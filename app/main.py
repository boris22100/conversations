import asyncio
import logging
import os
import re
import time
import uuid
from contextlib import asynccontextmanager
from contextvars import ContextVar
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import admin, auth, channels, export, spaces, media, messages, observability, oidc, polls, profile, webhooks, ws_router
from .auth import validate_env_secrets
from .database import DATA_DIR, DB_PATH, UPLOAD_DIR, init_db
from .icons import ensure_pwa_icons
from .push import ensure_vapid_keys
from .services.common import _RATE_BUCKETS, run_retention_and_maintenance  # noqa: F401
from .services.metrics import record_http_request
from .version import APP_VERSION

# B7 : identifiant de corrélation par requête, propagé dans les logs applicatifs.
# Toute ligne de log peut inclure %(request_id)s ; le middleware renvoie aussi
# l'identifiant au client via l'en-tête X-Request-ID.
_REQUEST_ID_CTX: ContextVar[str] = ContextVar("request_id", default="-")
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def get_request_id() -> str:
    return _REQUEST_ID_CTX.get()


_base_log_record_factory = logging.getLogRecordFactory()


def _request_id_log_record_factory(*args, **kwargs):
    record = _base_log_record_factory(*args, **kwargs)
    record.request_id = _REQUEST_ID_CTX.get()
    return record


logging.setLogRecordFactory(_request_id_log_record_factory)

logger = logging.getLogger(__name__)


async def _periodic_maintenance_loop():
    try:
        await asyncio.sleep(30)
        while True:
            try:
                await run_retention_and_maintenance(vacuum=False)
            except Exception:
                pass
            # B9 : contrôle d'intégrité SQLite journalier (integrity_check complet,
            # plus exhaustif que le quick_check du démarrage).
            try:
                from . import database as db_mod

                db = await db_mod.get_db()
                try:
                    cur = await db.execute("PRAGMA integrity_check(20);")
                    first = await cur.fetchone()
                    if not first or first[0] != "ok":
                        problems = [str(first[0]) if first else "unknown"]
                        while len(problems) < 20:
                            row = await cur.fetchone()
                            if not row:
                                break
                            problems.append(str(row[0]))
                        logger.error("SQLite integrity_check KO : %s", "; ".join(problems))
                finally:
                    await db.close()
            except Exception:
                logger.exception("integrity_check journalier en échec")
            await asyncio.sleep(86400)
    except asyncio.CancelledError:
        pass


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Commun #4 : refuse de démarrer avec un secret copié depuis la documentation.
    validate_env_secrets()
    await init_db()
    ensure_vapid_keys()
    ensure_pwa_icons()
    # Présence WS cloisonnée : chaque utilisateur ne voit que les membres de ses espaces.
    from .services.common import presence_scope_for
    from .ws import manager
    manager.presence_scope_fn = presence_scope_for
    maint_task = asyncio.create_task(_periodic_maintenance_loop())
    try:
        yield
    finally:
        maint_task.cancel()
        try:
            await maint_task
        except asyncio.CancelledError:
            pass
        # A4 : fermeture gracieuse — annonce l'arrêt aux clients WebSocket,
        # vide les files d'envoi bornées et ferme les sockets (code 1001).
        try:
            from .ws import manager

            await asyncio.wait_for(manager.shutdown(), timeout=10.0)
        except Exception:
            pass


app = FastAPI(title="Conversations", version=APP_VERSION, lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.mount("/static", StaticFiles(directory="app/static"), name="static")


# Commun #3 : défense CSRF complémentaire à SameSite=Lax (qui laisse passer les
# sous-domaines voisins). Toute requête de modification authentifiée PAR COOKIE doit
# prouver qu'elle vient du même site : en-tête Sec-Fetch-Site des navigateurs modernes
# ou en-tête Origin. Les routes à authentification propre (webhooks à jeton, callback
# OIDC) et les clients non-navigateurs (aucun de ces en-têtes) ne sont pas concernés.
_MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_CSRF_EXEMPT_PREFIXES = (
    "/api/webhooks/in/",       # authentification par jeton d'URL
    "/api/auth/oidc/callback",  # redirection signée du fournisseur d'identité
)


def _allowed_request_hosts(request: Request) -> set[str]:
    hosts = set()
    for header in ("host", "x-forwarded-host"):
        raw = request.headers.get(header, "")
        for part in raw.split(","):
            part = part.strip().lower()
            if part:
                hosts.add(part.split(":")[0] if ":" not in part else part)
    if not hosts:
        hosts.add(request.url.netloc.lower())
    return hosts


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    """B7 : X-Request-ID entrant réutilisé s'il est sûr, sinon généré ;
    renvoyé en réponse et injecté dans tous les enregistrements de log."""
    rid = (request.headers.get("x-request-id") or "").strip()
    if not _REQUEST_ID_RE.fullmatch(rid):
        rid = uuid.uuid4().hex[:16]
    token = _REQUEST_ID_CTX.set(rid)
    try:
        response = await call_next(request)
    finally:
        _REQUEST_ID_CTX.reset(token)
    response.headers["X-Request-ID"] = rid
    return response


@app.middleware("http")
async def csrf_origin_middleware(request: Request, call_next):
    if request.method in _MUTATING_METHODS and not request.url.path.startswith(_CSRF_EXEMPT_PREFIXES):
        if request.cookies.get("conv_token"):
            sec_fetch_site = (request.headers.get("sec-fetch-site") or "").lower()
            origin = (request.headers.get("origin") or "").strip()
            if sec_fetch_site:
                if sec_fetch_site not in ("same-origin", "none"):
                    return JSONResponse({"detail": "Requête cross-site refusée."}, status_code=403)
            elif origin:
                try:
                    origin_host = urlparse(origin).netloc.lower()
                except Exception:
                    origin_host = ""
                allowed = _allowed_request_hosts(request)
                if not origin_host or not any(
                    origin_host == h or origin_host.split(":")[0] == str(h).split(":")[0] for h in allowed
                ):
                    return JSONResponse({"detail": "Origine non autorisée."}, status_code=403)
            # Ni Sec-Fetch-Site ni Origin : client non-navigateur (curl, intégrations).
            # Un navigateur moderne enverrait au minimum Sec-Fetch-Site.
    return await call_next(request)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    record_http_request(request.method, response.status_code, time.perf_counter() - start)
    if request.url.path.startswith("/static/"):
        response.headers.setdefault("Cache-Control", "public, max-age=86400")
    elif request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    elif request.url.path == "/":
        response.headers.setdefault("Cache-Control", "no-cache")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; manifest-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
        "connect-src 'self' ws: wss:; style-src 'self' 'unsafe-inline'; script-src 'self'",
    )
    return response


app.include_router(media.router)
app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(export.router)
app.include_router(oidc.router)
app.include_router(spaces.router)
app.include_router(channels.router)
app.include_router(messages.router)
app.include_router(polls.router)
app.include_router(webhooks.router)
app.include_router(admin.router)
app.include_router(observability.router)
app.include_router(ws_router.router)


# ---------------------------------------------------------------------------
# B8 : sondes de vivacité et de préparation (orchestration / supervision)
# ---------------------------------------------------------------------------


@app.get("/livez")
async def livez():
    """Process vivant, sans dépendance externe — utilisé par le redémarrage auto."""
    return {"ok": True}


@app.get("/readyz")
async def readyz():
    """Prêt à servir : la BDD répond et le schéma est à la version attendue."""
    from . import database as db_mod
    from .database import SCHEMA_VERSION

    try:
        db = await db_mod.get_db()
        try:
            cur = await db.execute("SELECT 1;")
            await cur.fetchone()
            ver_cur = await db.execute("PRAGMA user_version;")
            version = int((await ver_cur.fetchone())[0])
        finally:
            await db.close()
        if version != SCHEMA_VERSION:
            return JSONResponse(
                {"ok": False, "reason": "schema_version", "expected": SCHEMA_VERSION, "actual": version},
                status_code=503,
            )
        return {"ok": True}
    except Exception:
        return JSONResponse({"ok": False, "reason": "database"}, status_code=503)


@app.get("/.well-known/assetlinks.json")
async def digital_asset_links():
    """App Links Android (C3) : déposez le fichier généré par Android Studio
    (Digital Asset Links, signé avec la clé de l'APK) dans /data/assetlinks.json."""
    dal_path = os.path.join(DATA_DIR, "assetlinks.json")
    if os.path.exists(dal_path):
        return FileResponse(dal_path, media_type="application/json", headers={"Cache-Control": "public, max-age=300"})
    return JSONResponse([], headers={"Cache-Control": "public, max-age=300"})
