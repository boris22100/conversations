import asyncio
import os
from pathlib import Path
import secrets
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .. import database as db_mod
from ..auth import get_current_user
from ..push import get_vapid_public_key, validate_unifiedpush_endpoint
from ..services.common import (
    MAX_STORAGE_BYTES,
    MAX_STORAGE_MB,
    MAX_UPLOAD_BYTES,
    get_channel_access,
    get_dir_size,
    get_user_display,
    require_channel_access,
)
from ..services.common import broadcast_channel_event
from ..ws import manager

router = APIRouter()


class PushSubscriptionPayload(BaseModel):
    endpoint: str
    p256dh: str
    auth: str


class PushUnsubscribePayload(BaseModel):
    endpoint: str


@router.get("/sw.js")
async def service_worker():
    return FileResponse("app/static/sw.js", media_type="application/javascript")


@router.get("/manifest.webmanifest")
async def pwa_manifest():
    return FileResponse("app/static/manifest.webmanifest", media_type="application/manifest+json")


@router.get("/api/push/vapid-public-key")
async def vapid_public_key(user: dict = Depends(get_current_user)):
    return {"public_key": get_vapid_public_key()}


# K4 : seuls les services push publics connus sont acceptés (pas d'URL interne arbitraire).
_KNOWN_PUSH_HOSTS = (
    "fcm.googleapis.com",
    "updates.push.services.mozilla.com",
    "push.services.mozilla.com",
    "web.push.apple.com",
    "push.apple.com",
    "notify.windows.com",
    "web.push.microsoft.com",
)



_ALLOWED_UPLOAD_MIME_PREFIXES = ("image/", "audio/", "video/")
_ALLOWED_UPLOAD_MIMES = {
    "application/pdf", "application/json", "application/zip", "application/x-7z-compressed",
    "application/x-tar", "application/x-rar-compressed", "application/vnd.rar",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "application/vnd.oasis.opendocument.text",
    "application/vnd.oasis.opendocument.spreadsheet",
    "text/plain", "text/csv", "text/markdown",
}
# Toujours refusés : exécutable par le navigateur (XSS via ouverture/preview).
_BLOCKED_UPLOAD_MIMES = {
    "text/html", "application/xhtml+xml", "image/svg+xml", "application/xml", "text/xml",
    "application/javascript", "text/javascript", "application/x-javascript",
    "application/x-httpd-php", "application/x-sh", "application/ecmascript",
}

# C12 : signatures binaires attendues par MIME déclaré. Un fichier dont les
# octets ne correspondent pas au Content-Type du client est refusé (fail-closed)
# — le Content-Type seul est contrôlé par l'expéditeur.
_MAGIC_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/gif": (b"GIF87a", b"GIF89a"),
    "image/webp": (b"RIFF",),  # + "WEBP" à l'offset 8
    "image/bmp": (b"BM",),
    "application/pdf": (b"%PDF-",),
    "application/zip": (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"),
    # docx/xlsx/pptx/odt/ods/odp sont des conteneurs ZIP
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (b"PK\x03\x04",),
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": (b"PK\x03\x04",),
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": (b"PK\x03\x04",),
    "application/vnd.oasis.opendocument.text": (b"PK\x03\x04",),
    "application/vnd.oasis.opendocument.spreadsheet": (b"PK\x03\x04",),
    "application/vnd.oasis.opendocument.presentation": (b"PK\x03\x04",),
    "application/x-7z-compressed": (b"7z\xbc\xaf\x27\x1c",),
    "application/vnd.rar": (b"Rar!\x1a\x07\x00", b"Rar!\x1a\x07\x01"),
    "application/x-rar-compressed": (b"Rar!\x1a\x07\x00", b"Rar!\x1a\x07\x01"),
    "application/x-tar": (b"ustar",),  # à l'offset 257 (contrôle dédié)
    "application/msword": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),  # OLE2
    "audio/mpeg": (b"ID3", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"),
    "audio/ogg": (b"OggS",),
    "audio/wav": (b"RIFF",),  # + "WAVE" à l'offset 8
    "audio/x-wav": (b"RIFF",),
    "audio/webm": (b"\x1a\x45\xdf\xa3",),
    "video/webm": (b"\x1a\x45\xdf\xa3",),
    "video/mp4": (b"ftyp",),  # à l'offset 4 (contrôle dédié)
    "audio/mp4": (b"ftyp",),
}
_TEXTUAL_UPLOAD_MIMES = {"text/plain", "text/csv", "text/markdown", "application/json"}


def _content_matches_signature(data: bytes, mime: str) -> bool:
    """C12 : vérifie que les octets correspondent au MIME déclaré (fail-closed).

    Les types textuels doivent se décoder en UTF-8 sans octet NUL ; les autres
    doivent présenter la signature binaire attendue. Une signature inconnue
    pour un MIME autorisé est refusée.
    """
    head = data[:8192]
    if mime in _TEXTUAL_UPLOAD_MIMES:
        try:
            head.decode("utf-8")
        except UnicodeDecodeError:
            return False
        return b"\x00" not in head
    sigs = _MAGIC_SIGNATURES.get(mime)
    if not sigs:
        return False
    if mime == "image/webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    if mime in ("audio/wav", "audio/x-wav"):
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE"
    if mime == "application/x-tar":
        return len(data) >= 262 and data[257:262] == b"ustar"
    if mime in ("video/mp4", "audio/mp4"):
        return len(data) >= 8 and data[4:8] == b"ftyp"
    return any(head.startswith(sig) for sig in sigs)


def _is_known_push_endpoint(endpoint: str) -> bool:
    try:
        parsed = urlparse(endpoint)
    except Exception:
        return False
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in _KNOWN_PUSH_HOSTS)


@router.post("/api/push/subscribe")
async def push_subscribe(payload: PushSubscriptionPayload, user: dict = Depends(get_current_user)):
    if not _is_known_push_endpoint(payload.endpoint):
        raise HTTPException(400, "Endpoint de push non autorisé (service push public HTTPS requis).")
    db = await db_mod.get_db()
    try:
        await db.execute(
            """
            INSERT INTO push_subscriptions (user_id, endpoint, p256dh, auth)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(endpoint) DO UPDATE SET user_id=excluded.user_id, p256dh=excluded.p256dh, auth=excluded.auth
            """,
            (user["id"], payload.endpoint, payload.p256dh, payload.auth),
        )
        await db.commit()
        return {"ok": True}
    finally:
        await db.close()


@router.post("/api/push/unsubscribe")
async def push_unsubscribe(payload: PushUnsubscribePayload, user: dict = Depends(get_current_user)):
    db = await db_mod.get_db()
    try:
        await db.execute("DELETE FROM push_subscriptions WHERE endpoint = ? AND user_id = ?", (payload.endpoint, user["id"]))
        await db.commit()
        return {"ok": True}
    finally:
        await db.close()


class UnifiedPushSubscribePayload(BaseModel):
    endpoint: str
    device_label: str = ""


class UnifiedPushUnsubscribePayload(BaseModel):
    endpoint: str


@router.get("/api/push/unifiedpush")
async def unifiedpush_list(user: dict = Depends(get_current_user)):
    db = await db_mod.get_db()
    try:
        cur = await db.execute(
            "SELECT id, endpoint, device_label, created_at FROM unifiedpush_subscriptions WHERE user_id = ? ORDER BY id DESC",
            (user["id"],),
        )
        return [dict(r) for r in await cur.fetchall()]
    finally:
        await db.close()


@router.post("/api/push/unifiedpush")
async def unifiedpush_subscribe(payload: UnifiedPushSubscribePayload, user: dict = Depends(get_current_user)):
    try:
        safe_endpoint = await asyncio.to_thread(validate_unifiedpush_endpoint, payload.endpoint)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    label = (payload.device_label or "").strip()[:60]
    db = await db_mod.get_db()
    try:
        await db.execute(
            """
            INSERT INTO unifiedpush_subscriptions (user_id, endpoint, device_label)
            VALUES (?, ?, ?)
            ON CONFLICT(endpoint) DO UPDATE SET user_id=excluded.user_id, device_label=excluded.device_label
            """,
            (user["id"], safe_endpoint, label),
        )
        await db.commit()
        return {"ok": True, "endpoint": safe_endpoint}
    finally:
        await db.close()


@router.post("/api/push/unifiedpush/unsubscribe")
async def unifiedpush_unsubscribe(payload: UnifiedPushUnsubscribePayload, user: dict = Depends(get_current_user)):
    db = await db_mod.get_db()
    try:
        await db.execute(
            "DELETE FROM unifiedpush_subscriptions WHERE endpoint = ? AND user_id = ?",
            ((payload.endpoint or "").strip(), user["id"]),
        )
        await db.commit()
        return {"ok": True}
    finally:
        await db.close()


@router.get("/")
async def index():
    return FileResponse("app/static/index.html")


@router.post("/api/channels/{channel_id}/upload")
async def upload_file(
    channel_id: int,
    file: UploadFile = File(...),
    content: str = Form(""),
    is_voice: bool = Form(False),
    access: dict = Depends(require_channel_access),
):
    user = access["user"]
    ctype = access["ctype"]
    members = access["members"]

    chunks = bytearray()
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        chunks.extend(chunk)
        if len(chunks) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, f"Fichier trop volumineux (max {MAX_UPLOAD_BYTES // (1024 * 1024)} Mo).")
    data = bytes(chunks)
    if not data:
        raise HTTPException(400, "Fichier vide.")

    used_bytes = await asyncio.to_thread(get_dir_size, db_mod.UPLOAD_DIR)
    if used_bytes + len(data) > MAX_STORAGE_BYTES:
        raise HTTPException(507, f"Quota de stockage atteint ({MAX_STORAGE_MB} Mo).")

    upload_mime = (file.content_type or "application/octet-stream").split(";")[0].strip().lower()
    if upload_mime in _BLOCKED_UPLOAD_MIMES or not (
        upload_mime.startswith(_ALLOWED_UPLOAD_MIME_PREFIXES) or upload_mime in _ALLOWED_UPLOAD_MIMES
    ):
        raise HTTPException(400, "Type de fichier non autorisé.")
    # C12 : les octets doivent correspondre au MIME déclaré (anti-usurpation du
    # Content-Type, qui est contrôlé par le client).
    if not _content_matches_signature(data, upload_mime):
        try:
            from ..services.metrics import incr_metric

            incr_metric("uploads_rejected_signature_total")
        except Exception:
            pass
        raise HTTPException(400, "Contenu du fichier incompatible avec le type déclaré.")

    orig_name = os.path.basename(file.filename or ("vocal.webm" if is_voice else "fichier"))
    ext = os.path.splitext(orig_name)[1][:10]
    stored_name = f"{secrets.token_hex(16)}{ext}"
    dest_path = os.path.join(db_mod.UPLOAD_DIR, stored_name)
    await asyncio.to_thread(Path(dest_path).write_bytes, data)

    mime_type = file.content_type or "application/octet-stream"
    msg_text = content.strip()

    db = await db_mod.get_db()
    try:
        cur = await db.execute("INSERT INTO messages (channel_id, user_id, content) VALUES (?, ?, ?)", (channel_id, user["id"], msg_text))
        msg_id = cur.lastrowid

        att_cur = await db.execute(
            "INSERT INTO attachments (message_id, filename, stored_name, mime_type, size, is_voice) VALUES (?, ?, ?, ?, ?, ?)",
            (msg_id, orig_name, stored_name, mime_type, len(data), 1 if is_voice else 0),
        )
        att_id = att_cur.lastrowid
        await db.commit()

        cur = await db.execute("SELECT created_at FROM messages WHERE id = ?", (msg_id,))
        created_at = (await cur.fetchone())["created_at"]
        author = await get_user_display(db, user["id"])
    finally:
        await db.close()

    message_obj = {
        "id": msg_id,
        "channel_id": channel_id,
        "user_id": user["id"],
        "username": author,
        "is_webhook": False,
        "content": msg_text,
        "created_at": created_at,
        "attachments": [{"id": att_id, "message_id": msg_id, "filename": orig_name, "mime_type": mime_type, "size": len(data), "is_voice": 1 if is_voice else 0}],
        "reactions": {},
    }
    payload = {"type": "message", "message": message_obj}
    await broadcast_channel_event(channel_id, ctype, members, payload)
    return message_obj


@router.get("/api/files/{attachment_id}")
async def download_file(attachment_id: int, user: dict = Depends(get_current_user)):
    db = await db_mod.get_db()
    try:
        cur = await db.execute(
            "SELECT a.filename, a.stored_name, a.mime_type, m.channel_id FROM attachments a JOIN messages m ON m.id = a.message_id WHERE a.id = ?",
            (attachment_id,),
        )
        att = await cur.fetchone()
        if not att:
            raise HTTPException(404, "Fichier introuvable.")
        allowed, _, _, _ = await get_channel_access(db, user["id"], att["channel_id"])
        if not allowed:
            raise HTTPException(403, "Accès refusé.")
        path = os.path.join(db_mod.UPLOAD_DIR, att["stored_name"])
        if not os.path.exists(path):
            raise HTTPException(404, "Fichier absent du disque.")
        return FileResponse(path, media_type=att["mime_type"], filename=att["filename"])
    finally:
        await db.close()

@router.get("/api/channels/{channel_id}/media")
async def list_channel_media(
    channel_id: int,
    kind: str = "all",
    limit: int = 60,
    access: dict = Depends(require_channel_access),
):
    if kind not in ("all", "images", "files", "voice"):
        raise HTTPException(400, "Filtre média invalide.")
    clamped_limit = max(1, min(limit, 120))
    where_kind = ""
    if kind == "images":
        where_kind = " AND a.is_voice = 0 AND a.mime_type LIKE 'image/%'"
    elif kind == "voice":
        where_kind = " AND a.is_voice = 1"
    elif kind == "files":
        where_kind = " AND a.is_voice = 0 AND a.mime_type NOT LIKE 'image/%'"

    db = await db_mod.get_db()
    try:
        cur = await db.execute(
            f"""
            SELECT a.id, a.message_id, a.filename, a.mime_type, a.size, a.is_voice, a.created_at,
                   COALESCE(m.webhook_name, NULLIF(u.display_name, ''), u.username) AS username
            FROM attachments a
            JOIN messages m ON m.id = a.message_id
            JOIN users u ON u.id = m.user_id
            WHERE m.channel_id = ? {where_kind}
            ORDER BY a.id DESC
            LIMIT ?
            """,
            (channel_id, clamped_limit),
        )
        return [dict(r) for r in await cur.fetchall()]
    finally:
        await db.close()

