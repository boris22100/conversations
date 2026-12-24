import time
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import os
import re
import secrets
from urllib.parse import urlencode

from pydantic import BaseModel
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
import httpx
import jwt

from .. import database as db_mod
from ..auth import ALGORITHM, COOKIE_SECURE, SECRET_KEY, create_session, create_token, hash_password
from ..services.common import (
    check_rate_limit,
    format_avatar_url,
    log_audit_event,
    parse_vip_ids,
    set_auth_cookie,
)

router = APIRouter()

OIDC_STATE_COOKIE = "conv_oidc_state"
_DISCOVERY_CACHE: dict[str, dict] = {}


def get_oidc_settings() -> dict:
    issuer = os.getenv("OIDC_ISSUER_URL", "").strip().rstrip("/")
    client_id = os.getenv("OIDC_CLIENT_ID", "").strip()
    client_secret = os.getenv("OIDC_CLIENT_SECRET", "").strip()
    redirect_uri = os.getenv("OIDC_REDIRECT_URI", "").strip()
    provider_name = os.getenv("OIDC_PROVIDER_NAME", "SSO / OIDC").strip() or "SSO / OIDC"
    scopes = os.getenv("OIDC_SCOPES", "openid profile email").strip() or "openid profile email"
    auto_provision = os.getenv("OIDC_AUTO_PROVISION", "true").strip().lower() in ("1", "true", "yes", "on")
    auto_link = os.getenv("OIDC_AUTO_LINK", "false").strip().lower() in ("1", "true", "yes", "on")
    # K2 : si défini (liste séparée par virgules), la liaison automatique n'accepte
    # que les e-mails vérifiés de ces domaines.
    auto_link_domains = tuple(
        d.strip().lower() for d in os.getenv("OIDC_AUTO_LINK_DOMAINS", "").split(",") if d.strip()
    )
    enabled = bool(issuer and client_id)
    return {
        "enabled": enabled,
        "issuer": issuer,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
        "provider_name": provider_name,
        "scopes": scopes,
        "auto_provision": auto_provision,
        "auto_link": auto_link,
        "auto_link_domains": auto_link_domains,
    }


def _resolve_redirect_uri(request: Request, cfg: dict) -> str:
    if cfg["redirect_uri"]:
        return cfg["redirect_uri"]
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return f"{proto}://{host}/api/auth/oidc/callback"


def _auto_link_email(claims: dict, cfg: dict) -> str | None:
    """K2 : retourne l'e-mail utilisable pour la liaison automatique, ou None.

    Conditions : OIDC_AUTO_LINK activé, claim email_verified True, e-mail COMPLET
    (jamais la partie locale) et domaine autorisé si OIDC_AUTO_LINK_DOMAINS est défini.
    """
    if not cfg.get("auto_link") or claims.get("email_verified") is not True:
        return None
    verified_email = str(claims.get("email") or "").strip().lower()
    if "@" not in verified_email:
        return None
    email_domain = verified_email.rsplit("@", 1)[1]
    if not email_domain:
        return None
    allowed_domains = cfg.get("auto_link_domains") or ()
    if allowed_domains and email_domain not in allowed_domains:
        return None
    return verified_email


async def _find_autolink_candidate(db, verified_email: str):
    """M11 : retrouve le compte local à lier par e-mail complet STOCKÉ et VÉRIFIÉ.

    Fail-closed : seuls les comptes dont la colonne users.email est renseignée
    (e-mails vérifiés stockés par le provisionnement OIDC) peuvent être liés ;
    les comptes déjà liés (oidc_sub non vide) sont exclus ; en cas d'ambiguïté,
    aucune liaison.
    """
    u_cur = await db.execute(
        "SELECT id, username, role, oidc_sub FROM users WHERE email != '' AND LOWER(email) = ?",
        (verified_email.strip().lower(),),
    )
    matches = [r for r in await u_cur.fetchall() if not r["oidc_sub"]]
    return matches[0] if len(matches) == 1 else None


async def _fetch_oidc_metadata(issuer: str) -> dict:
    if issuer in _DISCOVERY_CACHE:
        return _DISCOVERY_CACHE[issuer]
    well_known = f"{issuer}/.well-known/openid-configuration"
    async with httpx.AsyncClient(timeout=8.0) as client:
        res = await client.get(well_known)
        if res.status_code != 200:
            raise HTTPException(502, "Impossible de joindre le fournisseur OIDC (.well-known).")
        meta = res.json()
    _DISCOVERY_CACHE[issuer] = meta
    return meta


async def _exchange_and_verify_oidc(
    meta: dict,
    cfg: dict,
    code: str,
    code_verifier: str,
    redirect_uri: str,
    expected_nonce: str,
) -> dict:
    token_data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "client_id": cfg["client_id"],
        "code_verifier": code_verifier,
    }
    if cfg["client_secret"]:
        token_data["client_secret"] = cfg["client_secret"]

    async with httpx.AsyncClient(timeout=10.0) as client:
        tok_res = await client.post(meta["token_endpoint"], data=token_data)
        if tok_res.status_code != 200:
            raise HTTPException(401, "Échec de l'échange du code OIDC auprès du fournisseur.")
        tokens = tok_res.json()

    id_token = tokens.get("id_token")
    if not id_token:
        raise HTTPException(401, "id_token absent de la réponse OIDC.")

    jwks_uri = meta.get("jwks_uri")
    if not jwks_uri:
        raise HTTPException(502, "jwks_uri manquant dans la configuration OIDC.")

    jwk_client = jwt.PyJWKClient(jwks_uri)
    signing_key = jwk_client.get_signing_key_from_jwt(id_token)
    claims = jwt.decode(
        id_token,
        signing_key.key,
        algorithms=["RS256", "RS384", "RS512", "ES256", "ES384", "ES512", "EdDSA"],
        audience=cfg["client_id"],
        issuer=meta.get("issuer") or cfg["issuer"],
    )
    if expected_nonce and claims.get("nonce") != expected_nonce:
        raise HTTPException(401, "Nonce OIDC invalide.")
    return claims


def _sanitize_oidc_username(claims: dict) -> str:
    raw = (
        claims.get("preferred_username")
        or claims.get("nickname")
        or (str(claims.get("email") or "").split("@")[0])
        or f"sso_{hashlib.sha256(str(claims.get('sub', '')).encode()).hexdigest()[:10]}"
    )
    cleaned = re.sub(r"[^a-zA-Z0-9._-]", "_", str(raw).strip())[:24]
    if len(cleaned) < 3:
        cleaned = f"user_{cleaned}"[:24]
    return cleaned


@router.get("/api/auth/oidc/config")
async def oidc_public_config():
    cfg = get_oidc_settings()
    return {
        "enabled": cfg["enabled"],
        "provider_name": cfg["provider_name"] if cfg["enabled"] else "",
    }


# Redirection du callback OIDC mobile : scheme custom par défaut, mais App Links HTTPS
# recommandé (C3) — configurer MOBILE_OIDC_REDIRECT_URL=https://MON_DOMAINE/auth/callback
# et définir APP_LINK_HOST à la construction de l'APK + /.well-known/assetlinks.json côté serveur.
MOBILE_OIDC_REDIRECT = (os.getenv("MOBILE_OIDC_REDIRECT_URL") or "").strip() or "conversations://auth/callback"
_MOBILE_OIDC_CODES: dict[str, tuple[int, float]] = {}


class OidcMobileExchangePayload(BaseModel):
    code: str


def _issue_mobile_oidc_code(user_id: int) -> str:
    now = time.monotonic()
    expired = [k for k, (_, exp) in _MOBILE_OIDC_CODES.items() if exp <= now]
    for k in expired:
        _MOBILE_OIDC_CODES.pop(k, None)
    if len(_MOBILE_OIDC_CODES) >= 500:
        oldest = min(_MOBILE_OIDC_CODES, key=lambda k: _MOBILE_OIDC_CODES[k][1])
        _MOBILE_OIDC_CODES.pop(oldest, None)
    code = secrets.token_urlsafe(32)
    _MOBILE_OIDC_CODES[code] = (int(user_id), now + 60.0)
    return code


def _oidc_error_redirect(err_code: str, is_mobile: bool) -> RedirectResponse:
    target = f"{MOBILE_OIDC_REDIRECT}?{urlencode({'error': err_code})}" if is_mobile else f"/?oidc_error={err_code}"
    resp = RedirectResponse(url=target, status_code=302)
    resp.delete_cookie(OIDC_STATE_COOKIE)
    return resp


@router.get("/api/auth/oidc/login")
async def oidc_login(request: Request, client: str = ""):
    cfg = get_oidc_settings()
    if not cfg["enabled"]:
        raise HTTPException(404, "Authentification OIDC non configurée.")

    client_ip = request.client.host if request.client else "unknown"
    if not check_rate_limit(f"oidc:init:{client_ip}", 20, 60):
        raise HTTPException(429, "Trop de tentatives SSO. Réessaie dans une minute.")

    meta = await _fetch_oidc_metadata(cfg["issuer"])
    state_val = secrets.token_urlsafe(24)
    nonce_val = secrets.token_urlsafe(24)
    code_verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    code_challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    redirect_uri = _resolve_redirect_uri(request, cfg)

    params = {
        "response_type": "code",
        "client_id": cfg["client_id"],
        "redirect_uri": redirect_uri,
        "scope": cfg["scopes"],
        "state": state_val,
        "nonce": nonce_val,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    auth_url = f"{meta['authorization_endpoint']}?{urlencode(params)}"

    state_jwt = jwt.encode(
        {
            "state": state_val,
            "nonce": nonce_val,
            "cv": code_verifier,
            "ru": redirect_uri,
            "cm": client.strip().lower() == "mobile",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
        },
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    resp = RedirectResponse(url=auth_url, status_code=302)
    resp.set_cookie(
        key=OIDC_STATE_COOKIE,
        value=state_jwt,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        max_age=600,
    )
    return resp


@router.get("/api/auth/oidc/callback")
async def oidc_callback(
    request: Request,
    code: str = "",
    state: str = "",
    error: str = "",
):
    cfg = get_oidc_settings()
    if not cfg["enabled"]:
        raise HTTPException(404, "Authentification OIDC non configurée.")

    raw_cookie = request.cookies.get(OIDC_STATE_COOKIE)
    st_payload: dict | None = None
    is_mobile = False
    if raw_cookie:
        try:
            st_payload = jwt.decode(raw_cookie, SECRET_KEY, algorithms=[ALGORITHM])
            is_mobile = bool(st_payload.get("cm"))
        except jwt.PyJWTError:
            st_payload = None

    if error or not code or not state:
        return _oidc_error_redirect("cancelled", is_mobile)

    if not raw_cookie:
        return _oidc_error_redirect("state_missing", False)

    if st_payload is None:
        return _oidc_error_redirect("state_expired", False)

    if not secrets.compare_digest(str(st_payload.get("state", "")), state):
        return _oidc_error_redirect("state_mismatch", is_mobile)

    meta = await _fetch_oidc_metadata(cfg["issuer"])
    claims = await _exchange_and_verify_oidc(
        meta=meta,
        cfg=cfg,
        code=code,
        code_verifier=st_payload["cv"],
        redirect_uri=st_payload["ru"],
        expected_nonce=st_payload.get("nonce", ""),
    )

    sub = str(claims.get("sub") or "").strip()
    if not sub:
        raise HTTPException(401, "Identifiant unique (sub) manquant dans le jeton OIDC.")

    client_ip = request.client.host if request.client else "unknown"
    db = await db_mod.get_db()
    try:
        # 1. Recherche par oidc_sub déjà lié (seul chemin actif par défaut)
        cur = await db.execute(
            "SELECT id, username, role, email FROM users WHERE oidc_sub = ?", (sub,)
        )
        user_row = await cur.fetchone()
        just_linked = False

        # 2. Liaison automatique UNIQUEMENT si OIDC_AUTO_LINK=true ET email_verified=True
        #    K2/M11 : correspondance sur l'e-mail complet STOCKÉ et VÉRIFIÉ (colonne
        #    users.email), jamais sur la partie locale du username ; domaine
        #    restreint si OIDC_AUTO_LINK_DOMAINS est défini ; fail-closed.
        verified_email = _auto_link_email(claims, cfg)
        if not user_row and verified_email:
            existing = await _find_autolink_candidate(db, verified_email)
            if existing:
                await db.execute(
                    "UPDATE users SET oidc_sub = ? WHERE id = ?", (sub, existing["id"])
                )
                await log_audit_event(
                    db,
                    int(existing["id"]),
                    existing["username"],
                    "auth.oidc_link",
                    target_type="user",
                    target_id=existing["id"],
                    details=f"Liaison SSO par email vérifié ({verified_email})",
                    ip_address=client_ip,
                )
                await db.commit()
                user_row = existing
                just_linked = True

        # M11 : si le compte est déjà lié par sub mais n'a pas d'e-mail stocké
        # (comptes liés avant la v1.3.2), on complète avec l'e-mail vérifié.
        if user_row and verified_email and not user_row["email"]:
            await db.execute(
                "UPDATE users SET email = ? WHERE id = ? AND email = ''",
                (verified_email, user_row["id"]),
            )

        # 3. Provisionnement automatique d'un nouveau compte si autorisé (sans jamais écraser un compte existant)
        if not user_row:
            if not cfg["auto_provision"]:
                return _oidc_error_redirect("provision_disabled", is_mobile)

            # M12 : verrou d'écriture immédiat — un seul premier utilisateur admin.
            if not db.in_transaction:
                await db.execute("BEGIN IMMEDIATE")
            cnt_cur = await db.execute("SELECT COUNT(*) AS c FROM users")
            is_first_user = int((await cnt_cur.fetchone())["c"]) == 0
            role = "admin" if is_first_user else "member"

            base_uname = _sanitize_oidc_username(claims)
            final_uname = base_uname
            suffix = 1
            while True:
                chk = await db.execute("SELECT 1 FROM users WHERE LOWER(username) = LOWER(?)", (final_uname,))
                if not await chk.fetchone():
                    break
                suffix += 1
                final_uname = f"{base_uname[:20]}_{suffix}"

            display_name = str(claims.get("name") or "").strip()[:40]
            # M11 : on ne stocke l'e-mail que s'il est vérifié par l'IdP — la colonne
            # users.email ne contient que des e-mails vérifiés (fail-closed pour l'auto-link).
            stored_email = ""
            if claims.get("email_verified") is True:
                candidate = str(claims.get("email") or "").strip().lower()
                if "@" in candidate:
                    stored_email = candidate
            ins = await db.execute(
                "INSERT INTO users (username, password_hash, email, role, display_name, oidc_sub) VALUES (?, ?, ?, ?, ?, ?)",
                (final_uname, hash_password(secrets.token_urlsafe(32)), stored_email, role, display_name, sub),
            )
            new_uid = int(ins.lastrowid)
            await db.execute(
                "INSERT OR IGNORE INTO space_members (space_id, user_id, role) VALUES (1, ?, ?)",
                (new_uid, "owner" if role == "admin" else "member"),
            )

            if is_first_user:
                ch_cur = await db.execute(
                    "INSERT INTO channels (name, type, created_by) VALUES ('général', 'public', ?)",
                    (new_uid,),
                )
                await db.execute(
                    "INSERT INTO channel_members (channel_id, user_id) VALUES (?, ?)",
                    (ch_cur.lastrowid, new_uid),
                )
            else:
                pub_cur = await db.execute("SELECT id FROM channels WHERE type = 'public'")
                for ch in await pub_cur.fetchall():
                    await db.execute(
                        "INSERT OR IGNORE INTO channel_members (channel_id, user_id) VALUES (?, ?)",
                        (ch["id"], new_uid),
                    )

            await log_audit_event(
                db,
                new_uid,
                final_uname,
                "auth.oidc_register",
                target_type="user",
                target_id=new_uid,
                details=f"Provisionnement SSO ({role})",
                ip_address=client_ip,
            )
            await db.commit()
            user_id, username, user_role = new_uid, final_uname, role
        else:
            user_id, username, user_role = int(user_row["id"]), user_row["username"], user_row["role"]
            if not just_linked:
                await log_audit_event(
                    db,
                    user_id,
                    username,
                    "auth.oidc_login",
                    target_type="user",
                    target_id=user_id,
                    details="Connexion SSO OIDC",
                    ip_address=client_ip,
                )
                await db.commit()
    finally:
        await db.close()

    # K5 : le jeton embarque la version de session courante du compte.
    db = await db_mod.get_db()
    try:
        tv_cur = await db.execute("SELECT token_version FROM users WHERE id = ?", (user_id,))
        tv_row = await tv_cur.fetchone()
    finally:
        await db.close()
    if is_mobile:
        exchange_code = _issue_mobile_oidc_code(user_id)
        resp = RedirectResponse(url=f"{MOBILE_OIDC_REDIRECT}?{urlencode({'code': exchange_code})}", status_code=302)
        resp.delete_cookie(OIDC_STATE_COOKIE)
        return resp
    sid = await create_session(user_id, client_ip, request.headers.get("user-agent", ""))
    token = create_token(
        user_id, username, user_role, int(tv_row["token_version"]) if tv_row else 0, sid=sid
    )
    resp = RedirectResponse(url="/", status_code=302)
    resp.delete_cookie(OIDC_STATE_COOKIE)
    set_auth_cookie(resp, token)
    return resp


@router.post("/api/auth/oidc/exchange")
async def oidc_mobile_exchange(payload: OidcMobileExchangePayload, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    if not check_rate_limit(f"oidc:exchange:{client_ip}", 20, 60):
        raise HTTPException(429, "Trop de tentatives SSO. Réessaie dans une minute.")

    entry = _MOBILE_OIDC_CODES.pop((payload.code or "").strip(), None)
    if not entry or entry[1] <= time.monotonic():
        raise HTTPException(401, "Code d'échange SSO invalide ou expiré.")
    user_id = entry[0]

    db = await db_mod.get_db()
    try:
        cur = await db.execute(
            "SELECT id, username, display_name, bio, avatar, role, status, auto_away_minutes, vip_user_ids, totp_enabled, token_version FROM users WHERE id = ?",
            (user_id,),
        )
        row = await cur.fetchone()
    finally:
        await db.close()

    if not row:
        raise HTTPException(401, "Compte introuvable.")

    sid = await create_session(
        int(row["id"]), client_ip, request.headers.get("user-agent", "")
    )
    token = create_token(
        int(row["id"]), row["username"], row["role"], int(row["token_version"]), sid=sid
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": row["id"],
            "username": row["username"],
            "display_name": row["display_name"],
            "bio": row["bio"],
            "avatar_url": format_avatar_url(row["avatar"]),
            "role": row["role"],
            "status": row["status"],
            "auto_away_minutes": row["auto_away_minutes"],
            "vip_user_ids": parse_vip_ids(row["vip_user_ids"]),
            "totp_enabled": bool(row["totp_enabled"]),
        },
    }
