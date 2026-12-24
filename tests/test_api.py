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

def test_pagination_unread_persistence_and_message_edit():
    with TestClient(app) as admin_client, TestClient(app) as member_client:
        admin_client.post("/api/auth/login", json={"username": "admin", "password": "password123"})
        inv = admin_client.post("/api/invites", json={"max_uses": 1, "expires_hours": 24}).json()["code"]
        r_reg = member_client.post(
            "/api/auth/register",
            json={"username": "readerbob", "password": "password123", "invite_code": inv},
        )
        assert r_reg.status_code == 200

        ch_id = admin_client.post("/api/channels", json={"name": "hist-test", "type": "public", "member_ids": []}).json()["id"]

        # Envoi de 4 messages par l'admin
        sent_ids = []
        with admin_client.websocket_connect("/ws") as ws:
            ws.receive_json()
            for idx in range(1, 5):
                ws.send_json({"type": "message", "channel_id": ch_id, "content": f"Message #{idx} @readerbob"})
                ev = ws.receive_json()
                while ev.get("type") != "message":
                    ev = ws.receive_json()
                sent_ids.append(ev["message"]["id"])

        # Édition du 3e message par son auteur -> 200 + edited_at renseigné
        target_msg_id = sent_ids[2]
        r_edit = admin_client.patch(f"/api/messages/{target_msg_id}", json={"content": "Message #3 corrigé @readerbob"})
        assert r_edit.status_code == 200
        assert r_edit.json()["edited_at"] is not None

        # Un autre membre ne peut pas éditer le message de l'admin -> 403
        assert member_client.patch(f"/api/messages/{target_msg_id}", json={"content": "Piratage"}).status_code == 403

        # Persistance non-lus côté membre : 4 messages non lus avant lecture
        chans_before = member_client.get("/api/channels").json()
        target_ch = next(c for c in chans_before if c["id"] == ch_id)
        assert target_ch["unread_count"] == 4

        # Pagination : récupération des 2 derniers messages (X-Has-More: true), puis des 2 précédents via before_id
        page1 = member_client.get(f"/api/channels/{ch_id}/messages", params={"limit": 2})
        assert page1.status_code == 200
        assert page1.headers.get("X-Has-More") == "true"
        p1_data = page1.json()
        assert [m["id"] for m in p1_data] == sent_ids[2:]
        assert p1_data[0]["content"] == "Message #3 corrigé @readerbob"
        assert p1_data[0]["edited_at"] is not None

        page2 = member_client.get(f"/api/channels/{ch_id}/messages", params={"limit": 2, "before_id": p1_data[0]["id"]})
        assert page2.status_code == 200
        assert page2.headers.get("X-Has-More") == "false"
        assert [m["id"] for m in page2.json()] == sent_ids[:2]

        # Après lecture de page1 (without before_id), unread_count passe à 0 et persiste
        chans_after = member_client.get("/api/channels").json()
        assert next(c for c in chans_after if c["id"] == ch_id)["unread_count"] == 0

def test_pin_and_unpin_messages():
    with TestClient(app) as admin_client, TestClient(app) as outsider_client:
        admin_client.post("/api/auth/login", json={"username": "admin", "password": "password123"})
        inv = admin_client.post("/api/invites", json={"max_uses": 1, "expires_hours": 24}).json()["code"]
        outsider_client.post("/api/auth/register", json={"username": "outsiderpin", "password": "password123", "invite_code": inv})

        # Création d'un canal privé accessible uniquement à l'admin
        priv_id = admin_client.post("/api/channels", json={"name": "pins-priv", "type": "private", "member_ids": []}).json()["id"]

        with admin_client.websocket_connect("/ws") as ws:
            ws.receive_json()
            ws.send_json({"type": "message", "channel_id": priv_id, "content": "Procédure de déploiement à garder"})
            ev = ws.receive_json()
            while ev.get("type") != "message":
                ev = ws.receive_json()
            msg_id = ev["message"]["id"]

        # Un non-membre du canal privé ne peut ni lire les épingles ni épingler (403)
        assert outsider_client.get(f"/api/channels/{priv_id}/pins").status_code == 403
        assert outsider_client.post(f"/api/messages/{msg_id}/pin").status_code == 403

        # L'admin épingle le message -> 200 + présent dans /pins
        r_pin = admin_client.post(f"/api/messages/{msg_id}/pin")
        assert r_pin.status_code == 200
        assert r_pin.json()["pinned"] is True

        pins = admin_client.get(f"/api/channels/{priv_id}/pins").json()
        assert len(pins) == 1
        assert pins[0]["id"] == msg_id

        # Désépinglage -> 200 + liste vide
        r_unpin = admin_client.post(f"/api/messages/{msg_id}/pin")
        assert r_unpin.status_code == 200
        assert r_unpin.json()["pinned"] is False
        assert admin_client.get(f"/api/channels/{priv_id}/pins").json() == []

def test_2fa_totp_backup_codes_and_admin_reset():
    import time
    from app.totp import _hotp

    with TestClient(app) as admin_client, TestClient(app) as user_client:
        admin_client.post("/api/auth/login", json={"username": "admin", "password": "password123"})
        inv = admin_client.post("/api/invites", json={"max_uses": 1, "expires_hours": 24}).json()["code"]
        r_reg = user_client.post(
            "/api/auth/register",
            json={"username": "totpuser", "password": "password123", "invite_code": inv},
        )
        assert r_reg.status_code == 200
        uid = r_reg.json()["id"]

        # 1. Initialisation 2FA -> secret + SVG local
        setup_res = user_client.post("/api/profile/2fa/setup")
        assert setup_res.status_code == 200
        secret = setup_res.json()["secret"]
        assert "<svg" in setup_res.json()["qr_svg"]

        # 2. Activation avec code TOTP valide -> 8 codes de secours
        valid_code = _hotp(secret, int(time.time()) // 30)
        ver_res = user_client.post("/api/profile/2fa/verify", json={"code": valid_code, "password": "password123"})
        assert ver_res.status_code == 200
        backup_codes = ver_res.json()["backup_codes"]
        assert len(backup_codes) == 8

        # 3. Déconnexion puis tentative de connexion sans code -> requires_2fa: True
        user_client.post("/api/auth/logout")
        step1 = user_client.post("/api/auth/login", json={"username": "totpuser", "password": "password123"})
        assert step1.status_code == 200
        assert step1.json().get("requires_2fa") is True

        # 4. Mauvais code -> 401
        bad = user_client.post(
            "/api/auth/login",
            json={"username": "totpuser", "password": "password123", "totp_code": "000000"},
        )
        assert bad.status_code == 401

        # 5. Connexion avec un code de secours à usage unique -> 200, puis réutilisation -> 401
        used_backup = backup_codes[0]
        ok_backup = user_client.post(
            "/api/auth/login",
            json={"username": "totpuser", "password": "password123", "totp_code": used_backup},
        )
        assert ok_backup.status_code == 200
        assert ok_backup.json()["totp_enabled"] is True

        user_client.post("/api/auth/logout")
        replay_backup = user_client.post(
            "/api/auth/login",
            json={"username": "totpuser", "password": "password123", "totp_code": used_backup},
        )
        assert replay_backup.status_code == 401

        # 6. Réinitialisation 2FA par l'administrateur -> connexion directe restaurée
        assert admin_client.delete(f"/api/admin/users/{uid}/2fa").status_code == 200
        direct = user_client.post("/api/auth/login", json={"username": "totpuser", "password": "password123"})
        assert direct.status_code == 200
        assert direct.json()["totp_enabled"] is False


def test_reply_quote_and_paginated_search():
    with TestClient(app) as client:
        client.post("/api/auth/login", json={"username": "admin", "password": "password123"})
        ch_id = client.post("/api/channels", json={"name": "quotes-search", "type": "public", "member_ids": []}).json()["id"]

        with client.websocket_connect("/ws") as ws:
            ws.receive_json()
            ws.send_json({"type": "message", "channel_id": ch_id, "content": "Message parent uniquealpha"})
            ev1 = ws.receive_json()
            while ev1.get("type") != "message":
                ev1 = ws.receive_json()
            parent_id = ev1["message"]["id"]

            ws.send_json(
                {
                    "type": "message",
                    "channel_id": ch_id,
                    "content": "Réponse citée uniquealpha",
                    "reply_to_id": parent_id,
                }
            )
            ev2 = ws.receive_json()
            while ev2.get("type") != "message":
                ev2 = ws.receive_json()
            reply_id = ev2["message"]["id"]
            assert ev2["message"]["reply_to"]["id"] == parent_id

        # Vérification via GET /messages
        msgs = client.get(f"/api/channels/{ch_id}/messages").json()
        rep = next(m for m in msgs if m["id"] == reply_id)
        assert rep["reply_to"]["content"] == "Message parent uniquealpha"
        assert rep["reply_to"]["deleted"] is False

        # Pagination de la recherche FTS5 + filtre canal
        s1 = client.get("/api/search", params={"q": "uniquealpha", "channel_id": ch_id, "limit": 1, "offset": 0})
        assert s1.status_code == 200
        assert s1.headers.get("X-Has-More") == "true"
        assert len(s1.json()) == 1

        s2 = client.get("/api/search", params={"q": "uniquealpha", "channel_id": ch_id, "limit": 1, "offset": 1})
        assert s2.status_code == 200
        assert s2.headers.get("X-Has-More") == "false"
        assert len(s2.json()) == 1

        # Suppression du message parent -> la réponse conserve un marqueur deleted=True
        assert client.delete(f"/api/messages/{parent_id}").status_code == 200
        msgs_after = client.get(f"/api/channels/{ch_id}/messages").json()
        rep_after = next(m for m in msgs_after if m["id"] == reply_id)
        assert rep_after["reply_to"]["deleted"] is True

def test_incoming_webhook_multi_format_maintenant_and_generic():
    with TestClient(app) as client:
        assert client.post("/api/auth/login", json={"username": "admin", "password": "password123"}).status_code == 200
        ch_id = client.post("/api/channels", json={"name": "alerts-in", "type": "public", "member_ids": []}).json()["id"]
        hook = client.post("/api/admin/webhooks/incoming", json={"channel_id": ch_id, "name": "Maintenant"}).json()
        token = hook["token"]

        # 1. Payload Maintenant (tel qu'envoyé par le bouton Test Your Channel)
        r1 = client.post(
            f"/api/webhooks/in/{token}",
            json={
                "event": "test",
                "alert": {
                    "entity_name": "srv1-docker",
                    "severity": "info",
                    "status": "active",
                    "message": "maintenant test notification",
                },
            },
        )
        assert r1.status_code == 200

        # 2. Payload Discord (content) + générique (title/message) + repli JSON
        assert client.post(f"/api/webhooks/in/{token}", json={"content": "Alerte Discord OK"}).status_code == 200
        assert client.post(f"/api/webhooks/in/{token}", json={"title": "Backup", "message": "Terminé"}).status_code == 200
        assert client.post(f"/api/webhooks/in/{token}", json={"custom_key": 42}).status_code == 200

        # 3. Payload vide rejeté en 400
        assert client.post(f"/api/webhooks/in/{token}", json={}).status_code == 400

        msgs = [m["content"] for m in client.get(f"/api/channels/{ch_id}/messages").json()]
        assert any("[INFO]" in m and "`srv1-docker`" in m and "maintenant test notification" in m for m in msgs)
        assert any("Alerte Discord OK" in m for m in msgs)
        assert any("**Backup**" in m and "Terminé" in m for m in msgs)
        assert any("```json" in m and '"custom_key": 42' in m for m in msgs)

def test_incoming_webhook_custom_avatar_lifecycle():
    import base64

    # PNG valide 1x1 pixel
    tiny_png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    )

    with TestClient(app) as client:
        assert client.post("/api/auth/login", json={"username": "admin", "password": "password123"}).status_code == 200
        ch_id = client.post("/api/channels", json={"name": "wh-icons", "type": "public", "member_ids": []}).json()["id"]
        hook = client.post("/api/admin/webhooks/incoming", json={"channel_id": ch_id, "name": "Maintenant"}).json()
        wh_id, token = hook["id"], hook["token"]

        # Rejet d'un SVG / fichier non image (anti-XSS)
        r_bad = client.post(
            f"/api/admin/webhooks/incoming/{wh_id}/avatar",
            files={"file": ("evil.svg", b"<svg onload=alert(1)></svg>", "image/svg+xml")},
        )
        assert r_bad.status_code == 400

        # Upload d'une icône PNG valide
        r_up = client.post(
            f"/api/admin/webhooks/incoming/{wh_id}/avatar",
            files={"file": ("maintenant.png", tiny_png, "image/png")},
        )
        assert r_up.status_code == 200
        avatar_url = r_up.json()["avatar_url"]
        assert avatar_url.startswith("/api/avatars/")

        # L'icône est servie en 200 et remontée dans la liste admin
        r_img = client.get(avatar_url)
        assert r_img.status_code == 200
        assert r_img.headers.get("content-type", "").startswith("image/")
        wh_list = client.get("/api/admin/webhooks/incoming").json()
        assert next(w for w in wh_list if w["id"] == wh_id)["avatar_url"] == avatar_url

        # Un message envoyé via le webhook expose avatar_url dans l'historique
        assert client.post(f"/api/webhooks/in/{token}", json={"text": "Test icône"}).status_code == 200
        msgs = client.get(f"/api/channels/{ch_id}/messages").json()
        wh_msg = next(m for m in msgs if m["content"] == "Test icône")
        assert wh_msg["is_webhook"] == 1
        assert wh_msg["avatar_url"] == avatar_url

        # Suppression de l'icône -> plus de 404 sur le message et fichier nettoyé
        assert client.delete(f"/api/admin/webhooks/incoming/{wh_id}/avatar").status_code == 200
        msgs_after = client.get(f"/api/channels/{ch_id}/messages").json()
        assert next(m for m in msgs_after if m["content"] == "Test icône")["avatar_url"] == ""
        assert client.get(avatar_url).status_code == 404

def test_sqlite_pragmas_configured():
    import asyncio
    from app.database import get_db, init_db

    async def _check():
        await init_db()
        db = await get_db()
        try:
            vals = {}
            for pr in ("journal_mode", "busy_timeout", "foreign_keys", "synchronous", "temp_store", "cache_size"):
                cur = await db.execute(f"PRAGMA {pr};")
                row = await cur.fetchone()
                vals[pr] = row[0]
            return vals
        finally:
            await db.close()

    vals = asyncio.run(_check())
    assert str(vals["journal_mode"]).lower() == "wal"
    assert int(vals["busy_timeout"]) == 5000
    assert int(vals["foreign_keys"]) == 1
    assert int(vals["synchronous"]) == 1
    assert int(vals["temp_store"]) == 2
    assert int(vals["cache_size"]) == -8000

def test_ws_heartbeat_and_resync_missed_messages():
    import app.main as main_mod
    main_mod._RATE_BUCKETS.clear()
    with TestClient(app) as admin_client, TestClient(app) as member_client:
        assert admin_client.post("/api/auth/login", json={"username": "admin", "password": "password123"}).status_code == 200
        inv = admin_client.post("/api/invites", json={"max_uses": 1, "expires_hours": 24}).json()["code"]
        assert member_client.post(
            "/api/auth/register",
            json={"username": "syncuser", "password": "password123", "invite_code": inv},
        ).status_code == 200

        pub_id = admin_client.post("/api/channels", json={"name": "resync-pub", "type": "public", "member_ids": []}).json()["id"]
        priv_id = admin_client.post("/api/channels", json={"name": "resync-priv", "type": "private", "member_ids": []}).json()["id"]

        with admin_client.websocket_connect("/ws") as ws_admin:
            ws_admin.receive_json()
            ws_admin.send_json({"type": "message", "channel_id": pub_id, "content": "M1 avant coupure"})
            ev1 = ws_admin.receive_json()
            while ev1.get("type") != "message":
                ev1 = ws_admin.receive_json()
            m1_id = ev1["message"]["id"]

            # Messages postés pendant que syncuser est déconnecté
            ws_admin.send_json({"type": "message", "channel_id": pub_id, "content": "M2 manqué public"})
            ev2 = ws_admin.receive_json()
            while ev2.get("type") != "message":
                ev2 = ws_admin.receive_json()
            m2_id = ev2["message"]["id"]

            ws_admin.send_json({"type": "message", "channel_id": priv_id, "content": "M3 secret privé"})
            ev3 = ws_admin.receive_json()
            while ev3.get("type") != "message":
                assert ev3.get("type") != "error", f"Erreur WS inattendue: {ev3}"
                ev3 = ws_admin.receive_json()

        # Reconnexion de syncuser : heartbeat ping/pong + resync filtré par droits
        with member_client.websocket_connect("/ws") as ws_member:
            pres = ws_member.receive_json()
            assert pres["type"] == "presence"

            ws_member.send_json({"type": "ping", "ts": 987654})
            pong = ws_member.receive_json()
            assert pong == {"type": "pong", "ts": 987654}

            r_sync = member_client.get("/api/sync", params={"after_id": m1_id})
            assert r_sync.status_code == 200
            body = r_sync.json()
            contents = [m["content"] for m in body["messages"]]
            assert "M2 manqué public" in contents
            assert "M3 secret privé" not in contents
            assert body["latest_id"] >= m2_id

            # Appel suivant avec latest_id -> aucun doublon
            r_empty = member_client.get("/api/sync", params={"after_id": body["latest_id"]})
            assert r_empty.status_code == 200
            assert r_empty.json()["messages"] == []


def test_presence_broadcast_debounced():
    import asyncio
    from app.ws import ConnectionManager

    class DummyWS:
        def __init__(self):
            self.accepted = False
            self.sent = []

        async def accept(self):
            self.accepted = True

        async def send_json(self, data):
            self.sent.append(data)

    async def _run():
        cm = ConnectionManager(presence_debounce=0.08)
        broadcast_calls = 0
        orig_broadcast = cm.broadcast_presence

        async def tracked_broadcast():
            nonlocal broadcast_calls
            broadcast_calls += 1
            await orig_broadcast()

        cm.broadcast_presence = tracked_broadcast

        sockets = [DummyWS() for _ in range(5)]
        for idx, sock in enumerate(sockets, start=1):
            await cm.connect(idx, sock, "online")
            await cm.set_auto_away(idx, True)

        # Avant expiration de la fenêtre de debounce, aucun broadcast global n'a encore été déclenché
        assert broadcast_calls == 0
        await asyncio.sleep(0.14)
        # Les 10 événements (5 connect + 5 auto_away) ont été regroupés en 1 seule diffusion
        assert broadcast_calls == 1

    asyncio.run(_run())

def test_gdpr_export_isolation_and_self_service_account_deletion():
    import io
    import json
    import zipfile

    with TestClient(app) as admin_client, TestClient(app) as user_client:
        assert admin_client.post("/api/auth/login", json={"username": "admin", "password": "password123"}).status_code == 200
        inv = admin_client.post("/api/invites", json={"max_uses": 1, "expires_hours": 24}).json()["code"]
        assert user_client.post(
            "/api/auth/register",
            json={"username": "rgpduser", "password": "password123", "invite_code": inv},
        ).status_code == 200

        pub_id = admin_client.post("/api/channels", json={"name": "rgpd-pub", "type": "public", "member_ids": []}).json()["id"]
        priv_id = admin_client.post("/api/channels", json={"name": "rgpd-secret", "type": "private", "member_ids": []}).json()["id"]

        # L'admin écrit un message confidentiel dans le canal privé
        with admin_client.websocket_connect("/ws") as ws_a:
            ws_a.receive_json()
            ws_a.send_json({"type": "message", "channel_id": priv_id, "content": "CONFIDENTIEL_ADMIN_ONLY"})
            ev = ws_a.receive_json()
            while ev.get("type") != "message":
                ev = ws_a.receive_json()

        # L'utilisateur envoie un message public et téléverse une pièce jointe
        with user_client.websocket_connect("/ws") as ws_u:
            ws_u.receive_json()
            ws_u.send_json({"type": "message", "channel_id": pub_id, "content": "Mon message exportable"})
            ev = ws_u.receive_json()
            while ev.get("type") != "message":
                ev = ws_u.receive_json()

        up = user_client.post(
            f"/api/channels/{pub_id}/upload",
            files={"file": ("note.txt", b"Contenu souverain", "text/plain")},
            data={"content": "Fichier joint", "is_voice": "false"},
        )
        assert up.status_code == 200
        file_id = up.json()["attachments"][0]["id"]

        # 1. Export RGPD ZIP : contient ses messages & fichiers, zéro fuite du canal privé
        r_exp = user_client.get("/api/profile/export")
        assert r_exp.status_code == 200
        assert r_exp.headers["content-type"] == "application/zip"
        with zipfile.ZipFile(io.BytesIO(r_exp.content), "r") as zf:
            names = zf.namelist()
            assert "profile.json" in names
            assert "messages.json" in names
            assert "attachments.json" in names
            msgs_exported = json.loads(zf.read("messages.json").decode("utf-8"))
            assert any(m["content"] == "Mon message exportable" for m in msgs_exported)
            assert not any("CONFIDENTIEL_ADMIN_ONLY" in m["content"] for m in msgs_exported)
            att_files = [n for n in names if n.startswith("attachments/")]
            assert len(att_files) == 1
            assert zf.read(att_files[0]) == b"Contenu souverain"

        # 2. Protection du dernier administrateur
        r_last_adm = admin_client.post("/api/profile/delete", json={"password": "password123"})
        assert r_last_adm.status_code == 400

        # 3. Suppression self-service avec mauvais mot de passe -> 401
        assert user_client.post("/api/profile/delete", json={"password": "wrong"}).status_code == 401

        # 4. Suppression self-service valide -> 200 + fichier supprimé + session révoquée
        r_del = user_client.post("/api/profile/delete", json={"password": "password123"})
        assert r_del.status_code == 200
        assert user_client.get("/api/auth/me").status_code == 401
        assert admin_client.get(f"/api/files/{file_id}").status_code == 404


def test_retention_policy_and_sqlite_maintenance():
    import asyncio
    import os
    from app.database import UPLOAD_DIR, get_db
    from app.main import run_retention_and_maintenance

    with TestClient(app) as admin_client:
        assert admin_client.post("/api/auth/login", json={"username": "admin", "password": "password123"}).status_code == 200
        ch_id = admin_client.post("/api/channels", json={"name": "retention-test", "type": "public", "member_ids": []}).json()["id"]

        with admin_client.websocket_connect("/ws") as ws:
            ws.receive_json()
            ws.send_json({"type": "message", "channel_id": ch_id, "content": "Ancien message à purger"})
            ev = ws.receive_json()
            while ev.get("type") != "message":
                ev = ws.receive_json()
            old_msg_id = ev["message"]["id"]

        # Vieillir artificiellement le message de 45 jours + créer un fichier orphelin
        orphan_path = os.path.join(UPLOAD_DIR, "orphan_leftover_test.bin")

        async def _prepare():
            db = await get_db()
            try:
                await db.execute(
                    "UPDATE messages SET created_at = datetime('now', '-45 days') WHERE id = ?",
                    (old_msg_id,),
                )
                await db.commit()
            finally:
                await db.close()
            os.makedirs(UPLOAD_DIR, exist_ok=True)
            with open(orphan_path, "wb") as f:
                f.write(b"orphan")

        asyncio.run(_prepare())
        assert os.path.isfile(orphan_path)

        # Exécuter la rétention à 30 jours -> purge du message ancien + fichier orphelin
        res = asyncio.run(run_retention_and_maintenance(retention_days=30, vacuum=False))
        assert res["deleted_messages"] >= 1
        assert res["deleted_orphan_files"] >= 1
        assert not os.path.isfile(orphan_path)

        # Endpoint admin POST /api/admin/maintenance -> 200 + VACUUM OK
        r_maint = admin_client.post("/api/admin/maintenance")
        assert r_maint.status_code == 200
        assert r_maint.json()["vacuumed"] is True

def test_schema_migrations_versioned():
    import asyncio
    from app.database import SCHEMA_VERSION, get_db, init_db

    async def _check():
        await init_db()
        db = await get_db()
        try:
            ver_cur = await db.execute("PRAGMA user_version;")
            user_ver = int((await ver_cur.fetchone())[0])
            mig_cur = await db.execute("SELECT version, description FROM schema_migrations ORDER BY version ASC")
            rows = [dict(r) for r in await mig_cur.fetchall()]
            return user_ver, rows
        finally:
            await db.close()

    user_ver, rows = asyncio.run(_check())
    assert user_ver == SCHEMA_VERSION
    assert any(r["version"] == 1 for r in rows)

def test_polls_single_multiple_close_and_access_control():
    with TestClient(app) as admin_client, TestClient(app) as member_client:
        assert admin_client.post("/api/auth/login", json={"username": "admin", "password": "password123"}).status_code == 200
        inv = admin_client.post("/api/invites", json={"max_uses": 1, "expires_hours": 24}).json()["code"]
        assert member_client.post(
            "/api/auth/register",
            json={"username": "pollvoter", "password": "password123", "invite_code": inv},
        ).status_code == 200

        pub_id = admin_client.post("/api/channels", json={"name": "polls-pub", "type": "public", "member_ids": []}).json()["id"]
        priv_id = admin_client.post("/api/channels", json={"name": "polls-priv", "type": "private", "member_ids": []}).json()["id"]

        # 1. Sondage à choix unique
        r_poll = admin_client.post(
            f"/api/channels/{pub_id}/polls",
            json={"question": "Quel créneau pour la maintenance ?", "options": ["21h00", "22h30", "Demain 07h00"], "multiple": False},
        )
        assert r_poll.status_code == 200
        msg = r_poll.json()
        poll = msg["poll"]
        assert poll["question"] == "Quel créneau pour la maintenance ?"
        assert poll["multiple"] is False
        assert len(poll["options"]) == 3
        opt0, opt1 = poll["options"][0]["id"], poll["options"][1]["id"]

        # Vote sur opt0 puis changement vers opt1 -> remplace le premier vote
        v1 = member_client.post(f"/api/polls/{poll['id']}/vote", json={"option_id": opt0})
        assert v1.status_code == 200
        assert v1.json()["poll"]["options"][0]["votes"] == 1

        v2 = member_client.post(f"/api/polls/{poll['id']}/vote", json={"option_id": opt1})
        assert v2.status_code == 200
        opts_after = v2.json()["poll"]["options"]
        assert opts_after[0]["votes"] == 0
        assert opts_after[1]["votes"] == 1
        assert v2.json()["poll"]["total_voters"] == 1

        # Re-clic sur opt1 -> retire le vote
        v3 = member_client.post(f"/api/polls/{poll['id']}/vote", json={"option_id": opt1})
        assert v3.status_code == 200
        assert v3.json()["poll"]["total_voters"] == 0

        # Non-créateur non-admin ne peut pas clôturer -> 403
        assert member_client.post(f"/api/polls/{poll['id']}/close").status_code == 403

        # Clôture par le créateur -> 200, puis vote bloqué -> 400
        r_close = admin_client.post(f"/api/polls/{poll['id']}/close")
        assert r_close.status_code == 200
        assert r_close.json()["poll"]["closed"] is True
        assert member_client.post(f"/api/polls/{poll['id']}/vote", json={"option_id": opt0}).status_code == 400

        # 2. Sondage à choix multiple + isolation canal privé
        r_multi = admin_client.post(
            f"/api/channels/{pub_id}/polls",
            json={"question": "Quels services migrer ?", "options": ["Stalwart", "Nextcloud", "Mattermost"], "multiple": True},
        )
        assert r_multi.status_code == 200
        mpoll = r_multi.json()["poll"]
        m_opt0, m_opt1 = mpoll["options"][0]["id"], mpoll["options"][1]["id"]
        assert member_client.post(f"/api/polls/{mpoll['id']}/vote", json={"option_id": m_opt0}).status_code == 200
        mv2 = member_client.post(f"/api/polls/{mpoll['id']}/vote", json={"option_id": m_opt1}).json()["poll"]
        assert mv2["options"][0]["votes"] == 1
        assert mv2["options"][1]["votes"] == 1
        assert mv2["total_voters"] == 1

        # Sondage dans un canal privé inaccessible -> 403
        priv_poll = admin_client.post(
            f"/api/channels/{priv_id}/polls",
            json={"question": "Secret ?", "options": ["Oui", "Non"], "multiple": False},
        ).json()["poll"]
        assert member_client.post(f"/api/polls/{priv_poll['id']}/vote", json={"option_id": priv_poll["options"][0]["id"]}).status_code == 403

def test_oidc_sso_flow_audit_logs_and_observability(monkeypatch):
    import app.api.oidc as oidc_mod

    monkeypatch.setenv("OIDC_ISSUER_URL", "https://sso.example.org")
    monkeypatch.setenv("OIDC_CLIENT_ID", "conv-client")
    monkeypatch.setenv("OIDC_CLIENT_SECRET", "super-secret-oidc")
    monkeypatch.setenv("OIDC_PROVIDER_NAME", "Stalwart ID")
    monkeypatch.setenv("OIDC_AUTO_PROVISION", "true")
    monkeypatch.setenv("METRICS_TOKEN", "prom-scrape-secret-token")

    async def fake_meta(issuer: str):
        return {
            "issuer": issuer,
            "authorization_endpoint": f"{issuer}/oauth/authorize",
            "token_endpoint": f"{issuer}/oauth/token",
            "jwks_uri": f"{issuer}/oauth/jwks",
        }

    async def fake_exchange(meta, cfg, code, code_verifier, redirect_uri, expected_nonce):
        assert code == "auth-code-123"
        assert len(code_verifier) >= 32
        return {
            "sub": "oidc-sub-alice-999",
            "preferred_username": "alice.sso",
            "name": "Alice SSO",
            "nonce": expected_nonce,
        }

    monkeypatch.setattr(oidc_mod, "_fetch_oidc_metadata", fake_meta)
    monkeypatch.setattr(oidc_mod, "_exchange_and_verify_oidc", fake_exchange)

    with TestClient(app) as client:
        # 1. Config publique OIDC
        cfg_res = client.get("/api/auth/oidc/config")
        assert cfg_res.status_code == 200
        assert cfg_res.json() == {"enabled": True, "provider_name": "Stalwart ID"}

        # 2. Démarrage du flux OIDC -> redirection 302 + cookie state
        init_res = client.get("/api/auth/oidc/login", follow_redirects=False)
        assert init_res.status_code == 302
        loc = init_res.headers["location"]
        assert loc.startswith("https://sso.example.org/oauth/authorize?")
        from urllib.parse import parse_qs, urlparse
        qs = parse_qs(urlparse(loc).query)
        state_token = qs["state"][0]

        # 3. Callback OIDC -> provisionnement automatique + cookie session
        cb_res = client.get(
            "/api/auth/oidc/callback",
            params={"code": "auth-code-123", "state": state_token},
            follow_redirects=False,
        )
        assert cb_res.status_code == 302
        assert cb_res.headers["location"] == "/"

        me_res = client.get("/api/auth/me")
        assert me_res.status_code == 200
        assert me_res.json()["username"] == "alice.sso"

        # 4. /healthz & /metrics Prometheus (refus sans token, OK avec Bearer token)
        hz = client.get("/healthz")
        assert hz.status_code == 200
        assert hz.json()["status"] == "ok"
        assert hz.json()["journal_mode"] == "wal"

        assert client.get("/metrics").status_code == 401
        m_res = client.get("/metrics", headers={"Authorization": "Bearer prom-scrape-secret-token"})
        assert m_res.status_code == 200
        assert "conversations_ws_active_connections" in m_res.text
        assert "conversations_messages_total" in m_res.text

        # 5. Journal d'audit accessible à l'admin
        client.post("/api/auth/logout")
        assert client.post("/api/auth/login", json={"username": "admin", "password": "password123"}).status_code == 200
        audit_res = client.get("/api/admin/audit-logs")
        assert audit_res.status_code == 200
        actions = [entry["action"] for entry in audit_res.json()]
        assert "auth.oidc_register" in actions
        assert "auth.login" in actions


def test_require_admin_2fa_policy(monkeypatch):
    with TestClient(app) as admin_client:
        assert admin_client.post("/api/auth/login", json={"username": "admin", "password": "password123"}).status_code == 200
        # Sans REQUIRE_ADMIN_2FA -> accès admin autorisé
        assert admin_client.get("/api/invites").status_code == 200

        # Avec REQUIRE_ADMIN_2FA=true et 2FA désactivé -> 403 sur l'administration, mais /api/profile/2fa/setup reste accessible
        monkeypatch.setenv("REQUIRE_ADMIN_2FA", "true")
        r_blocked = admin_client.get("/api/invites")
        assert r_blocked.status_code == 403
        assert "2FA" in r_blocked.json()["detail"]

        r_setup = admin_client.post("/api/profile/2fa/setup")
        assert r_setup.status_code == 200

def test_static_assets_cache_busting_matches_app_version():
    with TestClient(app) as client:
        ver = client.get("/healthz").json()["version"]
        html = client.get("/").text
        assert f"/static/styles.css?v={ver}" in html
        for mod in ("00-base", "10-auth", "20-app", "30-ws", "40-outbox", "50-modals", "60-push", "70-extras", "80-features"):
            assert f"/static/app/{mod}.js?v={ver}" in html, f"tag script manquant : {mod}"

def test_v070_channel_mute_media_gallery_pin_role_and_author_search(monkeypatch, tmp_path):
    import asyncio
    import app.database as db_mod
    import app.push as push_mod

    monkeypatch.setattr(db_mod, "DB_PATH", str(tmp_path / "v070.db"))
    monkeypatch.setattr(db_mod, "UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setattr(db_mod, "AVATAR_DIR", str(tmp_path / "avatars"))

    with TestClient(app) as client:
        assert client.post("/api/auth/register", json={"username": "admin_v07", "password": "password123"}).status_code == 200
        inv = client.post("/api/invites", json={"max_uses": 2, "expires_hours": 24}).json()["code"]
        client.post("/api/auth/logout")

        assert client.post("/api/auth/register", json={"username": "alice_v07", "password": "password123", "invite_code": inv}).status_code == 200
        chans = client.get("/api/channels").json()
        gen_id = chans[0]["id"]

        assert client.post(
            "/api/push/subscribe",
            json={"endpoint": "https://fcm.googleapis.com/fcm/send/alice", "p256dh": "key1", "auth": "auth1"},
        ).status_code == 200
        mute_res = client.post(f"/api/channels/{gen_id}/mute", json={"muted": True})
        assert mute_res.status_code == 200
        assert mute_res.json()["muted"] is True
        assert client.get("/api/channels").json()[0]["muted"] == 1

        sent_pushes = []
        monkeypatch.setattr(push_mod, "_send_single_push", lambda sub, payload, priv: sent_pushes.append(payload) or True)
        asyncio.run(push_mod.dispatch_web_push(gen_id, "public", [], 1, "admin_v07", "Message normal sans mention", "général"))
        assert len(sent_pushes) == 0
        asyncio.run(push_mod.dispatch_web_push(gen_id, "public", [], 1, "admin_v07", "Salut @alice_v07 urgente", "général"))
        assert len(sent_pushes) == 1

        up = client.post(
            f"/api/channels/{gen_id}/upload",
            files={"file": ("rapport.pdf", b"%PDF-1.4 test", "application/pdf")},
            data={"content": "Document projet Alpha", "is_voice": "false"},
        )
        assert up.status_code == 200
        gal_all = client.get(f"/api/channels/{gen_id}/media?kind=all").json()
        assert len(gal_all) == 1
        assert gal_all[0]["filename"] == "rapport.pdf"
        assert len(client.get(f"/api/channels/{gen_id}/media?kind=images").json()) == 0
        assert len(client.get(f"/api/channels/{gen_id}/media?kind=files").json()) == 1

        s_alice = client.get("/api/search", params={"q": "Alpha", "author": "alice_v07"}).json()
        assert len(s_alice) == 1
        s_other = client.get("/api/search", params={"q": "Alpha", "author": "admin_v07"}).json()
        assert len(s_other) == 0

        msg_id = up.json()["id"]
        monkeypatch.setenv("PIN_ROLE", "admin")
        assert client.post(f"/api/messages/{msg_id}/pin").status_code == 403
        client.post("/api/auth/logout")

        assert client.post("/api/auth/login", json={"username": "admin_v07", "password": "password123"}).status_code == 200
        pin_ok = client.post(f"/api/messages/{msg_id}/pin")
        assert pin_ok.status_code == 200
        assert pin_ok.json()["pinned"] is True

