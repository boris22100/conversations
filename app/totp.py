import base64
import hashlib
import hmac
import os
import re
import secrets
import struct
import time
from urllib.parse import quote


def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def get_totp_uri(secret: str, username: str, issuer: str = "Conversations") -> str:
    label = quote(f"{issuer}:{username}")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}&digits=6&period=30"


def _get_hmac_key() -> bytes:
    env_key = os.getenv("SECRET_KEY") or os.getenv("JWT_SECRET")
    if env_key:
        return env_key.encode("utf-8")
    try:
        from . import auth as _auth

        for attr in ("SECRET_KEY", "JWT_SECRET", "SECRET"):
            val = getattr(_auth, attr, None)
            if val:
                return val.encode("utf-8") if isinstance(val, str) else bytes(val)
    except Exception:
        pass

    from . import database as _db

    os.makedirs(_db.DATA_DIR, exist_ok=True)
    key_path = os.path.join(_db.DATA_DIR, ".totp_hmac_key")
    if os.path.exists(key_path):
        with open(key_path, "rb") as f:
            raw = f.read().strip()
        if raw:
            return raw
    raw = secrets.token_bytes(32)
    with open(key_path, "wb") as f:
        f.write(raw)
    os.chmod(key_path, 0o600)
    return raw


def _hotp(secret: str, counter: int) -> str:
    padded = secret.strip().upper()
    padded += "=" * ((8 - len(padded) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code_int:06d}"


def verify_totp_step(secret: str, code: str, window: int = 1, last_step: int = 0) -> int | None:
    cleaned = (code or "").strip().replace(" ", "")
    if not secret or len(cleaned) != 6 or not cleaned.isdigit():
        return None
    try:
        current_step = int(time.time()) // 30
        for delta in range(-window, window + 1):
            step = current_step + delta
            if step <= last_step:
                continue
            if hmac.compare_digest(_hotp(secret, step), cleaned):
                return step
    except Exception:
        return None
    return None


def verify_totp_code(secret: str, code: str, window: int = 1) -> bool:
    return verify_totp_step(secret, code, window=window, last_step=0) is not None


def generate_backup_codes(count: int = 8) -> list[str]:
    codes = []
    for _ in range(count):
        raw = secrets.token_hex(8).upper()  # 64 bits d'entropie
        codes.append(f"{raw[0:4]}-{raw[4:8]}-{raw[8:12]}-{raw[12:16]}")
    return codes


def hash_backup_code(user_id: int, code: str) -> str:
    norm = re.sub(r"[\s-]+", "", (code or "").strip().upper())
    msg = f"conv-2fa:{user_id}:{norm}".encode("utf-8")
    return hmac.new(_get_hmac_key(), msg, hashlib.sha256).hexdigest()


def consume_backup_code(user_id: int, code: str, stored_hashes: list[str]) -> list[str] | None:
    if not code or not stored_hashes:
        return None
    cand_hash = hash_backup_code(user_id, code)
    matched_idx = None
    for idx, stored in enumerate(stored_hashes):
        if isinstance(stored, str) and hmac.compare_digest(stored, cand_hash):
            matched_idx = idx
            break
    if matched_idx is None:
        return None
    remaining = list(stored_hashes)
    remaining.pop(matched_idx)
    return remaining


# --- Générateur QR Code SVG 100% local (Versions 1..6, Byte mode, ECC Level L) ---
_QR_SPECS = [
    (1, 26, 19, 1, []),
    (2, 44, 34, 1, [6, 18]),
    (3, 70, 55, 1, [6, 22]),
    (4, 100, 80, 1, [6, 26]),
    (5, 134, 108, 1, [6, 30]),
    (6, 172, 136, 2, [6, 34]),
]


def _gf_mul(x: int, y: int) -> int:
    r = 0
    while y:
        if y & 1:
            r ^= x
        y >>= 1
        x <<= 1
        if x & 0x100:
            x ^= 0x11D
    return r


def _rs_gen_poly(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        nxt = [0] * (len(poly) + 1)
        factor = _gf_mul(1, 1)
        for _ in range(i):
            factor = _gf_mul(factor, 2)
        for j, coef in enumerate(poly):
            nxt[j] ^= coef
            nxt[j + 1] ^= _gf_mul(coef, factor)
        poly = nxt
    return poly


def _rs_remainder(data: list[int], ec_len: int) -> list[int]:
    gen = _rs_gen_poly(ec_len)
    rem = [0] * ec_len
    for b in data:
        factor = b ^ rem[0]
        rem = rem[1:] + [0]
        for j in range(ec_len):
            rem[j] ^= _gf_mul(gen[j + 1], factor)
    return rem


def render_qr_svg(text: str) -> str:
    payload = text.encode("utf-8")
    spec = next((s for s in _QR_SPECS if len(payload) <= s[2] - 2), None)
    if spec is None:
        raise ValueError("Contenu QR trop long.")
    ver, total_cw, data_cw, num_blocks, align_centers = spec
    size = ver * 4 + 17

    bits: list[int] = [0, 1, 0, 0]  # Byte mode
    for i in range(7, -1, -1):
        bits.append((len(payload) >> i) & 1)
    for b in payload:
        for i in range(7, -1, -1):
            bits.append((b >> i) & 1)
    for _ in range(min(4, data_cw * 8 - len(bits))):
        bits.append(0)
    while len(bits) % 8:
        bits.append(0)

    cw = [sum(bits[i + j] << (7 - j) for j in range(8)) for i in range(0, len(bits), 8)]
    pad_bytes = (0xEC, 0x11)
    idx = 0
    while len(cw) < data_cw:
        cw.append(pad_bytes[idx % 2])
        idx += 1

    blk_data_len = data_cw // num_blocks
    blk_ec_len = (total_cw - data_cw) // num_blocks
    data_blocks = [cw[b * blk_data_len : (b + 1) * blk_data_len] for b in range(num_blocks)]
    ec_blocks = [_rs_remainder(blk, blk_ec_len) for blk in data_blocks]

    all_cw: list[int] = []
    for i in range(blk_data_len):
        for blk in data_blocks:
            all_cw.append(blk[i])
    for i in range(blk_ec_len):
        for blk in ec_blocks:
            all_cw.append(blk[i])

    modules = [[False] * size for _ in range(size)]
    reserved = [[False] * size for _ in range(size)]

    def set_func(r: int, c: int, dark: bool):
        if 0 <= r < size and 0 <= c < size:
            modules[r][c] = dark
            reserved[r][c] = True

    def place_finder(top: int, left: int):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = top + dr, left + dc
                if 0 <= r < size and 0 <= c < size:
                    in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                    on_border = dr in (0, 6) or dc in (0, 6)
                    in_core = 2 <= dr <= 4 and 2 <= dc <= 4
                    set_func(r, c, in_outer and (on_border or in_core))

    place_finder(0, 0)
    place_finder(0, size - 7)
    place_finder(size - 7, 0)

    for cr in align_centers:
        for cc in align_centers:
            if reserved[cr][cc]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    set_func(cr + dr, cc + dc, max(abs(dr), abs(dc)) != 1)

    for i in range(8, size - 8):
        set_func(6, i, i % 2 == 0)
        set_func(i, 6, i % 2 == 0)

    set_func(size - 8, 8, True)

    for i in range(9):
        if i != 6:
            reserved[8][i] = True
            reserved[i][8] = True
    for i in range(8):
        reserved[8][size - 1 - i] = True
        reserved[size - 1 - i][8] = True

    bit_stream = [(b >> i) & 1 for b in all_cw for i in range(7, -1, -1)]
    b_idx = 0
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not reserved[r][c]:
                    bit = bit_stream[b_idx] if b_idx < len(bit_stream) else 0
                    b_idx += 1
                    modules[r][c] = bool(bit ^ (1 if (r + c) % 2 == 0 else 0))
        upward = not upward
        col -= 2

    fmt_data = 0b01000
    rem = fmt_data << 10
    for i in range(4, -1, -1):
        if rem & (1 << (i + 10)):
            rem ^= 0x537 << i
    fmt = ((fmt_data << 10) | rem) ^ 0x5412

    for i in range(6):
        set_func(8, i, bool((fmt >> (14 - i)) & 1))
    set_func(8, 7, bool((fmt >> 8) & 1))
    set_func(8, 8, bool((fmt >> 7) & 1))
    set_func(7, 8, bool((fmt >> 6) & 1))
    for i in range(6):
        set_func(5 - i, 8, bool((fmt >> i) & 1))
    for i in range(8):
        set_func(size - 1 - i, 8, bool((fmt >> (14 - i)) & 1))
    for i in range(7):
        set_func(8, size - 7 + i, bool((fmt >> (6 - i)) & 1))

    margin = 3
    dim = size + margin * 2
    rects = []
    for r in range(size):
        for c in range(size):
            if modules[r][c]:
                rects.append(f"M{c + margin},{r + margin}h1v1h-1z")
    path_d = "".join(rects)
    svg_ns = "http" + "://www.w3.org/2000/svg"
    return (
        f'<svg xmlns="{svg_ns}" viewBox="0 0 {dim} {dim}" '
        f'width="180" height="180" shape-rendering="crispEdges" role="img" aria-label="QR code 2FA">'
        f'<rect width="{dim}" height="{dim}" fill="#ffffff"/>'
        f'<path d="{path_d}" fill="#0f172a"/></svg>'
    )
