import os
import secrets
from datetime import datetime, timedelta, timezone
import bcrypt
import jwt
from fastapi import HTTPException, Request, status

from .database import get_db

DATA_DIR = os.getenv("DATA_DIR", "/data")
COOKIE_NAME = "conv_token"
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
ALGORITHM = "HS256"
TOKEN_TTL_DAYS = 7

_WEAK_SECRETS = {
    "change-moi-par-une-cle-aleatoire",
    "changeme",
    "secret",
    "secret_key",
    "password",
    "default",
}


def _load_secret_key() -> str:
    env_key = os.getenv("SECRET_KEY")
    if env_key is not None:
        cleaned = env_key.strip()
        if len(cleaned) < 32 or cleaned.lower() in _WEAK_SECRETS:
            raise RuntimeError(
                "SECRET_KEY invalide : doit contenir au moins 32 caractères aléatoires (placeholder refusé)."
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


SECRET_KEY = _load_secret_key()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))


def create_token(user_id: int, username: str, role: str) -> str:
    payload = {
        "sub": str(user_id),
        "username": username,
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(days=TOKEN_TTL_DAYS),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> dict | None:
    try:
        data = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        data["id"] = int(data["sub"])
        return data
    except jwt.PyJWTError:
        return None


async def get_current_user(request: Request) -> dict:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Non authentifié")
    token_data = decode_token(token)
    if not token_data:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expirée")

    db = await get_db()
    try:
        cur = await db.execute(
            "SELECT id, username, role, totp_enabled FROM users WHERE id = ?",
            (token_data["id"],),
        )
        row = await cur.fetchone()
    finally:
        await db.close()

    if not row:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Compte inexistant ou supprimé")
    return {
        "id": row["id"],
        "username": row["username"],
        "role": row["role"],
        "totp_enabled": bool(row["totp_enabled"]),
    }
