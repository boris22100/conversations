import os
import re
import secrets

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import database as db_mod
from ..auth import get_current_user
from ..services.common import (
    enrich_messages,
    get_space_role,
    get_user_display,
    log_audit_event,
    require_admin,
    require_channel_access,
)
from ..ws import manager

router = APIRouter()


class ChannelCreate(BaseModel):
    name: str
    type: str = "public"
    member_ids: list[int] = []
    space_id: int = 1


class ReadReceiptPayload(BaseModel):
    last_read_msg_id: int | None = None


@router.get("/api/channels")
async def list_channels(space_id: int | None = None, user: dict = Depends(get_current_user)):
    db = await db_mod.get_db()
    try:
        if space_id is not None and not await get_space_role(db, user["id"], space_id):
            raise HTTPException(403, "Accès refusé à cet espace.")
        space_filter = " AND c.space_id = ?" if space_id is not None else ""
        params = [user["id"], user["id"], user["id"], user["id"], user["id"]]
        if space_id is not None:
            params.append(space_id)
        cur = await db.execute(
            f"""
            SELECT DISTINCT c.id, c.space_id, c.name, c.type,
                   (
                     SELECT COUNT(*)
                     FROM messages m
                     WHERE m.channel_id = c.id
                       AND m.user_id != ?
                       AND m.id > COALESCE(
                         (SELECT cr.last_read_msg_id FROM channel_reads cr WHERE cr.user_id = ? AND cr.channel_id = c.id),
                         0
                       )
                   ) AS unread_count,
                   COALESCE(
                     (SELECT cr.muted FROM channel_reads cr WHERE cr.user_id = ? AND cr.channel_id = c.id),
                     0
                   ) AS muted
            FROM channels c
            JOIN space_members sm ON sm.space_id = c.space_id AND sm.user_id = ?
            LEFT JOIN channel_members cm ON c.id = cm.channel_id
            WHERE (c.type = 'public' OR cm.user_id = ?){space_filter}
            ORDER BY c.type DESC, c.name ASC
            """,
            params,
        )
        channels = []
        for row in await cur.fetchall():
            item = dict(row)
            if item["type"] == "dm":
                other_cur = await db.execute(
                    """
                    SELECT u.id, COALESCE(NULLIF(u.display_name, ''), u.username) as label
                    FROM channel_members cm
                    JOIN users u ON u.id = cm.user_id
                    WHERE cm.channel_id = ?
                    ORDER BY (u.id = ?) ASC
                    LIMIT 1
                    """,
                    (item["id"], user["id"]),
                )
                other = await other_cur.fetchone()
                if other:
                    item["dm_user_id"] = other["id"]
                    item["name"] = f"{other['label']} (moi)" if other["id"] == user["id"] else other["label"]
            channels.append(item)
        return channels
    finally:
        await db.close()


@router.post("/api/channels/{channel_id}/read")
async def mark_channel_read(
    channel_id: int,
    payload: ReadReceiptPayload | None = None,
    access: dict = Depends(require_channel_access),
):
    user = access["user"]
    db = await db_mod.get_db()
    try:
        target_id = payload.last_read_msg_id if (payload and payload.last_read_msg_id) else None
        if not target_id:
            cur = await db.execute("SELECT COALESCE(MAX(id), 0) AS max_id FROM messages WHERE channel_id = ?", (channel_id,))
            target_id = (await cur.fetchone())["max_id"]

        if target_id > 0:
            await db.execute(
                """
                INSERT INTO channel_reads (user_id, channel_id, last_read_msg_id)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id, channel_id) DO UPDATE SET
                    last_read_msg_id = MAX(channel_reads.last_read_msg_id, excluded.last_read_msg_id)
                """,
                (user["id"], channel_id, target_id),
            )
            await db.commit()
        return {"ok": True, "last_read_msg_id": target_id}
    finally:
        await db.close()


@router.post("/api/channels")
async def create_channel(payload: ChannelCreate, user: dict = Depends(get_current_user)):
    name = re.sub(r"[^a-zA-Z0-9À-ÿ_-]", "-", payload.name.strip().lower()).strip("-")
    if not name or len(name) > 32:
        raise HTTPException(400, "Nom de canal invalide.")
    if payload.type not in ("public", "private"):
        raise HTTPException(400, "Type de canal invalide.")

    db = await db_mod.get_db()
    try:
        if not await get_space_role(db, user["id"], payload.space_id):
            raise HTTPException(403, "Accès refusé à cet espace.")
        cur = await db.execute(
            "INSERT INTO channels (space_id, name, type, created_by) VALUES (?, ?, ?, ?)",
            (payload.space_id, name, payload.type, user["id"]),
        )
        channel_id = cur.lastrowid
        sm_cur = await db.execute("SELECT user_id FROM space_members WHERE space_id = ?", (payload.space_id,))
        space_user_ids = {int(r["user_id"]) for r in await sm_cur.fetchall()}
        member_ids = (set(payload.member_ids) & space_user_ids) | {user["id"]}
        for uid in member_ids:
            await db.execute(
                "INSERT OR IGNORE INTO channel_members (channel_id, user_id) VALUES (?, ?)",
                (channel_id, uid),
            )
        await log_audit_event(db, user["id"], user["username"], "channel.created", "channel", channel_id, f"#{name} ({payload.type}, space={payload.space_id})")
        await db.commit()

        event = {"type": "channel_created", "channel": {"id": channel_id, "space_id": payload.space_id, "name": name, "type": payload.type}}
        if payload.type == "public":
            await manager.send_to_users(list(space_user_ids), event)
        else:
            await manager.send_to_users(list(member_ids), event)
        return {"id": channel_id, "space_id": payload.space_id, "name": name, "type": payload.type}
    finally:
        await db.close()


@router.delete("/api/channels/{channel_id}")
async def delete_channel(channel_id: int, user: dict = Depends(require_admin)):
    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT name, type FROM channels WHERE id = ?", (channel_id,))
        ch = await cur.fetchone()
        if not ch:
            raise HTTPException(404, "Canal introuvable.")
        if ch["name"] == "général" and ch["type"] == "public":
            raise HTTPException(400, "Le canal #général ne peut pas être supprimé.")

        att_cur = await db.execute(
            "SELECT a.stored_name FROM attachments a JOIN messages m ON m.id = a.message_id WHERE m.channel_id = ?",
            (channel_id,),
        )
        files = [r["stored_name"] for r in await att_cur.fetchall()]

        await log_audit_event(db, user["id"], user["username"], "channel.deleted", "channel", channel_id, f"#{ch['name']}")
        await db.execute("DELETE FROM channels WHERE id = ?", (channel_id,))
        await db.commit()
    finally:
        await db.close()

    for fname in files:
        try:
            os.remove(os.path.join(db_mod.UPLOAD_DIR, fname))
        except OSError:
            pass

    await manager.broadcast_all({"type": "channels_refresh"})
    return {"ok": True}


@router.post("/api/dm/{target_user_id}")
async def get_or_create_dm(target_user_id: int, space_id: int = 1, user: dict = Depends(get_current_user)):
    is_self = target_user_id == user["id"]
    db = await db_mod.get_db()
    try:
        if not await get_space_role(db, user["id"], space_id):
            raise HTTPException(403, "Accès refusé à cet espace.")
        if not is_self and not await get_space_role(db, target_user_id, space_id):
            raise HTTPException(403, "Cet utilisateur ne fait pas partie de cet espace.")
        cur = await db.execute(
            "SELECT id, COALESCE(NULLIF(display_name, ''), username) as label FROM users WHERE id = ?",
            (target_user_id,),
        )
        target = await cur.fetchone()
        if not target:
            raise HTTPException(404, "Utilisateur introuvable.")

        dm_label = f"{target['label']} (moi)" if is_self else target["label"]

        if is_self:
            cur = await db.execute(
                """
                SELECT c.id FROM channels c
                JOIN channel_members cm ON c.id = cm.channel_id AND cm.user_id = ?
                WHERE c.type = 'dm' AND c.space_id = ?
                  AND (SELECT COUNT(*) FROM channel_members WHERE channel_id = c.id) = 1
                LIMIT 1
                """,
                (user["id"], space_id),
            )
        else:
            cur = await db.execute(
                """
                SELECT c.id FROM channels c
                JOIN channel_members cm1 ON c.id = cm1.channel_id AND cm1.user_id = ?
                JOIN channel_members cm2 ON c.id = cm2.channel_id AND cm2.user_id = ?
                WHERE c.type = 'dm' AND c.space_id = ?
                LIMIT 1
                """,
                (user["id"], target_user_id, space_id),
            )
        existing = await cur.fetchone()
        if existing:
            return {"id": existing["id"], "space_id": space_id, "name": dm_label, "type": "dm", "dm_user_id": target["id"]}

        cur = await db.execute(
            "INSERT INTO channels (space_id, name, type, created_by) VALUES (?, ?, 'dm', ?)",
            (space_id, f"dm-{min(user['id'], target_user_id)}-{max(user['id'], target_user_id)}", user["id"]),
        )
        channel_id = cur.lastrowid
        if is_self:
            await db.execute(
                "INSERT INTO channel_members (channel_id, user_id) VALUES (?, ?)",
                (channel_id, user["id"]),
            )
        else:
            await db.execute(
                "INSERT INTO channel_members (channel_id, user_id) VALUES (?, ?), (?, ?)",
                (channel_id, user["id"], channel_id, target_user_id),
            )
        await db.commit()
        return {"id": channel_id, "space_id": space_id, "name": dm_label, "type": "dm", "dm_user_id": target["id"]}
    finally:
        await db.close()


@router.post("/api/channels/{channel_id}/jitsi")
async def start_jitsi(channel_id: int, access: dict = Depends(require_channel_access)):
    user = access["user"]
    ctype = access["ctype"]
    members = access["members"]
    cname = access["cname"]

    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT value FROM settings WHERE key = 'jitsi_url'")
        row = await cur.fetchone()
        base_url = (row["value"] if row else "https://meet.jit.si").rstrip("/")
        safe_slug = re.sub(r"[^a-zA-Z0-9]", "", cname or "salon")[:20] or "salon"
        room_url = f"{base_url}/conv-{safe_slug}-{secrets.token_hex(3)}"
        content = f"📹 Visioconférence lancée : {room_url}"

        cur = await db.execute(
            "INSERT INTO messages (channel_id, user_id, content) VALUES (?, ?, ?)",
            (channel_id, user["id"], content),
        )
        msg_id = cur.lastrowid
        await db.commit()

        cur = await db.execute("SELECT created_at FROM messages WHERE id = ?", (msg_id,))
        created_at = (await cur.fetchone())["created_at"]
        author = await get_user_display(db, user["id"])
    finally:
        await db.close()

    payload = {
        "type": "message",
        "message": {
            "id": msg_id,
            "channel_id": channel_id,
            "user_id": user["id"],
            "username": author,
            "is_webhook": False,
            "content": content,
            "created_at": created_at,
            "attachments": [],
            "reactions": {},
        },
    }
    if ctype == "public":
        await manager.broadcast_all(payload)
    else:
        await manager.send_to_users(members, payload)
    return {"url": room_url}


@router.get("/api/sync")
async def sync_messages(
    after_id: int = 0,
    limit: int = 100,
    user: dict = Depends(get_current_user),
):
    if after_id < 0:
        raise HTTPException(400, "Paramètre after_id invalide.")
    clamped_limit = max(1, min(limit, 200))

    db = await db_mod.get_db()
    try:
        c_cur = await db.execute(
            """
            SELECT c.id FROM channels c
            JOIN space_members sm ON sm.space_id = c.space_id AND sm.user_id = ?
            LEFT JOIN channel_members cm ON cm.channel_id = c.id AND cm.user_id = ?
            WHERE c.type = 'public' OR cm.user_id IS NOT NULL
            """,
            (user["id"], user["id"]),
        )
        accessible_ids = [int(r["id"]) for r in await c_cur.fetchall()]
        if not accessible_ids:
            return {"messages": [], "has_more": False, "latest_id": after_id, "statuses": manager.presence_map()}

        c_ph = ",".join("?" * len(accessible_ids))
        if after_id == 0:
            max_cur = await db.execute(
                f"SELECT COALESCE(MAX(id), 0) AS max_id FROM messages WHERE channel_id IN ({c_ph})",
                accessible_ids,
            )
            latest_id = int((await max_cur.fetchone())["max_id"])
            return {"messages": [], "has_more": False, "latest_id": latest_id, "statuses": manager.presence_map()}

        cur = await db.execute(
            f"""
            SELECT m.id, m.channel_id, m.user_id,
                   COALESCE(m.webhook_name, NULLIF(u.display_name, ''), u.username) as username,
                   CASE WHEN m.webhook_name IS NOT NULL THEN 1 ELSE 0 END as is_webhook,
                   m.content, m.edited_at, m.pinned, m.webhook_id, m.reply_to_id, m.created_at
            FROM messages m
            JOIN users u ON u.id = m.user_id
            WHERE m.channel_id IN ({c_ph}) AND m.id > ?
            ORDER BY m.id ASC
            LIMIT ?
            """,
            (*accessible_ids, after_id, clamped_limit + 1),
        )
        raw_rows = [dict(r) for r in await cur.fetchall()]
        has_more = len(raw_rows) > clamped_limit
        raw_rows = raw_rows[:clamped_limit]
        enriched = await enrich_messages(db, raw_rows)
        latest_id = int(enriched[-1]["id"]) if enriched else after_id
        return {
            "messages": enriched,
            "has_more": has_more,
            "latest_id": latest_id,
            "statuses": manager.presence_map(),
        }
    finally:
        await db.close()

class MuteChannelPayload(BaseModel):
    muted: bool


@router.post("/api/channels/{channel_id}/mute")
async def toggle_mute_channel(
    channel_id: int,
    payload: MuteChannelPayload,
    access: dict = Depends(require_channel_access),
):
    user = access["user"]
    muted_int = 1 if payload.muted else 0
    db = await db_mod.get_db()
    try:
        await db.execute(
            """
            INSERT INTO channel_reads (user_id, channel_id, last_read_msg_id, muted)
            VALUES (?, ?, 0, ?)
            ON CONFLICT(user_id, channel_id) DO UPDATE SET
                muted = excluded.muted
            """,
            (user["id"], channel_id, muted_int),
        )
        await db.commit()
        return {"ok": True, "channel_id": channel_id, "muted": bool(muted_int)}
    finally:
        await db.close()

