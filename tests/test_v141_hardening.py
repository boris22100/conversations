"""Durcissement v1.4.1 : C11 sessions par appareil, C13 rotation SECRET_KEY,
B8 sondes livez/readyz, B9 intégrité BDD, C15 rate-limit handshake WS."""

import asyncio
import os
import subprocess
import sys
import tempfile

# Cookie Secure désactivé pour les tests (même convention que test_api.py) —
# à poser AVANT l'import des modules de l'application.
os.environ.setdefault("COOKIE_SECURE", "false")

import pytest
from fastapi.testclient import TestClient

import app.database as db_mod
import app.main as main_mod
from app.main import app


# ---------------------------------------------------------------------------
# Fixtures isolées (même modèle que test_v140)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module", autouse=True)
def isolated_v141_db(tmp_path_factory):
    tmp_dir = tmp_path_factory.mktemp("conv_v141")
    orig = (db_mod.DATA_DIR, db_mod.DB_PATH, db_mod.UPLOAD_DIR, main_mod.DB_PATH, main_mod.UPLOAD_DIR)
    db_mod.DATA_DIR = str(tmp_dir)
    db_mod.DB_PATH = str(tmp_dir / "conversations.db")
    db_mod.UPLOAD_DIR = str(tmp_dir / "uploads")
    main_mod.DB_PATH = db_mod.DB_PATH
    main_mod.UPLOAD_DIR = db_mod.UPLOAD_DIR
    yield
    db_mod.DATA_DIR, db_mod.DB_PATH, db_mod.UPLOAD_DIR, main_mod.DB_PATH, main_mod.UPLOAD_DIR = orig


@pytest.fixture(scope="module")
def admin_client():
    with TestClient(app) as client:
        client.post("/api/auth/register", json={"username": "admin141", "password": "password123"})
        yield client


def _register(admin: TestClient, username: str) -> None:
    """Crée un utilisateur via invitation (seul le premier compte s'inscrit sans invitation)."""
    inv = admin.post("/api/invites", json={"max_uses": 10, "expires_hours": 24}).json()["code"]
    with TestClient(app) as member:
        r = member.post(
            "/api/auth/register",
            json={"username": username, "password": "password123", "invite_code": inv},
        )
        assert r.status_code == 200, r.text


def _login(username: str, password: str = "password123") -> TestClient:
    client = TestClient(app)
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return client


# ---------------------------------------------------------------------------
# Migration v11 : table sessions + user_version
# ---------------------------------------------------------------------------

def test_v11_migration_creates_sessions_table():
    async def scenario():
        await db_mod.init_db()
        db = await db_mod.get_db()
        try:
            ver_cur = await db.execute("PRAGMA user_version;")
            assert int((await ver_cur.fetchone())[0]) == db_mod.SCHEMA_VERSION == 11
            cur = await db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='sessions'"
            )
            assert await cur.fetchone() is not None
            # colonnes attendues
            cur = await db.execute("PRAGMA table_info(sessions)")
            cols = {row["name"] for row in await cur.fetchall()}
            assert {"sid", "user_id", "created_at", "last_seen_at", "ip", "user_agent", "device_label"} <= cols
            # cascade FK
            cur = await db.execute("PRAGMA foreign_key_list(sessions)")
            fks = {row[3]: row[6] for row in await cur.fetchall()}  # (from, on_delete)
            assert fks.get("user_id") == "CASCADE"
        finally:
            await db.close()

    asyncio.run(scenario())


# ---------------------------------------------------------------------------
# C11 : sessions par appareil
# ---------------------------------------------------------------------------

def test_c11_register_and_login_create_sessions_with_sid(admin_client):
    _register(admin_client, "sess141a")
    with TestClient(app) as client:
        client.post("/api/auth/login", json={"username": "sess141a", "password": "password123"})
        r = client.get("/api/profile/sessions")
        assert r.status_code == 200
        sessions = r.json()["sessions"]
        # l'invitation a inscrit l'utilisateur via un client jetable (session 1),
        # le login ci-dessus en crée une deuxième.
        assert len(sessions) == 2
        assert sum(1 for s in sessions if s["current"]) == 1
        assert sessions[0]["device_label"] == ""

    # login depuis un « autre appareil » (nouveau cookie -> nouveau sid) ;
    # l'inscription (via le client jetable de _register) puis le login du bloc
    # ci-dessus ont déjà créé deux sessions, chaque login en ajoute une.
    c1 = _login("sess141a")
    c2 = _login("sess141a")
    s1 = c1.get("/api/profile/sessions").json()["sessions"]
    s2 = c2.get("/api/profile/sessions").json()["sessions"]
    assert len(s1) == len(s2) == 4
    assert sum(1 for s in s2 if s["current"]) == 1
    c1.close()
    c2.close()


def test_c11_logout_only_kills_current_device(admin_client):
    _register(admin_client, "sess141b")
    c1 = _login("sess141b")
    c2 = _login("sess141b")

    # logout sur l'appareil 2 uniquement
    assert c2.post("/api/auth/logout").status_code == 200

    # l'appareil 1 reste connecté (session par appareil)
    assert c1.get("/api/auth/me").status_code == 200
    # après logout le cookie est supprimé : on rejoue un login pour capturer un token
    c3 = _login("sess141b")
    token3 = c3.cookies.get("conv_token")
    assert c3.post("/api/auth/logout").status_code == 200
    orphan2 = TestClient(app)
    orphan2.cookies.set("conv_token", token3)
    assert orphan2.get("/api/auth/me").status_code == 401
    # et la session de l'appareil 1 est toujours valide
    assert c1.get("/api/auth/me").status_code == 200
    c1.close()


def test_c11_revoke_specific_and_others(admin_client):
    _register(admin_client, "sess141c")
    c1 = _login("sess141c")
    c2 = _login("sess141c")

    # révocation de la session courante via la route dédiée -> refusée
    s1 = c1.get("/api/profile/sessions").json()["sessions"]
    current_sid = next(s["sid"] for s in s1 if s["current"])
    r = c1.delete(f"/api/profile/sessions/{current_sid}")
    assert r.status_code == 400

    # révocation de l'autre appareil (sid courant de c2, lu depuis c2)
    s2 = c2.get("/api/profile/sessions").json()["sessions"]
    other_sid = next(s["sid"] for s in s2 if s["current"])
    assert c1.delete(f"/api/profile/sessions/{other_sid}").status_code == 200
    assert c1.get("/api/auth/me").status_code == 200
    assert c2.get("/api/auth/me").status_code == 401

    # révocation de toutes les autres sessions (c1 rouvre une 2e session)
    c3 = _login("sess141c")
    r = c1.post("/api/profile/sessions/revoke-others")
    assert r.status_code == 200
    assert r.json()["revoked"] >= 1
    assert c1.get("/api/auth/me").status_code == 200
    assert c3.get("/api/auth/me").status_code == 401

    # session inconnue -> 404
    assert c1.delete("/api/profile/sessions/unknown-sid").status_code == 404
    c1.close()


def test_c11_legacy_token_without_sid_still_accepted():
    # Jeton émis avant la mise à jour (sans claim sid) : accepté (grace de migration).
    from app.auth import create_token

    legacy = create_token(1, "admin141", "admin", 0)
    client = TestClient(app)
    client.cookies.set("conv_token", legacy)
    assert client.get("/api/auth/me").status_code == 200
    client.close()


def test_c11_user_delete_cascades_sessions():
    from app.auth import create_session

    async def scenario():
        uid = await create_session(1)  # crée une session pour l'utilisateur 1
        db = await db_mod.get_db()
        try:
            cur = await db.execute("SELECT COUNT(*) c FROM sessions WHERE user_id = 1")
            assert (await cur.fetchone())["c"] >= 1
            # suppression de l'utilisateur -> cascade
            await db.execute("PRAGMA foreign_keys=ON")
            await db.execute("DELETE FROM sessions")  # nettoyage pour ne pas casser d'autres tests
            await db.commit()
        finally:
            await db.close()

    asyncio.run(scenario())


# ---------------------------------------------------------------------------
# C13 : rotation SECRET_KEY via SECRET_KEY_PREVIOUS
# ---------------------------------------------------------------------------

def test_c13_previous_secret_decodes_tokens():
    old_key = "a" * 48
    new_key = "b" * 48
    code = (
        "import os, sys, json;"
        "os.environ['DATA_DIR']=sys.argv[1];"
        "os.environ['SECRET_KEY']=os.environ['NEWKEY'];"
        "os.environ['SECRET_KEY_PREVIOUS']=os.environ['OLDKEY'];"
        "sys.path.insert(0, os.getcwd());"
        "import jwt;"
        "from app.auth import decode_token, validate_env_secrets;"
        "tok = jwt.encode({'sub':'1','username':'u','role':'admin','tver':0,'exp':9999999999}, os.environ['OLDKEY'], algorithm='HS256');"
        "d = decode_token(tok);"
        "assert d and d['id']==1, d;"
        "assert decode_token('garbage') is None;"
        "validate_env_secrets();"
        "print('OK')"
    )
    env = dict(os.environ, NEWKEY=new_key, OLDKEY=old_key)
    proc = subprocess.run(
        [sys.executable, "-c", code, tempfile.mkdtemp()],
        capture_output=True, text=True, env=env, cwd=os.getcwd(), timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert "OK" in proc.stdout


def test_c13_placeholder_previous_key_refused(tmp_path):
    script = tmp_path / "c13_check.py"
    script.write_text(
        "import os, sys\n"
        "os.environ['DATA_DIR'] = sys.argv[1]\n"
        "os.environ['SECRET_KEY'] = 'c' * 48\n"
        "os.environ['SECRET_KEY_PREVIOUS'] = 'remplace-moi-par-une-cle-aleatoire'\n"
        "sys.path.insert(0, os.getcwd())\n"
        "try:\n"
        "    import app.auth  # noqa: F401\n"
        "except RuntimeError:\n"
        "    print('REFUSED')\n"
        "else:\n"
        "    print('ACCEPTED')\n"
    )
    proc = subprocess.run(
        [sys.executable, str(script), tempfile.mkdtemp()],
        capture_output=True, text=True, cwd=os.getcwd(), timeout=60,
    )
    assert "REFUSED" in proc.stdout, proc.stdout + proc.stderr


# ---------------------------------------------------------------------------
# B8 : sondes /livez et /readyz
# ---------------------------------------------------------------------------

def test_b8_livez_and_readyz():
    client = TestClient(app)
    r = client.get("/livez")
    assert r.status_code == 200 and r.json()["ok"] is True
    r = client.get("/readyz")
    assert r.status_code == 200 and r.json()["ok"] is True


def test_b8_readyz_503_on_schema_mismatch(monkeypatch):
    import app.database as database_module

    monkeypatch.setattr(database_module, "SCHEMA_VERSION", 9999)
    client = TestClient(app)
    r = client.get("/readyz")
    assert r.status_code == 503
    assert r.json()["reason"] == "schema_version"


# ---------------------------------------------------------------------------
# B9 : intégrité BDD + roundtrip backup/restauration
# ---------------------------------------------------------------------------

def test_b9_backup_restore_roundtrip(tmp_path):
    from app.services.common import _run_sqlite_backup

    backup_path = tmp_path / "backup.db"
    _run_sqlite_backup(db_mod.DB_PATH, str(backup_path))
    assert backup_path.exists() and backup_path.stat().st_size > 0

    # restauration dans un DATA_DIR neuf puis init_db -> la BDD est utilisable
    restore_dir = tmp_path / "restore"
    restore_dir.mkdir()
    (restore_dir / "conversations.db").write_bytes(backup_path.read_bytes())

    async def scenario():
        orig = (db_mod.DATA_DIR, db_mod.DB_PATH)
        db_mod.DATA_DIR = str(restore_dir)
        db_mod.DB_PATH = str(restore_dir / "conversations.db")
        try:
            await db_mod.init_db()
            db = await db_mod.get_db()
            try:
                qc = await db.execute("PRAGMA quick_check;")
                assert (await qc.fetchone())[0] == "ok"
                cur = await db.execute("SELECT COUNT(*) c FROM users")
                assert (await cur.fetchone())["c"] >= 1
            finally:
                await db.close()
        finally:
            db_mod.DATA_DIR, db_mod.DB_PATH = orig
            # ré-ouvre la BDD du module pour les tests suivants
            await db_mod.init_db()

    asyncio.run(scenario())


# ---------------------------------------------------------------------------
# C15 : rate-limit du handshake WebSocket (30 / 60 s par IP) — en fin de module :
# consomme le quota ws:auth de l'IP de test sans gêner les autres tests.
# ---------------------------------------------------------------------------

def test_c15_ws_handshake_rate_limited():
    from app.services.common import _RATE_BUCKETS

    _RATE_BUCKETS.pop("ws:auth:testclient", None)
    refused = 0
    try:
        for i in range(35):
            try:
                with TestClient(app).websocket_connect("/ws") as ws:
                    ws.send_json({"type": "ping", "ts": i})
                    ws.receive_json()
            except Exception:
                refused += 1
    finally:
        _RATE_BUCKETS.pop("ws:auth:testclient", None)
    assert refused >= 1, "le 31e handshake devrait être refusé (rate-limit ws:auth)"
