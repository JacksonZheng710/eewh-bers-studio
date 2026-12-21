"""Generate crisp multi-resolution brand icons for EEWH-BERS Studio (Win .ico, macOS 1024px .png, web favicon)."""

from __future__ import annotations

from pathlib import Path
import struct
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "apps" / "desktop"
BUILD_DIR = DESKTOP / "build"
PUBLIC_DIR = DESKTOP / "public"


def render_master_icon(size: int = 2048) -> Image.Image:
    """Render supersampled 2048px architectural + green energy brand icon."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # 1. Rounded squircle background with rich emerald -> deep teal vertical gradient
    pad = int(size * 0.06)
    rad = int(size * 0.22)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([pad, pad, size - pad, size - pad], radius=rad, fill=255)

    grad = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grad)
    c_top = (6, 95, 70)      # Deep emerald (#065F46)
    c_mid = (4, 120, 87)     # Brand primary (#047857)
    c_bot = (13, 148, 136)   # Teal accent (#0D9488)
    for y in range(pad, size - pad):
        t = (y - pad) / max(1, (size - 2 * pad))
        if t < 0.55:
            u = t / 0.55
            r = int(c_top[0] + (c_mid[0] - c_top[0]) * u)
            g = int(c_top[1] + (c_mid[1] - c_top[1]) * u)
            b = int(c_top[2] + (c_mid[2] - c_top[2]) * u)
        else:
            u = (t - 0.55) / 0.45
            r = int(c_mid[0] + (c_bot[0] - c_mid[0]) * u)
            g = int(c_mid[1] + (c_bot[1] - c_mid[1]) * u)
            b = int(c_mid[2] + (c_bot[2] - c_mid[2]) * u)
        gdraw.line([(pad, y), (size - pad, y)], fill=(r, g, b, 255))
    img.paste(grad, (0, 0), mask)

    # Subtle inner border highlight
    draw = ImageDraw.Draw(img)
    inset = int(size * 0.085)
    draw.rounded_rectangle(
        [inset, inset, size - inset, size - inset],
        radius=int(size * 0.195),
        outline=(255, 255, 255, 42),
        width=max(4, size // 180),
    )

    # 2. Modern architectural twin-tower silhouette (crisp white)
    white = (255, 255, 255, 250)
    soft_mint = (209, 250, 229, 240)
    gold = (251, 191, 36, 255)  # Warm energy amber (#FBBF24)

    base_y = int(size * 0.77)
    # Left tall tower (slanted green roof)
    draw.polygon([
        (int(size * 0.22), base_y),
        (int(size * 0.22), int(size * 0.34)),
        (int(size * 0.46), int(size * 0.24)),
        (int(size * 0.46), base_y),
    ], fill=white)

    # Right stepped wing
    draw.polygon([
        (int(size * 0.50), base_y),
        (int(size * 0.50), int(size * 0.44)),
        (int(size * 0.76), int(size * 0.37)),
        (int(size * 0.76), base_y),
    ], fill=soft_mint)

    # Architectural floor window cutouts (emerald slots)
    slot_color = (4, 110, 82, 255)
    for row in range(4):
        wy = int(size * (0.40 + row * 0.085))
        draw.rounded_rectangle(
            [int(size * 0.27), wy, int(size * 0.41), wy + int(size * 0.042)],
            radius=int(size * 0.01),
            fill=slot_color,
        )
    for row in range(3):
        wy = int(size * (0.49 + row * 0.085))
        draw.rounded_rectangle(
            [int(size * 0.55), wy, int(size * 0.71), wy + int(size * 0.042)],
            radius=int(size * 0.01),
            fill=(10, 128, 110, 255),
        )

    # Ground datum bar (engineering baseline)
    draw.rounded_rectangle(
        [int(size * 0.17), base_y + int(size * 0.018), int(size * 0.83), base_y + int(size * 0.056)],
        radius=int(size * 0.019),
        fill=white,
    )

    # 3. Crisp geometric energy bolt + leaf badge (top-right solar/BERS energy emblem)
    cx, cy, cr = int(size * 0.69), int(size * 0.25), int(size * 0.125)
    draw.ellipse([cx - cr, cy - cr, cx + cr, cy + cr], fill=gold)
    # Energy bolt inside golden circle
    bolt = [
        (cx + int(cr * 0.12), cy - int(cr * 0.62)),
        (cx - int(cr * 0.42), cy + int(cr * 0.08)),
        (cx - int(cr * 0.02), cy + int(cr * 0.08)),
        (cx - int(cr * 0.16), cy + int(cr * 0.64)),
        (cx + int(cr * 0.44), cy - int(cr * 0.08)),
        (cx + int(cr * 0.04), cy - int(cr * 0.08)),
    ]
    draw.polygon(bolt, fill=(6, 78, 59, 255))

    return img


def main() -> None:
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)

    master = render_master_icon(2048)

    # 1024x1024 PNG for macOS electron-builder & Linux
    icon_1024 = master.resize((1024, 1024), Image.Resampling.LANCZOS)
    icon_png_path = BUILD_DIR / "icon.png"
    icon_1024.save(icon_png_path, format="PNG")

    # 256x256 PNG for web/Electron runtime window icon
    icon_256 = master.resize((256, 256), Image.Resampling.LANCZOS)
    icon_256.save(PUBLIC_DIR / "icon.png", format="PNG")

    # Multi-resolution Windows ICO (16, 24, 32, 48, 64, 128, 256)
    ico_sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    ico_path = BUILD_DIR / "icon.ico"
    master.save(ico_path, format="ICO", sizes=ico_sizes)
    master.save(PUBLIC_DIR / "favicon.ico", format="ICO", sizes=[(16, 16), (32, 32), (48, 48)])

    # Verify ICO header frame count & sizes
    raw = ico_path.read_bytes()
    reserved, ico_type, count = struct.unpack_from("<HHH", raw, 0)
    dims = []
    for i in range(count):
        w, h = struct.unpack_from("<BB", raw, 6 + i * 16)
        dims.append((256 if w == 0 else w, 256 if h == 0 else h))
    print(f"Generated {icon_png_path} (1024x1024) & {ico_path} (type={ico_type}, frames={count}: {dims})")


if __name__ == "__main__":
    main()
