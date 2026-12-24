"""Export RGPD (GET /api/profile/export) — extrait de app/api/auth.py (refactor 1.5 R2)."""

import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import secrets
import tempfile

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .. import database as db_mod
from ..auth import (
    COOKIE_NAME,
    bump_token_version,
    create_session,
    create_token,
    decode_token,
    get_current_user,
    hash_password,
    revoke_all_sessions,
    revoke_session,
    verify_password_async,
    verify_password_or_dummy,
    extract_request_token,
    is_mobile_client,
)
from ..services.common import (
    MAX_AVATAR_BYTES,
    VALID_STATUSES,
    _build_gdpr_zip,
    _cleanup_deleted_user_files,
    _delete_user_account_db,
    _process_avatar_bytes,
    check_rate_limit,
    clear_rate_key,
    format_avatar_url,
    log_audit_event,
    parse_vip_ids,
    record_rate_event,
    set_auth_cookie,
)
from ..totp import (
    consume_backup_code,
    generate_backup_codes,
    generate_totp_secret,
    get_totp_uri,
    hash_backup_code,
    render_qr_svg,
    verify_totp_step,
)
from ..ws import manager

router = APIRouter()


@router.get("/api/profile/export")
async def export_personal_data(background_tasks: BackgroundTasks, user: dict = Depends(get_current_user)):
    if not check_rate_limit(f"gdpr-export:user:{user['id']}", 3, 600):
        raise HTTPException(429, "Trop d'exports demandés. Réessaie dans quelques minutes.")

    db = await db_mod.get_db()
    try:
        u_cur = await db.execute(
            """
            SELECT id, username, display_name, bio, role, status, auto_away_minutes,
                   avatar, totp_enabled, created_at
            FROM users WHERE id = ?
            """,
            (user["id"],),
        )
        u_row = await u_cur.fetchone()
        if not u_row:
            raise HTTPException(404, "Utilisateur introuvable.")
        profile_data = dict(u_row)
        profile_data["totp_enabled"] = bool(profile_data["totp_enabled"])

        c_cur = await db.execute(
            """
            SELECT DISTINCT c.id, c.name, c.type, c.created_at
            FROM channels c
            LEFT JOIN channel_members cm ON cm.channel_id = c.id AND cm.user_id = ?
            WHERE c.type = 'public' OR cm.user_id IS NOT NULL
            ORDER BY c.id ASC
            """,
            (user["id"],),
        )
        channels_data = [dict(r) for r in await c_cur.fetchall()]

        m_cur = await db.execute(
            """
            SELECT m.id, m.channel_id, c.name AS channel_name, c.type AS channel_type,
                   m.content, m.edited_at, m.pinned, m.reply_to_id, m.created_at
            FROM messages m
            JOIN channels c ON c.id = m.channel_id
            LEFT JOIN channel_members cm ON cm.channel_id = c.id AND cm.user_id = ?
            WHERE m.user_id = ? AND m.webhook_name IS NULL
              AND (c.type = 'public' OR cm.user_id IS NOT NULL)
            ORDER BY m.id ASC
            """,
            (user["id"], user["id"]),
        )
        messages_data = [dict(r) for r in await m_cur.fetchall()]

        dm_cur = await db.execute(
            """
            SELECT m.id, m.channel_id, m.user_id,
                   COALESCE(NULLIF(u.display_name, ''), u.username) AS author,
                   m.content, m.edited_at, m.created_at
            FROM messages m
            JOIN channels c ON c.id = m.channel_id
            JOIN channel_members cm ON cm.channel_id = c.id AND cm.user_id = ?
            JOIN users u ON u.id = m.user_id
            WHERE c.type = 'dm'
            ORDER BY m.id ASC
            """,
            (user["id"],),
        )
        dm_messages_data = [dict(r) for r in await dm_cur.fetchall()]

        r_cur = await db.execute(
            """
            SELECT r.message_id, r.emoji
            FROM reactions r
            JOIN messages m ON m.id = r.message_id
            JOIN channels c ON c.id = m.channel_id
            LEFT JOIN channel_members cm ON cm.channel_id = c.id AND cm.user_id = ?
            WHERE r.user_id = ? AND (c.type = 'public' OR cm.user_id IS NOT NULL)
            ORDER BY r.message_id ASC
            """,
            (user["id"], user["id"]),
        )
        reactions_data = [dict(r) for r in await r_cur.fetchall()]

        a_cur = await db.execute(
            """
            SELECT a.id, a.message_id, a.filename, a.stored_name, a.mime_type, a.size, a.is_voice, a.created_at
            FROM attachments a
            JOIN messages m ON m.id = a.message_id
            WHERE m.user_id = ? AND m.webhook_name IS NULL
            ORDER BY a.id ASC
            """,
            (user["id"],),
        )
        attachments_data = [dict(r) for r in await a_cur.fetchall()]
    finally:
        await db.close()

    fd, tmp_zip = tempfile.mkstemp(suffix=".zip")
    os.close(fd)
    await asyncio.to_thread(
        _build_gdpr_zip,
        tmp_zip,
        profile_data,
        channels_data,
        messages_data,
        dm_messages_data,
        reactions_data,
        attachments_data,
    )
    background_tasks.add_task(os.remove, tmp_zip)
    safe_username = re.sub(r"[^a-zA-Z0-9_-]", "_", profile_data["username"])
    dl_name = f"conversations-export-{safe_username}-{datetime.now().strftime('%Y%m%d_%H%M')}.zip"
    return FileResponse(tmp_zip, media_type="application/zip", filename=dl_name)


