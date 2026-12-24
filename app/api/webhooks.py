import asyncio
import json
import os
from pathlib import Path
import re
import secrets

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel

from .. import database as db_mod
from ..push import extract_mentions
from ..services.common import (
    validate_outgoing_webhook_url,
    MAX_AVATAR_BYTES,
    _process_avatar_bytes,
    _remove_avatar_file,
    format_avatar_url,
    log_audit_event,
    require_admin,
)
from ..services.common import broadcast_channel_event
from ..ws import manager

router = APIRouter()


class IncomingWebhookCreate(BaseModel):
    name: str
    channel_id: int


class OutgoingWebhookCreate(BaseModel):
    name: str
    channel_id: int | None = None
    target_url: str
    trigger_word: str = ""
    secret: str = ""


def _extract_webhook_payload(data: object) -> tuple[str, str | None, bool]:
    """Retourne (content, custom_username, strict_length) depuis divers formats de webhooks."""
    if isinstance(data, dict):
        custom_user = str(data.get("username") or "").strip() or None

        if "text" in data and isinstance(data["text"], str):
            return data["text"].strip(), custom_user, True

        if isinstance(data.get("alert"), dict):
            alert = data["alert"]
            sev_raw = str(alert.get("severity") or data.get("event") or "info").strip().lower()
            status = str(alert.get("status") or "").strip()
            icon = (
                "✅"
                if status.lower() in ("resolved", "ok", "recovered")
                else {
                    "critical": "🚨",
                    "error": "🚨",
                    "high": "🚨",
                    "warning": "⚠️",
                    "warn": "⚠️",
                    "medium": "⚠️",
                    "info": "ℹ️",
                }.get(sev_raw, "🔔")
            )
            entity = str(alert.get("entity_name") or alert.get("source") or "").strip()
            msg = str(alert.get("message") or alert.get("title") or alert.get("alert_type") or "").strip()
            parts = [f"{icon} **[{sev_raw.upper()}]**"]
            if entity:
                parts.append(f"`{entity}`")
            if status:
                parts.append(f"({status})")
            header = " ".join(parts)
            content = f"{header} — {msg}" if msg else header
            return content[:4000], custom_user, False

        if "content" in data and isinstance(data["content"], str):
            return data["content"].strip()[:4000], custom_user, False

        title = str(data.get("title") or "").strip()
        body = str(data.get("message") or data.get("msg") or data.get("description") or "").strip()
        if title or body:
            if title and body:
                content = f"**{title}**\n{body}"
            elif title:
                content = f"**{title}**"
            else:
                content = body
            return content[:4000], custom_user, False

        if isinstance(data.get("alerts"), list) and data["alerts"]:
            lines = []
            for a in data["alerts"][:5]:
                if not isinstance(a, dict):
                    continue
                st = str(a.get("status") or data.get("status") or "firing").strip()
                ic = "✅" if st.lower() == "resolved" else "🚨"
                lbl = a.get("labels") if isinstance(a.get("labels"), dict) else {}
                ann = a.get("annotations") if isinstance(a.get("annotations"), dict) else {}
                name = str(lbl.get("alertname") or "Alerte").strip()
                desc = str(ann.get("summary") or ann.get("description") or "").strip()
                lines.append(f"{ic} **{name}** ({st})" + (f" — {desc}" if desc else ""))
            if lines:
                return "\n".join(lines)[:4000], custom_user, False

        if data:
            dumped = json.dumps(data, ensure_ascii=False, indent=2)
            if len(dumped) > 3950:
                dumped = dumped[:3950] + "\n..."
            return f"```json\n{dumped}\n```", custom_user, False
        return "", custom_user, False

    if isinstance(data, str):
        return data.strip()[:4000], None, False

    if data:
        dumped = json.dumps(data, ensure_ascii=False, indent=2)
        if len(dumped) > 3950:
            dumped = dumped[:3950] + "\n..."
        return f"```json\n{dumped}\n```", None, False
    return "", None, False


@router.get("/api/admin/webhooks/incoming")
async def list_incoming_webhooks(user: dict = Depends(require_admin)):
    db = await db_mod.get_db()
    try:
        cur = await db.execute(
            "SELECT w.id, w.name, w.token, w.avatar, w.channel_id, c.name as channel_name, w.created_at FROM incoming_webhooks w JOIN channels c ON c.id = w.channel_id ORDER BY w.id DESC"
        )
        rows = []
        for r in await cur.fetchall():
            d = dict(r)
            d["avatar_url"] = format_avatar_url(d.pop("avatar", ""))
            rows.append(d)
        return rows
    finally:
        await db.close()


@router.post("/api/admin/webhooks/incoming")
async def create_incoming_webhook(payload: IncomingWebhookCreate, user: dict = Depends(require_admin)):
    name = payload.name.strip()[:40]
    if not name:
        raise HTTPException(400, "Nom requis.")
    token = secrets.token_urlsafe(24)
    db = await db_mod.get_db()
    try:
        cur = await db.execute("INSERT INTO incoming_webhooks (channel_id, name, token, created_by) VALUES (?, ?, ?, ?)", (payload.channel_id, name, token, user["id"]))
        wid = cur.lastrowid
        await log_audit_event(db, user["id"], user["username"], "webhook.in_created", "incoming_webhook", wid, name)
        await db.commit()
        return {"id": wid, "name": name, "token": token, "channel_id": payload.channel_id, "avatar_url": ""}
    finally:
        await db.close()


@router.post("/api/admin/webhooks/incoming/{webhook_id}/avatar")
async def upload_incoming_webhook_avatar(
    webhook_id: int,
    file: UploadFile = File(...),
    user: dict = Depends(require_admin),
):
    raw = await file.read(MAX_AVATAR_BYTES + 1)
    if len(raw) > MAX_AVATAR_BYTES:
        raise HTTPException(413, "Icône trop volumineuse (max 5 Mo).")
    if not raw:
        raise HTTPException(400, "Fichier vide.")

    try:
        webp_bytes = await asyncio.to_thread(_process_avatar_bytes, raw)
    except Exception:
        raise HTTPException(400, "Format d'image invalide (PNG, JPG, WebP ou GIF attendu).")

    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT id, avatar FROM incoming_webhooks WHERE id = ?", (webhook_id,))
        hook = await cur.fetchone()
        if not hook:
            raise HTTPException(404, "Webhook introuvable.")

        stored_name = f"{secrets.token_hex(16)}.webp"
        os.makedirs(db_mod.AVATAR_DIR, exist_ok=True)
        await asyncio.to_thread(Path(os.path.join(db_mod.AVATAR_DIR, stored_name)).write_bytes, webp_bytes)

        await db.execute("UPDATE incoming_webhooks SET avatar = ? WHERE id = ?", (stored_name, webhook_id))
        await db.commit()
        _remove_avatar_file(hook["avatar"])
        return {"ok": True, "avatar_url": format_avatar_url(stored_name)}
    finally:
        await db.close()


@router.delete("/api/admin/webhooks/incoming/{webhook_id}/avatar")
async def delete_incoming_webhook_avatar(webhook_id: int, user: dict = Depends(require_admin)):
    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT id, avatar FROM incoming_webhooks WHERE id = ?", (webhook_id,))
        hook = await cur.fetchone()
        if not hook:
            raise HTTPException(404, "Webhook introuvable.")
        await db.execute("UPDATE incoming_webhooks SET avatar = '' WHERE id = ?", (webhook_id,))
        await db.commit()
        _remove_avatar_file(hook["avatar"])
        return {"ok": True, "avatar_url": ""}
    finally:
        await db.close()


@router.delete("/api/admin/webhooks/incoming/{webhook_id}")
async def delete_incoming_webhook(webhook_id: int, user: dict = Depends(require_admin)):
    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT avatar FROM incoming_webhooks WHERE id = ?", (webhook_id,))
        hook = await cur.fetchone()
        await log_audit_event(db, user["id"], user["username"], "webhook.in_deleted", "incoming_webhook", webhook_id)
        await db.execute("DELETE FROM incoming_webhooks WHERE id = ?", (webhook_id,))
        await db.commit()
        if hook:
            _remove_avatar_file(hook["avatar"])
        return {"ok": True}
    finally:
        await db.close()


@router.post("/api/webhooks/in/{token}")
async def trigger_incoming_webhook(token: str, request: Request):
    db = await db_mod.get_db()
    try:
        # K3 : le jeton est vérifié AVANT toute lecture du corps.
        cur = await db.execute(
            "SELECT w.id, w.channel_id, w.name, w.avatar, w.created_by, c.type FROM incoming_webhooks w JOIN channels c ON c.id = w.channel_id WHERE w.token = ?",
            (token,),
        )
        hook = await cur.fetchone()
        if not hook:
            raise HTTPException(404, "Webhook introuvable.")

        # K3 : refus immédiat sur Content-Length, puis lecture en flux avec plafond strict
        # (jamais plus de 64 Ko + 1 chunk en mémoire).
        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit() and int(content_length) > 65536:
            raise HTTPException(413, "Payload webhook trop volumineux (max 64 Ko).")
        chunks = bytearray()
        async for chunk in request.stream():
            chunks.extend(chunk)
            if len(chunks) > 65536:
                raise HTTPException(413, "Payload webhook trop volumineux (max 64 Ko).")
        raw_body = bytes(chunks)

        if not raw_body.strip():
            raise HTTPException(400, "Payload webhook vide.")

        content_type = (request.headers.get("content-type") or "").lower()
        try:
            parsed = json.loads(raw_body.decode("utf-8"))
        except Exception:
            if "text/plain" in content_type:
                parsed = raw_body.decode("utf-8", errors="replace")
            else:
                raise HTTPException(400, "Payload JSON invalide.")

        content, custom_user, strict_len = _extract_webhook_payload(parsed)
        if not content or (strict_len and len(content) > 4000):
            raise HTTPException(400, "Contenu webhook vide ou trop long.")

        bot_name = (custom_user or hook["name"]).strip()[:40]
        cur = await db.execute(
            "INSERT INTO messages (channel_id, user_id, content, webhook_name, webhook_id) VALUES (?, ?, ?, ?, ?)",
            (hook["channel_id"], hook["created_by"], content, bot_name, hook["id"]),
        )
        msg_id = cur.lastrowid
        await db.commit()

        cur = await db.execute("SELECT created_at FROM messages WHERE id = ?", (msg_id,))
        created_at = (await cur.fetchone())["created_at"]

        members = []
        if hook["type"] != "public":
            m_cur = await db.execute("SELECT user_id FROM channel_members WHERE channel_id = ?", (hook["channel_id"],))
            members = [r["user_id"] for r in await m_cur.fetchall()]
    finally:
        await db.close()

    ws_payload = {
        "type": "message",
        "message": {"id": msg_id, "channel_id": hook["channel_id"], "user_id": hook["created_by"], "username": bot_name, "avatar_url": format_avatar_url(hook["avatar"]), "webhook_id": hook["id"], "is_webhook": True, "content": content, "mentions": sorted(extract_mentions(content)), "created_at": created_at, "attachments": [], "reactions": {}},
    }
    await broadcast_channel_event(int(hook["channel_id"]), hook["type"], members, ws_payload)
    return {"ok": True, "message_id": msg_id}


@router.get("/api/admin/webhooks/outgoing")
async def list_outgoing_webhooks(user: dict = Depends(require_admin)):
    db = await db_mod.get_db()
    try:
        cur = await db.execute(
            "SELECT w.id, w.name, w.channel_id, COALESCE(c.name, 'Tous les canaux') as channel_name, w.target_url, w.trigger_word, w.secret, w.enabled, w.created_at FROM outgoing_webhooks w LEFT JOIN channels c ON c.id = w.channel_id ORDER BY w.id DESC"
        )
        return [dict(r) for r in await cur.fetchall()]
    finally:
        await db.close()


@router.post("/api/admin/webhooks/outgoing")
async def create_outgoing_webhook(payload: OutgoingWebhookCreate, user: dict = Depends(require_admin)):
    name = payload.name.strip()[:40]
    url = payload.target_url.strip()
    if not name or not re.match(r"^https?://", url):
        raise HTTPException(400, "Nom et URL cible (http/https) requis.")
    try:
        await asyncio.to_thread(validate_outgoing_webhook_url, url)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    db = await db_mod.get_db()
    try:
        cur = await db.execute(
            "INSERT INTO outgoing_webhooks (channel_id, name, target_url, trigger_word, secret) VALUES (?, ?, ?, ?, ?)",
            (payload.channel_id, name, url, payload.trigger_word.strip(), payload.secret.strip()),
        )
        wid = cur.lastrowid
        await log_audit_event(db, user["id"], user["username"], "webhook.out_created", "outgoing_webhook", wid, name)
        await db.commit()
        return {"id": wid, "name": name}
    finally:
        await db.close()


@router.delete("/api/admin/webhooks/outgoing/{webhook_id}")
async def delete_outgoing_webhook(webhook_id: int, user: dict = Depends(require_admin)):
    db = await db_mod.get_db()
    try:
        await log_audit_event(db, user["id"], user["username"], "webhook.out_deleted", "outgoing_webhook", webhook_id)
        await db.execute("DELETE FROM outgoing_webhooks WHERE id = ?", (webhook_id,))
        await db.commit()
        return {"ok": True}
    finally:
        await db.close()
