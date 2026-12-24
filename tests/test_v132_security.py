"""Régressions sécurité v1.3.2 (M1, M2, M4, M5, M8, M9 — C1/C2 voir test_spaces.py)."""

import asyncio

import pytest
from fastapi.testclient import TestClient

import app.database as db_mod
import app.main as main_mod
import app.services.common as common_mod
from app.main import app


@pytest.fixture(scope="module", autouse=True)
def isolated_v132_db(tmp_path_factory):
    tmp_dir = tmp_path_factory.mktemp("conv_v132")
    orig_data = db_mod.DATA_DIR
    orig_db = db_mod.DB_PATH
    orig_up = db_mod.UPLOAD_DIR
    orig_main_db = main_mod.DB_PATH
    orig_main_up = main_mod.UPLOAD_DIR

    db_mod.DATA_DIR = str(tmp_dir)
    db_mod.DB_PATH = str(tmp_dir / "conversations.db")
    db_mod.UPLOAD_DIR = str(tmp_dir / "uploads")
    main_mod.DB_PATH = db_mod.DB_PATH
    main_mod.UPLOAD_DIR = db_mod.UPLOAD_DIR

    # Les buckets de rate-limit sont en mémoire et partagés par toute la session
    # pytest (mêmes clés user_id=1, même IP testclient) — on repart à zéro pour
    # éviter les 429 inter-modules.
    common_mod._RATE_BUCKETS.clear()

    yield

    db_mod.DATA_DIR = orig_data
    db_mod.DB_PATH = orig_db
    db_mod.UPLOAD_DIR = orig_up
    main_mod.DB_PATH = orig_main_db
    main_mod.UPLOAD_DIR = orig_main_up


@pytest.fixture(scope="module")
def admin_client():
    with TestClient(app) as client:
        client.post("/api/auth/register", json={"username": "admin132", "password": "password123"})
        yield client


def _register(admin: TestClient, username: str) -> None:
    """Crée un utilisateur via un client séparé (ne touche pas au cookie de l'admin)."""
    _inv_resp = admin.post("/api/invites", json={"max_uses": 5, "expires_hours": 24})
    assert _inv_resp.status_code == 200, _inv_resp.text
    inv = _inv_resp.json()["code"]
    with TestClient(app) as member:
        r = member.post(
            "/api/auth/register",
            json={"username": username, "password": "password123", "invite_code": inv},
        )
        assert r.status_code == 200, r.text


def _chan_id(client: TestClient) -> int:
    chans = client.get("/api/channels").json()
    return chans[0]["id"]


# ---------------------------------------------------------------------------
# M1 : SSRF webhooks sortants — IP privées / identifiants / hôtes locaux refusés
# ---------------------------------------------------------------------------

def test_m1_outgoing_webhook_ssrf_blocked(admin_client, monkeypatch):
    base = {"name": "ssrf132", "channel_id": _chan_id(admin_client)}

    # Boucle locale (résolue) -> refusée
    r = admin_client.post("/api/admin/webhooks/outgoing", json={**base, "target_url": "http://127.0.0.1:9090/hook"})
    assert r.status_code == 400, r.text

    # Identifiants dans l'URL -> refusés (avant toute résolution DNS)
    r = admin_client.post(
        "/api/admin/webhooks/outgoing", json={**base, "target_url": "http://user:pass@10.0.0.5/hook"}
    )
    assert r.status_code == 400, r.text

    # Hôte local explicite -> refusé
    r = admin_client.post(
        "/api/admin/webhooks/outgoing", json={**base, "target_url": "http://alertmanager.internal:9093/hook"}
    )
    assert r.status_code == 400, r.text

    # Lien metadata cloud -> refusé (link-local)
    r = admin_client.post(
        "/api/admin/webhooks/outgoing", json={**base, "target_url": "http://169.254.169.254/latest/meta-data"}
    )
    assert r.status_code == 400, r.text

    # Échappatoire documentée pour un usage interne (Alertmanager, etc.)
    monkeypatch.setenv("WEBHOOKS_ALLOW_PRIVATE", "true")
    try:
        r = admin_client.post(
            "/api/admin/webhooks/outgoing", json={**base, "target_url": "http://127.0.0.1:9090/hook"}
        )
        assert r.status_code == 200, r.text
    finally:
        monkeypatch.delenv("WEBHOOKS_ALLOW_PRIVATE", raising=False)


# ---------------------------------------------------------------------------
# M2 : allowlist MIME des uploads — types actifs refusés, documents sûrs acceptés
# ---------------------------------------------------------------------------

def test_m2_upload_mime_allowlist(admin_client):
    cid = _chan_id(admin_client)

    # Types actifs / dangereux -> 400
    for name, mime in [
        ("page.html", "text/html"),
        ("page.xhtml", "application/xhtml+xml"),
        ("vector.svg", "image/svg+xml"),
        ("doc.xml", "application/xml"),
        ("script.js", "text/javascript"),
    ]:
        r = admin_client.post(
            f"/api/channels/{cid}/upload",
            files={"file": (name, b"<html><script>alert(1)</script></html>", mime)},
            data={"content": "", "is_voice": "false"},
        )
        assert r.status_code == 400, f"{mime} devrait être refusé : {r.status_code} {r.text}"

    # Documents sûrs -> 200
    for name, mime, payload in [
        ("note.txt", "text/plain", b"hello"),
        ("doc.pdf", "application/pdf", b"%PDF-1.4 fake"),
        ("data.json", "application/json", b"{}"),
    ]:
        r = admin_client.post(
            f"/api/channels/{cid}/upload",
            files={"file": (name, payload, mime)},
            data={"content": "", "is_voice": "false"},
        )
        assert r.status_code == 200, f"{mime} devrait être accepté : {r.status_code} {r.text}"


# ---------------------------------------------------------------------------
# M4 : bcrypt 72 octets — mot de passe trop long -> 400 (et non 500)
# ---------------------------------------------------------------------------

def test_m4_password_over_72_bytes_rejected(admin_client):
    long_pwd = "x" * 73
    r = admin_client.post("/api/auth/register", json={"username": "longpwd132", "password": long_pwd})
    assert r.status_code == 400, r.text
    assert "72" in r.json().get("detail", "")

    r = admin_client.post("/api/auth/login", json={"username": "admin132", "password": long_pwd})
    assert r.status_code == 400, r.text


# ---------------------------------------------------------------------------
# M5 : /api/settings réservé aux administrateurs
# ---------------------------------------------------------------------------

def test_m5_settings_admin_only(admin_client):
    _register(admin_client, "member132")

    with TestClient(app) as member:
        login = member.post("/api/auth/login", json={"username": "member132", "password": "password123"})
        assert login.status_code == 200, login.text
        r = member.get("/api/settings")
        assert r.status_code == 403, r.text

    r = admin_client.get("/api/settings")
    assert r.status_code == 200, r.text


# ---------------------------------------------------------------------------
# M8 : invitations illimitées (max_uses=0) acceptées sur join
# ---------------------------------------------------------------------------

def test_m8_unlimited_invite_join(admin_client):
    r = admin_client.post("/api/spaces", json={"name": "Espace M8"})
    assert r.status_code == 200, r.text
    space_id = r.json()["id"]

    r = admin_client.post("/api/invites", json={"max_uses": 0, "expires_hours": 24, "space_id": space_id})
    assert r.status_code == 200, r.text
    code = r.json()["code"]

    _register(admin_client, "joiner132")
    with TestClient(app) as joiner:
        login = joiner.post("/api/auth/login", json={"username": "joiner132", "password": "password123"})
        assert login.status_code == 200, login.text

        r = joiner.post(f"/api/invites/{code}/join")
        assert r.status_code == 200, f"Une invitation max_uses=0 doit être acceptée : {r.text}"
        spaces = joiner.get("/api/spaces").json()
        assert any(s["id"] == space_id for s in spaces)

        # Re-join idempotent (déjà membre) — ne doit pas consommer ni échouer
        r2 = joiner.post(f"/api/invites/{code}/join")
        assert r2.status_code in (200, 400), r2.text


# ---------------------------------------------------------------------------
# M9 : activation du 2FA protégée par mot de passe
# ---------------------------------------------------------------------------

def test_m9_2fa_verify_requires_password(admin_client):
    # 1. Sans champ password -> 422 (validation Pydantic)
    r = admin_client.post("/api/profile/2fa/verify", json={"code": "123456"})
    assert r.status_code == 422, r.text

    # 2. Avec un mauvais mot de passe -> 400 (avant même la vérification TOTP)
    setup = admin_client.post("/api/profile/2fa/setup")
    assert setup.status_code == 200, setup.text
    r = admin_client.post("/api/profile/2fa/verify", json={"code": "000000", "password": "mauvais-mot-de-passe"})
    assert r.status_code == 400, r.text
    assert "Mot de passe incorrect" in r.json()["detail"]


def test_m9_2fa_setup_refused_when_already_enabled(admin_client):
    setup = admin_client.post("/api/profile/2fa/setup")
    assert setup.status_code == 200, setup.text

    # Simule un 2FA déjà actif
    async def force_enable():
        db = await db_mod.get_db()
        try:
            await db.execute("UPDATE users SET totp_enabled = 1 WHERE username = 'admin132'")
            await db.commit()
        finally:
            await db.close()

    asyncio.run(force_enable())

    r = admin_client.post("/api/profile/2fa/setup")
    assert r.status_code == 400, "setup doit refuser un compte déjà protégé par 2FA"
    assert "déjà actif" in r.json()["detail"]

    # Nettoyage pour les autres tests du module
    async def force_disable():
        db = await db_mod.get_db()
        try:
            await db.execute("UPDATE users SET totp_enabled = 0, totp_secret = '' WHERE username = 'admin132'")
            await db.commit()
        finally:
            await db.close()

    asyncio.run(force_disable())
