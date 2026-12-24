"""Qualité / process v1.4.2 : C16 purge des sessions expirées (maintenance).

D17/D18/D19 (couverture CI, CONTRIBUTING, templates, badges) sont vérifiés
par la CI elle-même et par la présence des fichiers — testés ci-dessous.
"""

import asyncio
import os

# Cookie Secure désactivé pour les tests (même convention que test_api.py) —
# à poser AVANT l'import des modules de l'application.
os.environ.setdefault("COOKIE_SECURE", "false")

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.database as db_mod
import app.main as main_mod
from app.main import app


# ---------------------------------------------------------------------------
# Fixtures isolées (même modèle que test_v141)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module", autouse=True)
def isolated_v142_db(tmp_path_factory):
    tmp_dir = tmp_path_factory.mktemp("conv_v142")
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
        client.post("/api/auth/register", json={"username": "admin142", "password": "password123"})
        yield client


# ---------------------------------------------------------------------------
# C16 : purge des sessions expirées dans run_retention_and_maintenance
# ---------------------------------------------------------------------------

def test_c16_expired_sessions_purged_in_maintenance(admin_client):
    async def scenario():
        from app.auth import TOKEN_TTL_DAYS, create_session

        # Une session ancienne (au-delà de TTL + marge) et une récente.
        old_sid = await create_session(1, ip="127.0.0.1", user_agent="test-old")
        db = await db_mod.get_db()
        try:
            await db.execute(
                "UPDATE sessions SET created_at = datetime('now', ?) WHERE sid = ?",
                (f"-{TOKEN_TTL_DAYS + 2} days", old_sid),
            )
            await db.commit()
        finally:
            await db.close()

        recent_sid = await create_session(1, ip="127.0.0.1", user_agent="test-recent")

        from app.services.common import run_retention_and_maintenance

        res = await run_retention_and_maintenance(retention_days=0, vacuum=False)
        assert res["ok"] is True
        assert "deleted_expired_sessions" in res
        assert res["deleted_expired_sessions"] >= 1

        # L'ancienne session est purgée, la récente conservée.
        db = await db_mod.get_db()
        try:
            cur = await db.execute("SELECT sid FROM sessions")
            remaining = {row["sid"] for row in await cur.fetchall()}
        finally:
            await db.close()
        assert old_sid not in remaining
        assert recent_sid in remaining

    asyncio.run(scenario())


def test_c16_purge_is_independent_of_retention_days(admin_client):
    """C16 doit purger même quand la rétention des messages est désactivée (0)."""

    async def scenario():
        from app.auth import TOKEN_TTL_DAYS, create_session

        ghost_sid = await create_session(1, ip="127.0.0.1", user_agent="ghost")
        db = await db_mod.get_db()
        try:
            await db.execute(
                "UPDATE sessions SET created_at = datetime('now', ?) WHERE sid = ?",
                (f"-{TOKEN_TTL_DAYS + 30} days", ghost_sid),
            )
            await db.commit()
        finally:
            await db.close()

        from app.services.common import run_retention_and_maintenance

        res = await run_retention_and_maintenance(retention_days=0, vacuum=False)
        assert res["ok"] is True

        db = await db_mod.get_db()
        try:
            cur = await db.execute("SELECT 1 FROM sessions WHERE sid = ?", (ghost_sid,))
            assert await cur.fetchone() is None
        finally:
            await db.close()

    asyncio.run(scenario())


# ---------------------------------------------------------------------------
# D18 : fichiers de contribution / templates présents
# ---------------------------------------------------------------------------

def test_d18_contributing_and_templates_exist():
    root = Path(__file__).resolve().parent.parent
    assert (root / "CONTRIBUTING.md").is_file()
    assert (root / ".github" / "PULL_REQUEST_TEMPLATE.md").is_file()
    assert (root / ".github" / "ISSUE_TEMPLATE" / "bug_report.md").is_file()
    assert (root / ".github" / "ISSUE_TEMPLATE" / "feature_request.md").is_file()
    assert (root / ".github" / "ISSUE_TEMPLATE" / "config.yml").is_file()
