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


MAX_PASSWORD_BYTES = 72  # bcrypt ne hache que les 72 premiers octets et lève ValueError au-delà


def _check_password_length(password: str) -> None:
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise HTTPException(400, "Mot de passe trop long (72 octets maximum).")


class AuthPayload(BaseModel):
    username: str
    password: str
    invite_code: str | None = None
    totp_code: str | None = None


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


@router.get("/api/setup-status")
async def setup_status():
    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT COUNT(*) as c FROM users")
        return {"initialized": (await cur.fetchone())["c"] > 0}
    finally:
        await db.close()


@router.post("/api/auth/register")
async def register(payload: AuthPayload, request: Request, response: Response):
    client_ip = request.client.host if request.client else "unknown"
    if not check_rate_limit(f"register:ip:{client_ip}", 15, 60):
        raise HTTPException(429, "Trop de tentatives d'inscription. Réessaie dans une minute.")
    username = payload.username.strip()
    if not re.match(r"^[a-zA-Z0-9._-]{3,24}$", username):
        raise HTTPException(400, "Nom d'utilisateur invalide (3-24 caractères alphanumériques).")
    _check_password_length(payload.password)
    if len(payload.password) < 6:
        raise HTTPException(400, "Mot de passe trop court (6 caractères minimum).")

    db = await db_mod.get_db()
    try:
        # M12 : verrou d'écriture immédiat pour que le test « premier utilisateur »
        # soit transactionnel (deux inscriptions simultanées sur instance vierge
        # ne doivent donner qu'un seul admin).
        if not db.in_transaction:
            await db.execute("BEGIN IMMEDIATE")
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

        target_space_id = int(inv["space_id"]) if (role != "admin" and inv and inv["space_id"]) else 1
        space_role = "owner" if role == "admin" else "member"
        await db.execute(
            "INSERT OR IGNORE INTO space_members (space_id, user_id, role) VALUES (?, ?, ?)",
            (target_space_id, user_id, space_role),
        )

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

        await log_audit_event(db, user_id, username, "auth.register", "user", user_id, f"Création de compte ({role})", client_ip)
        await db.commit()
        sid = await create_session(
            user_id,
            request.client.host if request.client else "unknown",
            request.headers.get("user-agent", ""),
        )
        token = create_token(user_id, username, role, 0, sid=sid)
        set_auth_cookie(response, token)
        res = {
            "id": user_id,
            "username": username,
            "display_name": "",
            "bio": "",
            "role": role,
            "status": "online",
            "auto_away_minutes": 10,
            "vip_user_ids": [],
        }
        if is_mobile_client(request):
            res["access_token"] = token
            res["token_type"] = "bearer"
        return res
    finally:
        await db.close()


async def _progressive_login_delay(fail_count: int) -> None:
    """Délai progressif après échecs répétés (K6) : 0,5 s puis doublement, plafonné à 4 s."""
    if fail_count >= 3:
        await asyncio.sleep(min(0.5 * (2 ** (fail_count - 3)), 4.0))


@router.post("/api/auth/login")
async def login(payload: AuthPayload, request: Request, response: Response):
    client_ip = request.client.host if request.client else "unknown"
    uname = payload.username.strip().lower()
    # K6 : on ne compte QUE les échecs, par couple (IP, utilisateur), avec délai progressif.
    # Un plafond d'échecs par IP subsiste comme garde-fou DoS (jamais les connexions réussies).
    fail_key = f"login:fail:{client_ip}:{uname}"
    if not check_rate_limit(f"login:ipfail:{client_ip}", 100, 60):
        raise HTTPException(429, "Trop d'échecs depuis cette adresse. Réessaie dans une minute.")
    db = await db_mod.get_db()
    try:
        cur = await db.execute(
            "SELECT id, username, display_name, bio, avatar, status, auto_away_minutes, vip_user_ids, totp_secret, totp_enabled, totp_backup_codes, totp_last_step, token_version, password_hash, role FROM users WHERE username = ?",
            (payload.username.strip(),),
        )
        user = await cur.fetchone()

        async def _register_failure() -> None:
            fails = record_rate_event(fail_key, 300)
            if fails >= 10:
                raise HTTPException(429, "Trop de tentatives échouées pour ce compte. Réessaie dans 5 minutes.")
            await _progressive_login_delay(fails)
            raise HTTPException(401, "Identifiants incorrects.")

        if not user:
            # Temps de réponse identique que le compte existe ou non (anti-énumération).
            await verify_password_or_dummy(payload.password, None)
            await _register_failure()
        _check_password_length(payload.password)
        if not await verify_password_async(payload.password, user["password_hash"]):
            await _register_failure()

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
                await _register_failure()

        clear_rate_key(fail_key)
        await log_audit_event(db, user["id"], user["username"], "auth.login", "user", user["id"], "Connexion locale", client_ip)
        await db.commit()
        sid = await create_session(
            user["id"], client_ip, request.headers.get("user-agent", "")
        )
        token = create_token(
            user["id"], user["username"], user["role"], int(user["token_version"]), sid=sid
        )
        set_auth_cookie(response, token)
        res = {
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
        if is_mobile_client(request):
            res["access_token"] = token
            res["token_type"] = "bearer"
        return res
    finally:
        await db.close()


@router.post("/api/auth/logout")
async def logout(request: Request, response: Response):
    # K5 : révocation côté serveur du jeton présenté (s'il est encore valide),
    # en complément de la suppression du cookie.
    token = extract_request_token(request)
    if token:
        token_data = decode_token(token)
        if token_data:
            try:
                sid = token_data.get("sid", "")
                if sid:
                    # C11 : déconnexion par appareil — seule la session présentée est révoquée.
                    await revoke_session(token_data["id"], sid)
                else:
                    # Jeton legacy sans sid : révocation globale (comportement K5 d'origine).
                    await bump_token_version(token_data["id"])
            except Exception:
                pass
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


@router.get("/api/auth/me")
async def me(user: dict = Depends(get_current_user)):
    db = await db_mod.get_db()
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


# ---------------------------------------------------------------------------
# C11 : gestion des sessions par appareil
# ---------------------------------------------------------------------------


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


@router.get("/api/users")
async def list_users(space_id: int | None = None, user: dict = Depends(get_current_user)):
    db = await db_mod.get_db()
    try:
        if space_id is not None:
            chk = await db.execute(
                "SELECT 1 FROM space_members WHERE space_id = ? AND user_id = ?",
                (space_id, user["id"]),
            )
            if not await chk.fetchone():
                raise HTTPException(403, "Accès refusé à cet espace.")
            cur = await db.execute(
                """
                SELECT u.id, u.username, u.display_name, u.bio, u.avatar, u.role, u.totp_enabled
                FROM users u
                JOIN space_members sm ON sm.user_id = u.id AND sm.space_id = ?
                ORDER BY u.username ASC
                """,
                (space_id,),
            )
        else:
            cur = await db.execute(
                """
                SELECT DISTINCT u.id, u.username, u.display_name, u.bio, u.avatar, u.role, u.totp_enabled
                FROM users u
                JOIN space_members sm ON sm.user_id = u.id
                WHERE sm.space_id IN (SELECT space_id FROM space_members WHERE user_id = ?)
                ORDER BY u.username ASC
                """,
                (user["id"],),
            )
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
