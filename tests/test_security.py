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

def test_outgoing_webhook_all_channels_ignores_private_and_dm():
    import sqlite3

    with _make_client() as client:
        r_login = client.post("/api/auth/login", json={"username": "secadmin", "password": "password123"})
        assert r_login.status_code == 200
        me_id = r_login.json()["id"]

        # Création d'un webhook sortant global (channel_id = None)
        # M1 v1.3.2 : l'URL doit être résolvable (example.invalid était refusé par
        # la nouvelle validation anti-SSRF, qui exige une résolution DNS réelle).
        r_wh = client.post(
            "/api/admin/webhooks/outgoing",
            json={"name": "GlobalHook", "target_url": "https://example.com/hook", "channel_id": None},
        )
        assert r_wh.status_code == 200, r_wh.text

        # Création d'un canal privé et d'un DM personnel
        priv_id = client.post("/api/channels", json={"name": "secret-ops", "type": "private", "member_ids": []}).json()["id"]
        dm_id = client.post(f"/api/dm/{me_id}").json()["id"]

        con = sqlite3.connect(db_mod.DB_PATH)
        try:
            q = """
                SELECT COUNT(*) FROM outgoing_webhooks
                WHERE enabled = 1
                  AND (channel_id = ? OR (channel_id IS NULL AND EXISTS (SELECT 1 FROM channels WHERE id = ? AND type = 'public')))
            """
            assert con.execute(q, (1, 1)).fetchone()[0] == 1
            assert con.execute(q, (priv_id, priv_id)).fetchone()[0] == 0
            assert con.execute(q, (dm_id, dm_id)).fetchone()[0] == 0
        finally:
            con.close()


def test_single_use_invite_and_admin_channel_deletion():
    with _make_client() as admin_client, _make_client() as member_client:
        admin_client.post("/api/auth/login", json={"username": "secadmin", "password": "password123"})

        # Invitation à usage unique
        inv = admin_client.post("/api/invites", json={"max_uses": 1, "expires_hours": 24}).json()["code"]
        r1 = member_client.post("/api/auth/register", json={"username": "oneuseuser", "password": "password123", "invite_code": inv})
        assert r1.status_code == 200

        # Réutilisation de la même invitation -> rejetée (403)
        r2 = _make_client().post("/api/auth/register", json={"username": "secondtry", "password": "password123", "invite_code": inv})
        assert r2.status_code == 403

        # Création d'un canal par l'admin
        ch_id = admin_client.post("/api/channels", json={"name": "temp-chan", "type": "public", "member_ids": []}).json()["id"]

        # Un simple membre ne peut pas supprimer de canal (403)
        assert member_client.delete(f"/api/channels/{ch_id}").status_code == 403

        # Le canal #général (id=1) est protégé (400)
        assert admin_client.delete("/api/channels/1").status_code == 400

        # L'admin peut supprimer le canal depuis l'administration (200)
        assert admin_client.delete(f"/api/channels/{ch_id}").status_code == 200

def test_delete_user_who_created_channel_and_self_dm():
    with _make_client() as admin_client, _make_client() as creator_client:
        admin_client.post("/api/auth/login", json={"username": "secadmin", "password": "password123"})
        inv = admin_client.post("/api/invites", json={"max_uses": 1, "expires_hours": 24}).json()["code"]

        r_reg = creator_client.post(
            "/api/auth/register",
            json={"username": "creatoruser", "password": "password123", "invite_code": inv},
        )
        assert r_reg.status_code == 200
        creator_id = r_reg.json()["id"]

        # L'utilisateur crée un canal public et ouvre ses notes personnelles (self-DM)
        ch_res = creator_client.post("/api/channels", json={"name": "projet-surviving", "type": "public", "member_ids": []})
        assert ch_res.status_code == 200
        surviving_ch_id = ch_res.json()["id"]

        dm_res = creator_client.post(f"/api/dm/{creator_id}")
        assert dm_res.status_code == 200
        self_dm_id = dm_res.json()["id"]

        # L'admin supprime cet utilisateur -> 200 OK (plus d'IntegrityError 500)
        del_res = admin_client.delete(f"/api/admin/users/{creator_id}")
        assert del_res.status_code == 200

        # Le canal public survit (created_by = NULL) tandis que le self-DM orphelin est nettoyé
        chans = admin_client.get("/api/channels").json()
        assert any(c["id"] == surviving_ch_id for c in chans)
        assert not any(c["id"] == self_dm_id for c in chans)

def test_mention_push_bypasses_busy_and_pin_rate_limit(monkeypatch):
    import asyncio
    import json
    import app.push as push_mod

    with _make_client() as admin_client, _make_client() as busy_client:
        r_admin = admin_client.post("/api/auth/login", json={"username": "secadmin", "password": "password123"})
        assert r_admin.status_code == 200
        admin_id = r_admin.json()["id"]

        inv = admin_client.post("/api/invites", json={"max_uses": 1, "expires_hours": 24}).json()["code"]
        r_busy = busy_client.post(
            "/api/auth/register",
            json={"username": "busytarget", "password": "password123", "invite_code": inv},
        )
        assert r_busy.status_code == 200
        busy_id = r_busy.json()["id"]

        # Passage en statut Occupé sans VIP + abonnement Web Push fictif
        assert busy_client.patch("/api/profile", json={"status": "busy", "vip_user_ids": []}).status_code == 200
        r_sub = busy_client.post(
            "/api/push/subscribe",
            json={
                "endpoint": "https://updates.push.services.mozilla.com/wpush/v2/sub-busytarget",
                "p256dh": "BEl62iUYgUivxIkv69yViEuiBIa-Ib9-SkvMeAtA3LFgDzkrxZJjSgSnfEmjB-P5s",
                "auth": "tBHItJI5svbpez7KI4CCXg",
            },
        )
        assert r_sub.status_code == 200, r_sub.text

        sent_payloads = []

        def fake_send_single_push(sub_info, payload_str, priv_path):
            sent_payloads.append((sub_info["endpoint"], json.loads(payload_str)))
            return True

        monkeypatch.setattr(push_mod, "_send_single_push", fake_send_single_push)

        # 1) Message sans mention -> bloqué par le mode Occupé
        asyncio.run(push_mod.dispatch_web_push(1, "public", [admin_id, busy_id], admin_id, "secadmin", "Message général", "général"))
        assert sent_payloads == []

        # 2) Message avec @busytarget -> contourne le mode Occupé avec titre dédié
        asyncio.run(push_mod.dispatch_web_push(1, "public", [admin_id, busy_id], admin_id, "secadmin", "Salut @busytarget urgent", "général"))
        assert len(sent_payloads) == 1
        assert "t'a mentionné" in sent_payloads[0][1]["title"]

        # 3) Rate-limit sur POST /api/messages/{id}/pin (max 5/min/user)
        with admin_client.websocket_connect("/ws") as ws:
            ws.receive_json()
            ws.send_json({"type": "message", "channel_id": 1, "content": "Test rate-limit pin"})
            ev = ws.receive_json()
            while ev.get("type") != "message":
                ev = ws.receive_json()
            msg_id = ev["message"]["id"]

        import app.main as main_mod
        main_mod._RATE_BUCKETS.pop(f"pin:user:{admin_id}", None)

        for _ in range(5):
            assert admin_client.post(f"/api/messages/{msg_id}/pin").status_code == 200
        assert admin_client.post(f"/api/messages/{msg_id}/pin").status_code == 429

def test_totp_anti_replay_and_hardened_backup_codes():
    import hashlib
    import json
    import sqlite3
    import time
    import app.database as db_mod
    import app.main as main_mod
    from app.totp import _hotp

    with _make_client() as admin_client, _make_client() as user_client:
        main_mod._RATE_BUCKETS.clear()
        assert admin_client.post("/api/auth/login", json={"username": "secadmin", "password": "password123"}).status_code == 200
        inv = admin_client.post("/api/invites", json={"max_uses": 1, "expires_hours": 24}).json()["code"]
        r_reg = user_client.post(
            "/api/auth/register",
            json={"username": "totpreplay", "password": "password123", "invite_code": inv},
        )
        assert r_reg.status_code == 200
        uid = r_reg.json()["id"]

        secret = user_client.post("/api/profile/2fa/setup").json()["secret"]
        step_now = int(time.time()) // 30
        code_now = _hotp(secret, step_now)

        # Activation consomme le compteur step_now
        ver = user_client.post("/api/profile/2fa/verify", json={"code": code_now, "password": "password123"})
        assert ver.status_code == 200
        backup_codes = ver.json()["backup_codes"]
        assert len(backup_codes) == 8
        # Entropie 64 bits (16 caractères hexadécimaux hors tirets)
        assert all(len(c.replace("-", "")) == 16 for c in backup_codes)

        # Vérification que les empreintes en BDD ne sont pas du SHA-256 non clé
        conn = sqlite3.connect(db_mod.DB_PATH)
        stored_hashes = json.loads(conn.execute("SELECT totp_backup_codes FROM users WHERE id = ?", (uid,)).fetchone()[0])
        conn.close()
        naive_sha256 = hashlib.sha256(f"conv-2fa:{uid}:{backup_codes[0]}".encode("utf-8")).hexdigest()
        assert naive_sha256 not in stored_hashes

        # Rejeu du code d'activation (step_now) au login -> refusé (401)
        user_client.post("/api/auth/logout")
        assert user_client.post(
            "/api/auth/login",
            json={"username": "totpreplay", "password": "password123", "totp_code": code_now},
        ).status_code == 401

        # Code du créneau suivant (step_now + 1, dans la fenêtre ±1) -> accepté une fois (200)
        code_next = _hotp(secret, step_now + 1)
        assert user_client.post(
            "/api/auth/login",
            json={"username": "totpreplay", "password": "password123", "totp_code": code_next},
        ).status_code == 200

        # Rejeu immédiat de code_next -> refusé (401)
        user_client.post("/api/auth/logout")
        assert user_client.post(
            "/api/auth/login",
            json={"username": "totpreplay", "password": "password123", "totp_code": code_next},
        ).status_code == 401

def test_strict_csp_without_unsafe_inline_script():
    from pathlib import Path

    with _make_client() as client:
        res = client.get("/")
        csp = res.headers.get("Content-Security-Policy", "")
        assert "script-src 'self'" in csp
        script_directive = next((d.strip() for d in csp.split(";") if d.strip().startswith("script-src")), "")
        assert "'unsafe-inline'" not in script_directive

    js_code = Path("app/static/app.js").read_text(encoding="utf-8")
    html_code = Path("app/static/index.html").read_text(encoding="utf-8")
    assert "onclick=" not in js_code
    assert "onclick=" not in html_code

def test_oidc_no_silent_username_takeover_and_header_only_metrics(monkeypatch, tmp_path):
    import app.api.oidc as oidc_mod
    import app.database as db_mod

    monkeypatch.setattr(db_mod, "DB_PATH", str(tmp_path / "oidc_sec.db"))
    monkeypatch.setenv("OIDC_ISSUER_URL", "https://sso.untrusted.example")
    monkeypatch.setenv("OIDC_CLIENT_ID", "conv-client")
    monkeypatch.setenv("OIDC_CLIENT_SECRET", "super-secret-oidc")
    monkeypatch.setenv("METRICS_TOKEN", "header-only-prom-secret")
    monkeypatch.delenv("OIDC_AUTO_LINK", raising=False)

    async def fake_meta(issuer: str):
        return {
            "issuer": issuer,
            "authorization_endpoint": f"{issuer}/oauth/authorize",
            "token_endpoint": f"{issuer}/oauth/token",
            "jwks_uri": f"{issuer}/oauth/jwks",
        }

    attacker_claims = {
        "sub": "attacker-sub-001",
        "preferred_username": "admin",
        "email": "admin@untrusted.example",
        "email_verified": True,
        "nonce": "",
    }

    async def fake_exchange(meta, cfg, code, code_verifier, redirect_uri, expected_nonce):
        claims = dict(attacker_claims)
        claims["nonce"] = expected_nonce
        return claims

    monkeypatch.setattr(oidc_mod, "_fetch_oidc_metadata", fake_meta)
    monkeypatch.setattr(oidc_mod, "_exchange_and_verify_oidc", fake_exchange)

    from urllib.parse import parse_qs, urlparse

    def do_oidc_callback(client):
        init_res = client.get("/api/auth/oidc/login", follow_redirects=False)
        state_token = parse_qs(urlparse(init_res.headers["location"]).query)["state"][0]
        return client.get(
            "/api/auth/oidc/callback",
            params={"code": "code-xyz", "state": state_token},
            follow_redirects=False,
        )

    with TestClient(app) as client:
        # Création préalable du compte administrateur local "admin" sur base isolée
        reg = client.post("/api/auth/register", json={"username": "admin", "password": "password123"})
        assert reg.status_code == 200
        client.post("/api/auth/logout")

        # 1. /metrics rejette ?token=... en query string (401), accepte Bearer header (200)
        assert client.get("/metrics?token=header-only-prom-secret").status_code == 401
        assert client.get("/metrics", headers={"Authorization": "Bearer header-only-prom-secret"}).status_code == 200

        # 2. Avec OIDC_AUTO_LINK=false (défaut) et OIDC_AUTO_PROVISION=false -> refus (pas de prise de contrôle du compte admin local)
        monkeypatch.setenv("OIDC_AUTO_PROVISION", "false")
        cb1 = do_oidc_callback(client)
        assert cb1.status_code == 302
        assert "oidc_error=provision_disabled" in cb1.headers["location"]
        assert client.get("/api/auth/me").status_code == 401

        # 3. Avec OIDC_AUTO_LINK=false et OIDC_AUTO_PROVISION=true -> crée un compte distinct (admin_2, role=member), jamais admin
        monkeypatch.setenv("OIDC_AUTO_PROVISION", "true")
        cb2 = do_oidc_callback(client)
        assert cb2.status_code == 302
        assert cb2.headers["location"] == "/"
        me_sso = client.get("/api/auth/me").json()
        assert me_sso["username"] != "admin"
        assert me_sso["role"] == "member"
        client.post("/api/auth/logout")

        # 4. Liaison manuelle par l'administrateur + trace dans audit_logs
        assert client.post("/api/auth/login", json={"username": "admin", "password": "password123"}).status_code == 200
        me_admin = client.get("/api/auth/me").json()
        link_res = client.post(
            f"/api/admin/users/{me_admin['id']}/oidc",
            json={"oidc_sub": "legit-admin-sub-777"},
        )
        assert link_res.status_code == 200
        assert link_res.json()["oidc_linked"] is True

        audit_actions = [e["action"] for e in client.get("/api/admin/audit-logs").json()]
        assert "user.oidc_linked" in audit_actions
        client.post("/api/auth/logout")

        # Connexion OIDC avec le sub légitime -> récupère bien le compte admin lié
        attacker_claims["sub"] = "legit-admin-sub-777"
        cb3 = do_oidc_callback(client)
        assert cb3.status_code == 302
        assert client.get("/api/auth/me").json()["username"] == "admin"
