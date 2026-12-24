"""R4 — montée en couverture v1.5.0 : ws_router, webhooks, oidc, icons.

Objectif : porter les 4 modules les moins couverts (ws_router 70 %, webhooks 76 %,
oidc 75 %, icons 35 %) au niveau du reste de la suite, sans changer le code produit.
"""

import asyncio
import io
import json
import os

# Cookie Secure désactivé pour les tests (même convention que test_api.py) —
# à poser AVANT l'import des modules de l'application.
os.environ.setdefault("COOKIE_SECURE", "false")

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import app.database as db_mod
import app.main as main_mod
from app.main import app


# ---------------------------------------------------------------------------
# Fixtures isolées (délégation à conftest)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module", autouse=True)
def isolated_v150_db(isolated_db):
    """Délègue l'isolation BDD à la factory partagée de conftest."""
    return isolated_db


@pytest.fixture(scope="module")
def admin_client():
    with TestClient(app) as client:
        client.post("/api/auth/register", json={"username": "admin150", "password": "password123"})
        yield client


def _make_channel(admin: TestClient, name: str = "gen150") -> int:
    r = admin.post("/api/channels", json={"name": name, "type": "public", "member_ids": []})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _make_incoming_webhook(admin: TestClient, channel_id: int) -> dict:
    r = admin.post(
        "/api/admin/webhooks/incoming", json={"name": "Bot 150", "channel_id": channel_id}
    )
    assert r.status_code == 200, r.text
    return r.json()


def _recv_until(ws, frame_type: str, max_frames: int = 12) -> dict:
    """Lit les frames jusqu'au type voulu (la connexion émet une frame 'presence' à l'ouverture)."""
    for _ in range(max_frames):
        frame = ws.receive_json()
        if frame.get("type") == frame_type:
            return frame
    raise AssertionError(f"frame {frame_type} non reçue")


# ---------------------------------------------------------------------------
# icons.ensure_pwa_icons
# ---------------------------------------------------------------------------

def test_ensure_pwa_icons_generates_and_is_idempotent(tmp_path):
    from app.icons import ensure_pwa_icons

    static_dir = tmp_path / "static"
    ensure_pwa_icons(str(static_dir))
    paths = {}
    for size in (192, 512):
        p = static_dir / f"icon-{size}.png"
        assert p.is_file(), f"icône {size} manquante"
        with Image.open(p) as img:
            assert img.size == (size, size)
        paths[size] = p

    # Second appel : fichiers déjà présents -> aucune régénération.
    before = paths[512].stat().st_mtime_ns
    ensure_pwa_icons(str(static_dir))
    assert paths[512].stat().st_mtime_ns == before


# ---------------------------------------------------------------------------
# webhooks : _extract_webhook_payload (formats entrants)
# ---------------------------------------------------------------------------

def _extract(data):
    from app.api.webhooks import _extract_webhook_payload

    return _extract_webhook_payload(data)


def test_extract_webhook_payload_slack_text_is_strict():
    content, custom_user, strict = _extract({"text": "  Coucou  ", "username": "Robbie"})
    assert content == "Coucou"
    assert custom_user == "Robbie"
    assert strict is True


def test_extract_webhook_payload_content_and_username():
    content, custom_user, strict = _extract({"content": "Salut", "username": "X"})
    assert content == "Salut"
    assert custom_user == "X"
    assert strict is False


def test_extract_webhook_payload_title_message_combinations():
    assert _extract({"title": "T", "message": "M"})[0] == "**T**\nM"
    assert _extract({"title": "T"})[0] == "**T**"
    assert _extract({"message": "M"})[0] == "M"
    assert _extract({"title": "T", "msg": "M2"})[0] == "**T**\nM2"
    assert _extract({"title": "T", "description": "D"})[0] == "**T**\nD"


def test_extract_webhook_payload_alertmanager_alerts():
    payload = {
        "status": "firing",
        "alerts": [
            {"status": "firing", "labels": {"alertname": "Disque"}, "annotations": {"summary": "95 %"}},
            {"status": "resolved", "labels": {"alertname": "CPU"}, "annotations": {}},
            "pas-un-dict",
        ],
    }
    content, _, strict = _extract(payload)
    assert strict is False
    assert "🚨 **Disque** (firing) — 95 %" in content
    assert "✅ **CPU** (resolved)" in content


def test_extract_webhook_payload_now_alert_format():
    alert = {
        "alert": {"severity": "critical", "status": "firing", "entity_name": "srv-1", "message": "CPU à 98 %"},
        "username": "Maintenant",
    }
    content, custom_user, _ = _extract(alert)
    assert custom_user == "Maintenant"
    assert content.startswith("🚨 **[CRITICAL]**")
    assert "`srv-1`" in content and "(firing)" in content and "CPU à 98 %" in content

    resolved = _extract({"alert": {"severity": "info", "status": "resolved", "message": "Retour"}})[0]
    assert resolved.startswith("✅ **[INFO]**")
    assert "(resolved)" in resolved


def test_extract_webhook_payload_fallbacks():
    # dict inconnu -> bloc json
    content, _, _ = _extract({"foo": "bar", "n": 1})
    assert content.startswith("```json")
    # long dict tronqué à 4000
    big = {"blob": "x" * 9000}
    assert len(_extract(big)[0]) <= 4000
    # str simple
    assert _extract("  plain  ")[0] == "plain"
    # vide
    assert _extract({})[0] == ""
    assert _extract("")[0] == ""
    assert _extract(None)[0] == ""


# ---------------------------------------------------------------------------
# webhooks : webhook entrant (validation, limites, formats)
# ---------------------------------------------------------------------------

def test_incoming_webhook_trigger_paths(admin_client):
    channel_id = _make_channel(admin_client)
    hook = _make_incoming_webhook(admin_client, channel_id)
    token = hook["token"]
    url = f"/api/webhooks/in/{token}"

    # Corps vide -> 400
    r = admin_client.post(url, content=b"   ", headers={"content-type": "application/json"})
    assert r.status_code == 400

    # JSON invalide (et pas text/plain) -> 400
    r = admin_client.post(url, content=b"{oops", headers={"content-type": "application/json"})
    assert r.status_code == 400

    # text/plain non JSON -> accepté comme texte
    r = admin_client.post(url, content=b"Message brut", headers={"content-type": "text/plain"})
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True

    # Titre + message -> rendu markdown
    r = admin_client.post(url, json={"title": "Déploiement", "message": "OK"})
    assert r.status_code == 200

    # Payload > 64 Ko -> 413
    r = admin_client.post(url, json={"text": "x" * 70000})
    assert r.status_code == 413

    # Jeton inconnu -> 404
    r = admin_client.post("/api/webhooks/in/nope", json={"text": "hi"})
    assert r.status_code == 404


def test_incoming_webhook_avatar_lifecycle(admin_client):
    channel_id = _make_channel(admin_client, "gen150b")
    hook = _make_incoming_webhook(admin_client, channel_id)

    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (10, 200, 120)).save(buf, "PNG")
    png = buf.getvalue()

    # Fichier vide -> 400
    r = admin_client.post(
        f"/api/admin/webhooks/incoming/{hook['id']}/avatar",
        files={"file": ("a.png", b"", "image/png")},
    )
    assert r.status_code == 400

    # Format invalide -> 400
    r = admin_client.post(
        f"/api/admin/webhooks/incoming/{hook['id']}/avatar",
        files={"file": ("a.png", b"pas-une-image", "image/png")},
    )
    assert r.status_code == 400

    # Webhook inexistant -> 404
    r = admin_client.post(
        "/api/admin/webhooks/incoming/999999/avatar",
        files={"file": ("a.png", png, "image/png")},
    )
    assert r.status_code == 404

    # Upload OK puis suppression (y compris idempotence sur avatar absent)
    r = admin_client.post(
        f"/api/admin/webhooks/incoming/{hook['id']}/avatar",
        files={"file": ("a.png", png, "image/png")},
    )
    assert r.status_code == 200, r.text
    assert r.json()["avatar_url"]

    r = admin_client.delete(f"/api/admin/webhooks/incoming/{hook['id']}/avatar")
    assert r.status_code == 200
    r = admin_client.delete(f"/api/admin/webhooks/incoming/{hook['id']}/avatar")
    assert r.status_code == 200
    r = admin_client.delete("/api/admin/webhooks/incoming/999999/avatar")
    assert r.status_code == 404


def test_incoming_webhook_create_and_delete(admin_client):
    channel_id = _make_channel(admin_client, "gen150c")

    # Nom vide (espaces) -> 400
    r = admin_client.post("/api/admin/webhooks/incoming", json={"name": "   ", "channel_id": channel_id})
    assert r.status_code == 400

    r = admin_client.post("/api/admin/webhooks/incoming", json={"name": "Temp", "channel_id": channel_id})
    assert r.status_code == 200
    wid = r.json()["id"]

    r = admin_client.delete(f"/api/admin/webhooks/incoming/{wid}")
    assert r.status_code == 200


def test_outgoing_webhook_validation(admin_client):
    # Schéma non http(s) -> 400
    r = admin_client.post(
        "/api/admin/webhooks/outgoing",
        json={"name": "out", "target_url": "ftp://example.com/x"},
    )
    assert r.status_code == 400

    # URL privée (anti-SSRF) -> 400
    r = admin_client.post(
        "/api/admin/webhooks/outgoing",
        json={"name": "out", "target_url": "http://127.0.0.1:9090/hook"},
    )
    assert r.status_code == 400

    # URL publique -> 200
    r = admin_client.post(
        "/api/admin/webhooks/outgoing",
        json={"name": "out", "target_url": "https://example.com/hook", "trigger_word": "!dep", "secret": "s"},
    )
    assert r.status_code == 200, r.text
    wid = r.json()["id"]

    listing = admin_client.get("/api/admin/webhooks/outgoing").json()
    assert any(w["id"] == wid for w in listing)

    r = admin_client.delete(f"/api/admin/webhooks/outgoing/{wid}")
    assert r.status_code == 200


# ---------------------------------------------------------------------------
# ws_router : chemins d'authentification et cadence
# ---------------------------------------------------------------------------

def test_ws_rejects_token_version_mismatch(admin_client):
    """Utilise un compte dédié : l'incrément de token_version invaliderait le cookie admin."""
    inv = admin_client.post("/api/invites", json={"max_uses": 1, "expires_hours": 24}).json()["code"]
    member = TestClient(app)
    r = member.post(
        "/api/auth/register",
        json={"username": "stale150", "password": "password123", "invite_code": inv},
    )
    assert r.status_code == 200, r.text

    async def bump():
        db = await db_mod.get_db()
        try:
            await db.execute("UPDATE users SET token_version = token_version + 1 WHERE username = 'stale150'")
            await db.commit()
        finally:
            await db.close()

    asyncio.run(bump())
    with pytest.raises(Exception):
        with member.websocket_connect("/ws"):
            pass


def test_ws_rejects_deleted_user(admin_client):
    inv = admin_client.post("/api/invites", json={"max_uses": 1, "expires_hours": 24}).json()["code"]
    member = TestClient(app)
    r = member.post(
        "/api/auth/register",
        json={"username": "ghost150", "password": "password123", "invite_code": inv},
    )
    assert r.status_code == 200, r.text
    uid = int(r.json()["id"])

    r = admin_client.delete(f"/api/admin/users/{uid}")
    assert r.status_code in (200, 204), r.text

    with pytest.raises(Exception):
        with member.websocket_connect("/ws"):
            pass


def test_ws_non_dict_frame_ignored(admin_client):
    """Une frame JSON non-objet (liste, scalaire) est ignorée sans casser la connexion.

    (Un JSON réellement invalide fait mourir le handler côté TestClient sans frame de
    fermeture — en production uvicorn ferme avec 1000 ; non testable proprement ici.)
    """
    with admin_client.websocket_connect("/ws") as ws:
        _recv_until(ws, "presence")
        ws.send_json(["pas", "un", "objet"])
        ws.send_json(42)
        ws.send_json({"type": "ping", "ts": 4})
        assert _recv_until(ws, "pong")["type"] == "pong"


def test_ws_activity_then_ping(admin_client):
    with admin_client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "activity", "away": True})
        ws.send_json({"type": "ping", "ts": 1})
        assert _recv_until(ws, "pong")["type"] == "pong"


def test_ws_message_rate_limit_and_unknown_channel(admin_client):
    with admin_client.websocket_connect("/ws") as ws:
        # Canal inexistant : pas de broadcast, seul le rate-limit (10/10 s) répond.
        for _ in range(12):
            ws.send_json({"type": "message", "channel_id": 999999, "content": "spam"})
        frame = _recv_until(ws, "error")
        assert "rapide" in frame.get("detail", "")


def test_ws_empty_and_oversized_content_ignored(admin_client):
    channel_id = _make_channel(admin_client, "gen150ws")
    with admin_client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "message", "channel_id": channel_id, "content": "   "})
        ws.send_json({"type": "message", "channel_id": channel_id, "content": "x" * 4001})
        ws.send_json({"type": "message", "channel_id": channel_id, "content": ""})
        ws.send_json({"type": "ping", "ts": 2})
        assert _recv_until(ws, "pong")["type"] == "pong"


def test_ws_ping_revalidation_forced(admin_client, monkeypatch):
    """Force l'échéance de revalidation (last_authz_check > 300 s) avec un horloge factice."""
    from types import SimpleNamespace

    fake_loop = SimpleNamespace(time=lambda: 10_000_000.0)
    fake_asyncio = SimpleNamespace(
        TimeoutError=asyncio.TimeoutError,
        get_event_loop=lambda: fake_loop,
        wait_for=asyncio.wait_for,
    )
    monkeypatch.setattr("app.api.ws_router.asyncio", fake_asyncio)

    with admin_client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "ping", "ts": 3})
        assert _recv_until(ws, "pong")["type"] == "pong"


def test_ws_typing_broadcast(admin_client):
    channel_id = _make_channel(admin_client, "gen150t")
    with admin_client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "typing", "channel_id": channel_id})
        frame = _recv_until(ws, "typing")
        assert frame["channel_id"] == channel_id


# ---------------------------------------------------------------------------
# oidc : erreurs de flux + helpers
# ---------------------------------------------------------------------------

def _oidc_env(monkeypatch):
    monkeypatch.setenv("OIDC_ISSUER_URL", "https://sso.example.com")
    monkeypatch.setenv("OIDC_CLIENT_ID", "conversations-test")
    monkeypatch.setenv("OIDC_CLIENT_SECRET", "secret-test-150")
    monkeypatch.delenv("OIDC_REDIRECT_URI", raising=False)
    monkeypatch.delenv("OIDC_AUTO_LINK", raising=False)


def test_oidc_public_config_and_login_disabled(admin_client):
    with TestClient(app) as c:
        r = c.get("/api/auth/oidc/config")
        assert r.status_code == 200
        r = c.get("/api/auth/oidc/login", follow_redirects=False)
        assert r.status_code == 404


def test_oidc_login_redirect_sets_state_cookie(admin_client, monkeypatch):
    _oidc_env(monkeypatch)

    async def fake_metadata(issuer):
        return {
            "authorization_endpoint": "https://sso.example.com/authorize",
            "token_endpoint": "https://sso.example.com/token",
            "issuer": issuer,
        }

    import app.api.oidc as oidc

    monkeypatch.setattr(oidc, "_fetch_oidc_metadata", fake_metadata)
    with TestClient(app) as c:
        r = c.get("/api/auth/oidc/login", follow_redirects=False)
        assert r.status_code == 302, r.text
        assert r.headers["location"].startswith("https://sso.example.com/authorize?")
        assert "code_challenge_method=S256" in r.headers["location"]
        assert "conv_oidc_state=" in r.headers.get("set-cookie", "")


def test_oidc_callback_error_paths(admin_client, monkeypatch):
    _oidc_env(monkeypatch)

    with TestClient(app) as c:
        # Paramètre error renvoyé par l'IdP -> redirect "cancelled"
        r = c.get("/api/auth/oidc/callback?error=access_denied", follow_redirects=False)
        assert r.status_code == 302
        assert "oidc_error=cancelled" in r.headers["location"]

        # Callback sans cookie d'état -> state_missing
        r = c.get("/api/auth/oidc/callback?code=x&state=y", follow_redirects=False)
        assert r.status_code == 302
        assert "oidc_error=state_missing" in r.headers["location"]

        # Cookie d'état invalide -> state_expired
        c.cookies.set("conv_oidc_state", "garbage.jwt.value")
        r = c.get("/api/auth/oidc/callback?code=x&state=y", follow_redirects=False)
        assert r.status_code == 302
        assert "oidc_error=state_expired" in r.headers["location"]


def test_oidc_mobile_exchange_invalid_and_expired(admin_client):
    with TestClient(app) as c:
        r = c.post("/api/auth/oidc/exchange", json={"code": "inconnu"})
        assert r.status_code == 401

        import time

        import app.api.oidc as oidc

        oidc._MOBILE_OIDC_CODES["expired-code"] = (1, time.monotonic() - 1)
        r = c.post("/api/auth/oidc/exchange", json={"code": "expired-code"})
        assert r.status_code == 401


def test_oidc_mobile_exchange_valid(admin_client):
    import time

    import app.api.oidc as oidc

    async def uid():
        db = await db_mod.get_db()
        try:
            cur = await db.execute("SELECT id FROM users WHERE username = 'admin150'")
            return int((await cur.fetchone())["id"])
        finally:
            await db.close()

    admin_id = asyncio.run(uid())
    oidc._MOBILE_OIDC_CODES["valid-code-150"] = (admin_id, time.monotonic() + 60)
    with TestClient(app) as c:
        r = c.post("/api/auth/oidc/exchange", json={"code": "valid-code-150"})
        assert r.status_code == 200, r.text
        assert r.json().get("access_token")
        # code à usage unique
        r2 = c.post("/api/auth/oidc/exchange", json={"code": "valid-code-150"})
        assert r2.status_code == 401


def test_oidc_auto_link_email_rules(monkeypatch):
    import app.api.oidc as oidc

    cfg_on = {"auto_link": True, "auto_link_domains": ()}
    cfg_domains = {"auto_link": True, "auto_link_domains": ("corp.example.com",)}

    # désactivé -> None
    assert oidc._auto_link_email({"email_verified": True, "email": "a@b.c"}, {"auto_link": False}) is None
    # email non vérifié -> None
    assert oidc._auto_link_email({"email_verified": False, "email": "a@b.c"}, cfg_on) is None
    # email_verified absent -> None
    assert oidc._auto_link_email({"email": "a@b.c"}, cfg_on) is None
    # pas de @ -> None
    assert oidc._auto_link_email({"email_verified": True, "email": "localpart"}, cfg_on) is None
    # domaine hors liste -> None
    assert oidc._auto_link_email({"email_verified": True, "email": "a@evil.com"}, cfg_domains) is None
    # chemin nominal
    assert oidc._auto_link_email({"email_verified": True, "email": "A@Corp.Example.com"}, cfg_domains) == "a@corp.example.com"


def test_oidc_sanitize_username():
    import app.api.oidc as oidc

    assert oidc._sanitize_oidc_username({"preferred_username": "Jean Dupont!"}) == "Jean_Dupont_"
    assert oidc._sanitize_oidc_username({"nickname": "ab"}) == "user_ab"
    assert oidc._sanitize_oidc_username({"email": "moi@exemple.fr"}) == "moi"
    long = oidc._sanitize_oidc_username({"preferred_username": "a" * 40})
    assert len(long) <= 24
    fallback = oidc._sanitize_oidc_username({"sub": "abc"})
    assert fallback.startswith("sso_")


def test_oidc_find_autolink_candidate_ambiguous(admin_client):
    async def scenario():
        db = await db_mod.get_db()
        try:
            # Deux comptes locaux avec le même e-mail stocké -> ambiguïté -> None
            for i in (1, 2):
                await db.execute(
                    "INSERT INTO users (username, password_hash, email, role) VALUES (?, ?, ?, 'member')",
                    (f"duplicat{i}", "x", "double@corp.example.com"),
                )
            await db.commit()
            cand = await oidc_mod._find_autolink_candidate(db, "double@corp.example.com")
            assert cand is None

            # Un seul compte non lié -> candidat retourné
            await db.execute(
                "INSERT INTO users (username, password_hash, email, role) VALUES (?, ?, ?, 'member')",
                ("unique150", "x", "unique@corp.example.com"),
            )
            await db.commit()
            cand = await oidc_mod._find_autolink_candidate(db, "unique@corp.example.com")
            assert cand is not None and cand["username"] == "unique150"

            # E-mail absent -> None
            cand = await oidc_mod._find_autolink_candidate(db, "absent@corp.example.com")
            assert cand is None
        finally:
            await db.close()

    import app.api.oidc as oidc_mod

    asyncio.run(scenario())

# ---------------------------------------------------------------------------
# oidc : metadata discovery + échange (via client httpx factice)
# ---------------------------------------------------------------------------

class _FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload if payload is not None else {}

    def json(self):
        return self._payload


class _FakeAsyncClient:
    """Remplace httpx.AsyncClient dans le module oidc pour tester les erreurs d'échange."""

    behavior = {"meta_status": 200, "meta": {}, "token_status": 200, "token": {}, "calls": 0}

    def __init__(self, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get(self, url):
        _FakeAsyncClient.behavior["calls"] += 1
        return _FakeResponse(_FakeAsyncClient.behavior["meta_status"], _FakeAsyncClient.behavior["meta"])

    async def post(self, url, data=None):
        _FakeAsyncClient.behavior["calls"] += 1
        return _FakeResponse(_FakeAsyncClient.behavior["token_status"], _FakeAsyncClient.behavior["token"])


@pytest.fixture()
def fake_httpx(monkeypatch):
    import app.api.oidc as oidc

    _FakeAsyncClient.behavior = {"meta_status": 200, "meta": {}, "token_status": 200, "token": {}, "calls": 0}
    monkeypatch.setattr(oidc, "httpx", type("httpx_shim", (), {"AsyncClient": _FakeAsyncClient}))
    monkeypatch.setattr(oidc, "_DISCOVERY_CACHE", {})
    return _FakeAsyncClient.behavior


def test_oidc_metadata_http_error_and_cache(fake_httpx):
    import app.api.oidc as oidc
    from fastapi import HTTPException

    fake_httpx["meta_status"] = 500
    with pytest.raises(HTTPException) as exc:
        asyncio.run(oidc._fetch_oidc_metadata("https://sso.example.com"))
    assert exc.value.status_code == 502

    fake_httpx["meta_status"] = 200
    fake_httpx["meta"] = {"issuer": "https://sso.example.com", "token_endpoint": "https://sso.example.com/token"}
    meta = asyncio.run(oidc._fetch_oidc_metadata("https://sso.example.com"))
    assert meta["issuer"] == "https://sso.example.com"
    calls_after_first = fake_httpx["calls"]

    # second appel : servi depuis le cache (aucun appel HTTP)
    asyncio.run(oidc._fetch_oidc_metadata("https://sso.example.com"))
    assert fake_httpx["calls"] == calls_after_first


def test_oidc_exchange_error_paths(fake_httpx):
    import app.api.oidc as oidc
    from fastapi import HTTPException

    cfg = {"client_id": "cid", "client_secret": "sec", "issuer": "https://sso.example.com"}
    meta = {
        "issuer": "https://sso.example.com",
        "token_endpoint": "https://sso.example.com/token",
        "jwks_uri": "https://sso.example.com/jwks",
    }

    # Échange refusé par l'IdP -> 401
    fake_httpx["token_status"] = 400
    with pytest.raises(HTTPException) as exc:
        asyncio.run(oidc._exchange_and_verify_oidc(meta, cfg, "code", "cv", "ru", "nonce"))
    assert exc.value.status_code == 401

    # id_token absent -> 401
    fake_httpx["token_status"] = 200
    fake_httpx["token"] = {"access_token": "x"}
    with pytest.raises(HTTPException) as exc:
        asyncio.run(oidc._exchange_and_verify_oidc(meta, cfg, "code", "cv", "ru", "nonce"))
    assert exc.value.status_code == 401

    # jwks_uri manquant -> 502
    fake_httpx["token"] = {"id_token": "pretend.jwt"}
    meta_no_jwks = {k: v for k, v in meta.items() if k != "jwks_uri"}
    with pytest.raises(HTTPException) as exc:
        asyncio.run(oidc._exchange_and_verify_oidc(meta_no_jwks, cfg, "code", "cv", "ru", "nonce"))
    assert exc.value.status_code == 502


async def _fake_metadata_ok(issuer):
    return {
        "issuer": issuer,
        "token_endpoint": "https://sso.example.com/token",
        "jwks_uri": "https://sso.example.com/jwks",
        "authorization_endpoint": "https://sso.example.com/authorize",
    }


async def _fake_exchange_no_sub(meta, cfg, code, code_verifier, redirect_uri, expected_nonce):
    return {}  # claims sans sub


def test_oidc_sub_missing_rejected(admin_client, monkeypatch):
    """Callback avec état valide mais claims sans sub -> 401 (jamais de provisionnement vide)."""
    import app.api.oidc as oidc

    _oidc_env(monkeypatch)
    monkeypatch.setattr(oidc, "_fetch_oidc_metadata", _fake_metadata_ok)
    monkeypatch.setattr(oidc, "_exchange_and_verify_oidc", _fake_exchange_no_sub)
    with TestClient(app) as c:
        r = c.get("/api/auth/oidc/login", follow_redirects=False)
        assert r.status_code == 302
        # Rejouer le callback avec le cookie d'état et le state du cookie
        import jwt as pyjwt

        from app.auth import ALGORITHM, SECRET_KEY

        raw = c.cookies.get("conv_oidc_state")
        st = pyjwt.decode(raw, SECRET_KEY, algorithms=[ALGORITHM])
        r2 = c.get(
            f"/api/auth/oidc/callback?code=good&state={st['state']}",
            follow_redirects=False,
        )
        assert r2.status_code == 401, r2.text
