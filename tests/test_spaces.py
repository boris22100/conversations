import os
import time

from fastapi.testclient import TestClient

from app import database as db_mod
from app.main import app
from app.services import common as common_mod


def test_spaces_strict_isolation_and_multi_space_join(monkeypatch, tmp_path):
    monkeypatch.setattr(db_mod, "DB_PATH", str(tmp_path / "spaces.db"))
    monkeypatch.setattr(db_mod, "UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setattr(db_mod, "AVATAR_DIR", str(tmp_path / "avatars"))
    common_mod._RATE_BUCKETS.clear()

    with TestClient(app) as admin_c, TestClient(app) as alice_c, TestClient(app) as bob_c:
        # 1. Admin crée le compte initial (Espace 1) + Espace 2
        assert admin_c.post("/api/auth/register", json={"username": "boss", "password": "password123"}).status_code == 200
        sp2 = admin_c.post("/api/spaces", json={"name": "Labo Secret", "description": "R&D"}).json()
        sp2_id = sp2["id"]
        assert sp2_id > 1

        inv_sp1 = admin_c.post("/api/invites", json={"space_id": 1, "max_uses": 5, "expires_hours": 24}).json()["code"]
        inv_sp2 = admin_c.post("/api/invites", json={"space_id": sp2_id, "max_uses": 5, "expires_hours": 24}).json()["code"]

        # 2. Alice rejoint uniquement l'Espace 1 ; Bob rejoint uniquement l'Espace 2
        assert alice_c.post("/api/auth/register", json={"username": "alice_sp", "password": "password123", "invite_code": inv_sp1}).status_code == 200
        assert bob_c.post("/api/auth/register", json={"username": "bob_sp", "password": "password123", "invite_code": inv_sp2}).status_code == 200
        alice_id = alice_c.get("/api/auth/me").json()["id"]
        bob_id = bob_c.get("/api/auth/me").json()["id"]

        # 3. Visibilité des Espaces
        assert [s["id"] for s in alice_c.get("/api/spaces").json()] == [1]
        assert [s["id"] for s in bob_c.get("/api/spaces").json()] == [sp2_id]
        assert [s["id"] for s in admin_c.get("/api/spaces").json()] == [1, sp2_id]

        # 4. Isolation stricte de l'annuaire (/api/users)
        alice_users = {u["username"] for u in alice_c.get("/api/users").json()}
        bob_users = {u["username"] for u in bob_c.get("/api/users").json()}
        assert "bob_sp" not in alice_users
        assert "alice_sp" not in bob_users
        assert alice_c.get(f"/api/users?space_id={sp2_id}").status_code == 403

        # 5. Isolation des canaux, messages, DM et recherche FTS5
        ch_sp1 = admin_c.get("/api/channels?space_id=1").json()[0]["id"]
        ch_sp2 = admin_c.get(f"/api/channels?space_id={sp2_id}").json()[0]["id"]

        assert bob_c.get(f"/api/channels/{ch_sp1}/messages").status_code == 403
        assert alice_c.get(f"/api/channels/{ch_sp2}/messages").status_code == 403
        assert alice_c.post(f"/api/dm/{bob_id}?space_id=1").status_code == 403
        assert bob_c.post(f"/api/dm/{alice_id}?space_id={sp2_id}").status_code == 403

        with admin_c.websocket_connect("/ws") as ws:
            ws.receive_json()
            ws.send_json({"type": "message", "channel_id": ch_sp1, "content": "SECRET_ESPACE_UN"})
            while ws.receive_json().get("type") != "message":
                pass
            ws.send_json({"type": "message", "channel_id": ch_sp2, "content": "SECRET_ESPACE_DEUX"})
            while ws.receive_json().get("type") != "message":
                pass

        assert alice_c.get("/api/search?q=SECRET_ESPACE_DEUX").json() == []
        assert len(alice_c.get("/api/search?q=SECRET_ESPACE_UN").json()) == 1
        assert bob_c.get("/api/search?q=SECRET_ESPACE_UN").json() == []
        assert len(bob_c.get("/api/search?q=SECRET_ESPACE_DEUX").json()) == 1

        # 6. Bob rejoint l'Espace 1 avec son compte existant via POST /api/invites/{code}/join
        join_res = bob_c.post(f"/api/invites/{inv_sp1}/join")
        assert join_res.status_code == 200
        assert [s["id"] for s in bob_c.get("/api/spaces").json()] == [1, sp2_id]

        # Bob peut maintenant parler en DM à Alice dans l'Espace 1, mais toujours PAS dans l'Espace 2
        dm_ok = bob_c.post(f"/api/dm/{alice_id}?space_id=1")
        assert dm_ok.status_code == 200
        assert dm_ok.json()["space_id"] == 1
        assert bob_c.post(f"/api/dm/{alice_id}?space_id={sp2_id}").status_code == 403


def test_space_creation_permission_flag(monkeypatch, tmp_path):
    monkeypatch.setattr(db_mod, "DB_PATH", str(tmp_path / "spaces_perm.db"))
    monkeypatch.setattr(db_mod, "UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setattr(db_mod, "AVATAR_DIR", str(tmp_path / "avatars"))
    common_mod._RATE_BUCKETS.clear()

    with TestClient(app) as admin_c, TestClient(app) as member_c:
        assert admin_c.post("/api/auth/register", json={"username": "admin_p", "password": "password123"}).status_code == 200
        inv = admin_c.post("/api/invites", json={"space_id": 1, "max_uses": 2, "expires_hours": 24}).json()["code"]
        assert member_c.post("/api/auth/register", json={"username": "mem_p", "password": "password123", "invite_code": inv}).status_code == 200

        # Par défaut ALLOW_SPACE_CREATION=false -> 403 pour un membre
        monkeypatch.setenv("ALLOW_SPACE_CREATION", "false")
        assert member_c.post("/api/spaces", json={"name": "Mon Espace"}).status_code == 403

        # Avec ALLOW_SPACE_CREATION=true -> 200 et rôle owner
        monkeypatch.setenv("ALLOW_SPACE_CREATION", "true")
        res = member_c.post("/api/spaces", json={"name": "Asso Breizh"})
        assert res.status_code == 200
        assert res.json()["my_role"] == "owner"


def test_space_member_management_icon_and_delete(monkeypatch, tmp_path):
    """Couvre POST /members, changement de rôle, édition d'icône et suppression d'Espace."""
    monkeypatch.setattr(db_mod, "DB_PATH", str(tmp_path / "spaces_mgmt.db"))
    monkeypatch.setattr(db_mod, "UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setattr(db_mod, "AVATAR_DIR", str(tmp_path / "avatars"))
    common_mod._RATE_BUCKETS.clear()

    with TestClient(app) as admin_c, TestClient(app) as bob_c:
        # 1. Créer l'admin (owner Espace 1) et bob via /api/invites
        r_adm = admin_c.post("/api/auth/register", json={"username": "sp_owner", "password": "password123"})
        assert r_adm.status_code == 200
        r_inv = admin_c.post("/api/invites", json={"space_id": 1, "max_uses": 5, "expires_hours": 24})
        assert r_inv.status_code == 200
        inv_code = r_inv.json()["code"]

        r_bob = bob_c.post(
            "/api/auth/register",
            json={"username": "sp_bob", "password": "password123", "invite_code": inv_code},
        )
        assert r_bob.status_code == 200
        bob_id = bob_c.get("/api/auth/me").json()["id"]

        # 2. Créer un nouvel espace avec icône personnalisée
        r_sp = admin_c.post("/api/spaces", json={"name": "Atelier", "description": "Tests", "icon": "🔧"})
        assert r_sp.status_code == 200
        sp_id = r_sp.json()["id"]
        spaces = admin_c.get("/api/spaces").json()
        assert any(s["id"] == sp_id and s["icon"] == "🔧" for s in spaces)

        # 3. Ajouter sp_bob comme membre, vérifier doublon (409) et inconnu (404)
        r_add = admin_c.post(f"/api/spaces/{sp_id}/members", json={"username": "sp_bob", "role": "member"})
        assert r_add.status_code == 200
        assert r_add.json()["role"] == "member"
        assert admin_c.post(f"/api/spaces/{sp_id}/members", json={"username": "sp_bob", "role": "member"}).status_code == 409
        assert admin_c.post(f"/api/spaces/{sp_id}/members", json={"username": "inexistant", "role": "member"}).status_code == 404

        # 4. Promouvoir sp_bob en admin puis le repasser en member
        assert admin_c.patch(f"/api/spaces/{sp_id}/members/{bob_id}", json={"role": "admin"}).status_code == 200
        members = admin_c.get(f"/api/spaces/{sp_id}/members").json()
        assert any(m["id"] == bob_id and m["space_role"] == "admin" for m in members)

        assert admin_c.patch(f"/api/spaces/{sp_id}/members/{bob_id}", json={"role": "member"}).status_code == 200
        members = admin_c.get(f"/api/spaces/{sp_id}/members").json()
        assert any(m["id"] == bob_id and m["space_role"] == "member" for m in members)

        # 5. Modifier l'icône et le nom de l'Espace
        r_upd = admin_c.patch(f"/api/spaces/{sp_id}", json={"name": "Atelier V2", "icon": "🚀", "description": "Maj"})
        assert r_upd.status_code == 200
        spaces = admin_c.get("/api/spaces").json()
        assert any(s["id"] == sp_id and s["icon"] == "🚀" and s["name"] == "Atelier V2" for s in spaces)

        # 6. Retirer sp_bob puis supprimer l'Espace (et vérifier protection sur Principal id=1)
        assert admin_c.delete(f"/api/spaces/{sp_id}/members/{bob_id}").status_code == 200
        assert admin_c.delete("/api/spaces/1").status_code in (400, 403)
        assert admin_c.delete(f"/api/spaces/{sp_id}").status_code == 200
        assert all(s["id"] != sp_id for s in admin_c.get("/api/spaces").json())


def test_space_avatar_upload_and_delete(monkeypatch, tmp_path):
    """Couvre POST/DELETE /api/spaces/{id}/avatar, autorisations et nettoyage disque."""
    import io
    from pathlib import Path
    from PIL import Image

    monkeypatch.setattr(db_mod, "DB_PATH", str(tmp_path / "spaces_avatar.db"))
    monkeypatch.setattr(db_mod, "UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setattr(db_mod, "AVATAR_DIR", str(tmp_path / "avatars"))
    common_mod._RATE_BUCKETS.clear()

    buf = io.BytesIO()
    Image.new("RGBA", (64, 64), (79, 70, 229, 255)).save(buf, format="PNG")
    png_bytes = buf.getvalue()

    with TestClient(app) as admin_c, TestClient(app) as member_c:
        assert admin_c.post("/api/auth/register", json={"username": "av_owner", "password": "password123"}).status_code == 200
        sp_id = admin_c.post("/api/spaces", json={"name": "Studio", "description": "Images"}).json()["id"]

        inv_code = admin_c.post("/api/invites", json={"space_id": sp_id, "max_uses": 2, "expires_hours": 24}).json()["code"]
        assert member_c.post(
            "/api/auth/register",
            json={"username": "av_member", "password": "password123", "invite_code": inv_code},
        ).status_code == 200

        # Un simple membre ne peut pas modifier/supprimer l'image de l'espace
        r_forbid = member_c.post(f"/api/spaces/{sp_id}/avatar", files={"file": ("logo.png", png_bytes, "image/png")})
        assert r_forbid.status_code == 403
        assert member_c.delete(f"/api/spaces/{sp_id}/avatar").status_code == 403

        # Fichier invalide -> 400
        r_bad = admin_c.post(f"/api/spaces/{sp_id}/avatar", files={"file": ("bad.png", b"not-an-image", "image/png")})
        assert r_bad.status_code == 400

        # Upload valide -> 200 + servi en image/webp
        r_up = admin_c.post(f"/api/spaces/{sp_id}/avatar", files={"file": ("logo.png", png_bytes, "image/png")})
        assert r_up.status_code == 200
        av_url = r_up.json()["avatar_url"]
        assert av_url.startswith("/api/avatars/") and av_url.endswith(".webp")
        spaces = admin_c.get("/api/spaces").json()
        assert any(s["id"] == sp_id and s["avatar_url"] == av_url for s in spaces)
        r_img = member_c.get(av_url)
        assert r_img.status_code == 200
        assert r_img.headers["content-type"] == "image/webp"

        # Suppression de l'image -> fichier retiré du disque
        r_del_av = admin_c.delete(f"/api/spaces/{sp_id}/avatar")
        assert r_del_av.status_code == 200
        assert r_del_av.json()["avatar_url"] == ""
        assert admin_c.get(av_url).status_code == 404

        # Ré-upload puis suppression de l'espace -> nettoyage du fichier avatar
        r_up2 = admin_c.post(f"/api/spaces/{sp_id}/avatar", files={"file": ("logo2.png", png_bytes, "image/png")})
        av_name2 = r_up2.json()["avatar_url"].rsplit("/", 1)[-1]
        assert (Path(db_mod.AVATAR_DIR) / av_name2).is_file()
        assert admin_c.delete(f"/api/spaces/{sp_id}").status_code == 200
        assert not (Path(db_mod.AVATAR_DIR) / av_name2).exists()


def test_space_last_owner_demotion_guard_and_file_cleanup(monkeypatch, tmp_path):
    monkeypatch.setattr(db_mod, "DB_PATH", str(tmp_path / "spaces_guard.db"))
    monkeypatch.setattr(db_mod, "UPLOAD_DIR", str(tmp_path / "uploads_guard"))
    monkeypatch.setattr(db_mod, "AVATAR_DIR", str(tmp_path / "avatars_guard"))
    common_mod._RATE_BUCKETS.clear()

    with TestClient(app) as admin_c, TestClient(app) as bob_c:
        assert admin_c.post("/api/auth/register", json={"username": "root_guard", "password": "password123"}).status_code == 200
        sp = admin_c.post("/api/spaces", json={"name": "Espace Garde"}).json()
        sp_id = sp["id"]
        inv = admin_c.post("/api/invites", json={"space_id": sp_id, "max_uses": 5, "expires_hours": 24}).json()["code"]
        assert bob_c.post("/api/auth/register", json={"username": "bob_guard", "password": "password123", "invite_code": inv}).status_code == 200
        bob_id = bob_c.get("/api/auth/me").json()["id"]
        admin_id = admin_c.get("/api/auth/me").json()["id"]

        # 1. Impossible de rétrograder le dernier owner (même via un admin de l'espace ou global)
        assert admin_c.patch(f"/api/spaces/{sp_id}/members/{admin_id}", json={"role": "member"}).status_code == 400
        # Un autre owner existe -> la rétrogradation redevient possible
        assert admin_c.patch(f"/api/spaces/{sp_id}/members/{bob_id}", json={"role": "owner"}).status_code == 200
        assert admin_c.patch(f"/api/spaces/{sp_id}/members/{admin_id}", json={"role": "member"}).status_code == 200

        # 2. La suppression d'un espace purge les fichiers uploadés de ses canaux
        os.makedirs(db_mod.UPLOAD_DIR, exist_ok=True)
        before = set(os.listdir(db_mod.UPLOAD_DIR))
        ch_id = admin_c.get(f"/api/channels?space_id={sp_id}").json()[0]["id"]
        resp = admin_c.post(
            f"/api/channels/{ch_id}/upload",
            files={"file": ("note.txt", b"contenu a purger", "text/plain")},
            data={"content": "avec piece jointe"},
        )
        assert resp.status_code == 200
        new_files = set(os.listdir(db_mod.UPLOAD_DIR)) - before
        assert len(new_files) == 1
        stored = new_files.pop()

        assert admin_c.delete(f"/api/spaces/{sp_id}").status_code == 200
        assert not os.path.exists(os.path.join(db_mod.UPLOAD_DIR, stored))


def test_ws_events_and_presence_scoped_by_space(monkeypatch, tmp_path):
    """C1 : aucun événement WS (message/typing) ni présence ne fuit entre espaces."""

    monkeypatch.setattr(db_mod, "DB_PATH", str(tmp_path / "ws_scope.db"))
    monkeypatch.setattr(db_mod, "UPLOAD_DIR", str(tmp_path / "ws_up"))
    monkeypatch.setattr(db_mod, "AVATAR_DIR", str(tmp_path / "ws_av"))
    common_mod._RATE_BUCKETS.clear()

    with TestClient(app) as admin_c, TestClient(app) as alice_c, TestClient(app) as bob_c:
        assert admin_c.post("/api/auth/register", json={"username": "root_ws", "password": "password123"}).status_code == 200
        sp2 = admin_c.post("/api/spaces", json={"name": "Espace WS"}).json()
        sp2_id = sp2["id"]
        inv1 = admin_c.post("/api/invites", json={"space_id": 1, "max_uses": 5, "expires_hours": 24}).json()["code"]
        inv2 = admin_c.post("/api/invites", json={"space_id": sp2_id, "max_uses": 5, "expires_hours": 24}).json()["code"]
        assert alice_c.post("/api/auth/register", json={"username": "alice_ws", "password": "password123", "invite_code": inv1}).status_code == 200
        assert bob_c.post("/api/auth/register", json={"username": "bob_ws", "password": "password123", "invite_code": inv2}).status_code == 200
        alice_id = alice_c.get("/api/auth/me").json()["id"]
        bob_id = bob_c.get("/api/auth/me").json()["id"]

        ch1 = admin_c.get("/api/channels?space_id=1").json()[0]["id"]
        ch2 = admin_c.get(f"/api/channels?space_id={sp2_id}").json()[0]["id"]

        with admin_c.websocket_connect("/ws") as ws_admin, \
             alice_c.websocket_connect("/ws") as ws_alice, \
             bob_c.websocket_connect("/ws") as ws_bob:
            time.sleep(1.6)  # laisse passer la diffusion de présence (debounce 1,2 s)

            # 1. Message WS dans un canal public de l'espace 2
            ws_admin.send_json({"type": "message", "channel_id": ch2, "content": "SECRET_ESPACE_2"})
            while True:
                ev = ws_admin.receive_json()
                if ev.get("type") == "message" and ev["message"]["channel_id"] == ch2:
                    break

            # Bob (membre espace 2) le reçoit
            got_bob = False
            for _ in range(30):
                ev = ws_bob.receive_json()
                if ev.get("type") == "message" and ev["message"]["channel_id"] == ch2:
                    got_bob = True
                    break
            assert got_bob

            # 2. Message dans un canal public de l'espace 1 : Alice le reçoit,
            #    et on vérifie qu'elle n'a JAMAIS reçu d'événement du canal espace 2.
            ws_admin.send_json({"type": "message", "channel_id": ch1, "content": "OK_ESPACE_1"})
            while True:
                ev = ws_admin.receive_json()
                if ev.get("type") == "message" and ev["message"]["channel_id"] == ch1:
                    break
            seen_message_events = []
            got_alice = False
            for _ in range(60):
                ev = ws_alice.receive_json()
                if ev.get("type") == "message":
                    seen_message_events.append(ev["message"]["channel_id"])
                    if ev["message"]["channel_id"] == ch1 and ev["message"]["content"] == "OK_ESPACE_1":
                        got_alice = True
                        break
            assert got_alice
            assert ch2 not in seen_message_events, "Fuite inter-espaces : Alice a reçu un événement de l'espace 2"

            # 3. Présence cloisonnée : on déclenche une mise à jour (admin passe en busy)
            admin_id = admin_c.get("/api/auth/me").json()["id"]
            assert admin_c.patch("/api/profile", json={"status": "busy"}).status_code == 200
            for _ in range(60):
                ev = ws_alice.receive_json()
                if ev.get("type") == "presence":
                    statuses = ev.get("statuses", {})
                    assert str(bob_id) not in statuses, "Fuite de présence inter-espaces"
                    if statuses.get(str(admin_id)) == "busy":
                        break


def test_web_push_dispatch_scoped_by_space(monkeypatch, tmp_path):
    """C2 : les Web Push d'un canal public ne partent que vers les membres de l'espace."""
    import asyncio

    from app import push as push_mod

    monkeypatch.setattr(db_mod, "DB_PATH", str(tmp_path / "wp_scope.db"))
    monkeypatch.setattr(db_mod, "UPLOAD_DIR", str(tmp_path / "wp_up"))
    monkeypatch.setattr(db_mod, "AVATAR_DIR", str(tmp_path / "wp_av"))
    common_mod._RATE_BUCKETS.clear()

    with TestClient(app) as admin_c, TestClient(app) as alice_c, TestClient(app) as bob_c:
        assert admin_c.post("/api/auth/register", json={"username": "root_wp", "password": "password123"}).status_code == 200
        sp2 = admin_c.post("/api/spaces", json={"name": "Espace Push"}).json()
        inv1 = admin_c.post("/api/invites", json={"space_id": 1, "max_uses": 5, "expires_hours": 24}).json()["code"]
        inv2 = admin_c.post("/api/invites", json={"space_id": sp2["id"], "max_uses": 5, "expires_hours": 24}).json()["code"]
        assert alice_c.post("/api/auth/register", json={"username": "alice_wp", "password": "password123", "invite_code": inv1}).status_code == 200
        assert bob_c.post("/api/auth/register", json={"username": "bob_wp", "password": "password123", "invite_code": inv2}).status_code == 200

        # Alice (espace 1) et Bob (espace 2) abonnés en Web Push
        assert alice_c.post("/api/push/subscribe", json={
            "endpoint": "https://fcm.googleapis.com/fcm/send/alice-wp",
            "p256dh": "k1", "auth": "a1",
        }).status_code == 200
        assert bob_c.post("/api/push/subscribe", json={
            "endpoint": "https://fcm.googleapis.com/fcm/send/bob-wp",
            "p256dh": "k2", "auth": "a2",
        }).status_code == 200

        sent: list[str] = []

        def fake_send(sub_info, payload_str, priv_path):
            sent.append(sub_info["endpoint"])
            return True

        monkeypatch.setattr(push_mod, "_send_single_push", fake_send)

        admin_id = admin_c.get("/api/auth/me").json()["id"]
        ch2 = admin_c.get(f"/api/channels?space_id={sp2['id']}").json()[0]["id"]
        asyncio.run(push_mod.dispatch_web_push(ch2, "public", [], admin_id, "root_wp", "notif espace 2", "général"))
        assert sent == ["https://fcm.googleapis.com/fcm/send/bob-wp"], f"Fuite push inter-espaces : {sent}"
