"""Suppression de compte : purge BDD et fichiers — extrait de services/common.py (1.5 R3)."""

import asyncio
import os

from fastapi import HTTPException

from .. import database as db_mod


async def _delete_user_account_db(db, target_id: int) -> tuple[str, list[str]]:
    cur = await db.execute("SELECT avatar FROM users WHERE id = ?", (target_id,))
    target_row = await cur.fetchone()
    if not target_row:
        raise HTTPException(404, "Utilisateur introuvable.")
    old_avatar = target_row["avatar"] or ""

    att_cur = await db.execute(
        """
        SELECT DISTINCT a.stored_name
        FROM attachments a
        JOIN messages m ON m.id = a.message_id
        WHERE m.user_id = ?
           OR m.channel_id IN (
               SELECT id FROM channels
               WHERE type = 'dm'
                 AND id NOT IN (SELECT DISTINCT channel_id FROM channel_members WHERE user_id != ?)
           )
        """,
        (target_id, target_id),
    )
    stored_files = [r["stored_name"] for r in await att_cur.fetchall() if r["stored_name"]]

    await db.execute("UPDATE channels SET created_by = NULL WHERE created_by = ?", (target_id,))
    await db.execute("DELETE FROM users WHERE id = ?", (target_id,))
    await db.execute(
        "DELETE FROM channels WHERE type = 'dm' AND id NOT IN (SELECT DISTINCT channel_id FROM channel_members)"
    )
    await db.commit()
    return old_avatar, stored_files


async def _cleanup_deleted_user_files(old_avatar: str, stored_files: list[str]) -> None:
    if old_avatar:
        old_path = os.path.join(db_mod.AVATAR_DIR, os.path.basename(old_avatar))
        if os.path.isfile(old_path):
            await asyncio.to_thread(os.remove, old_path)
    for fname in stored_files:
        fpath = os.path.join(db_mod.UPLOAD_DIR, os.path.basename(fname))
        if os.path.isfile(fpath):
            try:
                await asyncio.to_thread(os.remove, fpath)
            except OSError:
                pass
