import os
import re

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, field_validator

from .. import database as db_mod
from ..auth import get_current_user
from ..services.common import (
    check_rate_limit,
    enrich_messages,
    get_channel_access,
    is_valid_emoji,
    require_channel_access,
)
from ..ws import manager

router = APIRouter()


class MessageEdit(BaseModel):
    content: str


class ReactionPayload(BaseModel):
    emoji: str

    @field_validator("emoji")
    @classmethod
    def check_emoji(cls, v: str) -> str:
        if not is_valid_emoji(v):
            raise ValueError("Emoji invalide.")
        return v.strip()


@router.get("/api/channels/{channel_id}/messages")
async def get_messages(
    channel_id: int,
    response: Response,
    limit: int = 50,
    before_id: int | None = None,
    access: dict = Depends(require_channel_access),
):
    user = access["user"]
    clamped_limit = max(1, min(limit, 100))
    db = await db_mod.get_db()
    try:
        if before_id is not None and before_id > 0:
            cur = await db.execute(
                """
                SELECT m.id, m.channel_id, m.user_id,
                       COALESCE(m.webhook_name, NULLIF(u.display_name, ''), u.username) as username,
                       CASE WHEN m.webhook_name IS NOT NULL THEN 1 ELSE 0 END as is_webhook,
                       m.content, m.edited_at, m.pinned, m.webhook_id, m.reply_to_id, m.created_at
                FROM messages m
                JOIN users u ON u.id = m.user_id
                WHERE m.channel_id = ? AND m.id < ?
                ORDER BY m.id DESC
                LIMIT ?
                """,
                (channel_id, before_id, clamped_limit + 1),
            )
        else:
            cur = await db.execute(
                """
                SELECT m.id, m.channel_id, m.user_id,
                       COALESCE(m.webhook_name, NULLIF(u.display_name, ''), u.username) as username,
                       CASE WHEN m.webhook_name IS NOT NULL THEN 1 ELSE 0 END as is_webhook,
                       m.content, m.edited_at, m.pinned, m.webhook_id, m.reply_to_id, m.created_at
                FROM messages m
                JOIN users u ON u.id = m.user_id
                WHERE m.channel_id = ?
                ORDER BY m.id DESC
                LIMIT ?
                """,
                (channel_id, clamped_limit + 1),
            )

        raw_rows = [dict(r) for r in await cur.fetchall()]
        has_more = len(raw_rows) > clamped_limit
        rows = raw_rows[:clamped_limit]
        rows.reverse()

        if before_id is None and rows:
            latest_id = rows[-1]["id"]
            await db.execute(
                """
                INSERT INTO channel_reads (user_id, channel_id, last_read_msg_id)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id, channel_id) DO UPDATE SET
                    last_read_msg_id = MAX(channel_reads.last_read_msg_id, excluded.last_read_msg_id)
                """,
                (user["id"], channel_id, latest_id),
            )
            await db.commit()

        response.headers["X-Has-More"] = "true" if has_more else "false"
        return await enrich_messages(db, rows)
    finally:
        await db.close()


@router.patch("/api/messages/{message_id}")
async def edit_message(message_id: int, payload: MessageEdit, user: dict = Depends(get_current_user)):
    new_content = payload.content.strip()
    if not new_content or len(new_content) > 4000:
        raise HTTPException(400, "Contenu invalide (1 à 4000 caractères).")

    db = await db_mod.get_db()
    try:
        cur = await db.execute(
            "SELECT channel_id, user_id, webhook_name FROM messages WHERE id = ?",
            (message_id,),
        )
        msg = await cur.fetchone()
        if not msg:
            raise HTTPException(404, "Message introuvable.")
        if msg["webhook_name"] is not None or msg["user_id"] != user["id"]:
            raise HTTPException(403, "Tu ne peux modifier que tes propres messages.")

        poll_cur = await db.execute("SELECT 1 FROM polls WHERE message_id = ?", (message_id,))
        if await poll_cur.fetchone():
            raise HTTPException(400, "Un sondage ne peut pas être modifié après publication.")

        allowed, ctype, members, _ = await get_channel_access(db, user["id"], msg["channel_id"])
        if not allowed:
            raise HTTPException(403, "Accès refusé.")

        await db.execute(
            "UPDATE messages SET content = ?, edited_at = datetime('now') WHERE id = ?",
            (new_content, message_id),
        )
        await db.commit()

        cur_ed = await db.execute("SELECT edited_at FROM messages WHERE id = ?", (message_id,))
        edited_at = (await cur_ed.fetchone())["edited_at"]
    finally:
        await db.close()

    event = {
        "type": "message_edited",
        "channel_id": msg["channel_id"],
        "message_id": message_id,
        "content": new_content,
        "edited_at": edited_at,
    }
    if ctype == "public":
        await manager.broadcast_all(event)
    else:
        await manager.send_to_users(members, event)
    return {"ok": True, "id": message_id, "content": new_content, "edited_at": edited_at}


@router.get("/api/channels/{channel_id}/pins")
async def list_pinned_messages(channel_id: int, access: dict = Depends(require_channel_access)):
    db = await db_mod.get_db()
    try:
        cur = await db.execute(
            """
            SELECT m.id, m.channel_id, m.user_id,
                   COALESCE(m.webhook_name, NULLIF(u.display_name, ''), u.username) as username,
                   CASE WHEN m.webhook_name IS NOT NULL THEN 1 ELSE 0 END as is_webhook,
                   m.content, m.edited_at, m.pinned, m.webhook_id, m.reply_to_id, m.created_at
            FROM messages m
            JOIN users u ON u.id = m.user_id
            WHERE m.channel_id = ? AND m.pinned = 1
            ORDER BY m.id DESC
            LIMIT 50
            """,
            (channel_id,),
        )
        rows = [dict(r) for r in await cur.fetchall()]
        return await enrich_messages(db, rows)
    finally:
        await db.close()


@router.post("/api/messages/{message_id}/pin")
async def toggle_pin_message(message_id: int, user: dict = Depends(get_current_user)):
    pin_role = os.getenv("PIN_ROLE", "member").strip().lower()
    if pin_role == "admin" and user["role"] != "admin":
        raise HTTPException(403, "L'épinglage des messages est réservé aux administrateurs.")
    if not check_rate_limit(f"pin:user:{user['id']}", 5, 60):
        raise HTTPException(429, "Trop d'actions d'épinglage. Réessaie dans une minute.")

    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT channel_id, pinned FROM messages WHERE id = ?", (message_id,))
        msg = await cur.fetchone()
        if not msg:
            raise HTTPException(404, "Message introuvable.")

        allowed, ctype, members, _ = await get_channel_access(db, user["id"], msg["channel_id"])
        if not allowed:
            raise HTTPException(403, "Accès refusé à ce canal.")

        new_pinned = 0 if msg["pinned"] else 1
        if new_pinned == 1:
            cnt_cur = await db.execute(
                "SELECT COUNT(*) AS c FROM messages WHERE channel_id = ? AND pinned = 1",
                (msg["channel_id"],),
            )
            if (await cnt_cur.fetchone())["c"] >= 25:
                raise HTTPException(400, "Limite de 25 messages épinglés atteinte pour ce canal.")

        await db.execute("UPDATE messages SET pinned = ? WHERE id = ?", (new_pinned, message_id))
        await db.commit()
    finally:
        await db.close()

    event = {
        "type": "pin_update",
        "channel_id": msg["channel_id"],
        "message_id": message_id,
        "pinned": bool(new_pinned),
    }
    if ctype == "public":
        await manager.broadcast_all(event)
    else:
        await manager.send_to_users(members, event)
    return {"ok": True, "message_id": message_id, "pinned": bool(new_pinned)}


@router.delete("/api/messages/{message_id}")
async def delete_message(message_id: int, user: dict = Depends(get_current_user)):
    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT channel_id, user_id FROM messages WHERE id = ?", (message_id,))
        msg = await cur.fetchone()
        if not msg:
            raise HTTPException(404, "Message introuvable.")
        if msg["user_id"] != user["id"] and user["role"] != "admin":
            raise HTTPException(403, "Tu ne peux supprimer que tes propres messages.")

        allowed, ctype, members, _ = await get_channel_access(db, user["id"], msg["channel_id"])
        if not allowed and user["role"] != "admin":
            raise HTTPException(403, "Accès refusé.")

        att_cur = await db.execute("SELECT stored_name FROM attachments WHERE message_id = ?", (message_id,))
        files = [r["stored_name"] for r in await att_cur.fetchall()]

        await db.execute("DELETE FROM messages WHERE id = ?", (message_id,))
        await db.commit()
    finally:
        await db.close()

    for fname in files:
        try:
            os.remove(os.path.join(db_mod.UPLOAD_DIR, fname))
        except OSError:
            pass

    event = {"type": "message_deleted", "channel_id": msg["channel_id"], "message_id": message_id}
    if ctype == "public":
        await manager.broadcast_all(event)
    else:
        await manager.send_to_users(members, event)
    return {"ok": True}


@router.post("/api/messages/{message_id}/reactions")
async def toggle_reaction(message_id: int, payload: ReactionPayload, user: dict = Depends(get_current_user)):
    emoji = payload.emoji.strip()
    if not emoji or len(emoji) > 16:
        raise HTTPException(400, "Emoji invalide.")

    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT channel_id FROM messages WHERE id = ?", (message_id,))
        msg = await cur.fetchone()
        if not msg:
            raise HTTPException(404, "Message introuvable.")
        allowed, ctype, members, _ = await get_channel_access(db, user["id"], msg["channel_id"])
        if not allowed:
            raise HTTPException(403, "Accès refusé.")

        cur = await db.execute("SELECT 1 FROM reactions WHERE message_id = ? AND user_id = ? AND emoji = ?", (message_id, user["id"], emoji))
        if await cur.fetchone():
            await db.execute("DELETE FROM reactions WHERE message_id = ? AND user_id = ? AND emoji = ?", (message_id, user["id"], emoji))
        else:
            await db.execute("INSERT INTO reactions (message_id, user_id, emoji) VALUES (?, ?, ?)", (message_id, user["id"], emoji))
        await db.commit()

        react_cur = await db.execute(
            "SELECT r.emoji, r.user_id, COALESCE(NULLIF(u.display_name, ''), u.username) as username FROM reactions r JOIN users u ON u.id = r.user_id WHERE r.message_id = ?",
            (message_id,),
        )
        reactions: dict[str, list[dict]] = {}
        for r in await react_cur.fetchall():
            reactions.setdefault(r["emoji"], []).append({"user_id": r["user_id"], "username": r["username"]})

        event = {"type": "reaction_update", "channel_id": msg["channel_id"], "message_id": message_id, "reactions": reactions}
        if ctype == "public":
            await manager.broadcast_all(event)
        else:
            await manager.send_to_users(members, event)
        return {"ok": True, "reactions": reactions}
    finally:
        await db.close()


@router.get("/api/search")
async def search_messages(
    q: str,
    response: Response,
    space_id: int | None = None,
    channel_id: int | None = None,
    author: str | None = None,
    limit: int = 20,
    offset: int = 0,
    user: dict = Depends(get_current_user),
):
    terms = [re.sub(r'["\'*]', "", t) for t in q.strip().split() if t.strip()]
    if not terms:
        response.headers["X-Has-More"] = "false"
        return []
    fts_query = " ".join(f'"{t}"*' for t in terms)
    clamped_limit = max(1, min(limit, 50))
    clamped_offset = max(0, offset)

    db = await db_mod.get_db()
    try:
        params: list = [user["id"], user["id"], fts_query]
        extra_filters = ""
        if space_id is not None and space_id > 0:
            extra_filters += " AND c.space_id = ?"
            params.append(space_id)
        if channel_id is not None and channel_id > 0:
            extra_filters += " AND m.channel_id = ?"
            params.append(channel_id)
        clean_author = (author or "").strip().lstrip("@")
        if clean_author:
            extra_filters += " AND (LOWER(u.username) = LOWER(?) OR LOWER(u.display_name) LIKE LOWER(?) OR LOWER(COALESCE(m.webhook_name, '')) LIKE LOWER(?))"
            params.extend([clean_author, f"%{clean_author}%", f"%{clean_author}%"])
        params.extend([clamped_limit + 1, clamped_offset])

        cur = await db.execute(
            f"""
            SELECT m.id, m.channel_id, c.name as channel_name, c.type as channel_type,
                   COALESCE(m.webhook_name, NULLIF(u.display_name, ''), u.username) as username,
                   m.content, m.created_at
            FROM messages_fts
            JOIN messages m ON m.id = messages_fts.rowid
            JOIN users u ON u.id = m.user_id
            JOIN channels c ON c.id = m.channel_id
            JOIN space_members sm ON sm.space_id = c.space_id AND sm.user_id = ?
            LEFT JOIN channel_members cm ON cm.channel_id = c.id AND cm.user_id = ?
            WHERE messages_fts MATCH ?
              AND (c.type = 'public' OR cm.user_id IS NOT NULL)
              {extra_filters}
            ORDER BY m.id DESC
            LIMIT ? OFFSET ?
            """,
            params,
        )
        raw_rows = [dict(r) for r in await cur.fetchall()]
        has_more = len(raw_rows) > clamped_limit
        response.headers["X-Has-More"] = "true" if has_more else "false"
        return raw_rows[:clamped_limit]
    finally:
        await db.close()
