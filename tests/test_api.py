import os
import tempfile

# Isole DATA_DIR avant l'import des modules de l'application
_TEST_DIR = tempfile.mkdtemp(prefix="conversations_test_")
os.environ["DATA_DIR"] = _TEST_DIR
os.environ["COOKIE_SECURE"] = "false"

import pytest
from fastapi.testclient import TestClient
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_setup_and_first_admin(client):
    r = client.get("/api/setup-status")
    assert r.status_code == 200
    assert r.json()["initialized"] is False

    r = client.post("/api/auth/register", json={"username": "admin", "password": "password123"})
    assert r.status_code == 200
    data = r.json()
    assert data["username"] == "admin"
    assert data["role"] == "admin"

    r = client.get("/api/setup-status")
    assert r.json()["initialized"] is True


def test_invites_and_member_registration(client):
    # Admin crée une invitation
    r = client.post("/api/invites", json={"max_uses": 1, "expires_hours": 24})
    assert r.status_code == 200
    code = r.json()["code"]

    # Un second client s'inscrit avec l'invitation
    with TestClient(app) as member_client:
        r = member_client.post(
            "/api/auth/register",
            json={"username": "alice", "password": "password123", "invite_code": code},
        )
        assert r.status_code == 200
        assert r.json()["role"] == "member"

        # Vérifie qu'un membre n'a pas accès à l'admin
        assert member_client.get("/api/invites").status_code == 403

        # Réutilisation impossible (max_uses=1)
        r = member_client.post(
            "/api/auth/register",
            json={"username": "bob", "password": "password123", "invite_code": code},
        )
        assert r.status_code == 403


def test_profile_status_and_vip(client):
    users = client.get("/api/users").json()
    alice = next(u for u in users if u["username"] == "alice")

    r = client.patch(
        "/api/profile",
        json={
            "display_name": "Boris Admin",
            "bio": "En maintenance",
            "status": "busy",
            "auto_away_minutes": 15,
            "vip_user_ids": [alice["id"]],
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["display_name"] == "Boris Admin"
    assert body["status"] == "busy"
    assert body["auto_away_minutes"] == 15
    assert body["vip_user_ids"] == [alice["id"]]


def test_channels_ws_messages_search_reactions_and_delete(client):
    r = client.post("/api/channels", json={"name": "infra-tests", "type": "public", "member_ids": []})
    assert r.status_code == 200
    chan_id = r.json()["id"]

    # Envoi d'un message via WebSocket
    with client.websocket_connect("/ws") as ws:
        presence = ws.receive_json()
        assert presence["type"] == "presence"

        ws.send_json({"type": "message", "channel_id": chan_id, "content": "Déploiement nginx validé"})
        event = ws.receive_json()
        assert event["type"] == "message"
        msg_id = event["message"]["id"]
        assert event["message"]["content"] == "Déploiement nginx validé"

    # Recherche FTS5
    r = client.get("/api/search", params={"q": "nginx"})
    assert r.status_code == 200
    assert any(m["id"] == msg_id for m in r.json())

    # Réaction (ajout puis retrait)
    r = client.post(f"/api/messages/{msg_id}/reactions", json={"emoji": "🚀"})
    assert r.status_code == 200
    assert "🚀" in r.json()["reactions"]

    r = client.post(f"/api/messages/{msg_id}/reactions", json={"emoji": "🚀"})
    assert "🚀" not in r.json()["reactions"]

    # Suppression du message
    assert client.delete(f"/api/messages/{msg_id}").status_code == 200


def test_upload_and_download_file(client):
    chans = client.get("/api/channels").json()
    chan_id = chans[0]["id"]

    r = client.post(
        f"/api/channels/{chan_id}/upload",
        files={"file": ("note.txt", b"hello conversations", "text/plain")},
        data={"content": "Fichier joint", "is_voice": "false"},
    )
    assert r.status_code == 200
    att_id = r.json()["attachments"][0]["id"]

    dl = client.get(f"/api/files/{att_id}")
    assert dl.status_code == 200
    assert dl.content == b"hello conversations"


def test_jitsi_and_webhooks(client):
    # Config Jitsi
    r = client.put("/api/admin/settings", json={"jitsi_url": "https://jitsi.example.org"})
    assert r.status_code == 200
    assert r.json()["jitsi_url"] == "https://jitsi.example.org"

    chans = client.get("/api/channels").json()
    chan_id = chans[0]["id"]

    r = client.post(f"/api/channels/{chan_id}/jitsi")
    assert r.status_code == 200
    assert r.json()["url"].startswith("https://jitsi.example.org/conv-")

    # Webhook entrant
    r = client.post("/api/admin/webhooks/incoming", json={"channel_id": chan_id, "name": "CI Bot"})
    assert r.status_code == 200
    token = r.json()["token"]

    r = client.post(f"/api/webhooks/in/{token}", json={"text": "Build OK", "username": "GitHub"})
    assert r.status_code == 200
    assert r.json()["ok"] is True

    # Webhook sortant
    r = client.post(
        "/api/admin/webhooks/outgoing",
        json={
            "channel_id": chan_id,
            "name": "n8n",
            "target_url": "https://example.org/hook",
            "trigger_word": "!deploy",
            "secret": "s3cr3t",
        },
    )
    assert r.status_code == 200


def test_pwa_and_backup(client):
    assert client.get("/sw.js").status_code == 200
    assert client.get("/manifest.webmanifest").status_code == 200

    r = client.get("/api/push/vapid-public-key")
    assert r.status_code == 200
    assert len(r.json()["public_key"]) > 20

    r = client.get("/api/admin/backup")
    assert r.status_code == 200
    assert r.content.startswith(b"SQLite format 3")

def test_self_dm_and_profile_avatar():
    from io import BytesIO
    from PIL import Image

    with TestClient(app) as client:
        r_login = client.post("/api/auth/login", json={"username": "admin", "password": "password123"})
        assert r_login.status_code == 200
        me_id = r_login.json()["id"]

        # Export supprimé
        assert client.get("/api/channels/1/export").status_code == 404

        # DM avec soi-même
        r_dm = client.post(f"/api/dm/{me_id}")
        assert r_dm.status_code == 200
        dm_data = r_dm.json()
        assert dm_data["type"] == "dm"
        assert dm_data["dm_user_id"] == me_id
        assert "(moi)" in dm_data["name"]

        # Upload photo de profil rectangulaire -> recadrée en carré 256x256 WebP
        buf = BytesIO()
        Image.new("RGB", (400, 200), (33, 181, 115)).save(buf, format="PNG")
        r_av = client.post("/api/profile/avatar", files={"file": ("photo.png", buf.getvalue(), "image/png")})
        assert r_av.status_code == 200
        avatar_url = r_av.json()["avatar_url"]
        assert avatar_url.startswith("/api/avatars/")

        r_img = client.get(avatar_url)
        assert r_img.status_code == 200
        with Image.open(BytesIO(r_img.content)) as saved:
            assert saved.size == (256, 256)

        # Suppression de la photo de profil -> retour aux initiales
        r_del = client.delete("/api/profile/avatar")
        assert r_del.status_code == 200
        assert r_del.json()["avatar_url"] == ""

