import os
import tempfile
from pathlib import Path

_TEST_DATA_DIR = tempfile.mkdtemp(prefix="conversations-pytest-")
os.environ.setdefault("DATA_DIR", _TEST_DATA_DIR)
os.environ.setdefault("SECRET_KEY", "pytest-isolated-secret-key-at-least-32-bytes-long")
os.environ.setdefault("COOKIE_SECURE", "false")
Path(_TEST_DATA_DIR).mkdir(parents=True, exist_ok=True)

import pytest  # noqa: E402

import app.database as db_mod  # noqa: E402
import app.main as main_mod  # noqa: E402


@pytest.fixture(scope="module")
def isolated_db(tmp_path_factory, request):
    """Isole DATA_DIR / DB_PATH / UPLOAD_DIR dans un dossier temporaire dédié au module.

    Chaque module de test obtient sa propre base vierge ; les chemins sont
    restaurés à la fin du module. Les fichiers de tests déclarent leur fixture
    locale en délégant à celle-ci (une ligne) pour conserver la portée autouse.
    """
    tmp_dir = tmp_path_factory.mktemp(request.module.__name__.rsplit(".", 1)[-1])
    orig = (db_mod.DATA_DIR, db_mod.DB_PATH, db_mod.UPLOAD_DIR, main_mod.DB_PATH, main_mod.UPLOAD_DIR)
    db_mod.DATA_DIR = str(tmp_dir)
    db_mod.DB_PATH = str(tmp_dir / "conversations.db")
    db_mod.UPLOAD_DIR = str(tmp_dir / "uploads")
    main_mod.DB_PATH = db_mod.DB_PATH
    main_mod.UPLOAD_DIR = db_mod.UPLOAD_DIR
    yield tmp_dir
    db_mod.DATA_DIR, db_mod.DB_PATH, db_mod.UPLOAD_DIR, main_mod.DB_PATH, main_mod.UPLOAD_DIR = orig


@pytest.fixture(scope="module")
def admin_client(isolated_db):
    """Client authentifié en tant que premier compte (admin) sur la base isolée du module."""
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        client.post("/api/auth/register", json={"username": "admin", "password": "password123"})
        yield client


def register_member(admin_client, username: str, password: str = "password123"):
    """Crée un membre via invitation sur la base isolée et renvoie son client authentifié."""
    from fastapi.testclient import TestClient

    from app.main import app

    inv = admin_client.post("/api/invites", json={"max_uses": 10, "expires_hours": 24}).json()["code"]
    with TestClient(app) as member:
        r = member.post(
            "/api/auth/register",
            json={"username": username, "password": password, "invite_code": inv},
        )
        assert r.status_code == 200, r.text
    return member

@pytest.fixture(scope="module")
def isolated_db(tmp_path_factory, request):
    """Isole DATA_DIR / DB_PATH / UPLOAD_DIR dans un dossier temporaire dédié au module.

    Chaque module de test obtient sa propre base vierge ; les chemins sont
    restaurés à la fin du module. Les buckets de rate-limit (état mémoire de
    l'instance) sont réinitialisés avec la base : chaque module démarre avec
    des compteurs neutres, sans dépendre de la vitesse d'exécution des modules
    précédents. Les fichiers de tests déclarent leur fixture locale en
    délégant à celle-ci (une ligne) pour conserver la portée autouse.
    """
    import app.services.common as common

    tmp_dir = tmp_path_factory.mktemp(request.module.__name__.rsplit(".", 1)[-1])
    orig = (db_mod.DATA_DIR, db_mod.DB_PATH, db_mod.UPLOAD_DIR, main_mod.DB_PATH, main_mod.UPLOAD_DIR)
    orig_buckets = (common._RATE_BUCKETS.copy(), common._RATE_BUCKET_EXPIRY.copy())
    db_mod.DATA_DIR = str(tmp_dir)
    db_mod.DB_PATH = str(tmp_dir / "conversations.db")
    db_mod.UPLOAD_DIR = str(tmp_dir / "uploads")
    main_mod.DB_PATH = db_mod.DB_PATH
    main_mod.UPLOAD_DIR = db_mod.UPLOAD_DIR
    common._RATE_BUCKETS.clear()
    common._RATE_BUCKET_EXPIRY.clear()
    yield tmp_dir
    db_mod.DATA_DIR, db_mod.DB_PATH, db_mod.UPLOAD_DIR, main_mod.DB_PATH, main_mod.UPLOAD_DIR = orig
    common._RATE_BUCKETS.clear()
    common._RATE_BUCKETS.update(orig_buckets[0])
    common._RATE_BUCKET_EXPIRY.clear()
    common._RATE_BUCKET_EXPIRY.update(orig_buckets[1])
