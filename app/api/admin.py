import asyncio
from datetime import datetime, timedelta, timezone
import os
import re
import secrets
import tempfile

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .. import database as db_mod
from ..auth import get_current_user
from ..services.common import (
    _cleanup_deleted_user_files,
    _delete_user_account_db,
    _run_sqlite_backup,
    log_audit_event,
    require_admin,
    run_retention_and_maintenance,
)
from ..ws import manager

router = APIRouter()


class SettingsUpdate(BaseModel):
    jitsi_url: str


class RoleUpdate(BaseModel):
    role: str


class InviteCreate(BaseModel):
    max_uses: int = 1
    expires_hours: int = 72
    space_id: int = 1


@router.get("/api/settings")
async def get_settings(user: dict = Depends(get_current_user)):
    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT key, value FROM settings")
        return {r["key"]: r["value"] for r in await cur.fetchall()}
    finally:
        await db.close()


@router.put("/api/admin/settings")
async def update_settings(payload: SettingsUpdate, user: dict = Depends(require_admin)):
    url = payload.jitsi_url.strip().rstrip("/")
    if url and not re.match(r"^https?://", url):
        raise HTTPException(400, "L'URL Jitsi doit commencer par http:// ou https://")
    db = await db_mod.get_db()
    try:
        await db.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES ('jitsi_url', ?)",
            (url or "https://meet.jit.si",),
        )
        await log_audit_event(db, user["id"], user["username"], "admin.settings_updated", "settings", "jitsi_url", url or "https://meet.jit.si")
        await db.commit()
        return {"jitsi_url": url or "https://meet.jit.si"}
    finally:
        await db.close()


@router.patch("/api/admin/users/{target_id}/role")
async def update_user_role(target_id: int, payload: RoleUpdate, user: dict = Depends(require_admin)):
    if payload.role not in ("admin", "member"):
        raise HTTPException(400, "Rôle invalide.")
    if target_id == user["id"] and payload.role != "admin":
        raise HTTPException(400, "Tu ne peux pas te retirer tes propres droits admin.")

    db = await db_mod.get_db()
    try:
        await db.execute("UPDATE users SET role = ? WHERE id = ?", (payload.role, target_id))
        await log_audit_event(db, user["id"], user["username"], "user.role_updated", "user", target_id, f"Nouveau rôle : {payload.role}")
        await db.commit()
        await manager.broadcast_all({"type": "channels_refresh"})
        return {"ok": True}
    finally:
        await db.close()


@router.delete("/api/admin/users/{target_id}/2fa")
async def admin_reset_user_2fa(target_id: int, user: dict = Depends(require_admin)):
    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT id FROM users WHERE id = ?", (target_id,))
        if not await cur.fetchone():
            raise HTTPException(404, "Utilisateur introuvable.")
        await db.execute(
            "UPDATE users SET totp_secret = '', totp_enabled = 0, totp_backup_codes = '[]', totp_last_step = 0 WHERE id = ?",
            (target_id,),
        )
        await log_audit_event(db, user["id"], user["username"], "user.2fa_reset", "user", target_id, "Réinitialisation 2FA par admin")
        await db.commit()
        await manager.broadcast_all({"type": "channels_refresh"})
        return {"ok": True}
    finally:
        await db.close()


@router.delete("/api/admin/users/{target_id}")
async def delete_user(target_id: int, user: dict = Depends(require_admin)):
    if target_id == user["id"]:
        raise HTTPException(400, "Tu ne peux pas supprimer ton propre compte depuis l'administration.")
    db = await db_mod.get_db()
    try:
        await log_audit_event(db, user["id"], user["username"], "user.deleted", "user", target_id, "Suppression compte par admin")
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


@router.get("/api/admin/backup")
async def download_backup(background_tasks: BackgroundTasks, user: dict = Depends(require_admin)):
    fd, tmp_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    await asyncio.to_thread(_run_sqlite_backup, db_mod.DB_PATH, tmp_path)
    background_tasks.add_task(os.remove, tmp_path)
    return FileResponse(tmp_path, media_type="application/octet-stream", filename=f"conversations-backup-{datetime.now().strftime('%Y%m%d_%H%M')}.db")


@router.post("/api/admin/maintenance")
async def trigger_admin_maintenance(user: dict = Depends(require_admin)):
    return await run_retention_and_maintenance(vacuum=True)


@router.get("/api/invites")
async def list_invites(space_id: int | None = None, user: dict = Depends(require_admin)):
    db = await db_mod.get_db()
    try:
        if space_id is not None:
            cur = await db.execute(
                "SELECT code, space_id, max_uses, uses, expires_at, created_at FROM invites WHERE space_id = ? ORDER BY created_at DESC",
                (space_id,),
            )
        else:
            cur = await db.execute(
                "SELECT code, space_id, max_uses, uses, expires_at, created_at FROM invites ORDER BY created_at DESC"
            )
        return [dict(r) for r in await cur.fetchall()]
    finally:
        await db.close()


@router.post("/api/invites")
async def create_invite(payload: InviteCreate, user: dict = Depends(require_admin)):
    code = secrets.token_urlsafe(8)
    expires_at = (datetime.now(timezone.utc) + timedelta(hours=payload.expires_hours)).isoformat() if payload.expires_hours > 0 else None
    db = await db_mod.get_db()
    try:
        s_chk = await db.execute("SELECT 1 FROM spaces WHERE id = ?", (payload.space_id,))
        if not await s_chk.fetchone():
            raise HTTPException(404, "Espace introuvable.")
        await db.execute(
            "INSERT INTO invites (code, space_id, created_by, max_uses, expires_at) VALUES (?, ?, ?, ?, ?)",
            (code, payload.space_id, user["id"], max(0, payload.max_uses), expires_at),
        )
        await log_audit_event(db, user["id"], user["username"], "invite.created", "invite", code, f"space={payload.space_id} max_uses={payload.max_uses}")
        await db.commit()
        return {"code": code, "space_id": payload.space_id, "max_uses": payload.max_uses, "expires_at": expires_at}
    finally:
        await db.close()


@router.delete("/api/invites/{code}")
async def delete_invite(code: str, user: dict = Depends(require_admin)):
    db = await db_mod.get_db()
    try:
        await db.execute("DELETE FROM invites WHERE code = ?", (code,))
        await log_audit_event(db, user["id"], user["username"], "invite.deleted", "invite", code)
        await db.commit()
        return {"ok": True}
    finally:
        await db.close()

class AdminUserOidcPayload(BaseModel):
    oidc_sub: str = ""


@router.post("/api/admin/users/{target_id}/oidc")
async def set_user_oidc_subject(
    target_id: int,
    payload: AdminUserOidcPayload,
    user: dict = Depends(require_admin),
):
    sub = payload.oidc_sub.strip()
    if len(sub) > 255:
        raise HTTPException(400, "Identifiant OIDC (sub) trop long.")

    db = await db_mod.get_db()
    try:
        u_cur = await db.execute("SELECT id, username FROM users WHERE id = ?", (target_id,))
        target = await u_cur.fetchone()
        if not target:
            raise HTTPException(404, "Utilisateur introuvable.")

        if sub:
            dup_cur = await db.execute(
                "SELECT id FROM users WHERE oidc_sub = ? AND id != ?",
                (sub, target_id),
            )
            if await dup_cur.fetchone():
                raise HTTPException(409, "Cet identifiant OIDC est déjà associé à un autre compte.")

        await db.execute("UPDATE users SET oidc_sub = ? WHERE id = ?", (sub, target_id))
        action = "user.oidc_linked" if sub else "user.oidc_unlinked"
        detail = f"Liaison OIDC manuelle ({target['username']})" if sub else f"Déliaison OIDC ({target['username']})"
        await log_audit_event(db, user["id"], user["username"], action, "user", target_id, detail)
        await db.commit()
    finally:
        await db.close()

    return {"ok": True, "user_id": target_id, "oidc_linked": bool(sub)}

