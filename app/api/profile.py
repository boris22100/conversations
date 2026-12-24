"""Routes profil : sessions par appareil, 2FA, avatar, mise à jour, suppression self-service.

Extrait de app/api/auth.py (refactor 1.5 R2) — contrats URL inchangés.
"""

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
from .auth import _check_password_length, me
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


class TotpVerifyPayload(BaseModel):
    code: str
    password: str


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



@router.get("/api/profile/sessions")
async def list_sessions(user: dict = Depends(get_current_user)):
    db = await db_mod.get_db()
    try:
        cur = await db.execute(
            """
            SELECT sid, created_at, last_seen_at, ip, user_agent, device_label
            FROM sessions WHERE user_id = ? ORDER BY created_at DESC
            """,
            (user["id"],),
        )
        rows = await cur.fetchall()
    finally:
        await db.close()
    current_sid = user.get("sid", "")
    return {
        "sessions": [
            {
                "sid": r["sid"],
                "current": bool(current_sid) and r["sid"] == current_sid,
                "created_at": r["created_at"],
                "last_seen_at": r["last_seen_at"],
                "ip": r["ip"],
                "user_agent": r["user_agent"],
                "device_label": r["device_label"],
            }
            for r in rows
        ]
    }


@router.delete("/api/profile/sessions/{sid}")
async def delete_session(sid: str, user: dict = Depends(get_current_user)):
    if not check_rate_limit(f"sessions:{user['id']}", 30, 60):
        raise HTTPException(429, "Trop de requêtes. Réessaie dans une minute.")
    if sid and sid == user.get("sid", ""):
        raise HTTPException(
            400,
            "Utilisez /api/auth/logout pour déconnecter l'appareil courant.",
        )
    revoked = await revoke_session(user["id"], sid)
    if not revoked:
        raise HTTPException(404, "Session introuvable.")
    return {"ok": True, "revoked": sid}


@router.post("/api/profile/sessions/revoke-others")
async def revoke_other_sessions(user: dict = Depends(get_current_user)):
    if not check_rate_limit(f"sessions:{user['id']}", 30, 60):
        raise HTTPException(429, "Trop de requêtes. Réessaie dans une minute.")
    current_sid = user.get("sid", "")
    revoked = await revoke_all_sessions(user["id"], except_sid=current_sid or None)
    return {"ok": True, "revoked": revoked}




@router.post("/api/profile/2fa/setup")
async def setup_2fa(user: dict = Depends(get_current_user)):
    db0 = await db_mod.get_db()
    try:
        cur0 = await db0.execute("SELECT totp_enabled FROM users WHERE id = ?", (user["id"],))
        row0 = await cur0.fetchone()
        if row0 and int(row0["totp_enabled"] or 0) == 1:
            raise HTTPException(400, "Le 2FA est déjà actif : désactive-le d'abord (mot de passe requis).")
    finally:
        await db0.close()
    secret = generate_totp_secret()
    uri = get_totp_uri(secret, user["username"])
    qr_svg = render_qr_svg(uri)
    db = await db_mod.get_db()
    try:
        await db.execute(
            "UPDATE users SET totp_secret = ?, totp_enabled = 0, totp_backup_codes = '[]', totp_last_step = 0 WHERE id = ?",
            (secret, user["id"]),
        )
        await db.commit()
    finally:
        await db.close()
    return {"secret": secret, "otpauth_url": uri, "qr_svg": qr_svg}


@router.post("/api/profile/2fa/verify")
async def verify_2fa(payload: TotpVerifyPayload, user: dict = Depends(get_current_user), response: Response = None):
    if not check_rate_limit(f"2fa:verify:{user['id']}", 10, 60):
        raise HTTPException(429, "Trop de tentatives. Réessaie dans une minute.")
    # M9 : l'activation du 2FA exige le mot de passe (une session volée pourrait
    # sinon activer le 2FA et révoquer les sessions de la victime).
    if not check_rate_limit(f"pwd:verify:{user['id']}", 5, 60):
        raise HTTPException(429, "Trop de tentatives. Réessaie dans une minute.")
    _check_password_length(payload.password)
    db = await db_mod.get_db()
    try:
        pwd_cur = await db.execute("SELECT password_hash FROM users WHERE id = ?", (user["id"],))
        pwd_row = await pwd_cur.fetchone()
        if not pwd_row or not await verify_password_async(payload.password, pwd_row["password_hash"]):
            raise HTTPException(400, "Mot de passe incorrect.")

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
        # K5 : rotation de session à l'activation du 2FA (les autres sessions sont révoquées).
        new_version = await bump_token_version(user["id"])
        set_auth_cookie(
            response,
            create_token(user["id"], user["username"], user["role"], new_version, sid=user.get("sid", "")),
        )
        await manager.broadcast_all({"type": "channels_refresh"})
        return {"ok": True, "totp_enabled": True, "backup_codes": plain_codes}
    finally:
        await db.close()


@router.post("/api/profile/2fa/disable")
async def disable_2fa(payload: TotpDisablePayload, user: dict = Depends(get_current_user), response: Response = None):
    if not check_rate_limit(f"pwd:verify:{user['id']}", 5, 60):
        raise HTTPException(429, "Trop de tentatives. Réessaie dans une minute.")
    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT password_hash FROM users WHERE id = ?", (user["id"],))
        row = await cur.fetchone()
        if not row or not await verify_password_async(payload.password, row["password_hash"]):
            raise HTTPException(400, "Mot de passe incorrect.")
        await db.execute(
            "UPDATE users SET totp_secret = '', totp_enabled = 0, totp_backup_codes = '[]', totp_last_step = 0 WHERE id = ?",
            (user["id"],),
        )
        await db.commit()
        # K5 : rotation de session à la désactivation du 2FA.
        new_version = await bump_token_version(user["id"])
        set_auth_cookie(
            response,
            create_token(user["id"], user["username"], user["role"], new_version, sid=user.get("sid", "")),
        )
        await manager.broadcast_all({"type": "channels_refresh"})
        return {"ok": True, "totp_enabled": False}
    finally:
        await db.close()




@router.post("/api/profile/avatar")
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
    dest_path = os.path.join(db_mod.AVATAR_DIR, stored_name)
    await asyncio.to_thread(Path(dest_path).write_bytes, webp_bytes)

    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT avatar FROM users WHERE id = ?", (user["id"],))
        row = await cur.fetchone()
        old_avatar = row["avatar"] if row else ""
        await db.execute("UPDATE users SET avatar = ? WHERE id = ?", (stored_name, user["id"]))
        await db.commit()
    finally:
        await db.close()

    if old_avatar:
        old_path = os.path.join(db_mod.AVATAR_DIR, os.path.basename(old_avatar))
        if os.path.exists(old_path):
            await asyncio.to_thread(os.remove, old_path)

    await manager.broadcast_all({"type": "channels_refresh"})
    return await me(user)


@router.delete("/api/profile/avatar")
async def delete_avatar(user: dict = Depends(get_current_user)):
    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT avatar FROM users WHERE id = ?", (user["id"],))
        row = await cur.fetchone()
        old_avatar = row["avatar"] if row else ""
        await db.execute("UPDATE users SET avatar = '' WHERE id = ?", (user["id"],))
        await db.commit()
    finally:
        await db.close()

    if old_avatar:
        old_path = os.path.join(db_mod.AVATAR_DIR, os.path.basename(old_avatar))
        if os.path.exists(old_path):
            await asyncio.to_thread(os.remove, old_path)

    await manager.broadcast_all({"type": "channels_refresh"})
    return await me(user)


@router.get("/api/avatars/{filename}")
async def get_avatar(filename: str, user: dict = Depends(get_current_user)):
    safe_name = os.path.basename(filename)
    if safe_name != filename or not re.match(r"^[a-f0-9]{32}\.webp$", safe_name):
        raise HTTPException(404, "Avatar introuvable.")
    file_path = os.path.join(db_mod.AVATAR_DIR, safe_name)
    if not os.path.isfile(file_path):
        raise HTTPException(404, "Avatar introuvable.")
    return FileResponse(file_path, media_type="image/webp", headers={"Cache-Control": "private, max-age=3600"})




@router.patch("/api/profile")
async def update_profile(payload: ProfileUpdate, user: dict = Depends(get_current_user), response: Response = None):
    display_name = payload.display_name.strip()[:40]
    bio = payload.bio.strip()[:200]
    status_val = payload.status if payload.status in VALID_STATUSES else "online"
    auto_away = max(0, min(240, int(payload.auto_away_minutes)))
    vip_ids = sorted(set(int(i) for i in payload.vip_user_ids if i != user["id"]))
    vip_json = json.dumps(vip_ids)
    password_changed = bool(payload.new_password)

    if password_changed:
        # K8 : toute route qui vérifie un mot de passe est limitée.
        if not check_rate_limit(f"pwd:verify:{user['id']}", 5, 60):
            raise HTTPException(429, "Trop de tentatives. Réessaie dans une minute.")

    db = await db_mod.get_db()
    try:
        if payload.new_password:
            _check_password_length(payload.new_password)
            _check_password_length(payload.current_password or "")
            if len(payload.new_password) < 6:
                raise HTTPException(400, "Nouveau mot de passe trop court (6 caractères minimum).")
            cur = await db.execute("SELECT password_hash FROM users WHERE id = ?", (user["id"],))
            row = await cur.fetchone()
            if not payload.current_password or not await verify_password_async(payload.current_password, row["password_hash"]):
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
        # K5 : après un changement de mot de passe, toutes les autres sessions sont révoquées
        # et une session fraîche est réémise pour la requête courante.
        if password_changed:
            new_version = await bump_token_version(user["id"])
            set_auth_cookie(
            response,
            create_token(user["id"], user["username"], user["role"], new_version, sid=user.get("sid", "")),
        )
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




@router.post("/api/profile/delete")
async def delete_own_account(
    payload: SelfDeletePayload,
    response: Response,
    user: dict = Depends(get_current_user),
):
    if not check_rate_limit(f"self-delete:user:{user['id']}", 5, 300):
        raise HTTPException(429, "Trop de tentatives. Réessaie dans 5 minutes.")
    _check_password_length(payload.password)

    db = await db_mod.get_db()
    try:
        cur = await db.execute(
            "SELECT password_hash, role, totp_enabled, totp_secret FROM users WHERE id = ?",
            (user["id"],),
        )
        row = await cur.fetchone()
        if not row:
            raise HTTPException(404, "Utilisateur introuvable.")
        if not await verify_password_async(payload.password, row["password_hash"]):
            raise HTTPException(401, "Mot de passe incorrect.")
        if row["totp_enabled"]:
            if not payload.totp_code or verify_totp_step(row["totp_secret"], payload.totp_code) is None:
                raise HTTPException(401, "Code 2FA invalide ou requis.")

        if row["role"] == "admin":
            adm_cur = await db.execute("SELECT COUNT(*) AS c FROM users WHERE role = 'admin' AND id != ?", (user["id"],))
            if int((await adm_cur.fetchone())["c"]) == 0:
                raise HTTPException(400, "Impossible de supprimer le dernier administrateur de l'instance.")

        await log_audit_event(db, None, user["username"], "user.self_deleted", "user", user["id"], "Suppression self-service du compte")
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
