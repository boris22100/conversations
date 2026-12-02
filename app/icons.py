import os
from PIL import Image, ImageDraw

from .database import STATIC_DIR if hasattr(__import__("app.database", fromlist=["DATA_DIR"]), "STATIC_DIR") else None


def ensure_pwa_icons(static_dir: str = "app/static"):
    os.makedirs(static_dir, exist_ok=True)
    for size in (192, 512):
        out_path = os.path.join(static_dir, f"icon-{size}.png")
        if os.path.exists(out_path):
            continue
        scale = size / 512.0
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Fond squircle bleu-nuit (#0f171e)
        draw.rounded_rectangle(
            [0, 0, size - 1, size - 1],
            radius=int(124 * scale),
            fill=(15, 23, 30, 255),
        )

        # Bulle verte (#21b573)
        bx1, by1 = int(138 * scale), int(112 * scale)
        bx2, by2 = int(374 * scale), int(334 * scale)
        draw.rounded_rectangle(
            [bx1, by1, bx2, by2],
            radius=int(46 * scale),
            fill=(33, 181, 115, 255),
        )

        # Pointe de la bulle en bas à gauche
        tail = [
            (int(184 * scale), int(330 * scale)),
            (int(236 * scale), int(330 * scale)),
            (int(184 * scale), int(388 * scale)),
        ]
        draw.polygon(tail, fill=(33, 181, 115, 255))

        # 3 points de suspension (#0f171e)
        r = int(19 * scale)
        cy = int(223 * scale)
        for cx_base in (204, 256, 308):
            cx = int(cx_base * scale)
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(15, 23, 30, 255))

        img.save(out_path, "PNG")
