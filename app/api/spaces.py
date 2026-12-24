import asyncio
import os
import re
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel

from .. import database as db_mod
from ..auth import get_current_user
from ..services.common import (
    MAX_AVATAR_BYTES,
    _process_avatar_bytes,
    _remove_avatar_file,
    format_avatar_url,
    get_space_role,
    is_space_creation_allowed,
    log_audit_event,
    require_space_admin,
    require_space_member,
)
from ..ws import manager

router = APIRouter()


class SpaceCreate(BaseModel):
    name: str
    description: str = ""
    icon: str = ""


class SpaceUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    icon: str | None = None


class SpaceMemberRoleUpdate(BaseModel):
    role: str


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug[:32] or "espace"


@router.get("/api/spaces")
async def list_spaces(user: dict = Depends(get_current_user)):
    db = await db_mod.get_db()
    try:
        cur = await db.execute(
            """
            SELECT s.id, s.name, s.slug, s.description, s.icon, s.avatar, s.created_at,
                   sm.role AS my_role,
                   (SELECT COUNT(*) FROM space_members WHERE space_id = s.id) AS member_count,
                   (
                     SELECT COUNT(*)
                     FROM messages m
                     JOIN channels c ON c.id = m.channel_id
                     LEFT JOIN channel_members cm ON cm.channel_id = c.id AND cm.user_id = ?
                     LEFT JOIN channel_reads cr ON cr.channel_id = c.id AND cr.user_id = ?
                     WHERE c.space_id = s.id
                       AND (c.type = 'public' OR cm.user_id IS NOT NULL)
                       AND COALESCE(cr.muted, 0) = 0
                       AND m.user_id != ?
                       AND m.id > COALESCE(cr.last_read_msg_id, 0)
                   ) AS unread_count
            FROM spaces s
            JOIN space_members sm ON sm.space_id = s.id AND sm.user_id = ?
            ORDER BY s.id ASC
            """,
            (user["id"], user["id"], user["id"], user["id"]),
        )
        rows = []
        for r in await cur.fetchall():
            d = dict(r)
            d["avatar_url"] = format_avatar_url(d.pop("avatar", ""))
            rows.append(d)
        return rows
    finally:
        await db.close()


@router.post("/api/spaces")
async def create_space(payload: SpaceCreate, user: dict = Depends(get_current_user)):
    if user["role"] != "admin" and not is_space_creation_allowed():
        raise HTTPException(403, "La création d'espaces est réservée aux administrateurs.")
    name = payload.name.strip()
    if not name or len(name) > 40:
        raise HTTPException(400, "Nom d'espace invalide (1 à 40 caractères).")
    desc = payload.description.strip()[:200]
    icon = payload.icon.strip()[:16]
    base_slug = _slugify(name)

    db = await db_mod.get_db()
    try:
        slug = base_slug
        suffix = 1
        while True:
            chk = await db.execute("SELECT 1 FROM spaces WHERE slug = ?", (slug,))
            if not await chk.fetchone():
                break
            suffix += 1
            slug = f"{base_slug[:26]}-{suffix}"

        cur = await db.execute(
            "INSERT INTO spaces (name, slug, description, icon, created_by) VALUES (?, ?, ?, ?, ?)",
            (name, slug, desc, icon, user["id"]),
        )
        space_id = int(cur.lastrowid)
        await db.execute(
            "INSERT INTO space_members (space_id, user_id, role) VALUES (?, ?, 'owner')",
            (space_id, user["id"]),
        )
        await db.execute(
            "INSERT INTO channels (space_id, name, type, created_by) VALUES (?, 'général', 'public', ?)",
            (space_id, user["id"]),
        )
        await log_audit_event(db, user["id"], user["username"], "space.created", "space", space_id, name)
        await db.commit()
        return {
            "id": space_id,
            "name": name,
            "slug": slug,
            "description": desc,
            "icon": icon,
            "avatar_url": "",
            "my_role": "owner",
            "member_count": 1,
            "unread_count": 0,
        }
    finally:
        await db.close()


@router.patch("/api/spaces/{space_id}")
async def update_space(space_id: int, payload: SpaceUpdate, access: dict = Depends(require_space_admin)):
    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT id, name, slug, description, icon, avatar FROM spaces WHERE id = ?", (space_id,))
        row = await cur.fetchone()
        if not row:
            raise HTTPException(404, "Espace introuvable.")
        name = payload.name.strip() if payload.name is not None else row["name"]
        if not name or len(name) > 40:
            raise HTTPException(400, "Nom d'espace invalide.")
        desc = payload.description.strip()[:200] if payload.description is not None else row["description"]
        icon = payload.icon.strip()[:16] if payload.icon is not None else row["icon"]
        await db.execute(
            "UPDATE spaces SET name = ?, description = ?, icon = ? WHERE id = ?",
            (name, desc, icon, space_id),
        )
        await log_audit_event(db, access["user"]["id"], access["user"]["username"], "space.updated", "space", space_id, name)
        await db.commit()
        return {"id": space_id, "name": name, "slug": row["slug"], "description": desc, "icon": icon, "avatar_url": format_avatar_url(row["avatar"])}
    finally:
        await db.close()


@router.post("/api/spaces/{space_id}/avatar")
async def upload_space_avatar(
    space_id: int,
    file: UploadFile = File(...),
    access: dict = Depends(require_space_admin),
):
    raw = await file.read(MAX_AVATAR_BYTES + 1)
    if len(raw) > MAX_AVATAR_BYTES:
        raise HTTPException(413, "Image trop volumineuse (max 5 Mo).")
    if not raw:
        raise HTTPException(400, "Fichier vide.")

    try:
        webp_bytes = await asyncio.to_thread(_process_avatar_bytes, raw)
    except Exception:
        raise HTTPException(400, "Format d'image invalide (PNG, JPG, WebP ou GIF attendu).")

    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT id, name, avatar FROM spaces WHERE id = ?", (space_id,))
        row = await cur.fetchone()
        if not row:
            raise HTTPException(404, "Espace introuvable.")

        stored_name = f"{secrets.token_hex(16)}.webp"
        os.makedirs(db_mod.AVATAR_DIR, exist_ok=True)
        await asyncio.to_thread(Path(os.path.join(db_mod.AVATAR_DIR, stored_name)).write_bytes, webp_bytes)

        await db.execute("UPDATE spaces SET avatar = ? WHERE id = ?", (stored_name, space_id))
        await log_audit_event(db, access["user"]["id"], access["user"]["username"], "space.avatar_updated", "space", space_id, row["name"])
        await db.commit()
        _remove_avatar_file(row["avatar"])
        return {"ok": True, "avatar_url": format_avatar_url(stored_name)}
    finally:
        await db.close()


@router.delete("/api/spaces/{space_id}/avatar")
async def delete_space_avatar(space_id: int, access: dict = Depends(require_space_admin)):
    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT id, name, avatar FROM spaces WHERE id = ?", (space_id,))
        row = await cur.fetchone()
        if not row:
            raise HTTPException(404, "Espace introuvable.")
        await db.execute("UPDATE spaces SET avatar = '' WHERE id = ?", (space_id,))
        await log_audit_event(db, access["user"]["id"], access["user"]["username"], "space.avatar_deleted", "space", space_id, row["name"])
        await db.commit()
        _remove_avatar_file(row["avatar"])
        return {"ok": True, "avatar_url": ""}
    finally:
        await db.close()


@router.delete("/api/spaces/{space_id}")
async def delete_space(space_id: int, access: dict = Depends(require_space_admin)):
    if space_id == 1:
        raise HTTPException(400, "Impossible de supprimer l'espace principal.")
    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT name, avatar FROM spaces WHERE id = ?", (space_id,))
        row = await cur.fetchone()
        if not row:
            raise HTTPException(404, "Espace introuvable.")
        # Fichiers uploadés des canaux de l'espace : la suppression en cascade
        # nettoie la BDD (channels → messages → attachments), pas le disque.
        att_cur = await db.execute(
            """
            SELECT a.stored_name FROM attachments a
            JOIN messages m ON m.id = a.message_id
            JOIN channels c ON c.id = m.channel_id
            WHERE c.space_id = ?
            """,
            (space_id,),
        )
        files = [r["stored_name"] for r in await att_cur.fetchall()]
        await db.execute("DELETE FROM spaces WHERE id = ?", (space_id,))
        await log_audit_event(db, access["user"]["id"], access["user"]["username"], "space.deleted", "space", space_id, row["name"])
        await db.commit()
        _remove_avatar_file(row["avatar"])
        for fname in files:
            try:
                os.remove(os.path.join(db_mod.UPLOAD_DIR, fname))
            except OSError:
                pass
        return {"ok": True}
    finally:
        await db.close()


@router.get("/api/spaces/{space_id}/members")
async def list_space_members(space_id: int, access: dict = Depends(require_space_member)):
    db = await db_mod.get_db()
    try:
        cur = await db.execute(
            """
            SELECT u.id, u.username, u.display_name, u.avatar, sm.role AS space_role, sm.joined_at
            FROM space_members sm
            JOIN users u ON u.id = sm.user_id
            WHERE sm.space_id = ?
            ORDER BY u.username ASC
            """,
            (space_id,),
        )
        return [
            {
                "id": r["id"],
                "username": r["username"],
                "display_name": r["display_name"] or r["username"],
                "avatar_url": format_avatar_url(r["avatar"]),
                "space_role": r["space_role"],
                "joined_at": r["joined_at"],
                "effective_status": manager.get_effective_status(r["id"]),
            }
            for r in await cur.fetchall()
        ]
    finally:
        await db.close()


class SpaceMemberAdd(BaseModel):
    username: str
    role: str = "member"


@router.post("/api/spaces/{space_id}/members")
async def add_space_member(
    space_id: int,
    payload: SpaceMemberAdd,
    access: dict = Depends(require_space_admin),
):
    if payload.role not in ("admin", "member"):
        raise HTTPException(400, "Rôle invalide (admin ou member).")
    uname = payload.username.strip()
    if not uname:
        raise HTTPException(400, "Nom d'utilisateur requis.")
    db = await db_mod.get_db()
    try:
        cur = await db.execute(
            "SELECT id, username FROM users WHERE LOWER(username) = LOWER(?)",
            (uname,),
        )
        target = await cur.fetchone()
        if not target:
            raise HTTPException(404, "Utilisateur introuvable.")
        existing = await get_space_role(db, target["id"], space_id)
        if existing:
            raise HTTPException(409, "Cet utilisateur est déjà membre de l'espace.")
        await db.execute(
            "INSERT INTO space_members (space_id, user_id, role) VALUES (?, ?, ?)",
            (space_id, target["id"], payload.role),
        )
        await log_audit_event(
            db, access["user"]["id"], access["user"]["username"],
            "space.member_added", "space", space_id, f"user={target['id']} role={payload.role}"
        )
        await db.commit()
        return {"ok": True, "user_id": target["id"], "username": target["username"], "role": payload.role}
    finally:
        await db.close()


@router.patch("/api/spaces/{space_id}/members/{target_user_id}")
async def update_space_member_role(
    space_id: int,
    target_user_id: int,
    payload: SpaceMemberRoleUpdate,
    access: dict = Depends(require_space_admin),
):
    if payload.role not in ("owner", "admin", "member"):
        raise HTTPException(400, "Rôle invalide.")
    db = await db_mod.get_db()
    try:
        if payload.role == "owner":
            # Seul un owner de l'espace (ou un admin global) peut nommer un owner.
            actor_role = await get_space_role(db, access["user"]["id"], space_id)
            if access["user"]["role"] != "admin" and actor_role != "owner":
                raise HTTPException(403, "Seul un propriétaire de l'espace peut nommer un autre propriétaire.")
        role = await get_space_role(db, target_user_id, space_id)
        if not role:
            raise HTTPException(404, "Membre introuvable dans cet espace.")
        if role == "owner" and payload.role != "owner":
            cnt_cur = await db.execute(
                "SELECT COUNT(*) AS c FROM space_members WHERE space_id = ? AND role = 'owner'",
                (space_id,),
            )
            if int((await cnt_cur.fetchone())["c"]) <= 1:
                raise HTTPException(400, "Impossible de rétrograder le dernier propriétaire de l'espace.")
        await db.execute(
            "UPDATE space_members SET role = ? WHERE space_id = ? AND user_id = ?",
            (payload.role, space_id, target_user_id),
        )
        await log_audit_event(
            db, access["user"]["id"], access["user"]["username"],
            "space.member_role_updated", "space", space_id, f"user={target_user_id} role={payload.role}"
        )
        await db.commit()
        return {"ok": True, "user_id": target_user_id, "role": payload.role}
    finally:
        await db.close()


@router.delete("/api/spaces/{space_id}/members/{target_user_id}")
async def remove_space_member(
    space_id: int,
    target_user_id: int,
    user: dict = Depends(get_current_user),
):
    db = await db_mod.get_db()
    try:
        actor_role = await get_space_role(db, user["id"], space_id)
        is_self = target_user_id == user["id"]
        if not is_self and user["role"] != "admin" and actor_role not in ("owner", "admin"):
            raise HTTPException(403, "Réservé aux administrateurs de cet espace.")
        target_role = await get_space_role(db, target_user_id, space_id)
        if not target_role:
            raise HTTPException(404, "Membre introuvable dans cet espace.")
        if target_role == "owner":
            cnt_cur = await db.execute(
                "SELECT COUNT(*) AS c FROM space_members WHERE space_id = ? AND role = 'owner'",
                (space_id,),
            )
            if int((await cnt_cur.fetchone())["c"]) <= 1:
                raise HTTPException(400, "Impossible de retirer le dernier propriétaire de l'espace.")
        await db.execute(
            "DELETE FROM space_members WHERE space_id = ? AND user_id = ?",
            (space_id, target_user_id),
        )
        await db.execute(
            """
            DELETE FROM channel_members
            WHERE user_id = ? AND channel_id IN (SELECT id FROM channels WHERE space_id = ?)
            """,
            (target_user_id, space_id),
        )
        await db.commit()
        return {"ok": True}
    finally:
        await db.close()


@router.post("/api/invites/{code}/join")
async def join_space_by_invite(code: str, user: dict = Depends(get_current_user)):
    from datetime import datetime, timezone

    db = await db_mod.get_db()
    try:
        cur = await db.execute("SELECT * FROM invites WHERE code = ?", (code.strip(),))
        inv = await cur.fetchone()
        if not inv:
            raise HTTPException(404, "Code d'invitation invalide.")
        if inv["max_uses"] > 0 and inv["uses"] >= inv["max_uses"]:
            raise HTTPException(403, "Cette invitation a atteint sa limite d'utilisation.")
        if inv["expires_at"] and datetime.now(timezone.utc) > datetime.fromisoformat(inv["expires_at"]):
            raise HTTPException(403, "Cette invitation a expiré.")

        space_id = int(inv["space_id"] or 1)
        existing = await get_space_role(db, user["id"], space_id)
        if not existing:
            await db.execute(
                "INSERT OR IGNORE INTO space_members (space_id, user_id, role) VALUES (?, ?, 'member')",
                (space_id, user["id"]),
            )
            # Incrément atomique : refuse si la limite vient d'être atteinte en concurrence.
            up_cur = await db.execute(
                "UPDATE invites SET uses = uses + 1 WHERE code = ? AND (max_uses = 0 OR uses < max_uses)",
                (inv["code"],),
            )
            if up_cur.rowcount == 0:
                raise HTTPException(403, "Cette invitation a atteint sa limite d'utilisation.")
            await log_audit_event(db, user["id"], user["username"], "space.joined", "space", space_id, f"invite={inv['code']}")
            await db.commit()

        s_cur = await db.execute("SELECT id, name, slug, description, icon, avatar FROM spaces WHERE id = ?", (space_id,))
        space = await s_cur.fetchone()
        if space:
            sp_dict = dict(space)
            sp_dict["avatar_url"] = format_avatar_url(sp_dict.pop("avatar", ""))
        else:
            sp_dict = {"id": space_id}
        return {"ok": True, "space": sp_dict}
    finally:
        await db.close()
