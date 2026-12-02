import pytest
from fastapi.testclient import TestClient

import app.database as db_mod
import app.main as main_mod
from app.main import app


@pytest.fixture(scope="module", autouse=True)
def isolated_security_db(tmp_path_factory):
    tmp_dir = tmp_path_factory.mktemp("conv_sec")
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

    yield

    db_mod.DATA_DIR = orig_data
    db_mod.DB_PATH = orig_db
    db_mod.UPLOAD_DIR = orig_up
    main_mod.DB_PATH = orig_main_db
    main_mod.UPLOAD_DIR = orig_main_up


def _make_client():
    return TestClient(app)


def test_security_headers_and_negative_limit():
    with _make_client() as client:
        res = client.get("/api/setup-status")
        assert res.status_code == 200
        assert res.headers.get("X-Content-Type-Options") == "nosniff"
        assert res.headers.get("X-Frame-Options") == "DENY"
        assert "Content-Security-Policy" in res.headers

        # Création premier admin
        r = client.post("/api/auth/register", json={"username": "secadmin", "password": "password123"})
        assert r.status_code == 200

        # M1 : limit négatif ne doit pas planter ni contourner la borne
        r_msgs = client.get("/api/channels/1/messages?limit=-5")
        assert r_msgs.status_code == 200


def test_xss_reaction_rejected():
    with _make_client() as client:
        client.post("/api/auth/login", json={"username": "secadmin", "password": "password123"})
        # Crée un message via WS pour obtenir un msg_id
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"type": "message", "channel_id": 1, "content": "Hello security"})
            event = ws.receive_json()
            while event.get("type") != "message":
                event = ws.receive_json()
            msg_id = event["message"]["id"]

        # C1 : payload XSS rejeté (422)
        bad = client.post(f"/api/messages/{msg_id}/reactions", json={"emoji": "');alert(1)//"})
        assert bad.status_code == 422

        # Emoji valide accepté (200)
        good = client.post(f"/api/messages/{msg_id}/reactions", json={"emoji": "🔥"})
        assert good.status_code == 200


def test_demoted_admin_and_deleted_user_revoked_immediately():
    with _make_client() as admin_client, _make_client() as bob_client:
        admin_client.post("/api/auth/login", json={"username": "secadmin", "password": "password123"})
        inv = admin_client.post("/api/invites", json={"max_uses": 5, "expires_hours": 24}).json()["code"]

        r = bob_client.post("/api/auth/register", json={"username": "bobsec", "password": "password123", "invite_code": inv})
        assert r.status_code == 200
        bob_id = r.json()["id"]

        # Promouvoir bob admin -> bob crée une invite (200)
        admin_client.patch(f"/api/admin/users/{bob_id}/role", json={"role": "admin"})
        assert bob_client.post("/api/invites", json={"max_uses": 1, "expires_hours": 1}).status_code == 200

        # E1 : Rétrograder bob -> son cookie existant est immédiatement bloqué (403)
        admin_client.patch(f"/api/admin/users/{bob_id}/role", json={"role": "member"})
        assert bob_client.post("/api/invites", json={"max_uses": 1, "expires_hours": 1}).status_code == 403

        # E2 : Supprimer bob -> son cookie existant prend 401 sur l'API
        admin_client.delete(f"/api/admin/users/{bob_id}")
        assert bob_client.get("/api/channels").status_code == 401
