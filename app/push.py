import re
import asyncio
import base64
import json
import os
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pywebpush import WebPushException, webpush

from .database import DATA_DIR, get_db
from .ws import manager

VAPID_PRIV_PATH = os.path.join(DATA_DIR, ".vapid_private.pem")
VAPID_PUB_PATH = os.path.join(DATA_DIR, ".vapid_public")
VAPID_CLAIMS = {"sub": os.getenv("VAPID_SUBJECT", "mailto:admin@conversations.local")}


def extract_mentions(content: str) -> set[str]:
    return {m.lower() for m in re.findall(r"(?<![a-zA-Z0-9._-])@([a-zA-Z0-9._-]{3,24})", content or "")}


def ensure_vapid_keys() -> tuple[str, str]:
    os.makedirs(DATA_DIR, exist_ok=True)
    if os.path.exists(VAPID_PRIV_PATH) and os.path.exists(VAPID_PUB_PATH):
        with open(VAPID_PUB_PATH, "r", encoding="utf-8") as f:
            return VAPID_PRIV_PATH, f.read().strip()

    private_key = ec.generate_private_key(ec.SECP256R1())
    pem_private = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_bytes = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    pub_b64 = base64.urlsafe_b64encode(pub_bytes).rstrip(b"=").decode("ascii")

    with open(VAPID_PRIV_PATH, "wb") as f:
        f.write(pem_private)
    os.chmod(VAPID_PRIV_PATH, 0o600)
    with open(VAPID_PUB_PATH, "w", encoding="utf-8") as f:
        f.write(pub_b64)
    return VAPID_PRIV_PATH, pub_b64


def get_vapid_public_key() -> str:
    _, pub = ensure_vapid_keys()
    return pub


def _send_single_push(sub_info: dict, payload_str: str, priv_path: str) -> bool:
    try:
        webpush(
            subscription_info=sub_info,
            data=payload_str,
            vapid_private_key=priv_path,
            # K9 : copie par appel — pywebpush modifie les claims (aud) ; un dict
            # partagé polluerait les envois suivants vers d'autres services push.
            vapid_claims=dict(VAPID_CLAIMS),
            # K4 : délai maximal par requête sortante.
            timeout=10.0,
            ttl=3600,
        )
        return True
    except WebPushException as exc:
        if exc.response is not None and exc.response.status_code in (404, 410):
            return False  # Abonnement expiré à nettoyer
        return True
    except Exception:
        return True


async def dispatch_web_push(
    channel_id: int,
    channel_type: str,
    members: list[int],
    sender_id: int,
    sender_name: str,
    content: str,
    channel_name: str = "",
):
    priv_path, _ = ensure_vapid_keys()
    db = await get_db()
    try:
        if channel_type == "public":
            cur = await db.execute(
                """
                SELECT s.id, s.user_id, s.endpoint, s.p256dh, s.auth, u.username, u.status, u.vip_user_ids,
                       COALESCE(cr.muted, 0) AS channel_muted
                FROM push_subscriptions s
                JOIN users u ON u.id = s.user_id
                LEFT JOIN channel_reads cr ON cr.user_id = s.user_id AND cr.channel_id = ?
                WHERE s.user_id != ?
                """,
                (channel_id, sender_id),
            )
        else:
            targets = [uid for uid in members if uid != sender_id]
            if not targets:
                return
            placeholders = ",".join("?" * len(targets))
            cur = await db.execute(
                f"""
                SELECT s.id, s.user_id, s.endpoint, s.p256dh, s.auth, u.username, u.status, u.vip_user_ids,
                       COALESCE(cr.muted, 0) AS channel_muted
                FROM push_subscriptions s
                JOIN users u ON u.id = s.user_id
                LEFT JOIN channel_reads cr ON cr.user_id = s.user_id AND cr.channel_id = ?
                WHERE s.user_id IN ({placeholders})
                """,
                [channel_id, *targets],
            )
        subs = [dict(r) for r in await cur.fetchall()]
    finally:
        await db.close()

    if not subs:
        return

    channel_suffix = f" (#{channel_name})" if channel_name and channel_type != "dm" else ""
    default_title = f"{sender_name}{channel_suffix}"
    mention_title = f"{sender_name} t'a mentionné{channel_suffix}"
    body = (content or "Nouveau média reçu")[:180]
    mentioned_usernames = extract_mentions(content)

    expired_ids: list[int] = []
    for s in subs:
        is_mentioned = (s.get("username") or "").lower() in mentioned_usernames
        if int(s.get("channel_muted") or 0) == 1 and not is_mentioned:
            continue
        eff_status = manager.get_effective_status(s["user_id"])
        pref_status = s["status"] or "online"
        if (eff_status == "busy" or pref_status == "busy") and not is_mentioned:
            try:
                vips = json.loads(s["vip_user_ids"] or "[]")
            except Exception:
                vips = []
            if sender_id not in vips:
                continue

        payload_str = json.dumps(
            {"title": mention_title if is_mentioned else default_title, "body": body, "channel_id": channel_id},
            ensure_ascii=False,
        )
        sub_info = {
            "endpoint": s["endpoint"],
            "keys": {"p256dh": s["p256dh"], "auth": s["auth"]},
        }
        try:
            ok = await asyncio.wait_for(
                asyncio.to_thread(_send_single_push, sub_info, payload_str, priv_path), timeout=15.0
            )
        except asyncio.TimeoutError:
            ok = True  # service push trop lent : on ne purge pas l'abonnement
        if not ok:
            expired_ids.append(s["id"])

    if expired_ids:
        db = await get_db()
        try:
            placeholders = ",".join("?" * len(expired_ids))
            await db.execute(f"DELETE FROM push_subscriptions WHERE id IN ({placeholders})", expired_ids)
            await db.commit()
        finally:
            await db.close()
