import asyncio
import ipaddress
import socket
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import hmac
from io import BytesIO
import json
import os
import re
import sqlite3
import time
import warnings
import zipfile
from urllib.parse import urlparse

from fastapi import Depends, HTTPException, Response
import httpx
from PIL import Image, ImageOps

from .. import database as db_mod
from ..auth import COOKIE_NAME, COOKIE_SECURE, TOKEN_TTL_DAYS, get_current_user
from ..ws import manager

Image.MAX_IMAGE_PIXELS = 12_000_000  # M3 : 12 MP max (une image 5 Mo compressée peut décompresser des centaines de Mo)
warnings.simplefilter("error", Image.DecompressionBombWarning)  # 12→24 MP : erreur au lieu d'un simple avertissement

MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_MB", "25")) * 1024 * 1024
RETENTION_DAYS = max(0, int(os.getenv("RETENTION_DAYS", "0")))
VALID_STATUSES = ("online", "away", "busy", "offline")
MAX_STORAGE_MB = int(os.getenv("MAX_STORAGE_MB", "1024"))
MAX_STORAGE_BYTES = MAX_STORAGE_MB * 1024 * 1024
MAX_AVATAR_BYTES = 5 * 1024 * 1024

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
        # B6 : compteur de refus, exposé sous conversations_rate_limit_hits_total.
        try:
            from .metrics import incr_metric

            incr_metric("rate_limit_hits_total")
        except Exception:
            pass
        return False
    bucket.append(now)
    _RATE_BUCKETS[key] = bucket
    _RATE_BUCKET_EXPIRY[key] = now + window_sec
    return True


def record_rate_event(key: str, window_sec: float) -> int:
    """Enregistre un événement (ex. échec de connexion) et renvoie le total courant."""
    now = time.monotonic()
    bucket = [t for t in _RATE_BUCKETS.get(key, ()) if now - t < window_sec]
    bucket.append(now)
    _RATE_BUCKETS[key] = bucket
    _RATE_BUCKET_EXPIRY[key] = now + window_sec
    return len(bucket)


def clear_rate_key(key: str) -> None:
    _RATE_BUCKETS.pop(key, None)
    _RATE_BUCKET_EXPIRY.pop(key, None)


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
    if any(ord(c) < 128 for c in v):
        return False
    return True


def is_admin_2fa_required() -> bool:
    return os.getenv("REQUIRE_ADMIN_2FA", "false").strip().lower() in ("1", "true", "yes", "on")


def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(403, "Réservé aux administrateurs.")
    if is_admin_2fa_required() and not user.get("totp_enabled"):
        raise HTTPException(403, "L'authentification 2FA (TOTP) est obligatoire pour les administrateurs.")
    return user


async def log_audit_event(
    db,
    actor_id: int | None,
    actor_username: str,
    action: str,
    target_type: str = "",
    target_id: str | int = "",
    details: str = "",
    ip_address: str = "",
) -> None:
    try:
        await db.execute(
            """
            INSERT INTO audit_logs (actor_id, actor_username, action, target_type, target_id, details, ip_address)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                actor_id,
                (actor_username or "system")[:64],
                action[:80],
                target_type[:40],
                str(target_id)[:64],
                details[:300],
                ip_address[:64],
            ),
        )
    except Exception:
        pass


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


def is_space_creation_allowed() -> bool:
    return os.getenv("ALLOW_SPACE_CREATION", "false").strip().lower() in ("1", "true", "yes", "on")


async def get_space_role(db, user_id: int, space_id: int) -> str | None:
    cur = await db.execute(
        "SELECT role FROM space_members WHERE space_id = ? AND user_id = ?",
        (space_id, user_id),
    )
    row = await cur.fetchone()
    return row["role"] if row else None


async def require_space_member(space_id: int, user: dict = Depends(get_current_user)) -> dict:
    db = await db_mod.get_db()
    try:
        role = await get_space_role(db, user["id"], space_id)
    finally:
        await db.close()
    if not role:
        raise HTTPException(403, "Accès refusé à cet espace.")
    return {"user": user, "space_id": space_id, "space_role": role}


async def require_space_admin(space_id: int, user: dict = Depends(get_current_user)) -> dict:
    db = await db_mod.get_db()
    try:
        role = await get_space_role(db, user["id"], space_id)
    finally:
        await db.close()
    if user["role"] != "admin" and role not in ("owner", "admin"):
        raise HTTPException(403, "Réservé aux administrateurs de cet espace.")
    return {"user": user, "space_id": space_id, "space_role": role or "admin"}


async def get_channel_access(db, user_id: int, channel_id: int):
    cur = await db.execute("SELECT id, name, type, space_id FROM channels WHERE id = ?", (channel_id,))
    chan = await cur.fetchone()
    if not chan:
        return False, None, [], None
    space_role = await get_space_role(db, user_id, chan["space_id"])
    if not space_role:
        return False, None, [], None
    if chan["type"] == "public":
        return True, "public", [], chan["name"]
    cur = await db.execute(
        "SELECT user_id FROM channel_members WHERE channel_id = ?", (channel_id,)
    )
    members = [row["user_id"] for row in await cur.fetchall()]
    return (user_id in members), chan["type"], members, chan["name"]


async def require_channel_access(channel_id: int, user: dict = Depends(get_current_user)) -> dict:
    db = await db_mod.get_db()
    try:
        allowed, ctype, members, cname = await get_channel_access(db, user["id"], channel_id)
    finally:
        await db.close()
    if not allowed:
        raise HTTPException(403, "Accès refusé à ce canal.")
    return {
        "user": user,
        "channel_id": channel_id,
        "ctype": ctype,
        "members": members,
        "cname": cname,
    }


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


def _remove_avatar_file(filename: str) -> None:
    if not filename:
        return
    path = os.path.join(db_mod.AVATAR_DIR, os.path.basename(filename))
    try:
        if os.path.isfile(path):
            os.remove(path)
    except OSError:
        pass


async def get_user_avatar_url(user_id: int) -> str:
    db = await db_mod.get_db()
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


async def fetch_polls_map(db, message_ids: list[int]) -> dict[int, dict]:
    if not message_ids:
        return {}
    ph = ",".join("?" * len(message_ids))
    p_cur = await db.execute(
        f"""
        SELECT id, message_id, channel_id, created_by, question, multiple, closed
        FROM polls
        WHERE message_id IN ({ph})
        """,
        message_ids,
    )
    polls_rows = [dict(r) for r in await p_cur.fetchall()]
    if not polls_rows:
        return {}

    poll_ids = [int(r["id"]) for r in polls_rows]
    p_ph = ",".join("?" * len(poll_ids))

    opt_cur = await db.execute(
        f"""
        SELECT id, poll_id, position, label
        FROM poll_options
        WHERE poll_id IN ({p_ph})
        ORDER BY poll_id ASC, position ASC, id ASC
        """,
        poll_ids,
    )
    options_by_poll: dict[int, list[dict]] = {}
    for o in await opt_cur.fetchall():
        options_by_poll.setdefault(int(o["poll_id"]), []).append(dict(o))

    vote_cur = await db.execute(
        f"""
        SELECT poll_id, option_id, user_id
        FROM poll_votes
        WHERE poll_id IN ({p_ph})
        ORDER BY option_id ASC, user_id ASC
        """,
        poll_ids,
    )
    voters_by_opt: dict[int, list[int]] = {}
    unique_voters_by_poll: dict[int, set[int]] = {}
    for v in await vote_cur.fetchall():
        pid = int(v["poll_id"])
        oid = int(v["option_id"])
        uid = int(v["user_id"])
        voters_by_opt.setdefault(oid, []).append(uid)
        unique_voters_by_poll.setdefault(pid, set()).add(uid)

    result: dict[int, dict] = {}
    for pr in polls_rows:
        pid = int(pr["id"])
        opts = []
        for o in options_by_poll.get(pid, []):
            oid = int(o["id"])
            v_ids = voters_by_opt.get(oid, [])
            opts.append({
                "id": oid,
                "position": int(o["position"]),
                "label": o["label"],
                "votes": len(v_ids),
                "voter_ids": v_ids,
            })
        result[int(pr["message_id"])] = {
            "id": pid,
            "message_id": int(pr["message_id"]),
            "channel_id": int(pr["channel_id"]),
            "created_by": int(pr["created_by"]),
            "question": pr["question"],
            "multiple": bool(pr["multiple"]),
            "closed": bool(pr["closed"]),
            "total_voters": len(unique_voters_by_poll.get(pid, set())),
            "options": opts,
        }
    return result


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

    poll_map = await fetch_polls_map(db, msg_ids)

    for row in rows:
        row["attachments"] = att_map.get(row["id"], [])
        row["reactions"] = react_map.get(row["id"], {})
        row["poll"] = poll_map.get(row["id"])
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
    db = await db_mod.get_db()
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
                  AND EXISTS (
                    SELECT 1 FROM channels c
                    WHERE c.id = ? AND c.type = 'public' AND c.space_id = outgoing_webhooks.space_id
                  )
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
            try:
                await asyncio.to_thread(validate_outgoing_webhook_url, h["target_url"])
            except ValueError:
                continue  # cible devenue invalide/privée : on n'envoie pas
            headers = {"Content-Type": "application/json", "User-Agent": "Conversations-Webhook/1.0"}
            if h["secret"]:
                sig = hmac.new(h["secret"].encode("utf-8"), body_bytes, hashlib.sha256).hexdigest()
                headers["X-Conversations-Signature"] = f"sha256={sig}"
            try:
                await client.post(h["target_url"], content=body_bytes, headers=headers)
            except Exception:
                pass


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
            av_path = os.path.join(db_mod.AVATAR_DIR, os.path.basename(avatar_file))
            if os.path.isfile(av_path):
                zf.write(av_path, arcname=f"avatar/{os.path.basename(avatar_file)}")

        for att in attachments_data:
            stored = os.path.basename(att.get("stored_name") or "")
            safe_orig = re.sub(r"[^a-zA-Z0-9._-]", "_", os.path.basename(att.get("filename") or "fichier"))
            arcname = f"attachments/{att['id']}_{safe_orig}"
            src_path = os.path.join(db_mod.UPLOAD_DIR, stored) if stored else ""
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


async def broadcast_channel_event(channel_id: int, ctype: str, members: list[int], payload: dict) -> None:
    """Diffusion WebSocket cloisonnée par espace (CWE-862/CWE-200).

    - Canal public : envoi aux membres de l'ESPACE du canal (jamais à toute
      l'instance — les espaces sont censés être isolés).
    - Canal privé/DM : envoi aux membres du canal uniquement.
    """
    if ctype != "public":
        await manager.send_to_users(list(members), payload)
        return
    db = await db_mod.get_db()
    try:
        cur = await db.execute(
            """
            SELECT sm.user_id FROM space_members sm
            WHERE sm.space_id = (SELECT space_id FROM channels WHERE id = ?)
            """,
            (channel_id,),
        )
        ids = [r["user_id"] for r in await cur.fetchall()]
    finally:
        await db.close()
    await manager.send_to_users(ids, payload)


async def presence_scope_for(user_id: int) -> set[int]:
    """IDs visibles dans la présence : uniquement les utilisateurs partageant au moins un espace."""
    db = await db_mod.get_db()
    try:
        cur = await db.execute(
            """
            SELECT DISTINCT sm2.user_id AS uid FROM space_members sm1
            JOIN space_members sm2 ON sm2.space_id = sm1.space_id
            WHERE sm1.user_id = ?
            """,
            (user_id,),
        )
        return {r["uid"] for r in await cur.fetchall()}
    finally:
        await db.close()


def _webhooks_allow_private() -> bool:
    return os.getenv("WEBHOOKS_ALLOW_PRIVATE", "false").strip().lower() == "true"


def validate_outgoing_webhook_url(url: str) -> str:
    """Anti-SSRF pour les webhooks sortants (M1, défense en profondeur).

    http(s) uniquement, sans identifiants dans l'URL, résolution DNS vérifiée :
    IP privées/boucle/link-local refusées sauf WEBHOOKS_ALLOW_PRIVATE=true
    (utile pour un Alertmanager interne).
    """
    cleaned = (url or "").strip()
    if not cleaned or len(cleaned) > 1024:
        raise ValueError("URL webhook invalide.")
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("URL webhook http(s) requise (sans identifiants dans l'URL).")
    host = parsed.hostname.lower().rstrip(".")
    if not _webhooks_allow_private() and (
        host in ("localhost",) or host.endswith((".local", ".internal", ".arpa"))
    ):
        raise ValueError("Hôte local non autorisé pour un webhook sortant.")
    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError as exc:
        raise ValueError("Port invalide.") from exc
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError("Impossible de résoudre l'hôte du webhook.") from exc
    if not infos:
        raise ValueError("Aucune adresse IP résolue pour l'hôte du webhook.")
    if not _webhooks_allow_private():
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if (
                not ip.is_global
                or ip.is_private
                or ip.is_loopback
                or ip.is_link_local
                or ip.is_multicast
                or ip.is_reserved
                or ip.is_unspecified
            ):
                raise ValueError("Adresse IP privée ou réservée refusée pour un webhook sortant.")
    return cleaned
