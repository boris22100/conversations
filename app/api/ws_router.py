import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from .. import database as db_mod
from ..auth import COOKIE_NAME, decode_token
from ..push import dispatch_web_push, extract_mentions
from ..services.common import (
    check_rate_limit,
    dispatch_outgoing_webhooks,
    get_channel_access,
    get_user_avatar_url,
    get_user_display,
    spawn_task,
)
from ..ws import manager

router = APIRouter()


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    token = ws.cookies.get(COOKIE_NAME)
    user = decode_token(token) if token else None
    if not user:
        await ws.close(code=1008)
        return

    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT status, token_version FROM users WHERE id = ?", (user["id"],))
        row = await cur.fetchone()
        if not row:
            await ws.close(code=1008)
            return
        # K5 : un jeton révoqué (logout, changement de mot de passe, rotation 2FA)
        # ne peut plus ouvrir de WebSocket.
        if int(row["token_version"]) != int(user.get("tver", 0)):
            await ws.close(code=1008)
            return
        pref_status = row["status"]
    finally:
        await db.close()

    last_authz_check = asyncio.get_event_loop().time()

    await manager.connect(user["id"], ws, pref_status)
    try:
        while True:
            try:
                data = await asyncio.wait_for(ws.receive_json(), timeout=75.0)
            except asyncio.TimeoutError:
                await ws.close(code=1001)
                break
            if not isinstance(data, dict):
                continue
            msg_type = data.get("type")

            if msg_type == "ping":
                # K5 : revalidation périodique de la session (toutes les 5 min) sur les
                # WebSockets de longue durée.
                now_mono = asyncio.get_event_loop().time()
                if now_mono - last_authz_check > 300.0:
                    last_authz_check = now_mono
                    recheck = decode_token(ws.cookies.get(COOKIE_NAME) or "")
                    db = await db_mod.get_db()
                    try:
                        v_cur = await db.execute(
                            "SELECT token_version FROM users WHERE id = ?", (user["id"],)
                        )
                        v_row = await v_cur.fetchone()
                    finally:
                        await db.close()
                    if not v_row or not recheck or int(v_row["token_version"]) != int(recheck["tver"]):
                        await ws.close(code=1008)
                        break
                await ws.send_json({"type": "pong", "ts": data.get("ts")})
                continue

            if msg_type == "activity":
                await manager.set_auto_away(user["id"], bool(data.get("away")))

            elif msg_type == "message":
                if not check_rate_limit(f"ws:msg:{user['id']}", 10, 10):
                    await ws.send_json({"type": "error", "detail": "Envoi trop rapide, ralentis un peu."})
                    continue
                channel_id = int(data.get("channel_id", 0))
                content = str(data.get("content", "")).strip()
                raw_reply = data.get("reply_to_id")
                reply_to_id = int(raw_reply) if isinstance(raw_reply, int) or (isinstance(raw_reply, str) and raw_reply.isdigit()) else None
                if not content or len(content) > 4000:
                    continue

                db = await db_mod.get_db()
                try:
                    allowed, ctype, members, cname = await get_channel_access(db, user["id"], channel_id)
                    if not allowed:
                        continue
                    reply_obj = None
                    if reply_to_id:
                        r_cur = await db.execute(
                            """
                            SELECT m.id, m.content,
                                   COALESCE(m.webhook_name, NULLIF(u.display_name, ''), u.username) as username
                            FROM messages m
                            JOIN users u ON u.id = m.user_id
                            WHERE m.id = ? AND m.channel_id = ?
                            """,
                            (reply_to_id, channel_id),
                        )
                        r_row = await r_cur.fetchone()
                        if r_row:
                            reply_obj = {
                                "id": r_row["id"],
                                "username": r_row["username"],
                                "content": r_row["content"],
                                "deleted": False,
                            }
                        else:
                            reply_to_id = None

                    cur = await db.execute(
                        "INSERT INTO messages (channel_id, user_id, content, reply_to_id) VALUES (?, ?, ?, ?)",
                        (channel_id, user["id"], content, reply_to_id),
                    )
                    msg_id = cur.lastrowid
                    await db.execute(
                        """
                        INSERT INTO channel_reads (user_id, channel_id, last_read_msg_id)
                        VALUES (?, ?, ?)
                        ON CONFLICT(user_id, channel_id) DO UPDATE SET
                            last_read_msg_id = MAX(channel_reads.last_read_msg_id, excluded.last_read_msg_id)
                        """,
                        (user["id"], channel_id, msg_id),
                    )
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
                        "avatar_url": await get_user_avatar_url(user["id"]),
                        "is_webhook": False,
                        "content": content,
                        "mentions": sorted(extract_mentions(content)),
                        "reply_to_id": reply_to_id,
                        "reply_to": reply_obj,
                        "created_at": created_at,
                        "attachments": [],
                        "reactions": {},
                    },
                }
                if ctype == "public":
                    await manager.broadcast_all(payload)
                else:
                    await manager.send_to_users(members, payload)

                spawn_task(dispatch_outgoing_webhooks(channel_id, cname or "", author, content, msg_id))
                spawn_task(dispatch_web_push(channel_id, ctype, members, user["id"], author, content, cname or ""))

            elif msg_type == "typing":
                channel_id = int(data.get("channel_id", 0))
                db = await db_mod.get_db()
                try:
                    allowed, ctype, members, _ = await get_channel_access(db, user["id"], channel_id)
                    author = await get_user_display(db, user["id"])
                finally:
                    await db.close()
                if not allowed:
                    continue
                payload = {"type": "typing", "channel_id": channel_id, "username": author}
                if ctype == "public":
                    await manager.broadcast_all(payload)
                else:
                    await manager.send_to_users(members, payload)
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        await manager.disconnect(user["id"], ws)
