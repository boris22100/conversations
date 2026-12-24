import asyncio
import json
import socket

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app import database as db_mod
from app import push as push_mod
from app.api import oidc as oidc_mod
from app.main import app
from app.services import common as common_mod


def _setup_env(monkeypatch, tmp_path, name: str):
    monkeypatch.setattr(db_mod, "DB_PATH", str(tmp_path / f"{name}.db"))
    monkeypatch.setattr(db_mod, "UPLOAD_DIR", str(tmp_path / f"{name}_up"))
    monkeypatch.setattr(db_mod, "AVATAR_DIR", str(tmp_path / f"{name}_av"))
    common_mod._RATE_BUCKETS.clear()


def test_mobile_bearer_auth_rest_ws_and_logout_revocation(monkeypatch, tmp_path):
    _setup_env(monkeypatch, tmp_path, "mobile_bearer")

    with TestClient(app) as web_c, TestClient(app) as mob_c:
        # 1. Enregistrement Web : pas d'access_token dans le JSON
        r_web = web_c.post("/api/auth/register", json={"username": "mob_admin", "password": "password123"})
        assert r_web.status_code == 200
        assert "access_token" not in r_web.json()

        # 2. Login Mobile : retourne access_token Bearer
        r_mob = mob_c.post(
            "/api/auth/login",
            json={"username": "mob_admin", "password": "password123"},
            headers={"X-Client-Type": "mobile"},
        )
        assert r_mob.status_code == 200
        body = r_mob.json()
        assert body["token_type"] == "bearer"
        token = body["access_token"]
        assert len(token) > 20

        # 3. Client sans cookie, uniquement Authorization: Bearer
        mob_c.cookies.clear()
        auth_h = {"Authorization": f"Bearer {token}", "X-Client-Type": "mobile"}
        r_me = mob_c.get("/api/auth/me", headers=auth_h)
        assert r_me.status_code == 200
        assert r_me.json()["username"] == "mob_admin"

        # Mutation POST sans cookie passe sans blocage CSRF
        r_sp = mob_c.post("/api/spaces", json={"name": "Mobile Space"}, headers=auth_h)
        assert r_sp.status_code == 200

        # 4. WebSocket authentifié uniquement par en-tête Authorization: Bearer
        with mob_c.websocket_connect("/ws", headers={"Authorization": f"Bearer {token}"}) as ws:
            ws.send_json({"type": "ping"})
            frames = [ws.receive_json()]
            while frames[-1].get("type") != "pong" and len(frames) < 5:
                frames.append(ws.receive_json())
            assert frames[-1]["type"] == "pong"

        # 5. Logout Bearer révoque le jeton (token_version++) sur REST et WS
        assert mob_c.post("/api/auth/logout", headers=auth_h).status_code == 200
        assert mob_c.get("/api/auth/me", headers=auth_h).status_code == 401
        with pytest.raises(WebSocketDisconnect):
            with mob_c.websocket_connect("/ws", headers={"Authorization": f"Bearer {token}"}) as ws:
                ws.receive_json()


def test_mobile_oidc_one_time_exchange(monkeypatch, tmp_path):
    _setup_env(monkeypatch, tmp_path, "mobile_oidc")
    oidc_mod._MOBILE_OIDC_CODES.clear()

    with TestClient(app) as c:
        r_reg = c.post("/api/auth/register", json={"username": "sso_user", "password": "password123"})
        assert r_reg.status_code == 200
        uid = r_reg.json()["id"]

        code = oidc_mod._issue_mobile_oidc_code(uid)
        c.cookies.clear()

        # Premier échange valide -> JWT Bearer + profil
        r_ex = c.post("/api/auth/oidc/exchange", json={"code": code})
        assert r_ex.status_code == 200
        data = r_ex.json()
        assert data["token_type"] == "bearer"
        assert data["user"]["username"] == "sso_user"
        assert c.get("/api/auth/me", headers={"Authorization": f"Bearer {data['access_token']}"}).status_code == 200

        # Second échange avec le même code -> refusé (usage unique)
        assert c.post("/api/auth/oidc/exchange", json={"code": code}).status_code == 401
        assert c.post("/api/auth/oidc/exchange", json={"code": "inconnu"}).status_code == 401


def test_unifiedpush_ssrf_subscription_dispatch_and_purge(monkeypatch, tmp_path):
    _setup_env(monkeypatch, tmp_path, "mobile_up")

    def fake_getaddrinfo(host, port, type=0):
        mapping = {
            "ntfy.example.org": "93.184.216.34",
            "lan.example.org": "192.168.1.50",
            "loop.example.org": "127.0.0.1",
            "cgnat.example.org": "100.64.0.1",
        }
        if host not in mapping:
            raise socket.gaierror("unknown host")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (mapping[host], port))]

    monkeypatch.setattr(push_mod.socket, "getaddrinfo", fake_getaddrinfo)

    with TestClient(app) as admin_c, TestClient(app) as bob_c:
        assert admin_c.post("/api/auth/register", json={"username": "up_alice", "password": "password123"}).status_code == 200
        inv = admin_c.post("/api/invites", json={"space_id": 1, "max_uses": 5, "expires_hours": 24}).json()["code"]
        assert bob_c.post(
            "/api/auth/register",
            json={"username": "up_bob", "password": "password123", "invite_code": inv},
        ).status_code == 200
        alice_id = admin_c.get("/api/auth/me").json()["id"]

        # Rejets SSRF & schéma non HTTPS
        for bad_url in (
            "http://ntfy.example.org/up123",
            "https://127.0.0.1/up123",
            "https://loop.example.org/up123",
            "https://lan.example.org/up123",
            "https://cgnat.example.org/up123",
            "https://user:pass@ntfy.example.org/up123",
            "https://push.local/up123",
        ):
            assert bob_c.post("/api/push/unifiedpush", json={"endpoint": bad_url}).status_code == 400

        # Enregistrement valide + listing
        valid_ep = "https://ntfy.example.org/up-token-abc"
        r_sub = bob_c.post("/api/push/unifiedpush", json={"endpoint": valid_ep, "device_label": "Pixel 11 Pro"})
        assert r_sub.status_code == 200
        subs = bob_c.get("/api/push/unifiedpush").json()
        assert len(subs) == 1 and subs[0]["endpoint"] == valid_ep and subs[0]["device_label"] == "Pixel 11 Pro"

        # Dispatch : vérifie payload JSON + respect sourdine + bypass @mention + purge sur 410 (False)
        sent: list[tuple[str, dict]] = []
        return_value = {"ok": True}

        def fake_send(ep: str, payload_bytes: bytes) -> bool:
            sent.append((ep, json.loads(payload_bytes.decode("utf-8"))))
            return return_value["ok"]

        monkeypatch.setattr(push_mod, "_send_single_unifiedpush", fake_send)

        asyncio.run(push_mod.dispatch_web_push(1, "public", [], alice_id, "up_alice", "Bonjour !", "général"))
        assert len(sent) == 1
        assert sent[0][0] == valid_ep
        assert sent[0][1]["channel_id"] == 1
        assert sent[0][1]["space_id"] == 1
        assert sent[0][1]["mention"] is False

        # Canal en sourdine -> pas de notif sans mention, mais notif si @up_bob
        assert bob_c.post("/api/channels/1/mute", json={"muted": True}).status_code == 200
        sent.clear()
        asyncio.run(push_mod.dispatch_web_push(1, "public", [], alice_id, "up_alice", "Message discret", "général"))
        assert len(sent) == 0

        asyncio.run(push_mod.dispatch_web_push(1, "public", [], alice_id, "up_alice", "Salut @up_bob !", "général"))
        assert len(sent) == 1 and sent[0][1]["mention"] is True

        # Réponse 410/404 simulée (False) -> abonnement purgé automatiquement
        return_value["ok"] = False
        asyncio.run(push_mod.dispatch_web_push(1, "public", [], alice_id, "up_alice", "Ping @up_bob", "général"))
        assert bob_c.get("/api/push/unifiedpush").json() == []

        # Ré-abonnement puis désabonnement explicite
        assert bob_c.post("/api/push/unifiedpush", json={"endpoint": valid_ep}).status_code == 200
        assert bob_c.post("/api/push/unifiedpush/unsubscribe", json={"endpoint": valid_ep}).status_code == 200
        assert bob_c.get("/api/push/unifiedpush").json() == []


def test_unifiedpush_anti_toctou_pinned_ip(monkeypatch):
    """Anti-TOCTOU : la validation et l'envoi utilisent la même IP résolue,
    SNI et en-tête Host restant sur le nom d'hôte (pas de rebinding DNS possible)."""

    def fake_getaddrinfo(host, port, type=0):
        mapping = {"ntfy.example.org": "93.184.216.34", "v6.example.org": "2606:4700::1111"}
        if host not in mapping:
            raise socket.gaierror("unknown host")
        if ":" in mapping[host]:
            return [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", (mapping[host], port, 0, 0))]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (mapping[host], port))]

    monkeypatch.setattr(push_mod.socket, "getaddrinfo", fake_getaddrinfo)

    # 1. Résolution épinglée : URL sur IP, hôte conservé pour SNI/Host
    pinned_url, host, ip = push_mod._resolve_unifiedpush_target("https://ntfy.example.org/up-token-abc?ttl=3600")
    assert pinned_url == "https://93.184.216.34:443/up-token-abc?ttl=3600"
    assert host == "ntfy.example.org" and ip == "93.184.216.34"

    # IPv6 : crochets obligatoires dans l'URL épinglée
    pinned_url6, host6, ip6 = push_mod._resolve_unifiedpush_target("https://v6.example.org/sub")
    assert pinned_url6 == "https://[2606:4700::1111]:443/sub" or pinned_url6 == "https://[2606:4700::1111]/sub"
    assert ip6 == "2606:4700::1111" and host6 == "v6.example.org"

    # 2. L'enregistrement stocke bien l'URL d'origine (nom d'hôte), pas l'IP
    assert push_mod.validate_unifiedpush_endpoint("https://ntfy.example.org/up-token-abc") == "https://ntfy.example.org/up-token-abc"

    # 3. L'envoi réel se connecte sur l'IP validée, avec Host + SNI sur le nom d'hôte
    captured = {}

    class FakeResponse:
        status_code = 200

    class FakeClient:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, content=None, headers=None, extensions=None):
            captured["url"] = url
            captured["headers"] = headers
            captured["extensions"] = extensions
            return FakeResponse()

    monkeypatch.setattr(push_mod.httpx, "Client", FakeClient)
    assert push_mod._send_single_unifiedpush("https://ntfy.example.org/up-token-abc", b"payload") is True
    assert captured["url"] == "https://93.184.216.34:443/up-token-abc"
    assert captured["headers"]["Host"] == "ntfy.example.org"
    assert captured["extensions"]["sni_hostname"] == "ntfy.example.org"
