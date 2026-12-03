from fastapi.middleware.gzip import GZipMiddleware
from io import BytesIO
from PIL import Image, ImageOps

Image.MAX_IMAGE_PIXELS = 20_000_000
from pathlib import Path
from fastapi import Request
import asyncio
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import tempfile
import zipfile
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Response, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
import httpx
from pydantic import BaseModel, field_validator

from .auth import (
    COOKIE_NAME,
    COOKIE_SECURE,
    TOKEN_TTL_DAYS,
    create_token,
    decode_token,
    get_current_user,
    hash_password,
    verify_password,
)
from .database import AVATAR_DIR, DB_PATH, UPLOAD_DIR, get_db, init_db
from .icons import ensure_pwa_icons
from .push import dispatch_web_push, ensure_vapid_keys, extract_mentions, get_vapid_public_key
from .totp import (
    consume_backup_code,
    generate_backup_codes,
    generate_totp_secret,
    get_totp_uri,
    hash_backup_code,
    render_qr_svg,
    verify_totp_step,
)
from .ws import manager

MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_MB", "25")) * 1024 * 1024
RETENTION_DAYS = max(0, int(os.getenv("RETENTION_DAYS", "0")))
VALID_STATUSES = ("online", "away", "busy", "offline")


async def _periodic_maintenance_loop():
    try:
        await asyncio.sleep(30)
        while True:
            try:
                await run_retention_and_maintenance(vacuum=False)
            except Exception:
                pass
            await asyncio.sleep(86400)
    except asyncio.CancelledError:
        pass


@asynccontextmanager
async def lifespan(_: FastAPI):
    await init_db()
    ensure_vapid_keys()
    ensure_pwa_icons()
    maint_task = asyncio.create_task(_periodic_maintenance_loop())
    try:
        yield
    finally:
        maint_task.cancel()
        try:
            await maint_task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="Conversations", version="0.6.1", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.mount("/static", StaticFiles(directory="app/static"), name="static")


# --- Modèles Pydantic ---
class AuthPayload(BaseModel):
    username: str
    password: str
    invite_code: str | None = None
    totp_code: str | None = None


class TotpVerifyPayload(BaseModel):
    code: str


class TotpDisablePayload(BaseModel):
    password: str


class SelfDeletePayload(BaseModel):
    password: str
    totp_code: str = ""


class ProfileUpdate(BaseModel):
    display_name: str = ""
    bio: str = ""
    status: str = "online"
    auto_away_minutes: int = 10
    vip_user_ids: list[int] = []
    current_password: str | None = None
    new_password: str | None = None


class ChannelCreate(BaseModel):
    name: str
    type: str = "public"
    member_ids: list[int] = []


class InviteCreate(BaseModel):
    max_uses: int = 1
    expires_hours: int = 48


class ReactionPayload(BaseModel):
    emoji: str

    @field_validator("emoji")
    @classmethod
    def validate_emoji(cls, v: str) -> str:
        cleaned = v.strip()
        if not is_valid_emoji(cleaned):
            raise ValueError("Emoji invalide.")
        return cleaned


class SettingsUpdate(BaseModel):
    jitsi_url: str


class IncomingWebhookCreate(BaseModel):
    channel_id: int
    name: str


class IncomingWebhookTrigger(BaseModel):
    text: str
    username: str | None = None


class OutgoingWebhookCreate(BaseModel):
    channel_id: int | None = None
    name: str
    target_url: str
    trigger_word: str = ""
    secret: str = ""


class MessageEdit(BaseModel):
    content: str


class ReadReceiptPayload(BaseModel):
    last_read_msg_id: int | None = None


class RoleUpdate(BaseModel):
    role: str



MAX_STORAGE_MB = int(os.getenv("MAX_STORAGE_MB", "1024"))
MAX_STORAGE_BYTES = MAX_STORAGE_MB * 1024 * 1024
_RATE_BUCKETS: dict[str, list[float]] = defaultdict(list)
_RATE_BUCKET_EXPIRY: dict[str, float] = {}
_BACKGROUND_TASKS: set[asyncio.Task] = set()


def spawn_task(coro) -> asyncio.Task:
    task = asyncio.create_task(coro)
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)
    return task


def check_rate_limit(key: str, max_calls: int, window_sec: float) -> bool:
    now = time.monotonic()
    if len(_RATE_BUCKETS) > 256:
        expired = [k for k, exp in _RATE_BUCKET_EXPIRY.items() if exp <= now]
        for k in expired:
            _RATE_BUCKETS.pop(k, None)
            _RATE_BUCKET_EXPIRY.pop(k, None)

    bucket = [t for t in _RATE_BUCKETS.get(key, ()) if now - t < window_sec]
    if len(bucket) >= max_calls:
        _RATE_BUCKETS[key] = bucket
        _RATE_BUCKET_EXPIRY[key] = now + window_sec
        return False
    bucket.append(now)
    _RATE_BUCKETS[key] = bucket
    _RATE_BUCKET_EXPIRY[key] = now + window_sec
    return True


def get_dir_size(path: str) -> int:
    total = 0
    if not os.path.exists(path):
        return 0
    for entry in os.scandir(path):
        if entry.is_file():
            total += entry.stat().st_size
    return total


def is_valid_emoji(value: str) -> bool:
    v = value.strip()
    if not v or len(v) > 8:
        return False
    # Rejette tout caractère ASCII (< 128) : bloque toute injection JS/HTML
    if any(ord(c) < 128 for c in v):
        return False
    return True


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/static/"):
        response.headers.setdefault("Cache-Control", "public, max-age=86400")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; manifest-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
        "connect-src 'self' ws: wss:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'",
    )
    return response

# --- Utilitaires ---
def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(403, "Réservé aux administrateurs.")
    return user


def parse_vip_ids(raw: str | None) -> list[int]:
    try:
        data = json.loads(raw or "[]")
        return [int(x) for x in data if isinstance(x, int) or str(x).isdigit()]
    except Exception:
        return []


def set_auth_cookie(response: Response, token: str):
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        max_age=TOKEN_TTL_DAYS * 86400,
    )


async def get_channel_access(db, user_id: int, channel_id: int):
    cur = await db.execute("SELECT id, name, type FROM channels WHERE id = ?", (channel_id,))
    chan = await cur.fetchone()
    if not chan:
        return False, None, [], None
    if chan["type"] == "public":
        return True, "public", [], chan["name"]
    cur = await db.execute(
        "SELECT user_id FROM channel_members WHERE channel_id = ?", (channel_id,)
    )
    members = [row["user_id"] for row in await cur.fetchall()]
    return (user_id in members), chan["type"], members, chan["name"]



MAX_AVATAR_BYTES = 5 * 1024 * 1024


def format_avatar_url(avatar_file: str | None) -> str:
    return f"/api/avatars/{avatar_file}" if avatar_file else ""


def _process_avatar_bytes(raw_bytes: bytes) -> bytes:
    with Image.open(BytesIO(raw_bytes)) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGBA")
        w, h = img.size
        side = min(w, h)
        left = (w - side) // 2
        top = (h - side) // 2
        cropped = img.crop((left, top, left + side, top + side))
        resized = cropped.resize((256, 256), Image.Resampling.LANCZOS)
        out = BytesIO()
        resized.save(out, format="WEBP", quality=88)
        return out.getvalue()


async def get_user_avatar_url(user_id: int) -> str:
    db = await get_db()
    try:
        cur = await db.execute("SELECT avatar FROM users WHERE id = ?", (user_id,))
        row = await cur.fetchone()
        return format_avatar_url(row["avatar"] if row else "")
    finally:
        await db.close()


async def get_user_display(db, user_id: int) -> str:
    cur = await db.execute("SELECT username, display_name FROM users WHERE id = ?", (user_id,))
    row = await cur.fetchone()
    if not row:
        return "Inconnu"
    return row["display_name"].strip() or row["username"]


async def enrich_messages(db, rows: list[dict]) -> list[dict]:
    if not rows:
        return rows
    msg_ids = [r["id"] for r in rows]
    placeholders = ",".join("?" * len(msg_ids))

    att_cur = await db.execute(
        f"SELECT id, message_id, filename, mime_type, size, is_voice FROM attachments WHERE message_id IN ({placeholders})",
        msg_ids,
    )
    att_map: dict[int, list[dict]] = {}
    for a in await att_cur.fetchall():
        att_map.setdefault(a["message_id"], []).append(dict(a))

    react_cur = await db.execute(
        f"""
        SELECT r.message_id, r.emoji, r.user_id,
               COALESCE(NULLIF(u.display_name, ''), u.username) as username
        FROM reactions r
        JOIN users u ON u.id = r.user_id
        WHERE r.message_id IN ({placeholders})
        """,
        msg_ids,
    )
    react_map: dict[int, dict[str, list[dict]]] = {}
    for r in await react_cur.fetchall():
        react_map.setdefault(r["message_id"], {}).setdefault(r["emoji"], []).append(
            {"user_id": r["user_id"], "username": r["username"]}
        )

    user_ids = sorted({r["user_id"] for r in rows if not r.get("is_webhook")})
    avatar_map: dict[int, str] = {}
    if user_ids:
        u_ph = ",".join("?" * len(user_ids))
        u_cur = await db.execute(f"SELECT id, avatar FROM users WHERE id IN ({u_ph})", user_ids)
        for u in await u_cur.fetchall():
            avatar_map[u["id"]] = format_avatar_url(u["avatar"])

    reply_ids = sorted({int(r["reply_to_id"]) for r in rows if r.get("reply_to_id")})
    reply_map: dict[int, dict] = {}
    if reply_ids:
        r_ph = ",".join("?" * len(reply_ids))
        r_cur = await db.execute(
            f"""
            SELECT m.id, m.channel_id, m.content,
                   COALESCE(m.webhook_name, NULLIF(u.display_name, ''), u.username) as username
            FROM messages m
            JOIN users u ON u.id = m.user_id
            WHERE m.id IN ({r_ph})
            """,
            reply_ids,
        )
        for p_msg in await r_cur.fetchall():
            reply_map[p_msg["id"]] = {
                "id": p_msg["id"],
                "channel_id": p_msg["channel_id"],
                "username": p_msg["username"],
                "content": p_msg["content"],
                "deleted": False,
            }

    wh_ids = sorted({int(r["webhook_id"]) for r in rows if r.get("webhook_id")})
    wh_avatar_map: dict[int, str] = {}
    if wh_ids:
        w_ph = ",".join("?" * len(wh_ids))
        w_cur = await db.execute(f"SELECT id, avatar FROM incoming_webhooks WHERE id IN ({w_ph})", wh_ids)
        for wr in await w_cur.fetchall():
            wh_avatar_map[wr["id"]] = format_avatar_url(wr["avatar"])

    legacy_wh_chans = sorted({int(r["channel_id"]) for r in rows if r.get("is_webhook") and not r.get("webhook_id")})
    wh_name_avatar_map: dict[tuple[int, str], str] = {}
    if legacy_wh_chans:
        wc_ph = ",".join("?" * len(legacy_wh_chans))
        wc_cur = await db.execute(
            f"SELECT channel_id, name, avatar FROM incoming_webhooks WHERE channel_id IN ({wc_ph}) AND avatar != ''",
            legacy_wh_chans,
        )
        for wr in await wc_cur.fetchall():
            wh_name_avatar_map[(wr["channel_id"], wr["name"])] = format_avatar_url(wr["avatar"])

    for row in rows:
        row["attachments"] = att_map.get(row["id"], [])
        row["reactions"] = react_map.get(row["id"], {})
        if row.get("is_webhook"):
            wid = row.get("webhook_id")
            if wid:
                row["avatar_url"] = wh_avatar_map.get(int(wid), "")
            else:
                row["avatar_url"] = wh_name_avatar_map.get((row["channel_id"], row.get("username", "")), "")
        else:
            row["avatar_url"] = avatar_map.get(row["user_id"], "")
        rid = row.get("reply_to_id")
        if rid:
            parent = reply_map.get(int(rid))
            if parent and parent["channel_id"] == row["channel_id"]:
                row["reply_to"] = {
                    "id": parent["id"],
                    "username": parent["username"],
                    "content": parent["content"],
                    "deleted": False,
                }
            else:
                row["reply_to"] = {"id": int(rid), "username": "", "content": "Message supprimé", "deleted": True}
        else:
            row["reply_to"] = None
    return rows


async def dispatch_outgoing_webhooks(channel_id: int, channel_name: str, username: str, content: str, msg_id: int):
    db = await get_db()
    try:
        cur = await db.execute(
            """
            SELECT target_url, trigger_word, secret
            FROM outgoing_webhooks
            WHERE enabled = 1
              AND (
                channel_id = ?
                OR (
                  channel_id IS NULL
                  AND EXISTS (SELECT 1 FROM channels WHERE id = ? AND type = 'public')
                )
              )
            """,
            (channel_id, channel_id),
        )
        hooks = [dict(r) for r in await cur.fetchall()]
    finally:
        await db.close()

    if not hooks:
        return

    body_dict = {
        "event": "message.created",
        "message_id": msg_id,
        "channel_id": channel_id,
        "channel_name": channel_name,
        "username": username,
        "text": content,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    body_bytes = json.dumps(body_dict, ensure_ascii=False).encode("utf-8")

    async with httpx.AsyncClient(timeout=5.0) as client:
        for h in hooks:
            tw = (h["trigger_word"] or "").strip()
            if tw and not content.lower().startswith(tw.lower()):
                continue
            headers = {"Content-Type": "application/json", "User-Agent": "Conversations-Webhook/1.0"}
            if h["secret"]:
                sig = hmac.new(h["secret"].encode("utf-8"), body_bytes, hashlib.sha256).hexdigest()
                headers["X-Conversations-Signature"] = f"sha256={sig}"
            try:
                await client.post(h["target_url"], content=body_bytes, headers=headers)
            except Exception:
                pass



class PushSubscriptionPayload(BaseModel):
    endpoint: str
    p256dh: str
    auth: str


class PushUnsubscribePayload(BaseModel):
    endpoint: str


@app.get("/sw.js")
async def service_worker():
    return FileResponse("app/static/sw.js", media_type="application/javascript")


@app.get("/manifest.webmanifest")
async def pwa_manifest():
    return FileResponse("app/static/manifest.webmanifest", media_type="application/manifest+json")


@app.get("/api/push/vapid-public-key")
async def vapid_public_key(user: dict = Depends(get_current_user)):
    return {"public_key": get_vapid_public_key()}


@app.post("/api/push/subscribe")
async def push_subscribe(payload: PushSubscriptionPayload, user: dict = Depends(get_current_user)):
    db = await get_db()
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


@app.post("/api/push/unsubscribe")
async def push_unsubscribe(payload: PushUnsubscribePayload, user: dict = Depends(get_current_user)):
    db = await get_db()
    try:
        await db.execute("DELETE FROM push_subscriptions WHERE endpoint = ? AND user_id = ?", (payload.endpoint, user["id"]))
        await db.commit()
        return {"ok": True}
    finally:
        await db.close()


# --- Frontend ---
@app.get("/")
async def index():
    return FileResponse("app/static/index.html")


# --- Auth & Profil ---
@app.get("/api/setup-status")
async def setup_status():
    db = await get_db()
    try:
        cur = await db.execute("SELECT COUNT(*) as c FROM users")
        return {"initialized": (await cur.fetchone())["c"] > 0}
    finally:
        await db.close()


@app.post("/api/auth/register")
async def register(payload: AuthPayload, request: Request, response: Response):
    client_ip = request.client.host if request.client else "unknown"
    if not check_rate_limit(f"register:ip:{client_ip}", 15, 60):
        raise HTTPException(429, "Trop de tentatives d'inscription. Réessaie dans une minute.")
    username = payload.username.strip()
    if not re.match(r"^[a-zA-Z0-9._-]{3,24}$", username):
        raise HTTPException(400, "Nom d'utilisateur invalide (3-24 caractères alphanumériques).")
    if len(payload.password) < 6:
        raise HTTPException(400, "Mot de passe trop court (6 caractères minimum).")

    db = await get_db()
    try:
        cur = await db.execute("SELECT COUNT(*) as c FROM users")
        is_first_user = (await cur.fetchone())["c"] == 0
        role = "admin" if is_first_user else "member"

        if not is_first_user:
            if not payload.invite_code:
                raise HTTPException(403, "Un code d'invitation est requis.")
            cur = await db.execute("SELECT * FROM invites WHERE code = ?", (payload.invite_code.strip(),))
            inv = await cur.fetchone()
            if not inv:
                raise HTTPException(403, "Invitation invalide.")
            if inv["max_uses"] > 0 and inv["uses"] >= inv["max_uses"]:
                raise HTTPException(403, "Cette invitation a atteint sa limite d'utilisation.")
            if inv["expires_at"] and datetime.now(timezone.utc) > datetime.fromisoformat(inv["expires_at"]):
                raise HTTPException(403, "Cette invitation a expiré.")

        try:
            cur = await db.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                (username, hash_password(payload.password), role),
            )
            user_id = cur.lastrowid
        except Exception:
            raise HTTPException(409, "Ce nom d'utilisateur est déjà pris.")

        if is_first_user:
            cur = await db.execute(
                "INSERT INTO channels (name, type, created_by) VALUES ('général', 'public', ?)",
                (user_id,),
            )
            await db.execute(
                "INSERT INTO channel_members (channel_id, user_id) VALUES (?, ?)",
                (cur.lastrowid, user_id),
            )
        else:
            cur_inv = await db.execute(
                "UPDATE invites SET uses = uses + 1 WHERE code = ? AND (max_uses = 0 OR uses < max_uses)",
                (payload.invite_code.strip(),),
            )
            if cur_inv.rowcount == 0:
                raise HTTPException(403, "Cette invitation a atteint sa limite d'utilisation.")
            cur = await db.execute("SELECT id FROM channels WHERE type = 'public'")
            for ch in await cur.fetchall():
                await db.execute(
                    "INSERT OR IGNORE INTO channel_members (channel_id, user_id) VALUES (?, ?)",
                    (ch["id"], user_id),
                )

        await db.commit()
        token = create_token(user_id, username, role)
        set_auth_cookie(response, token)
        return {
            "id": user_id,
            "username": username,
            "display_name": "",
            "bio": "",
            "role": role,
            "status": "online",
            "auto_away_minutes": 10,
            "vip_user_ids": [],
        }
    finally:
        await db.close()


@app.post("/api/auth/login")
async def login(payload: AuthPayload, request: Request, response: Response):
    client_ip = request.client.host if request.client else "unknown"
    uname = payload.username.strip().lower()
    if not check_rate_limit(f"login:ip:{client_ip}", 25, 60) or not check_rate_limit(f"login:user:{uname}", 10, 60):
        raise HTTPException(429, "Trop de tentatives de connexion. Réessaie dans une minute.")
    db = await get_db()
    try:
        cur = await db.execute(
            "SELECT id, username, display_name, bio, avatar, status, auto_away_minutes, vip_user_ids, totp_secret, totp_enabled, totp_backup_codes, totp_last_step, password_hash, role FROM users WHERE username = ?",
            (payload.username.strip(),),
        )
        user = await cur.fetchone()
        if not user or not verify_password(payload.password, user["password_hash"]):
            raise HTTPException(401, "Identifiants incorrects.")

        if user["totp_enabled"]:
            code_in = (payload.totp_code or "").strip()
            if not code_in:
                return {"requires_2fa": True, "username": user["username"]}
            valid_totp = False
            last_step = int(user["totp_last_step"] or 0)
            matched_step = verify_totp_step(user["totp_secret"], code_in, last_step=last_step)
            if matched_step is not None:
                upd = await db.execute(
                    "UPDATE users SET totp_last_step = ? WHERE id = ? AND totp_last_step < ?",
                    (matched_step, user["id"], matched_step),
                )
                await db.commit()
                valid_totp = upd.rowcount == 1
            if not valid_totp:
                try:
                    hashes = json.loads(user["totp_backup_codes"] or "[]")
                except Exception:
                    hashes = []
                remaining = consume_backup_code(user["id"], code_in, hashes)
                if remaining is not None:
                    await db.execute(
                        "UPDATE users SET totp_backup_codes = ? WHERE id = ?",
                        (json.dumps(remaining), user["id"]),
                    )
                    await db.commit()
                    valid_totp = True
            if not valid_totp:
                raise HTTPException(401, "Code 2FA ou code de secours invalide.")

        token = create_token(user["id"], user["username"], user["role"])
        set_auth_cookie(response, token)
        return {
            "id": user["id"],
            "username": user["username"],
            "display_name": user["display_name"],
            "bio": user["bio"],
            "avatar_url": format_avatar_url(user["avatar"]),
            "role": user["role"],
            "status": user["status"],
            "auto_away_minutes": user["auto_away_minutes"],
            "vip_user_ids": parse_vip_ids(user["vip_user_ids"]),
            "totp_enabled": bool(user["totp_enabled"]),
        }
    finally:
        await db.close()


@app.post("/api/auth/logout")
async def logout(response: Response):
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


@app.get("/api/auth/me")
async def me(user: dict = Depends(get_current_user)):
    db = await get_db()
    try:
        cur = await db.execute(
            "SELECT id, username, display_name, bio, avatar, role, status, auto_away_minutes, vip_user_ids, totp_enabled FROM users WHERE id = ?",
            (user["id"],),
        )
        row = await cur.fetchone()
        if not row:
            raise HTTPException(401, "Utilisateur introuvable.")
        data = dict(row)
        data["avatar_url"] = format_avatar_url(data.pop("avatar", ""))
        data["vip_user_ids"] = parse_vip_ids(data["vip_user_ids"])
        data["totp_enabled"] = bool(data.get("totp_enabled"))
        return data
    finally:
        await db.close()


@app.post("/api/profile/2fa/setup")
async def setup_2fa(user: dict = Depends(get_current_user)):
    secret = generate_totp_secret()
    uri = get_totp_uri(secret, user["username"])
    qr_svg = render_qr_svg(uri)
    db = await get_db()
    try:
        await db.execute(
            "UPDATE users SET totp_secret = ?, totp_enabled = 0, totp_backup_codes = '[]', totp_last_step = 0 WHERE id = ?",
            (secret, user["id"]),
        )
        await db.commit()
    finally:
        await db.close()
    return {"secret": secret, "otpauth_url": uri, "qr_svg": qr_svg}


@app.post("/api/profile/2fa/verify")
async def verify_2fa(payload: TotpVerifyPayload, user: dict = Depends(get_current_user)):
    if not check_rate_limit(f"2fa:verify:{user['id']}", 10, 60):
        raise HTTPException(429, "Trop de tentatives. Réessaie dans une minute.")
    db = await get_db()
    try:
        cur = await db.execute("SELECT totp_secret, totp_last_step FROM users WHERE id = ?", (user["id"],))
        row = await cur.fetchone()
        secret = row["totp_secret"] if row else ""
        if not secret:
            raise HTTPException(400, "Initialise d'abord le 2FA.")
        matched_step = verify_totp_step(secret, payload.code, last_step=int(row["totp_last_step"] or 0))
        if matched_step is None:
            raise HTTPException(400, "Code à 6 chiffres invalide.")

        plain_codes = generate_backup_codes(8)
        hashed_codes = [hash_backup_code(user["id"], c) for c in plain_codes]
        await db.execute(
            "UPDATE users SET totp_enabled = 1, totp_last_step = ?, totp_backup_codes = ? WHERE id = ?",
            (matched_step, json.dumps(hashed_codes), user["id"]),
        )
        await db.commit()
        await manager.broadcast_all({"type": "channels_refresh"})
        return {"ok": True, "totp_enabled": True, "backup_codes": plain_codes}
    finally:
        await db.close()


@app.post("/api/profile/2fa/disable")
async def disable_2fa(payload: TotpDisablePayload, user: dict = Depends(get_current_user)):
    db = await get_db()
    try:
        cur = await db.execute("SELECT password_hash FROM users WHERE id = ?", (user["id"],))
        row = await cur.fetchone()
        if not row or not verify_password(payload.password, row["password_hash"]):
            raise HTTPException(400, "Mot de passe incorrect.")
        await db.execute(
            "UPDATE users SET totp_secret = '', totp_enabled = 0, totp_backup_codes = '[]', totp_last_step = 0 WHERE id = ?",
            (user["id"],),
        )
        await db.commit()
        await manager.broadcast_all({"type": "channels_refresh"})
        return {"ok": True, "totp_enabled": False}
    finally:
        await db.close()



@app.post("/api/profile/avatar")
async def upload_avatar(file: UploadFile = File(...), user: dict = Depends(get_current_user)):
    if not check_rate_limit(f"avatar:user:{user['id']}", 10, 60):
        raise HTTPException(429, "Trop de changements de photo. Réessaie dans une minute.")
    chunks = bytearray()
    while True:
        chunk = await file.read(512 * 1024)
        if not chunk:
            break
        chunks.extend(chunk)
        if len(chunks) > MAX_AVATAR_BYTES:
            raise HTTPException(413, "Photo de profil trop volumineuse (max 5 Mo).")
    if not chunks:
        raise HTTPException(400, "Fichier vide.")

    try:
        webp_bytes = await asyncio.to_thread(_process_avatar_bytes, bytes(chunks))
    except Exception:
        raise HTTPException(400, "Format d'image invalide (PNG, JPG, WebP ou GIF attendu).")

    stored_name = f"{secrets.token_hex(16)}.webp"
    dest_path = os.path.join(AVATAR_DIR, stored_name)
    await asyncio.to_thread(Path(dest_path).write_bytes, webp_bytes)

    db = await get_db()
    try:
        cur = await db.execute("SELECT avatar FROM users WHERE id = ?", (user["id"],))
        row = await cur.fetchone()
        old_avatar = row["avatar"] if row else ""
        await db.execute("UPDATE users SET avatar = ? WHERE id = ?", (stored_name, user["id"]))
        await db.commit()
    finally:
        await db.close()

    if old_avatar:
        old_path = os.path.join(AVATAR_DIR, os.path.basename(old_avatar))
        if os.path.exists(old_path):
            await asyncio.to_thread(os.remove, old_path)

    await manager.broadcast_all({"type": "channels_refresh"})
    return await me(user)


@app.delete("/api/profile/avatar")
async def delete_avatar(user: dict = Depends(get_current_user)):
    db = await get_db()
    try:
        cur = await db.execute("SELECT avatar FROM users WHERE id = ?", (user["id"],))
        row = await cur.fetchone()
        old_avatar = row["avatar"] if row else ""
        await db.execute("UPDATE users SET avatar = '' WHERE id = ?", (user["id"],))
        await db.commit()
    finally:
        await db.close()

    if old_avatar:
        old_path = os.path.join(AVATAR_DIR, os.path.basename(old_avatar))
        if os.path.exists(old_path):
            await asyncio.to_thread(os.remove, old_path)

    await manager.broadcast_all({"type": "channels_refresh"})
    return await me(user)


@app.get("/api/avatars/{filename}")
async def get_avatar(filename: str, user: dict = Depends(get_current_user)):
    safe_name = os.path.basename(filename)
    if safe_name != filename or not re.match(r"^[a-f0-9]{32}\.webp$", safe_name):
        raise HTTPException(404, "Avatar introuvable.")
    file_path = os.path.join(AVATAR_DIR, safe_name)
    if not os.path.isfile(file_path):
        raise HTTPException(404, "Avatar introuvable.")
    return FileResponse(file_path, media_type="image/webp", headers={"Cache-Control": "public, max-age=3600"})


@app.patch("/api/profile")
async def update_profile(payload: ProfileUpdate, user: dict = Depends(get_current_user)):
    display_name = payload.display_name.strip()[:40]
    bio = payload.bio.strip()[:200]
    status_val = payload.status if payload.status in VALID_STATUSES else "online"
    auto_away = max(0, min(240, int(payload.auto_away_minutes)))
    vip_ids = sorted(set(int(i) for i in payload.vip_user_ids if i != user["id"]))
    vip_json = json.dumps(vip_ids)

    db = await get_db()
    try:
        if payload.new_password:
            if len(payload.new_password) < 6:
                raise HTTPException(400, "Nouveau mot de passe trop court (6 caractères minimum).")
            cur = await db.execute("SELECT password_hash FROM users WHERE id = ?", (user["id"],))
            row = await cur.fetchone()
            if not payload.current_password or not verify_password(payload.current_password, row["password_hash"]):
                raise HTTPException(400, "Mot de passe actuel incorrect.")
            await db.execute(
                """
                UPDATE users
                SET display_name = ?, bio = ?, status = ?, auto_away_minutes = ?, vip_user_ids = ?, password_hash = ?
                WHERE id = ?
                """,
                (display_name, bio, status_val, auto_away, vip_json, hash_password(payload.new_password), user["id"]),
            )
        else:
            await db.execute(
                """
                UPDATE users
                SET display_name = ?, bio = ?, status = ?, auto_away_minutes = ?, vip_user_ids = ?
                WHERE id = ?
                """,
                (display_name, bio, status_val, auto_away, vip_json, user["id"]),
            )
        await db.commit()
    finally:
        await db.close()

    await manager.set_pref_status(user["id"], status_val)
    await manager.broadcast_all({"type": "channels_refresh"})
    return {
        "id": user["id"],
        "username": user["username"],
        "display_name": display_name,
        "bio": bio,
        "role": user["role"],
        "status": status_val,
        "auto_away_minutes": auto_away,
        "vip_user_ids": vip_ids,
    }


# --- Paramètres & Jitsi ---
@app.get("/api/settings")
async def get_settings(user: dict = Depends(get_current_user)):
    db = await get_db()
    try:
        cur = await db.execute("SELECT key, value FROM settings")
        return {r["key"]: r["value"] for r in await cur.fetchall()}
    finally:
        await db.close()


@app.put("/api/admin/settings")
async def update_settings(payload: SettingsUpdate, user: dict = Depends(require_admin)):
    url = payload.jitsi_url.strip().rstrip("/")
    if url and not re.match(r"^https?://", url):
        raise HTTPException(400, "L'URL Jitsi doit commencer par http:// ou https://")
    db = await get_db()
    try:
        await db.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES ('jitsi_url', ?)",
            (url or "https://meet.jit.si",),
        )
        await db.commit()
        return {"jitsi_url": url or "https://meet.jit.si"}
    finally:
        await db.close()


@app.post("/api/channels/{channel_id}/jitsi")
async def start_jitsi(channel_id: int, user: dict = Depends(get_current_user)):
    db = await get_db()
    try:
        allowed, ctype, members, cname = await get_channel_access(db, user["id"], channel_id)
        if not allowed:
            raise HTTPException(403, "Accès refusé à ce canal.")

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


# --- Utilisateurs & Modération ---
@app.get("/api/users")
async def list_users(user: dict = Depends(get_current_user)):
    db = await get_db()
    try:
        cur = await db.execute("SELECT id, username, display_name, bio, avatar, role, totp_enabled FROM users ORDER BY username ASC")
        return [
            {
                "id": r["id"],
                "username": r["username"],
                "display_name": r["display_name"] or r["username"],
                "bio": r["bio"],
                "avatar_url": format_avatar_url(r["avatar"]),
                "role": r["role"],
                "totp_enabled": bool(r["totp_enabled"]),
                "effective_status": manager.get_effective_status(r["id"]),
            }
            for r in await cur.fetchall()
        ]
    finally:
        await db.close()


@app.patch("/api/admin/users/{target_id}/role")
async def update_user_role(target_id: int, payload: RoleUpdate, user: dict = Depends(require_admin)):
    if payload.role not in ("admin", "member"):
        raise HTTPException(400, "Rôle invalide.")
    if target_id == user["id"] and payload.role != "admin":
        raise HTTPException(400, "Tu ne peux pas te retirer tes propres droits admin.")

    db = await get_db()
    try:
        await db.execute("UPDATE users SET role = ? WHERE id = ?", (payload.role, target_id))
        await db.commit()
        await manager.broadcast_all({"type": "channels_refresh"})
        return {"ok": True}
    finally:
        await db.close()

@app.delete("/api/admin/users/{target_id}/2fa")
async def admin_reset_user_2fa(target_id: int, user: dict = Depends(require_admin)):
    db = await get_db()
    try:
        cur = await db.execute("SELECT id FROM users WHERE id = ?", (target_id,))
        if not await cur.fetchone():
            raise HTTPException(404, "Utilisateur introuvable.")
        await db.execute(
            "UPDATE users SET totp_secret = '', totp_enabled = 0, totp_backup_codes = '[]', totp_last_step = 0 WHERE id = ?",
            (target_id,),
        )
        await db.commit()
        await manager.broadcast_all({"type": "channels_refresh"})
        return {"ok": True}
    finally:
        await db.close()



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
        old_path = os.path.join(AVATAR_DIR, os.path.basename(old_avatar))
        if os.path.isfile(old_path):
            await asyncio.to_thread(os.remove, old_path)
    for fname in stored_files:
        fpath = os.path.join(UPLOAD_DIR, os.path.basename(fname))
        if os.path.isfile(fpath):
            try:
                await asyncio.to_thread(os.remove, fpath)
            except OSError:
                pass


def _build_gdpr_zip(
    zip_path: str,
    profile_data: dict,
    channels_data: list[dict],
    messages_data: list[dict],
    dm_messages_data: list[dict],
    reactions_data: list[dict],
    attachments_data: list[dict],
) -> None:
    exported_at = datetime.now(timezone.utc).isoformat()
    readme = (
        f"Export personnel RGPD — Conversations\n"
        f"Utilisateur : {profile_data['username']} (ID #{profile_data['id']})\n"
        f"Date d'export (UTC) : {exported_at}\n\n"
        f"Contenu de l'archive :\n"
        f"- profile.json : informations de profil et paramètres\n"
        f"- channels.json : canaux accessibles ({len(channels_data)})\n"
        f"- messages.json : messages publiés par le compte ({len(messages_data)})\n"
        f"- dm_messages.json : historique des messages directs ({len(dm_messages_data)})\n"
        f"- reactions.json : réactions ajoutées ({len(reactions_data)})\n"
        f"- attachments/ : pièces jointes et notes vocales envoyées ({len(attachments_data)})\n"
    )
    clean_attachments = []
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("README.txt", readme)
        zf.writestr("profile.json", json.dumps(profile_data, ensure_ascii=False, indent=2))
        zf.writestr("channels.json", json.dumps(channels_data, ensure_ascii=False, indent=2))
        zf.writestr("messages.json", json.dumps(messages_data, ensure_ascii=False, indent=2))
        zf.writestr("dm_messages.json", json.dumps(dm_messages_data, ensure_ascii=False, indent=2))
        zf.writestr("reactions.json", json.dumps(reactions_data, ensure_ascii=False, indent=2))

        avatar_file = profile_data.get("avatar") or ""
        if avatar_file:
            av_path = os.path.join(AVATAR_DIR, os.path.basename(avatar_file))
            if os.path.isfile(av_path):
                zf.write(av_path, arcname=f"avatar/{os.path.basename(avatar_file)}")

        for att in attachments_data:
            stored = os.path.basename(att.get("stored_name") or "")
            safe_orig = re.sub(r"[^a-zA-Z0-9._-]", "_", os.path.basename(att.get("filename") or "fichier"))
            arcname = f"attachments/{att['id']}_{safe_orig}"
            src_path = os.path.join(UPLOAD_DIR, stored) if stored else ""
            included = False
            if src_path and os.path.isfile(src_path):
                zf.write(src_path, arcname=arcname)
                included = True
            clean_attachments.append({
                "id": att["id"],
                "message_id": att["message_id"],
                "filename": att["filename"],
                "mime_type": att["mime_type"],
                "size": att["size"],
                "is_voice": bool(att["is_voice"]),
                "created_at": att["created_at"],
                "archive_path": arcname if included else None,
            })
        zf.writestr("attachments.json", json.dumps(clean_attachments, ensure_ascii=False, indent=2))


@app.get("/api/profile/export")
async def export_personal_data(background_tasks: BackgroundTasks, user: dict = Depends(get_current_user)):
    if not check_rate_limit(f"gdpr-export:user:{user['id']}", 3, 600):
        raise HTTPException(429, "Trop d'exports demandés. Réessaie dans quelques minutes.")

    db = await get_db()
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


@app.post("/api/profile/delete")
async def delete_own_account(
    payload: SelfDeletePayload,
    response: Response,
    user: dict = Depends(get_current_user),
):
    if not check_rate_limit(f"self-delete:user:{user['id']}", 5, 300):
        raise HTTPException(429, "Trop de tentatives. Réessaie dans 5 minutes.")

    db = await get_db()
    try:
        cur = await db.execute(
            "SELECT password_hash, role, totp_enabled, totp_secret FROM users WHERE id = ?",
            (user["id"],),
        )
        row = await cur.fetchone()
        if not row:
            raise HTTPException(404, "Utilisateur introuvable.")
        if not verify_password(payload.password, row["password_hash"]):
            raise HTTPException(401, "Mot de passe incorrect.")
        if row["totp_enabled"]:
            if not payload.totp_code or verify_totp_step(row["totp_secret"], payload.totp_code) is None:
                raise HTTPException(401, "Code 2FA invalide ou requis.")

        if row["role"] == "admin":
            adm_cur = await db.execute("SELECT COUNT(*) AS c FROM users WHERE role = 'admin' AND id != ?", (user["id"],))
            if int((await adm_cur.fetchone())["c"]) == 0:
                raise HTTPException(400, "Impossible de supprimer le dernier administrateur de l'instance.")

        old_avatar, stored_files = await _delete_user_account_db(db, user["id"])
    finally:
        await db.close()

    await _cleanup_deleted_user_files(old_avatar, stored_files)
    for ws in list(manager.active.get(user["id"], [])):
        try:
            await ws.close(code=1008)
        except Exception:
            pass
    response.delete_cookie(COOKIE_NAME)
    await manager.broadcast_all({"type": "channels_refresh"})
    return {"ok": True}


@app.delete("/api/admin/users/{target_id}")
async def delete_user(target_id: int, user: dict = Depends(require_admin)):
    if target_id == user["id"]:
        raise HTTPException(400, "Tu ne peux pas supprimer ton propre compte depuis l'administration.")
    db = await get_db()
    try:
        old_avatar, stored_files = await _delete_user_account_db(db, target_id)
    finally:
        await db.close()

    await _cleanup_deleted_user_files(old_avatar, stored_files)
    for ws in list(manager.active.get(target_id, [])):
        try:
            await ws.close(code=1008)
        except Exception:
            pass
    await manager.broadcast_all({"type": "channels_refresh"})
    return {"ok": True}


# --- Canaux & DM ---
@app.get("/api/channels")
async def list_channels(user: dict = Depends(get_current_user)):
    db = await get_db()
    try:
        cur = await db.execute(
            """
            SELECT DISTINCT c.id, c.name, c.type,
                   (
                     SELECT COUNT(*)
                     FROM messages m
                     WHERE m.channel_id = c.id
                       AND m.user_id != ?
                       AND m.id > COALESCE(
                         (SELECT cr.last_read_msg_id FROM channel_reads cr WHERE cr.user_id = ? AND cr.channel_id = c.id),
                         0
                       )
                   ) AS unread_count
            FROM channels c
            LEFT JOIN channel_members cm ON c.id = cm.channel_id
            WHERE c.type = 'public' OR cm.user_id = ?
            ORDER BY c.type DESC, c.name ASC
            """,
            (user["id"], user["id"], user["id"]),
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


@app.post("/api/channels/{channel_id}/read")
async def mark_channel_read(
    channel_id: int,
    payload: ReadReceiptPayload | None = None,
    user: dict = Depends(get_current_user),
):
    db = await get_db()
    try:
        allowed, _, _, _ = await get_channel_access(db, user["id"], channel_id)
        if not allowed:
            raise HTTPException(403, "Accès refusé à ce canal.")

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


@app.post("/api/channels")
async def create_channel(payload: ChannelCreate, user: dict = Depends(get_current_user)):
    name = re.sub(r"[^a-zA-Z0-9À-ÿ_-]", "-", payload.name.strip().lower()).strip("-")
    if not name or len(name) > 32:
        raise HTTPException(400, "Nom de canal invalide.")
    if payload.type not in ("public", "private"):
        raise HTTPException(400, "Type de canal invalide.")

    db = await get_db()
    try:
        cur = await db.execute(
            "INSERT INTO channels (name, type, created_by) VALUES (?, ?, ?)",
            (name, payload.type, user["id"]),
        )
        channel_id = cur.lastrowid
        member_ids = set(payload.member_ids) | {user["id"]}
        for uid in member_ids:
            await db.execute(
                "INSERT OR IGNORE INTO channel_members (channel_id, user_id) VALUES (?, ?)",
                (channel_id, uid),
            )
        await db.commit()

        event = {"type": "channel_created", "channel": {"id": channel_id, "name": name, "type": payload.type}}
        if payload.type == "public":
            await manager.broadcast_all(event)
        else:
            await manager.send_to_users(list(member_ids), event)
        return {"id": channel_id, "name": name, "type": payload.type}
    finally:
        await db.close()


@app.delete("/api/channels/{channel_id}")
async def delete_channel(channel_id: int, user: dict = Depends(require_admin)):
    db = await get_db()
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

        await db.execute("DELETE FROM channels WHERE id = ?", (channel_id,))
        await db.commit()
    finally:
        await db.close()

    for fname in files:
        try:
            os.remove(os.path.join(UPLOAD_DIR, fname))
        except OSError:
            pass

    await manager.broadcast_all({"type": "channels_refresh"})
    return {"ok": True}


@app.post("/api/dm/{target_user_id}")
async def get_or_create_dm(target_user_id: int, user: dict = Depends(get_current_user)):
    is_self = target_user_id == user["id"]
    db = await get_db()
    try:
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
                WHERE c.type = 'dm'
                  AND (SELECT COUNT(*) FROM channel_members WHERE channel_id = c.id) = 1
                LIMIT 1
                """,
                (user["id"],),
            )
        else:
            cur = await db.execute(
                """
                SELECT c.id FROM channels c
                JOIN channel_members cm1 ON c.id = cm1.channel_id AND cm1.user_id = ?
                JOIN channel_members cm2 ON c.id = cm2.channel_id AND cm2.user_id = ?
                WHERE c.type = 'dm'
                LIMIT 1
                """,
                (user["id"], target_user_id),
            )
        existing = await cur.fetchone()
        if existing:
            return {"id": existing["id"], "name": dm_label, "type": "dm", "dm_user_id": target["id"]}

        cur = await db.execute(
            "INSERT INTO channels (name, type, created_by) VALUES (?, 'dm', ?)",
            (f"dm-{min(user['id'], target_user_id)}-{max(user['id'], target_user_id)}", user["id"]),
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
        return {"id": channel_id, "name": dm_label, "type": "dm", "dm_user_id": target["id"]}
    finally:
        await db.close()


@app.get("/api/sync")
async def sync_messages(
    after_id: int = 0,
    limit: int = 100,
    user: dict = Depends(get_current_user),
):
    if after_id < 0:
        raise HTTPException(400, "Paramètre after_id invalide.")
    clamped_limit = max(1, min(limit, 200))

    db = await get_db()
    try:
        c_cur = await db.execute(
            """
            SELECT c.id FROM channels c
            LEFT JOIN channel_members cm ON cm.channel_id = c.id AND cm.user_id = ?
            WHERE c.type = 'public' OR cm.user_id IS NOT NULL
            """,
            (user["id"],),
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


# --- Messages & Modération ---
@app.get("/api/channels/{channel_id}/messages")
async def get_messages(
    channel_id: int,
    response: Response,
    limit: int = 50,
    before_id: int | None = None,
    user: dict = Depends(get_current_user),
):
    clamped_limit = max(1, min(limit, 100))
    db = await get_db()
    try:
        allowed, _, _, _ = await get_channel_access(db, user["id"], channel_id)
        if not allowed:
            raise HTTPException(403, "Accès refusé à ce canal.")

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


@app.patch("/api/messages/{message_id}")
async def edit_message(message_id: int, payload: MessageEdit, user: dict = Depends(get_current_user)):
    new_content = payload.content.strip()
    if not new_content or len(new_content) > 4000:
        raise HTTPException(400, "Contenu invalide (1 à 4000 caractères).")

    db = await get_db()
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

@app.get("/api/channels/{channel_id}/pins")
async def list_pinned_messages(channel_id: int, user: dict = Depends(get_current_user)):
    db = await get_db()
    try:
        allowed, _, _, _ = await get_channel_access(db, user["id"], channel_id)
        if not allowed:
            raise HTTPException(403, "Accès refusé à ce canal.")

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


@app.post("/api/messages/{message_id}/pin")
async def toggle_pin_message(message_id: int, user: dict = Depends(get_current_user)):
    if not check_rate_limit(f"pin:user:{user['id']}", 5, 60):
        raise HTTPException(429, "Trop d'actions d'épinglage. Réessaie dans une minute.")

    db = await get_db()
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



@app.delete("/api/messages/{message_id}")
async def delete_message(message_id: int, user: dict = Depends(get_current_user)):
    db = await get_db()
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
            os.remove(os.path.join(UPLOAD_DIR, fname))
        except OSError:
            pass

    event = {"type": "message_deleted", "channel_id": msg["channel_id"], "message_id": message_id}
    if ctype == "public":
        await manager.broadcast_all(event)
    else:
        await manager.send_to_users(members, event)
    return {"ok": True}


# --- Backup ---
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
    for folder, allowed in ((UPLOAD_DIR, valid_uploads), (AVATAR_DIR, valid_avatars)):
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

    db = await get_db()
    try:
        if days > 0:
            cutoff_modifier = f"-{days} days"
            cur = await db.execute(
                "DELETE FROM messages WHERE created_at < datetime('now', ?)",
                (cutoff_modifier,),
            )
            deleted_messages = max(0, cur.rowcount or 0)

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
    if vacuum and os.path.exists(DB_PATH):
        await asyncio.to_thread(_run_sqlite_vacuum, DB_PATH)

    db_size = os.path.getsize(DB_PATH) if os.path.exists(DB_PATH) else 0
    return {
        "ok": True,
        "retention_days": days,
        "deleted_messages": deleted_messages,
        "deleted_orphan_files": deleted_orphans,
        "vacuumed": vacuum,
        "db_size_bytes": db_size,
    }


@app.get("/api/admin/backup")
async def download_backup(background_tasks: BackgroundTasks, user: dict = Depends(require_admin)):
    fd, tmp_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    await asyncio.to_thread(_run_sqlite_backup, DB_PATH, tmp_path)
    background_tasks.add_task(os.remove, tmp_path)
    return FileResponse(tmp_path, media_type="application/octet-stream", filename=f"conversations-backup-{datetime.now().strftime('%Y%m%d_%H%M')}.db")


@app.post("/api/admin/maintenance")
async def trigger_admin_maintenance(user: dict = Depends(require_admin)):
    return await run_retention_and_maintenance(vacuum=True)


# --- Upload fichiers & Vocaux ---
@app.post("/api/channels/{channel_id}/upload")
async def upload_file(
    channel_id: int,
    file: UploadFile = File(...),
    content: str = Form(""),
    is_voice: bool = Form(False),
    user: dict = Depends(get_current_user),
):
    db = await get_db()
    try:
        allowed, ctype, members, _ = await get_channel_access(db, user["id"], channel_id)
        if not allowed:
            raise HTTPException(403, "Accès refusé à ce canal.")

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

        used_bytes = await asyncio.to_thread(get_dir_size, UPLOAD_DIR)
        if used_bytes + len(data) > MAX_STORAGE_BYTES:
            raise HTTPException(507, f"Quota de stockage atteint ({MAX_STORAGE_MB} Mo).")

        orig_name = os.path.basename(file.filename or ("vocal.webm" if is_voice else "fichier"))
        ext = os.path.splitext(orig_name)[1][:10]
        stored_name = f"{secrets.token_hex(16)}{ext}"
        dest_path = os.path.join(UPLOAD_DIR, stored_name)
        await asyncio.to_thread(Path(dest_path).write_bytes, data)

        mime_type = file.content_type or "application/octet-stream"
        msg_text = content.strip()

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
        if ctype == "public":
            await manager.broadcast_all(payload)
        else:
            await manager.send_to_users(members, payload)
        return message_obj
    finally:
        await db.close()


@app.get("/api/files/{attachment_id}")
async def download_file(attachment_id: int, user: dict = Depends(get_current_user)):
    db = await get_db()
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
        path = os.path.join(UPLOAD_DIR, att["stored_name"])
        if not os.path.exists(path):
            raise HTTPException(404, "Fichier absent du disque.")
        return FileResponse(path, media_type=att["mime_type"], filename=att["filename"])
    finally:
        await db.close()


# --- Réactions ---
@app.post("/api/messages/{message_id}/reactions")
async def toggle_reaction(message_id: int, payload: ReactionPayload, user: dict = Depends(get_current_user)):
    emoji = payload.emoji.strip()
    if not emoji or len(emoji) > 16:
        raise HTTPException(400, "Emoji invalide.")

    db = await get_db()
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


# --- Recherche FTS5 ---
@app.get("/api/search")
async def search_messages(
    q: str,
    response: Response,
    channel_id: int | None = None,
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

    db = await get_db()
    try:
        params: list = [user["id"], fts_query]
        chan_filter = ""
        if channel_id is not None and channel_id > 0:
            chan_filter = " AND m.channel_id = ?"
            params.append(channel_id)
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
            LEFT JOIN channel_members cm ON cm.channel_id = c.id AND cm.user_id = ?
            WHERE messages_fts MATCH ?
              AND (c.type = 'public' OR cm.user_id IS NOT NULL)
              {chan_filter}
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


# --- Webhooks Entrants ---
def _remove_avatar_file(filename: str) -> None:
    if not filename:
        return
    path = os.path.join(AVATAR_DIR, os.path.basename(filename))
    try:
        if os.path.isfile(path):
            os.remove(path)
    except OSError:
        pass


@app.get("/api/admin/webhooks/incoming")
async def list_incoming_webhooks(user: dict = Depends(require_admin)):
    db = await get_db()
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


@app.post("/api/admin/webhooks/incoming")
async def create_incoming_webhook(payload: IncomingWebhookCreate, user: dict = Depends(require_admin)):
    name = payload.name.strip()[:40]
    if not name:
        raise HTTPException(400, "Nom requis.")
    token = secrets.token_urlsafe(24)
    db = await get_db()
    try:
        cur = await db.execute("INSERT INTO incoming_webhooks (channel_id, name, token, created_by) VALUES (?, ?, ?, ?)", (payload.channel_id, name, token, user["id"]))
        await db.commit()
        return {"id": cur.lastrowid, "name": name, "token": token, "channel_id": payload.channel_id, "avatar_url": ""}
    finally:
        await db.close()


@app.post("/api/admin/webhooks/incoming/{webhook_id}/avatar")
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

    db = await get_db()
    try:
        cur = await db.execute("SELECT id, avatar FROM incoming_webhooks WHERE id = ?", (webhook_id,))
        hook = await cur.fetchone()
        if not hook:
            raise HTTPException(404, "Webhook introuvable.")

        stored_name = f"{secrets.token_hex(16)}.webp"
        os.makedirs(AVATAR_DIR, exist_ok=True)
        await asyncio.to_thread(Path(os.path.join(AVATAR_DIR, stored_name)).write_bytes, webp_bytes)

        await db.execute("UPDATE incoming_webhooks SET avatar = ? WHERE id = ?", (stored_name, webhook_id))
        await db.commit()
        _remove_avatar_file(hook["avatar"])
        return {"ok": True, "avatar_url": format_avatar_url(stored_name)}
    finally:
        await db.close()


@app.delete("/api/admin/webhooks/incoming/{webhook_id}/avatar")
async def delete_incoming_webhook_avatar(webhook_id: int, user: dict = Depends(require_admin)):
    db = await get_db()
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


@app.delete("/api/admin/webhooks/incoming/{webhook_id}")
async def delete_incoming_webhook(webhook_id: int, user: dict = Depends(require_admin)):
    db = await get_db()
    try:
        cur = await db.execute("SELECT avatar FROM incoming_webhooks WHERE id = ?", (webhook_id,))
        hook = await cur.fetchone()
        await db.execute("DELETE FROM incoming_webhooks WHERE id = ?", (webhook_id,))
        await db.commit()
        if hook:
            _remove_avatar_file(hook["avatar"])
        return {"ok": True}
    finally:
        await db.close()


def _extract_webhook_payload(data: object) -> tuple[str, str | None, bool]:
    """Retourne (content, custom_username, strict_length) depuis divers formats de webhooks."""
    if isinstance(data, dict):
        custom_user = str(data.get("username") or "").strip() or None

        # 1. Format natif Conversations / Slack / Mattermost
        if "text" in data and isinstance(data["text"], str):
            return data["text"].strip(), custom_user, True

        # 2. Format Maintenant (objet alert)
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

        # 3. Format Discord
        if "content" in data and isinstance(data["content"], str):
            return data["content"].strip()[:4000], custom_user, False

        # 4. Format générique (Gotify, Uptime Kuma, n8n...)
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

        # 5. Format Alertmanager / Grafana (liste alerts)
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

        # 6. Repli JSON générique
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


@app.post("/api/webhooks/in/{token}")
async def trigger_incoming_webhook(token: str, request: Request):
    raw_body = await request.body()
    if len(raw_body) > 65536:
        raise HTTPException(413, "Payload webhook trop volumineux (max 64 Ko).")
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

    db = await get_db()
    try:
        cur = await db.execute(
            "SELECT w.id, w.channel_id, w.name, w.avatar, w.created_by, c.type FROM incoming_webhooks w JOIN channels c ON c.id = w.channel_id WHERE w.token = ?",
            (token,),
        )
        hook = await cur.fetchone()
        if not hook:
            raise HTTPException(404, "Webhook introuvable.")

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
    if hook["type"] == "public":
        await manager.broadcast_all(ws_payload)
    else:
        await manager.send_to_users(members, ws_payload)
    return {"ok": True, "message_id": msg_id}


# --- Webhooks Sortants ---
@app.get("/api/admin/webhooks/outgoing")
async def list_outgoing_webhooks(user: dict = Depends(require_admin)):
    db = await get_db()
    try:
        cur = await db.execute(
            "SELECT w.id, w.name, w.channel_id, COALESCE(c.name, 'Tous les canaux') as channel_name, w.target_url, w.trigger_word, w.secret, w.enabled, w.created_at FROM outgoing_webhooks w LEFT JOIN channels c ON c.id = w.channel_id ORDER BY w.id DESC"
        )
        return [dict(r) for r in await cur.fetchall()]
    finally:
        await db.close()


@app.post("/api/admin/webhooks/outgoing")
async def create_outgoing_webhook(payload: OutgoingWebhookCreate, user: dict = Depends(require_admin)):
    name = payload.name.strip()[:40]
    url = payload.target_url.strip()
    if not name or not re.match(r"^https?://", url):
        raise HTTPException(400, "Nom et URL cible (http/https) requis.")
    db = await get_db()
    try:
        cur = await db.execute(
            "INSERT INTO outgoing_webhooks (channel_id, name, target_url, trigger_word, secret) VALUES (?, ?, ?, ?, ?)",
            (payload.channel_id, name, url, payload.trigger_word.strip(), payload.secret.strip()),
        )
        await db.commit()
        return {"id": cur.lastrowid, "name": name}
    finally:
        await db.close()


@app.delete("/api/admin/webhooks/outgoing/{webhook_id}")
async def delete_outgoing_webhook(webhook_id: int, user: dict = Depends(require_admin)):
    db = await get_db()
    try:
        await db.execute("DELETE FROM outgoing_webhooks WHERE id = ?", (webhook_id,))
        await db.commit()
        return {"ok": True}
    finally:
        await db.close()


# --- Invitations ---
@app.get("/api/invites")
async def list_invites(user: dict = Depends(require_admin)):
    db = await get_db()
    try:
        cur = await db.execute("SELECT code, max_uses, uses, expires_at, created_at FROM invites ORDER BY created_at DESC")
        return [dict(r) for r in await cur.fetchall()]
    finally:
        await db.close()


@app.post("/api/invites")
async def create_invite(payload: InviteCreate, user: dict = Depends(require_admin)):
    code = secrets.token_urlsafe(8)
    expires_at = (datetime.now(timezone.utc) + timedelta(hours=payload.expires_hours)).isoformat() if payload.expires_hours > 0 else None
    db = await get_db()
    try:
        await db.execute("INSERT INTO invites (code, created_by, max_uses, expires_at) VALUES (?, ?, ?, ?)", (code, user["id"], max(0, payload.max_uses), expires_at))
        await db.commit()
        return {"code": code, "max_uses": payload.max_uses, "expires_at": expires_at}
    finally:
        await db.close()


@app.delete("/api/invites/{code}")
async def delete_invite(code: str, user: dict = Depends(require_admin)):
    db = await get_db()
    try:
        await db.execute("DELETE FROM invites WHERE code = ?", (code,))
        await db.commit()
        return {"ok": True}
    finally:
        await db.close()


# --- WebSocket Temps Réel ---
@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    token = ws.cookies.get(COOKIE_NAME)
    user = decode_token(token) if token else None
    if not user:
        await ws.close(code=1008)
        return

    db = await get_db()
    try:
        cur = await db.execute("SELECT status FROM users WHERE id = ?", (user["id"],))
        row = await cur.fetchone()
        if not row:
            await ws.close(code=1008)
            return
        pref_status = row["status"]
    finally:
        await db.close()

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

                db = await get_db()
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
                db = await get_db()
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
