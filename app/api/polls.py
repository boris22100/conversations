from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import database as db_mod
from ..auth import get_current_user
from ..push import dispatch_web_push
from ..services.common import (
    check_rate_limit,
    dispatch_outgoing_webhooks,
    fetch_polls_map,
    get_channel_access,
    get_user_avatar_url,
    get_user_display,
    require_channel_access,
    spawn_task,
)
from ..ws import manager

router = APIRouter()


class PollCreatePayload(BaseModel):
    question: str
    options: list[str]
    multiple: bool = False


class PollVotePayload(BaseModel):
    option_id: int


@router.post("/api/channels/{channel_id}/polls")
async def create_poll(
    channel_id: int,
    payload: PollCreatePayload,
    access: dict = Depends(require_channel_access),
):
    user = access["user"]
    ctype = access["ctype"]
    members = access["members"]
    cname = access["cname"]

    if not check_rate_limit(f"poll:user:{user['id']}", 10, 60):
        raise HTTPException(429, "Trop de sondages créés. Réessaie dans une minute.")

    question = payload.question.strip()
    if not question or len(question) > 200:
        raise HTTPException(400, "La question du sondage doit contenir entre 1 et 200 caractères.")

    cleaned_options: list[str] = []
    seen: set[str] = set()
    for raw_opt in payload.options:
        opt = str(raw_opt or "").strip()
        if not opt:
            continue
        if len(opt) > 100:
            raise HTTPException(400, "Chaque option doit contenir au maximum 100 caractères.")
        key = opt.lower()
        if key not in seen:
            seen.add(key)
            cleaned_options.append(opt)

    if len(cleaned_options) < 2 or len(cleaned_options) > 8:
        raise HTTPException(400, "Un sondage doit comporter entre 2 et 8 options distinctes.")

    content = f"📊 Sondage : {question}"
    db = await db_mod.get_db()
    try:
        m_cur = await db.execute(
            "INSERT INTO messages (channel_id, user_id, content) VALUES (?, ?, ?)",
            (channel_id, user["id"], content),
        )
        msg_id = int(m_cur.lastrowid)

        p_cur = await db.execute(
            "INSERT INTO polls (message_id, channel_id, created_by, question, multiple) VALUES (?, ?, ?, ?, ?)",
            (msg_id, channel_id, user["id"], question, 1 if payload.multiple else 0),
        )
        poll_id = int(p_cur.lastrowid)

        for idx, opt_label in enumerate(cleaned_options):
            await db.execute(
                "INSERT INTO poll_options (poll_id, position, label) VALUES (?, ?, ?)",
                (poll_id, idx, opt_label),
            )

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

        c_cur = await db.execute("SELECT created_at FROM messages WHERE id = ?", (msg_id,))
        created_at = (await c_cur.fetchone())["created_at"]
        author = await get_user_display(db, user["id"])
        polls_map = await fetch_polls_map(db, [msg_id])
        poll_obj = polls_map.get(msg_id)
    finally:
        await db.close()

    message_obj = {
        "id": msg_id,
        "channel_id": channel_id,
        "user_id": user["id"],
        "username": author,
        "avatar_url": await get_user_avatar_url(user["id"]),
        "is_webhook": False,
        "content": content,
        "mentions": [],
        "reply_to_id": None,
        "reply_to": None,
        "created_at": created_at,
        "attachments": [],
        "reactions": {},
        "poll": poll_obj,
    }
    ws_payload = {"type": "message", "message": message_obj}
    if ctype == "public":
        await manager.broadcast_all(ws_payload)
    else:
        await manager.send_to_users(members, ws_payload)

    spawn_task(dispatch_outgoing_webhooks(channel_id, cname or "", author, content, msg_id))
    spawn_task(dispatch_web_push(channel_id, ctype, members, user["id"], author, content, cname or ""))
    return message_obj


@router.post("/api/polls/{poll_id}/vote")
async def vote_poll(poll_id: int, payload: PollVotePayload, user: dict = Depends(get_current_user)):
    db = await db_mod.get_db()
    try:
        p_cur = await db.execute(
            "SELECT id, message_id, channel_id, multiple, closed FROM polls WHERE id = ?",
            (poll_id,),
        )
        poll = await p_cur.fetchone()
        if not poll:
            raise HTTPException(404, "Sondage introuvable.")

        allowed, ctype, members, _ = await get_channel_access(db, user["id"], int(poll["channel_id"]))
        if not allowed:
            raise HTTPException(403, "Accès refusé à ce canal.")

        if poll["closed"]:
            raise HTTPException(400, "Ce sondage est clôturé.")

        o_cur = await db.execute(
            "SELECT id FROM poll_options WHERE id = ? AND poll_id = ?",
            (payload.option_id, poll_id),
        )
        if not await o_cur.fetchone():
            raise HTTPException(404, "Option de sondage introuvable.")

        v_cur = await db.execute(
            "SELECT 1 FROM poll_votes WHERE poll_id = ? AND option_id = ? AND user_id = ?",
            (poll_id, payload.option_id, user["id"]),
        )
        if await v_cur.fetchone():
            await db.execute(
                "DELETE FROM poll_votes WHERE poll_id = ? AND option_id = ? AND user_id = ?",
                (poll_id, payload.option_id, user["id"]),
            )
        else:
            if not poll["multiple"]:
                await db.execute(
                    "DELETE FROM poll_votes WHERE poll_id = ? AND user_id = ?",
                    (poll_id, user["id"]),
                )
            await db.execute(
                "INSERT INTO poll_votes (poll_id, option_id, user_id) VALUES (?, ?, ?)",
                (poll_id, payload.option_id, user["id"]),
            )
        await db.commit()

        msg_id = int(poll["message_id"])
        poll_obj = (await fetch_polls_map(db, [msg_id])).get(msg_id)
    finally:
        await db.close()

    event = {
        "type": "poll_update",
        "channel_id": int(poll["channel_id"]),
        "message_id": int(poll["message_id"]),
        "poll": poll_obj,
    }
    if ctype == "public":
        await manager.broadcast_all(event)
    else:
        await manager.send_to_users(members, event)
    return {"ok": True, "poll": poll_obj}


@router.post("/api/polls/{poll_id}/close")
async def close_poll(poll_id: int, user: dict = Depends(get_current_user)):
    db = await db_mod.get_db()
    try:
        p_cur = await db.execute(
            "SELECT id, message_id, channel_id, created_by, closed FROM polls WHERE id = ?",
            (poll_id,),
        )
        poll = await p_cur.fetchone()
        if not poll:
            raise HTTPException(404, "Sondage introuvable.")

        allowed, ctype, members, _ = await get_channel_access(db, user["id"], int(poll["channel_id"]))
        if not allowed:
            raise HTTPException(403, "Accès refusé à ce canal.")

        if int(poll["created_by"]) != user["id"] and user["role"] != "admin":
            raise HTTPException(403, "Seul le créateur du sondage ou un administrateur peut le clôturer.")

        if not poll["closed"]:
            await db.execute("UPDATE polls SET closed = 1 WHERE id = ?", (poll_id,))
            await db.commit()

        msg_id = int(poll["message_id"])
        poll_obj = (await fetch_polls_map(db, [msg_id])).get(msg_id)
    finally:
        await db.close()

    event = {
        "type": "poll_update",
        "channel_id": int(poll["channel_id"]),
        "message_id": int(poll["message_id"]),
        "poll": poll_obj,
    }
    if ctype == "public":
        await manager.broadcast_all(event)
    else:
        await manager.send_to_users(members, event)
    return {"ok": True, "poll": poll_obj}
