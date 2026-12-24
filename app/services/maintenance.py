"""Maintenance : sauvegarde sqlite, purge orphelins, VACUUM, rétention + purge sessions (C16).

Extrait de services/common.py (1.5 R3).
"""

import asyncio
import os
import sqlite3

from .. import database as db_mod
from ..auth import TOKEN_TTL_DAYS

RETENTION_DAYS = max(0, int(os.getenv("RETENTION_DAYS", "0")))


def _run_sqlite_backup(src_path: str, dst_path: str):
    src = sqlite3.connect(src_path)
    dst = sqlite3.connect(dst_path)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def _sweep_orphan_files(valid_uploads: set[str], valid_avatars: set[str]) -> int:
    removed = 0
    for folder, allowed in ((db_mod.UPLOAD_DIR, valid_uploads), (db_mod.AVATAR_DIR, valid_avatars)):
        if not os.path.isdir(folder):
            continue
        for entry in os.listdir(folder):
            if entry.startswith(".") or entry in allowed:
                continue
            full_path = os.path.join(folder, entry)
            if os.path.isfile(full_path):
                try:
                    os.remove(full_path)
                    removed += 1
                except OSError:
                    pass
    return removed


def _run_sqlite_vacuum(db_path: str) -> None:
    conn = sqlite3.connect(db_path, timeout=10.0)
    try:
        conn.execute("VACUUM;")
    finally:
        conn.close()


async def run_retention_and_maintenance(retention_days: int | None = None, vacuum: bool = False) -> dict:
    days = RETENTION_DAYS if retention_days is None else max(0, int(retention_days))
    deleted_messages = 0

    db = await db_mod.get_db()
    try:
        # C16 : purge des sessions (C11) dont le jeton ne peut plus être valide —
        # un JWT expire TOKEN_TTL_DAYS jours après la création de sa session ; au-delà
        # de TTL + 1 jour de marge, la ligne de session est morte. Purge indépendante
        # de RETENTION_DAYS (qui ne concerne que messages et journal d'audit).
        session_cutoff = f"-{TOKEN_TTL_DAYS + 1} days"
        s_cur = await db.execute(
            "DELETE FROM sessions WHERE created_at < datetime('now', ?)",
            (session_cutoff,),
        )
        deleted_expired_sessions = max(0, s_cur.rowcount or 0)

        if days > 0:
            cutoff_modifier = f"-{days} days"
            cur = await db.execute(
                "DELETE FROM messages WHERE created_at < datetime('now', ?)",
                (cutoff_modifier,),
            )
            deleted_messages = max(0, cur.rowcount or 0)
            await db.execute(
                "DELETE FROM audit_logs WHERE created_at < datetime('now', ?)",
                (cutoff_modifier,),
            )

        u_cur = await db.execute("SELECT stored_name FROM attachments")
        valid_uploads = {os.path.basename(r["stored_name"]) for r in await u_cur.fetchall() if r["stored_name"]}

        av_cur = await db.execute(
            """
            SELECT avatar FROM users WHERE avatar != ''
            UNION
            SELECT avatar FROM incoming_webhooks WHERE avatar != ''
            """
        )
        valid_avatars = {os.path.basename(r["avatar"]) for r in await av_cur.fetchall() if r["avatar"]}

        await db.execute("INSERT INTO messages_fts(messages_fts) VALUES('optimize');")
        await db.commit()
        await db.execute("PRAGMA optimize;")
        try:
            await db.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        except sqlite3.OperationalError:
            await db.execute("PRAGMA wal_checkpoint(PASSIVE);")
    finally:
        await db.close()

    deleted_orphans = await asyncio.to_thread(_sweep_orphan_files, valid_uploads, valid_avatars)
    if vacuum and os.path.exists(db_mod.DB_PATH):
        await asyncio.to_thread(_run_sqlite_vacuum, db_mod.DB_PATH)

    db_size = os.path.getsize(db_mod.DB_PATH) if os.path.exists(db_mod.DB_PATH) else 0
    return {
        "ok": True,
        "retention_days": days,
        "deleted_messages": deleted_messages,
        "deleted_expired_sessions": deleted_expired_sessions,
        "deleted_orphan_files": deleted_orphans,
        "vacuumed": vacuum,
        "db_size_bytes": db_size,
    }
