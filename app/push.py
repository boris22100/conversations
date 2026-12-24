import asyncio
import base64
import ipaddress
import json
import os
import re
import socket
from urllib.parse import urlparse

import httpx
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


def _allow_private_unifiedpush() -> bool:
    return os.getenv("UNIFIEDPUSH_ALLOW_PRIVATE", "false").lower() == "true"


def _resolve_unifiedpush_target(endpoint: str) -> tuple[str, str, str]:
    """Valide une URL UnifiedPush et renvoie (url_épinglée_sur_IP, hôte, IP).

    Anti-SSRF avec anti-TOCTOU : la validation résout le DNS et vérifie les IP,
    puis l'envoi réel se connecte à cette IP déjà validée (SNI + en-tête Host
    conservés sur le nom d'hôte), ce qui empêche un rebinding DNS de rediriger
    la requête vers une adresse interne entre la validation et la connexion.
    """
    cleaned = (endpoint or "").strip()
    if not cleaned or len(cleaned) > 1024:
        raise ValueError("Endpoint UnifiedPush invalide.")
    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Endpoint UnifiedPush HTTPS public requis (sans identifiants dans l'URL).")

    host = parsed.hostname.lower().rstrip(".")
    allow_priv = _allow_private_unifiedpush()
    if not allow_priv and (
        host in ("localhost",)
        or host.endswith(".local")
        or host.endswith(".internal")
        or host.endswith(".arpa")
    ):
        raise ValueError("Hôte local non autorisé pour UnifiedPush.")

    try:
        port = parsed.port or 443
    except ValueError as exc:
        raise ValueError("Port invalide.") from exc

    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError("Impossible de résoudre l'hôte UnifiedPush.") from exc

    if not infos:
        raise ValueError("Aucune adresse IP résolue pour l'hôte UnifiedPush.")

    target_ip: str | None = None
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not allow_priv and (
            not ip.is_global
            or ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            raise ValueError("Adresse IP privée ou réservée refusée pour UnifiedPush.")
        if target_ip is None:
            target_ip = str(ip)
    if target_ip is None:
        raise ValueError("Aucune adresse IP valide résolue pour l'hôte UnifiedPush.")

    ip_host = f"[{target_ip}]" if ":" in target_ip else target_ip
    pinned_url = f"https://{ip_host}:{port}{parsed.path or '/'}"
    if parsed.query:
        pinned_url += f"?{parsed.query}"
    return pinned_url, host, target_ip


def validate_unifiedpush_endpoint(endpoint: str) -> str:
    """Valide une URL UnifiedPush HTTPS avec protection SSRF (IP publiques uniquement par défaut).

    Renvoie l'URL d'origine nettoyée (l'enregistrement garde le nom d'hôte) ;
    l'épinglage IP n'est appliqué qu'au moment de l'envoi.
    """
    _resolve_unifiedpush_target(endpoint)
    return (endpoint or "").strip()


def _send_single_unifiedpush(endpoint: str, payload_bytes: bytes) -> bool:
    try:
        # Anti-TOCTOU : connexion sur l'IP validée, SNI/Host sur le nom d'hôte.
        pinned_url, host, _ip = _resolve_unifiedpush_target(endpoint)
    except ValueError:
        return True
    try:
        with httpx.Client(timeout=10.0, follow_redirects=False) as client:
            resp = client.post(
                pinned_url,
                content=payload_bytes,
                headers={
                    "Host": host,
                    "Content-Type": "application/json",
                    "TTL": "3600",
                    "Urgency": "high",
                },
                extensions={"sni_hostname": host},
            )
        if resp.status_code in (404, 410):
            return False  # Abonnement expiré à nettoyer
        return True
    except Exception:
        return True


def _should_notify_recipient(rec: dict, sender_id: int, mentioned_usernames: set[str]) -> tuple[bool, bool]:
    is_mentioned = (rec.get("username") or "").lower() in mentioned_usernames
    if int(rec.get("channel_muted") or 0) == 1 and not is_mentioned:
        return False, is_mentioned
    eff_status = manager.get_effective_status(rec["user_id"])
    pref_status = rec.get("status") or "online"
    if (eff_status == "busy" or pref_status == "busy") and not is_mentioned:
        try:
            vips = json.loads(rec.get("vip_user_ids") or "[]")
        except Exception:
            vips = []
        if sender_id not in vips:
            return False, is_mentioned
    return True, is_mentioned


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
        sp_cur = await db.execute("SELECT space_id FROM channels WHERE id = ?", (channel_id,))
        sp_row = await sp_cur.fetchone()
        space_id = int(sp_row["space_id"]) if sp_row else 1

        if channel_type == "public":
            # Cloisonnement espace : comme pour UnifiedPush, seuls les membres
            # de l'espace du canal peuvent recevoir une notification (C2).
            cur = await db.execute(
                """
                SELECT s.id, s.user_id, s.endpoint, s.p256dh, s.auth, u.username, u.status, u.vip_user_ids,
                       COALESCE(cr.muted, 0) AS channel_muted
                FROM push_subscriptions s
                JOIN users u ON u.id = s.user_id
                JOIN space_members sm ON sm.space_id = ? AND sm.user_id = s.user_id
                LEFT JOIN channel_reads cr ON cr.user_id = s.user_id AND cr.channel_id = ?
                WHERE s.user_id != ?
                """,
                (space_id, channel_id, sender_id),
            )
            up_cur = await db.execute(
                """
                SELECT s.id, s.user_id, s.endpoint, u.username, u.status, u.vip_user_ids,
                       COALESCE(cr.muted, 0) AS channel_muted
                FROM unifiedpush_subscriptions s
                JOIN users u ON u.id = s.user_id
                JOIN space_members sm ON sm.space_id = ? AND sm.user_id = s.user_id
                LEFT JOIN channel_reads cr ON cr.user_id = s.user_id AND cr.channel_id = ?
                WHERE s.user_id != ?
                """,
                (space_id, channel_id, sender_id),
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
            up_cur = await db.execute(
                f"""
                SELECT s.id, s.user_id, s.endpoint, u.username, u.status, u.vip_user_ids,
                       COALESCE(cr.muted, 0) AS channel_muted
                FROM unifiedpush_subscriptions s
                JOIN users u ON u.id = s.user_id
                LEFT JOIN channel_reads cr ON cr.user_id = s.user_id AND cr.channel_id = ?
                WHERE s.user_id IN ({placeholders})
                """,
                [channel_id, *targets],
            )
        subs = [dict(r) for r in await cur.fetchall()]
        up_subs = [dict(r) for r in await up_cur.fetchall()]
    finally:
        await db.close()

    if not subs and not up_subs:
        return

    channel_suffix = f" (#{channel_name})" if channel_name and channel_type != "dm" else ""
    default_title = f"{sender_name}{channel_suffix}"
    mention_title = f"{sender_name} t'a mentionné{channel_suffix}"
    body = (content or "Nouveau média reçu")[:180]
    mentioned_usernames = extract_mentions(content)

    expired_ids: list[int] = []
    for s in subs:
        should_send, is_mentioned = _should_notify_recipient(s, sender_id, mentioned_usernames)
        if not should_send:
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

    expired_up_ids: list[int] = []
    for s in up_subs:
        should_send, is_mentioned = _should_notify_recipient(s, sender_id, mentioned_usernames)
        if not should_send:
            continue

        payload_bytes = json.dumps(
            {
                "title": mention_title if is_mentioned else default_title,
                "body": body,
                "channel_id": channel_id,
                "space_id": space_id,
                "channel_name": channel_name,
                "sender": sender_name,
                "mention": is_mentioned,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        try:
            ok = await asyncio.wait_for(
                asyncio.to_thread(_send_single_unifiedpush, s["endpoint"], payload_bytes), timeout=15.0
            )
        except asyncio.TimeoutError:
            ok = True
        if not ok:
            expired_up_ids.append(s["id"])

    if expired_ids or expired_up_ids:
        db = await get_db()
        try:
            if expired_ids:
                placeholders = ",".join("?" * len(expired_ids))
                await db.execute(f"DELETE FROM push_subscriptions WHERE id IN ({placeholders})", expired_ids)
            if expired_up_ids:
                placeholders = ",".join("?" * len(expired_up_ids))
                await db.execute(f"DELETE FROM unifiedpush_subscriptions WHERE id IN ({placeholders})", expired_up_ids)
            await db.commit()
        finally:
            await db.close()
