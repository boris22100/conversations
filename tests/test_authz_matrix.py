import pytest
from fastapi.testclient import TestClient

import app.database as db_mod
from app.main import app
from app.services import common as common_mod


@pytest.fixture(scope="module")
def authz_env(tmp_path_factory):
    base = tmp_path_factory.mktemp("authz_matrix")
    orig_db = db_mod.DB_PATH
    orig_up = db_mod.UPLOAD_DIR
    orig_av = db_mod.AVATAR_DIR

    db_mod.DB_PATH = str(base / "authz_matrix.db")
    db_mod.UPLOAD_DIR = str(base / "uploads")
    db_mod.AVATAR_DIR = str(base / "avatars")
    common_mod._RATE_BUCKETS.clear()

    try:
        with TestClient(app) as client:
            # 1. Admin (id=1)
            assert client.post("/api/auth/register", json={"username": "admin_m", "password": "password123"}).status_code == 200
            inv = client.post("/api/invites", json={"max_uses": 5, "expires_hours": 24}).json()["code"]
            del_inv = client.post("/api/invites", json={"max_uses": 1, "expires_hours": 24}).json()["code"]
            admin_cookies = dict(client.cookies)
            client.cookies.clear()

            # 2. Member inside private channel (id=2)
            assert client.post(
                "/api/auth/register",
                json={"username": "insider_m", "password": "password123", "invite_code": inv},
            ).status_code == 200
            insider_id = client.get("/api/auth/me").json()["id"]
            insider_cookies = dict(client.cookies)
            client.cookies.clear()

            # 3. Member outside private channel & DM (id=3)
            assert client.post(
                "/api/auth/register",
                json={"username": "outsider_m", "password": "password123", "invite_code": inv},
            ).status_code == 200
            outsider_id = client.get("/api/auth/me").json()["id"]
            outsider_cookies = dict(client.cookies)
            client.cookies.clear()

            # Admin crée un canal privé avec insider_m uniquement + 1 message + 1 fichier + 1 sondage + 1 DM
            client.cookies.update(admin_cookies)
            priv_ch = client.post(
                "/api/channels",
                json={"name": "secret-ops", "type": "private", "member_ids": [insider_id]},
            ).json()
            priv_id = priv_ch["id"]

            up = client.post(
                f"/api/channels/{priv_id}/upload",
                files={"file": ("secret.txt", b"top-secret-payload", "text/plain")},
                data={"content": "Message confidentiel", "is_voice": "false"},
            ).json()
            priv_msg_id = up["id"]
            priv_att_id = up["attachments"][0]["id"]

            poll_msg = client.post(
                f"/api/channels/{priv_id}/polls",
                json={"question": "Validation déploiement ?", "options": ["Oui", "Non"], "multiple": False},
            ).json()
            poll_obj = poll_msg.get("poll") or poll_msg
            priv_poll_id = poll_obj["id"]
            priv_opt_id = poll_obj["options"][0]["id"]

            dm_ch = client.post(f"/api/dm/{insider_id}").json()
            dm_id = dm_ch["id"]
            client.cookies.clear()

            yield {
                "client": client,
                "cookies": {
                    "anon": {},
                    "outsider": outsider_cookies,
                    "insider": insider_cookies,
                    "admin": admin_cookies,
                },
                "priv_id": priv_id,
                "priv_msg_id": priv_msg_id,
                "priv_att_id": priv_att_id,
                "priv_poll_id": priv_poll_id,
                "priv_opt_id": priv_opt_id,
                "dm_id": dm_id,
                "outsider_id": outsider_id,
                "del_inv": del_inv,
            }
    finally:
        common_mod._RATE_BUCKETS.clear()
        db_mod.DB_PATH = orig_db
        db_mod.UPLOAD_DIR = orig_up
        db_mod.AVATAR_DIR = orig_av


AUTHZ_CASES = [
    # --- Routes Authentifiées Globales ---
    ("GET", "/api/auth/me", None, {"anon": 401, "outsider": 200, "insider": 200, "admin": 200}),
    ("GET", "/api/users", None, {"anon": 401, "outsider": 200, "insider": 200, "admin": 200}),
    ("GET", "/api/channels", None, {"anon": 401, "outsider": 200, "insider": 200, "admin": 200}),
    ("GET", "/api/settings", None, {"anon": 401, "outsider": 403, "insider": 403, "admin": 200}),  # M5 v1.3.2 : admin-only
    ("GET", "/api/invites", None, {"anon": 401, "outsider": 403, "insider": 403, "admin": 200}),
    ("GET", "/api/profile/export", None, {"anon": 401, "outsider": 200, "insider": 200, "admin": 200}),
    # --- Routes Administrateur Strictes ---
    ("PUT", "/api/admin/settings", {"jitsi_url": "https://meet.jit.si"}, {"anon": 401, "outsider": 403, "insider": 403, "admin": 200}),
    ("GET", "/api/admin/backup", None, {"anon": 401, "outsider": 403, "insider": 403, "admin": 200}),
    ("GET", "/api/admin/audit-logs", None, {"anon": 401, "outsider": 403, "insider": 403, "admin": 200}),
    ("GET", "/api/admin/webhooks/incoming", None, {"anon": 401, "outsider": 403, "insider": 403, "admin": 200}),
    ("GET", "/api/admin/webhooks/outgoing", None, {"anon": 401, "outsider": 403, "insider": 403, "admin": 200}),
    ("POST", "/api/invites", {"max_uses": 1, "expires_hours": 1}, {"anon": 401, "outsider": 403, "insider": 403, "admin": 200}),
    ("DELETE", "/api/invites/{del_inv}", None, {"anon": 401, "outsider": 403, "insider": 403, "admin": 200}),
    ("POST", "/api/admin/maintenance", {"vacuum": False}, {"anon": 401, "outsider": 403, "insider": 403, "admin": 200}),
    ("PATCH", "/api/admin/users/{outsider_id}/role", {"role": "member"}, {"anon": 401, "outsider": 403, "insider": 403, "admin": 200}),
    ("POST", "/api/admin/users/{outsider_id}/oidc", {"oidc_sub": ""}, {"anon": 401, "outsider": 403, "insider": 403, "admin": 200}),
    ("GET", "/metrics", None, {"anon": 401, "outsider": 401, "insider": 401, "admin": 200}),
    # --- Cloisonnement Canal Privé ---
    ("GET", "/api/channels/{priv_id}/messages", None, {"anon": 401, "outsider": 403, "insider": 200, "admin": 200}),
    ("GET", "/api/channels/{priv_id}/pins", None, {"anon": 401, "outsider": 403, "insider": 200, "admin": 200}),
    ("GET", "/api/channels/{priv_id}/media", None, {"anon": 401, "outsider": 403, "insider": 200, "admin": 200}),
    ("POST", "/api/channels/{priv_id}/read", {}, {"anon": 401, "outsider": 403, "insider": 200, "admin": 200}),
    ("POST", "/api/channels/{priv_id}/mute", {"muted": True}, {"anon": 401, "outsider": 403, "insider": 200, "admin": 200}),
    ("POST", "/api/channels/{priv_id}/jitsi", None, {"anon": 401, "outsider": 403, "insider": 200, "admin": 200}),
    ("GET", "/api/files/{priv_att_id}", None, {"anon": 401, "outsider": 403, "insider": 200, "admin": 200}),
    ("POST", "/api/messages/{priv_msg_id}/reactions", {"emoji": "👍"}, {"anon": 401, "outsider": 403, "insider": 200, "admin": 200}),
    ("POST", "/api/polls/{priv_poll_id}/vote", {"option_id": "{priv_opt_id}"}, {"anon": 401, "outsider": 403, "insider": 200, "admin": 200}),
    ("POST", "/api/polls/{priv_poll_id}/close", None, {"anon": 401, "outsider": 403, "insider": 403, "admin": 200}),
    # --- Cloisonnement Message Direct (DM) ---
    ("GET", "/api/channels/{dm_id}/messages", None, {"anon": 401, "outsider": 403, "insider": 200, "admin": 200}),
    # --- Modification / Suppression message : auteur ou admin uniquement ---
    ("PATCH", "/api/messages/{priv_msg_id}", {"content": "Modif non autorisée"}, {"anon": 401, "outsider": 403, "insider": 403, "admin": 200}),
    ("DELETE", "/api/messages/{priv_msg_id}", None, {"anon": 401, "outsider": 403, "insider": 403, "admin": 200}),
]


def _render_val(val, ctx: dict):
    if isinstance(val, str):
        rendered = val.format(**ctx)
        return int(rendered) if val.startswith("{") and val.endswith("}") else rendered
    if isinstance(val, list):
        return [_render_val(v, ctx) for v in val]
    if isinstance(val, dict):
        return {k: _render_val(v, ctx) for k, v in val.items()}
    return val


@pytest.mark.parametrize("method,path_tpl,body_tpl,expected_by_role", AUTHZ_CASES)
def test_authorization_matrix(authz_env, method, path_tpl, body_tpl, expected_by_role):
    common_mod._RATE_BUCKETS.clear()
    client: TestClient = authz_env["client"]
    path = path_tpl.format(**authz_env)

    for role in ("anon", "outsider", "insider", "admin"):
        client.cookies.clear()
        client.cookies.update(authz_env["cookies"][role])
        payload = _render_val(body_tpl, authz_env) if body_tpl is not None else None
        res = client.request(method, path, json=payload)
        assert res.status_code == expected_by_role[role], (
            f"Échec matrice authz [{role}] {method} {path} : attendu {expected_by_role[role]}, reçu {res.status_code} ({res.text})"
        )
