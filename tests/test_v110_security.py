"""Régressions sécurité v1.1.0 (K1-K9 + défenses communes)."""

import json
import subprocess
import sys
import time
from pathlib import Path

import jwt as pyjwt
import pytest
from fastapi.testclient import TestClient

import app.database as db_mod
import app.main as main_mod
from app.main import app

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module", autouse=True)
def isolated_v110_db(tmp_path_factory):
    tmp_dir = tmp_path_factory.mktemp("conv_v110")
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


@pytest.fixture(scope="module")
def admin_client():
    with TestClient(app) as client:
        client.post("/api/auth/register", json={"username": "admin110", "password": "password123"})
        yield client


def _register(admin: TestClient, username: str) -> None:
    """Crée un utilisateur via un client séparé (ne touche pas au cookie de l'admin)."""
    _inv_resp = admin.post("/api/invites", json={"max_uses": 5, "expires_hours": 24})
    assert _inv_resp.status_code == 200, _inv_resp.text
    inv = _inv_resp.json()["code"]
    with TestClient(app) as member:
        r = member.post("/api/auth/register", json={"username": username, "password": "password123", "invite_code": inv})
        assert r.status_code == 200


# ---------------------------------------------------------------------------
# K1 : SECRET_KEY d'exemple refusée au démarrage + `exp` exigé au décodage
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "weak_key",
    [
        "remplace-moi-par-une-cle-aleatoire-de-plus-de-32-caracteres",
        "une-cle-aleatoire-de-plus-de-32-caracteres",
        "change-moi-par-une-cle-aleatoire",
    ],
)
def test_k1_weak_secret_key_refused_at_startup(weak_key):
    proc = subprocess.run(
        [sys.executable, "-c", "import app.auth"],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        env={
            "PATH": "/usr/bin:/bin:/usr/local/bin",
            "SECRET_KEY": weak_key,
            "DATA_DIR": "/tmp/k1-refused-data",
            "PYTHONPATH": str(REPO_ROOT),
        },
    )
    assert proc.returncode != 0, "Une SECRET_KEY d'exemple ne doit pas permettre le démarrage"
    assert "SECRET_KEY invalide" in proc.stderr


def test_k1_token_without_exp_is_rejected():
    import app.auth as auth_mod

    token_no_exp = pyjwt.encode(
        {"sub": "1", "username": "admin110", "role": "admin"},
        auth_mod.SECRET_KEY,
        algorithm="HS256",
    )
    assert auth_mod.decode_token(token_no_exp) is None


# ---------------------------------------------------------------------------
# K2 : liaison OIDC — e-mail complet stocké uniquement + domaines autorisés
# ---------------------------------------------------------------------------

def test_k2_auto_link_requires_full_email_and_domain():
    from app.api.oidc import _auto_link_email

    base_cfg = {"auto_link": True, "auto_link_domains": ()}

    # e-mail vérifié complet -> accepté
    assert _auto_link_email({"email": "admin@corp.fr", "email_verified": True}, base_cfg) == "admin@corp.fr"
    # email_verified manquant/faux -> refusé
    assert _auto_link_email({"email": "admin@corp.fr"}, base_cfg) is None
    assert _auto_link_email({"email": "admin@corp.fr", "email_verified": False}, base_cfg) is None
    # auto_link désactivé -> refusé
    assert (
        _auto_link_email({"email": "admin@corp.fr", "email_verified": True}, {"auto_link": False, "auto_link_domains": ()})
        is None
    )
    # K2 coeur du correctif : liste de domaines -> autre domaine refusé
    cfg_domains = {"auto_link": True, "auto_link_domains": ("corp.fr",)}
    assert _auto_link_email({"email": "admin@autre-domaine.fr", "email_verified": True}, cfg_domains) is None
    assert _auto_link_email({"email": "admin@corp.fr", "email_verified": True}, cfg_domains) == "admin@corp.fr"


# ---------------------------------------------------------------------------
# K3 : webhook entrant — jeton vérifié avant lecture, plafond 64 Ko en flux
# ---------------------------------------------------------------------------

def test_k3_webhook_token_checked_before_body_and_size_cap(admin_client):
    _register(admin_client, "wh110")
    _resp = admin_client.post("/api/admin/webhooks/incoming", json={"name": "Hook110", "channel_id": 1})
    assert _resp.status_code == 200, _resp.text
    hook = _resp.json()
    token = hook["token"]

    # 1. jeton invalide + Content-Length énorme -> 404 (jeton vérifié AVANT le corps)
    r = admin_client.post(
        "/api/webhooks/in/invalid-token-xyz",
        content=b"x",
        headers={"Content-Type": "application/json", "Content-Length": str(70000)},
    )
    assert r.status_code == 404

    # 2. jeton valide + Content-Length > 64 Ko -> 413 sans lire le corps
    r = admin_client.post(
        f"/api/webhooks/in/{token}",
        content=b"x",
        headers={"Content-Type": "application/json", "Content-Length": str(70000)},
    )
    assert r.status_code == 413

    # 3. jeton valide + corps en flux (sans Content-Length) > 64 Ko -> 413
    r = admin_client.post(
        f"/api/webhooks/in/{token}",
        content=b'{"text": "' + b"A" * 70000 + b'"}',
        headers={"Content-Type": "application/json"},
    )
    assert r.status_code == 413

    # 4. nominal toujours OK
    r = admin_client.post(
        f"/api/webhooks/in/{token}",
        content=json.dumps({"text": "hello from k3"}),
        headers={"Content-Type": "application/json"},
    )
    assert r.status_code == 200


# ---------------------------------------------------------------------------
# K4 : endpoints Web Push — HTTPS + services connus uniquement
# ---------------------------------------------------------------------------

def test_k4_push_endpoint_whitelist(admin_client):
    _register(admin_client, "push110")

    # HTTP clair -> refusé
    r = admin_client.post(
        "/api/push/subscribe",
        json={"endpoint": "http://fcm.googleapis.com/fcm/send/x", "p256dh": "k", "auth": "a"},
    )
    assert r.status_code == 400

    # HTTPS mais service inconnu (URL interne arbitraire) -> refusé
    r = admin_client.post(
        "/api/push/subscribe",
        json={"endpoint": "https://intranet.local/push/collect", "p256dh": "k", "auth": "a"},
    )
    assert r.status_code == 400

    # Service connu -> accepté
    r = admin_client.post(
        "/api/push/subscribe",
        json={"endpoint": "https://fcm.googleapis.com/fcm/send/ok", "p256dh": "k", "auth": "a"},
    )
    assert r.status_code == 200


# ---------------------------------------------------------------------------
# K5 : révocation des sessions (token_version)
# ---------------------------------------------------------------------------

def test_k5_logout_revokes_existing_token():
    with TestClient(app) as client:
        client.post("/api/auth/register", json={"username": "rev110", "password": "password123"})
        old_token = client.cookies.get("conv_token")

        # Déconnexion -> bump côté serveur
        assert client.post("/api/auth/logout").status_code == 200

    # L'ancien jeton (copié avant logout) est refusé
    with TestClient(app) as orphan:
        orphan.cookies.set("conv_token", old_token)
        assert orphan.get("/api/auth/me").status_code == 401

        # La WebSocket aussi
        with pytest.raises(Exception):
            with orphan.websocket_connect("/ws"):
                pass


def test_k5_password_change_revokes_other_sessions(admin_client):
    _register(admin_client, "pwd110")
    with TestClient(app) as client:
        client.post("/api/auth/login", json={"username": "pwd110", "password": "password123"})
        old_token = client.cookies.get("conv_token")

    with TestClient(app) as other:
        other.cookies.set("conv_token", old_token)
        with TestClient(app) as client:
            client.cookies.set("conv_token", old_token)
            r = client.patch(
                "/api/profile",
                json={
                    "display_name": "", "bio": "", "status": "online", "auto_away_minutes": 10,
                    "vip_user_ids": [], "current_password": "password123", "new_password": "newpassword1",
                },
            )
            assert r.status_code == 200

        # Session parallèle (ancien jeton) révoquée
        assert other.get("/api/auth/me").status_code == 401

    # Session courante (nouveau cookie) toujours valide
    with TestClient(app) as client2:
        client2.cookies.set("conv_token", old_token)
        r = client2.post("/api/auth/login", json={"username": "pwd110", "password": "newpassword1"})
        assert r.status_code == 200
        assert client2.get("/api/auth/me").status_code == 200


# ---------------------------------------------------------------------------
# K6 : ne compter que les échecs, par (IP, utilisateur), avec délai progressif
# ---------------------------------------------------------------------------

def test_k6_successful_logins_are_never_rate_limited(admin_client):
    _register(admin_client, "oklogins110")
    with TestClient(app) as client:
        codes = [
            client.post("/api/auth/login", json={"username": "oklogins110", "password": "password123"}).status_code
            for _ in range(15)
        ]
        assert all(c == 200 for c in codes), codes


def test_k6_failures_capped_per_ip_user_pair(admin_client):
    from app.services.common import _RATE_BUCKETS, _RATE_BUCKET_EXPIRY

    _register(admin_client, "failcap110")

    with TestClient(app) as client:
        # Pré-remplit 9 échecs pour éviter d'attendre les délais progressifs
        key = "login:fail:testclient:failcap110"
        now = time.monotonic()
        _RATE_BUCKETS[key] = [now - i for i in range(9)]
        _RATE_BUCKET_EXPIRY[key] = now + 300

        r = client.post("/api/auth/login", json={"username": "failcap110", "password": "wrong-password"})
        assert r.status_code == 429
        # Une connexion légitime du même couple (IP, utilisateur) n'est jamais bloquée
        # (pas de déni de connexion), et elle remet le compteur d'échecs à zéro.
        r = client.post("/api/auth/login", json={"username": "failcap110", "password": "password123"})
        assert r.status_code == 200
        # ...et une connexion réussie d'un autre compte (même IP) n'est jamais impactée
        _register(admin_client, "other110")
        r = client.post("/api/auth/login", json={"username": "other110", "password": "password123"})
        assert r.status_code == 200


# ---------------------------------------------------------------------------
# K8 : bcrypt hors boucle asyncio + limite sur les routes mot de passe
# ---------------------------------------------------------------------------

def test_k8_password_routes_are_rate_limited(admin_client):
    _register(admin_client, "rl110")
    statuses = []
    for _ in range(7):
        r = admin_client.post("/api/profile/2fa/disable", json={"password": "wrong-password"})
        statuses.append(r.status_code)
    assert 429 in statuses, statuses


# ---------------------------------------------------------------------------
# K9 : claims VAPID copiés (jamais le dict partagé)
# ---------------------------------------------------------------------------

def test_k9_vapid_claims_copied_per_call(monkeypatch):
    import app.push as push_mod

    calls = []

    class FakeResponse:
        status_code = 201

    def fake_webpush(**kwargs):
        calls.append(dict(kwargs["vapid_claims"]))
        # Simule pywebpush qui mute le dict de claims reçu
        kwargs["vapid_claims"]["aud"] = "polluted"
        return FakeResponse()

    monkeypatch.setattr(push_mod, "webpush", fake_webpush)
    sub_info = {"endpoint": "https://fcm.googleapis.com/fcm/send/x", "keys": {"p256dh": "k", "auth": "a"}}
    assert push_mod._send_single_push(sub_info, "payload", "/tmp/priv.pem") is True
    assert push_mod._send_single_push(sub_info, "payload", "/tmp/priv.pem") is True
    # La pollution du 1er appel ne doit pas fuiter dans le 2e
    assert "aud" not in calls[1], calls
    assert calls[1] == push_mod.VAPID_CLAIMS


# ---------------------------------------------------------------------------
# Commun #3 : contrôle Origin / Sec-Fetch-Site sur requêtes mutantes avec cookie
# ---------------------------------------------------------------------------

def test_csrf_origin_check(admin_client):
    # Cross-site (Origin voisin) -> 403
    r = admin_client.post("/api/auth/logout", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403

    # Sec-Fetch-Site: cross-site -> 403
    r = admin_client.post("/api/auth/logout", headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403

    # Sec-Fetch-Site: same-origin -> 200
    r = admin_client.post("/api/auth/logout", headers={"Sec-Fetch-Site": "same-origin"})
    assert r.status_code == 200

    # Origin correspondant à l'hôte -> 200
    r = admin_client.post("/api/auth/logout", headers={"Origin": "http://testserver"})
    assert r.status_code == 200

    # Sans aucun en-tête (client non-navigateur) -> 200
    r = admin_client.post("/api/auth/logout")
    assert r.status_code == 200


# ---------------------------------------------------------------------------
# Commun #4 : secrets d'exemple refusés au démarrage
# ---------------------------------------------------------------------------

def test_placeholder_env_secrets_refused(monkeypatch):
    from app.auth import validate_env_secrets

    monkeypatch.setenv("METRICS_TOKEN", "un-jeton-secret-prometheus")
    with pytest.raises(RuntimeError):
        validate_env_secrets()

    monkeypatch.setenv("METRICS_TOKEN", "une-vraie-valeur-aleatoire-tres-longue-1234567890")
    monkeypatch.setenv("OIDC_CLIENT_SECRET", "votre-secret-oidc")
    with pytest.raises(RuntimeError):
        validate_env_secrets()


# ---------------------------------------------------------------------------
# M11 : liaison OIDC par e-mail stocké et vérifié (colonne users.email)
# ---------------------------------------------------------------------------

def test_m11_autolink_matches_only_stored_verified_email(monkeypatch, tmp_path):
    """Fail-closed : seul un e-mail complet stocké et vérifié permet la liaison."""
    import asyncio
    import aiosqlite

    from app.api.oidc import _find_autolink_candidate

    tmp_dir = tmp_path / "m11"
    tmp_dir.mkdir()
    monkeypatch.setattr(db_mod, "DATA_DIR", str(tmp_dir))
    monkeypatch.setattr(db_mod, "DB_PATH", str(tmp_dir / "conversations.db"))
    monkeypatch.setattr(db_mod, "UPLOAD_DIR", str(tmp_dir / "uploads"))

    async def scenario():
        await db_mod.init_db()
        db = await db_mod.get_db()
        try:
            await db.executemany(
                "INSERT INTO users (username, password_hash, email, oidc_sub) VALUES (?, ?, ?, ?)",
                [
                    ("localadmin", "x", "admin@corp.fr", ""),          # cible valide
                    ("alreadylinked", "x", "linked@corp.fr", "sub-1"),  # déjà lié
                    ("noemail", "x", "", ""),                            # sans e-mail
                    ("amb1", "x", "duo@corp.fr", ""),
                    ("amb2", "x", "duo@corp.fr", ""),                    # ambiguïté
                ],
            )
            await db.commit()

            # 1. e-mail stocké + non lié -> candidat unique
            cand = await _find_autolink_candidate(db, "admin@corp.fr")
            assert cand is not None and cand["username"] == "localadmin"

            # 2. insensible à la casse
            cand = await _find_autolink_candidate(db, "ADMIN@CORP.FR")
            assert cand is not None and cand["username"] == "localadmin"

            # 3. compte déjà lié par sub -> jamais re-matché
            assert await _find_autolink_candidate(db, "linked@corp.fr") is None

            # 4. compte local sans e-mail -> jamais matché (fail-closed)
            assert await _find_autolink_candidate(db, "noemail@corp.fr") is None

            # 5. e-mail absent de la colonne -> aucun candidat
            assert await _find_autolink_candidate(db, "inconnu@corp.fr") is None

            # 6. deux comptes avec le même e-mail -> ambiguïté -> aucune liaison
            assert await _find_autolink_candidate(db, "duo@corp.fr") is None
        finally:
            await db.close()

    asyncio.run(scenario())
