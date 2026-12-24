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
