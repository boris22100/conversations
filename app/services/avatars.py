"""Avatars : traitement Pillow, stockage WebP 256×256, URLs — extrait de services/common.py (1.5 R3)."""

import os
import warnings
from io import BytesIO

from PIL import Image, ImageOps

from .. import database as db_mod

# M3 : 12 MP max (une image 5 Mo compressée peut décompresser des centaines de Mo).
Image.MAX_IMAGE_PIXELS = 12_000_000
warnings.simplefilter("error", Image.DecompressionBombWarning)  # 12→24 MP : erreur au lieu d'un simple avertissement

MAX_AVATAR_BYTES = 5 * 1024 * 1024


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
