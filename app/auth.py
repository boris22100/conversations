import asyncio
import os
import secrets
from datetime import datetime, timedelta, timezone
import bcrypt
import jwt
from fastapi import HTTPException, Request, WebSocket, status

from .database import get_db

DATA_DIR = os.getenv("DATA_DIR", "/data")
COOKIE_NAME = "conv_token"
# Par défaut : cookie Secure (HTTPS requis). Une instance volontairement en HTTP
# clair doit poser explicitement COOKIE_SECURE=false (déconseillé hors réseau de confiance).
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true").lower() == "true"
ALGORITHM = "HS256"
TOKEN_TTL_DAYS = 7

# Valeurs d'exemple documentées (README, docker-compose) : refusées au démarrage
# pour éviter qu'une instance ne signe ses JWT avec une clé publique.
_WEAK_SECRETS = {
    "change-moi-par-une-cle-aleatoire",
    "remplace-moi-par-une-cle-aleatoire-de-plus-de-32-caracteres",
    "une-cle-aleatoire-de-plus-de-32-caracteres",
    "un-jeton-secret-prometheus",
    "votre-secret-oidc",
    "changeme",
    "change_me",
    "secret",
    "secret_key",
    "password",
    "default",
}

# Fragments interdits dans toute valeur de secret configurée.
_PLACEHOLDER_MARKERS = (
    "remplace",
    "change-moi",
    "change_me",
    "changeme",
    "cle-aleatoire",
    "clé-aleatoire",
    "exemple",
    "example",
    "placeholder",
)


def is_placeholder_secret(value: str) -> bool:
    """Détecte une valeur de secret copiée depuis la documentation."""
    cleaned = (value or "").strip().lower()
    if not cleaned:
        return False
    if cleaned in _WEAK_SECRETS:
        return True
    return any(marker in cleaned for marker in _PLACEHOLDER_MARKERS)


def validate_env_secrets() -> None:
    """Refuse de démarrer avec un secret d'exemple (commun #4)."""
    for name in ("SECRET_KEY", "SECRET_KEY_PREVIOUS", "METRICS_TOKEN", "OIDC_CLIENT_SECRET"):
        value = os.getenv(name, "").strip()
        if value and is_placeholder_secret(value):
            raise RuntimeError(
                f"{name} est défini avec une valeur d'exemple documentée : "
                "générez une valeur aléatoire (ex. python -c 'import secrets; print(secrets.token_urlsafe(48))')."
            )


def _load_secret_key() -> str:
    env_key = os.getenv("SECRET_KEY")
    if env_key is not None:
        cleaned = env_key.strip()
        if len(cleaned) < 32 or is_placeholder_secret(cleaned):
            raise RuntimeError(
                "SECRET_KEY invalide : doit contenir au moins 32 caractères aléatoires "
                "(placeholders et valeurs d'exemple refusés). Laissez la variable vide "
                "pour une génération automatique dans /data/.secret_key."
            )
        return cleaned
    os.makedirs(DATA_DIR, exist_ok=True)
    key_file = os.path.join(DATA_DIR, ".secret_key")
    if os.path.exists(key_file):
        with open(key_file, "r", encoding="utf-8") as f:
            return f.read().strip()
    new_key = secrets.token_urlsafe(48)
    with open(key_file, "w", encoding="utf-8") as f:
        f.write(new_key)
    os.chmod(key_file, 0o600)
    return new_key


def _load_previous_secret_keys() -> list[str]:
    """C13 : anciennes clés de signature, utilisées UNIQUEMENT au décodage.

    Permet une rotation de SECRET_KEY sans déconnecter toute l'instance :
    on pose l'ancienne valeur dans SECRET_KEY_PREVIOUS (plusieurs clés séparées
    par des virgules pour deux rotations successives), on change SECRET_KEY,
    puis on retire SECRET_KEY_PREVIOUS après expiration des anciens jetons (7 jours).
    """
    raw = os.getenv("SECRET_KEY_PREVIOUS", "")
    keys: list[str] = []
    for part in raw.split(","):
        cleaned = part.strip()
        if not cleaned:
            continue
        if len(cleaned) < 32 or is_placeholder_secret(cleaned):
            raise RuntimeError(
                "SECRET_KEY_PREVIOUS invalide : chaque clé doit contenir au moins 32 "
                "caractères aléatoires (placeholders et valeurs d'exemple refusés)."
            )
        keys.append(cleaned)
    return keys


SECRET_KEY = _load_secret_key()
_PREVIOUS_SECRET_KEYS = _load_previous_secret_keys()

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


# Hash factice : consommé via verify_password quand l'utilisateur n'existe pas,
# pour que le temps de réponse ne révèle pas l'existence d'un compte.
_DUMMY_HASH = "$2b$12$3zxxVJkXlOQvVVlTDdH2R.cungkmVgYGqyzauLJCC3jb06ueyDtTO"


def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))


async def verify_password_async(password: str, hashed: str) -> bool:
    # bcrypt (~100-300 ms) doit sortir de la boucle asyncio (K8).
    return await asyncio.to_thread(verify_password, password, hashed)


async def verify_password_or_dummy(password: str, hashed: str | None) -> bool:
    return await asyncio.to_thread(verify_password, password, hashed or _DUMMY_HASH)


async def bump_token_version(user_id: int) -> int:
    """Incrémente token_version : invalide tous les JWT émis pour ce compte (K5)."""
    db = await get_db()
    try:
        cur = await db.execute(
            "UPDATE users SET token_version = token_version + 1 WHERE id = ? RETURNING token_version",
            (user_id,),
        )
        row = await cur.fetchone()
        await db.commit()
        return int(row["token_version"]) if row else 0
    finally:
        await db.close()


# ---------------------------------------------------------------------------
# C11 : sessions par appareil
# ---------------------------------------------------------------------------


async def create_session(user_id: int, ip: str = "", user_agent: str = "", device_label: str = "") -> str:
    """Crée une ligne de session et renvoie son identifiant (sid)."""
    sid = secrets.token_urlsafe(24)
    db = await get_db()
    try:
        await db.execute(
            """
            INSERT INTO sessions (sid, user_id, ip, user_agent, device_label)
            VALUES (?, ?, ?, ?, ?)
            """,
            (sid, user_id, ip[:64], user_agent[:256], device_label[:64]),
        )
        await db.commit()
    finally:
        await db.close()
    return sid


async def is_session_valid(user_id: int, sid: str) -> bool:
    db = await get_db()
    try:
        cur = await db.execute(
            "SELECT 1 FROM sessions WHERE sid = ? AND user_id = ?", (sid, user_id)
        )
        return await cur.fetchone() is not None
    finally:
        await db.close()


async def revoke_session(user_id: int, sid: str) -> bool:
    db = await get_db()
    try:
        cur = await db.execute(
            "DELETE FROM sessions WHERE sid = ? AND user_id = ?", (sid, user_id)
        )
        await db.commit()
        return cur.rowcount > 0
    finally:
        await db.close()


async def revoke_all_sessions(user_id: int, except_sid: str | None = None) -> int:
    db = await get_db()
    try:
        if except_sid:
            cur = await db.execute(
                "DELETE FROM sessions WHERE user_id = ? AND sid != ?", (user_id, except_sid)
            )
        else:
            cur = await db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        await db.commit()
        return cur.rowcount
    finally:
        await db.close()


def create_token(
    user_id: int,
    username: str,
    role: str,
    token_version: int = 0,
    sid: str = "",
) -> str:
    payload = {
        "sub": str(user_id),
        "username": username,
        "role": role,
        "tver": int(token_version),
        "exp": datetime.now(timezone.utc) + timedelta(days=TOKEN_TTL_DAYS),
    }
    if sid:
        payload["sid"] = sid
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def _decode_with_key(token: str, key: str) -> dict | None:
    try:
        data = jwt.decode(token, key, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]})
        data["id"] = int(data["sub"])
        data["tver"] = int(data.get("tver", 0))
        data["sid"] = str(data.get("sid", ""))
        return data
    except (jwt.PyJWTError, ValueError, TypeError):
        return None


def decode_token(token: str) -> dict | None:
    """Décode un JWT avec la clé courante, puis les clés précédentes (C13, rotation)."""
    data = _decode_with_key(token, SECRET_KEY)
    if data is not None:
        return data
    for old_key in _PREVIOUS_SECRET_KEYS:
        data = _decode_with_key(token, old_key)
        if data is not None:
            return data
    return None


def _extract_bearer(auth_header: str | None) -> str | None:
    if not auth_header:
        return None
    parts = auth_header.strip().split(None, 1)
    if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
        return parts[1].strip()
    return None


def extract_request_token(request: Request) -> str | None:
    return _extract_bearer(request.headers.get("authorization")) or request.cookies.get(COOKIE_NAME)


def extract_ws_token(ws: WebSocket) -> str | None:
    return _extract_bearer(ws.headers.get("authorization")) or ws.cookies.get(COOKIE_NAME)


def is_mobile_client(request: Request) -> bool:
    return (request.headers.get("x-client-type") or "").strip().lower() == "mobile"


async def get_current_user(request: Request) -> dict:
    token = extract_request_token(request)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Non authentifié")
    token_data = decode_token(token)
    if not token_data:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expirée")

    db = await get_db()
    try:
        cur = await db.execute(
            "SELECT id, username, role, totp_enabled, token_version FROM users WHERE id = ?",
            (token_data["id"],),
        )
        row = await cur.fetchone()
    finally:
        await db.close()

    if not row:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Compte inexistant ou supprimé")
    # K5 : un jeton émis avant une déconnexion / rotation de secret de session est révoqué.
    if int(row["token_version"]) != int(token_data.get("tver", 0)):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session révoquée")
    # C11 : si le jeton porte un sid, la session doit encore exister (logout par appareil,
    # révocation sélective). Les jetons legacy sans sid restent acceptés (grace de migration).
    sid = token_data.get("sid", "")
    if sid and not await is_session_valid(token_data["id"], sid):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session révoquée")
    return {
        "id": row["id"],
        "username": row["username"],
        "role": row["role"],
        "totp_enabled": bool(row["totp_enabled"]),
        "sid": sid,
    }
