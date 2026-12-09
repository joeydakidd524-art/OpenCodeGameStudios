#!/usr/bin/env python3
"""Draw the Habit Quest Valentine cover (1024x1024 PNG) with Pillow:
a schoolboy with a bright sword chasing love (big heart + princess on her
castle balcony) through the hedge maze. Deterministic flat illustration.
Output: downloads/habit-quest-v0.6-valentine/cover-valentine.png
"""

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path("downloads/habit-quest-v0.6-valentine/cover-valentine.png")
SS = 3  # supersample factor: draw at 3072, downscale to 2048 for smooth edges
W = H = 1024 * SS


def font(size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        "/data/user/0/ai.antigem/files/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
        "/data/user/0/ai.antigem/files/usr/share/fonts/TTF/DejaVuSansCondensed-Bold.ttf",
        "/data/user/0/ai.antigem/files/usr/share/fonts/TTF/DejaVuSans.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size * SS)
    return ImageFont.load_default()


def heart(draw: ImageDraw.ImageDraw, cx: float, cy: float, s: float, color: str) -> None:
    r = s * 0.5
    draw.ellipse([cx - r, cy - r * 0.9, cx, cy + r * 0.4], fill=color)
    draw.ellipse([cx, cy - r * 0.9, cx + r, cy + r * 0.4], fill=color)
    draw.polygon([(cx - r, cy - r * 0.1), (cx + r, cy - r * 0.1), (cx, cy + r * 1.15)], fill=color)
    draw.ellipse([cx - r * 0.55, cy - r * 0.55, cx - r * 0.15, cy - r * 0.15], fill="#ffffff")


def outlined_text(draw, xy, text, fnt, fill, outline, width=4):
    x, y = xy
    for dx in (-width, 0, width):
        for dy in (-width, 0, width):
            if dx or dy:
                draw.text((x + dx, y + dy), text, font=fnt, fill=outline, anchor="ma")
    draw.text(xy, text, font=fnt, fill=fill, anchor="ma")


class ScaledDraw:
    """Proxy around ImageDraw that scales geometry by SS (arc/pieslice angles untouched)."""

    def __init__(self, draw):
        self._d = draw

    def _s(self, v):
        if isinstance(v, (list, tuple)):
            return [self._s(x) for x in v]
        if isinstance(v, (int, float)):
            return v * SS
        return v

    def __getattr__(self, name):
        attr = getattr(self._d, name)
        if not callable(attr):
            return attr

        def wrapper(*args, **kw):
            if name in ("arc", "pieslice") and len(args) >= 3:
                args = (self._s(args[0]), args[1], args[2]) + tuple(self._s(a) for a in args[3:])
            else:
                args = tuple(self._s(a) for a in args)
            if "width" in kw:
                kw["width"] = kw["width"] * SS
            if "radius" in kw:
                kw["radius"] = kw["radius"] * SS
            return attr(*args, **kw)

        return wrapper


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(42)
    img = Image.new("RGB", (W, H), "#ffc2d4")
    d = ImageDraw.Draw(img)
    raw = d
    d = ScaledDraw(d)

    # sky gradient (valentine sunset)
    top = (247, 168, 196)
    mid = (255, 194, 212)
    low = (255, 229, 236)
    for y in range(0, 620 * SS):
        t = y / (620.0 * SS)
        if t < 0.55:
            k = t / 0.55
            c = tuple(int(top[i] + (mid[i] - top[i]) * k) for i in range(3))
        else:
            k = (t - 0.55) / 0.45
            c = tuple(int(mid[i] + (low[i] - mid[i]) * k) for i in range(3))
        raw.line([(0, y), (W, y)], fill=c)

    # sun + glow
    for r, col in [(120, "#ffe9f0"), (95, "#fff3b0"), (72, "#ffdf6b")]:
        d.ellipse([790 - r, 185 - r, 790 + r, 185 + r], fill=col)
    # clouds
    for cx, cy, s in [(180, 150, 70), (430, 110, 55), (640, 260, 48)]:
        for dx, dy, r in [(-s, 8, s * 0.55), (0, 0, s * 0.75), (s, 10, s * 0.5), (0, 14, s * 0.8)]:
            d.ellipse([cx + dx - r, cy + dy - r * 0.62, cx + dx + r, cy + dy + r * 0.62], fill="#fff0f5")

    # distant hills
    d.polygon([(0, 560), (260, 480), (520, 545), (760, 470), (1024, 550), (1024, 640), (0, 640)], fill="#8fbf7a")

    # castle on the right hill
    castle_x = 700
    d.rectangle([castle_x, 360, castle_x + 280, 580], fill="#b8a6b8")
    d.rectangle([castle_x + 95, 300, castle_x + 185, 580], fill="#c4b2c4")
    for tx in (castle_x, castle_x + 95, castle_x + 205):
        tw = 75 if tx != castle_x + 95 else 90
        d.rectangle([tx, 330, tx + tw, 580], fill="#a894a8")
        d.polygon([(tx - 10, 335), (tx + tw / 2, 255), (tx + tw + 10, 335)], fill="#e63950")
        d.polygon([(tx + tw / 2, 255), (tx + tw / 2 + 34, 268), (tx + tw / 2, 282)], fill="#ffd94a")
    for wx, wy in [(730, 420), (770, 420), (880, 420), (920, 420), (830, 360), (810, 480), (900, 480)]:
        d.rectangle([wx, wy, wx + 18, wy + 30], fill="#ffe27a")
    # balcony + princess (small, waving)
    d.rectangle([castle_x + 102, 392, castle_x + 178, 404], fill="#8a5a33")
    px, py = castle_x + 140, 392
    d.polygon([(px - 16, py), (px + 16, py), (px + 8, py - 34), (px - 8, py - 34)], fill="#ff8fa3")
    d.ellipse([px - 9, py - 52, px + 9, py - 34], fill="#f0c297")
    d.polygon([(px - 10, py - 50), (px, py - 62), (px + 10, py - 50)], fill="#ffd94a")
    d.line([(px + 7, py - 30), (px + 20, py - 44)], fill="#f0c297", width=5)

    # ground + winding path
    for y in range(620 * SS, H):
        t = (y - 620 * SS) / (H - 620 * SS)
        c = tuple(int(122 + (86 - 122) * t) for _ in range(1)), 
        col = (int(122 - 36 * t), int(174 - 34 * t), int(90 - 20 * t))
        raw.line([(0, y), (W, y)], fill=col)
    path_pts = [(60, 1050), (260, 900), (470, 780), (650, 680), (800, 610), (850, 580)]
    d.line(path_pts, fill="#e8d5b0", width=92, joint="curve")
    d.line(path_pts, fill="#f2e3c2", width=64, joint="curve")

    # hedge maze blocks (rows with gaps)
    hedge = "#2f6b4f"
    hedge_top = "#3f8a66"
    rows = [(660, [(0, 300), (430, 1024)]), (800, [(120, 560), (700, 1024)]), (935, [(0, 380), (620, 1024)])]
    for y, spans in rows:
        for x0, x1 in spans:
            d.rounded_rectangle([x0, y, x1, y + 52], radius=26, fill=hedge)
            d.rounded_rectangle([x0, y, x1, y + 18], radius=9, fill=hedge_top)
    # flowers in grass
    for _ in range(90):
        fx, fy = rng.randrange(10, 1014), rng.randrange(640, 1010)
        col = rng.choice(["#ff8fa3", "#ffffff", "#ffd94a", "#ff6b81"])
        d.ellipse([fx - 4, fy - 4, fx + 4, fy + 4], fill=col)

    # the big heart he chases + trail
    heart(d, 648, 405, 155, "#ffb3c2")
    heart(d, 648, 405, 122, "#ff8fa3")
    heart(d, 648, 405, 95, "#e63950")
    for (hx, hy, hs, col) in [(540, 520, 34, "#ff6b81"), (455, 600, 26, "#ff8fa3"),
                              (590, 300, 30, "#ff6b81"), (250, 300, 24, "#ffb3c2"),
                              (140, 420, 30, "#ff8fa3"), (930, 200, 34, "#ff6b81")]:
        heart(d, hx, hy, hs, col)

    # ---- boy (centre-left, running right, sword raised) ----
    bx, by = 330, 880  # feet ground point
    d.ellipse([bx - 95, by - 18, bx + 105, by + 14], fill="#4a7a45")  # shadow
    # motion lines
    for my in (660, 705, 750):
        d.line([(120, my), (235, my)], fill="#ffd6e0", width=6)
    # scarf flutter behind
    d.polygon([(315, 700), (228, 718), (298, 742)], fill="#e63950")
    # back leg (trailing) + front leg (striding)
    d.line([(322, 792), (282, 842), (250, 892)], fill="#3a3f4a", width=17)
    d.ellipse([228, 882, 268, 904], fill="#8a5a33")
    d.line([(348, 792), (382, 832), (418, 882)], fill="#3a3f4a", width=17)
    d.ellipse([400, 872, 442, 894], fill="#8a5a33")
    # shorts + blazer
    d.rounded_rectangle([304, 768, 368, 818], radius=10, fill="#7a7f8a")
    d.polygon([(300, 702), (372, 702), (366, 790), (306, 790)], fill="#26355e")
    d.polygon([(326, 702), (350, 702), (338, 748)], fill="#f2efe4")
    d.polygon([(333, 706), (343, 706), (338, 744)], fill="#b33a3a")
    # satchel (back side)
    d.rectangle([272, 728, 308, 778], fill="#8a5a33")
    d.rectangle([272, 728, 308, 748], fill="#6e4525")
    d.line([(272, 738), (308, 738)], fill="#5a3a22", width=3)
    # back arm swinging
    d.line([(314, 722), (268, 762)], fill="#f0c297", width=14)
    # head
    hx, hy, hr = 340, 655, 40
    d.ellipse([hx - hr, hy - hr, hx + hr, hy + hr], fill="#f0c297")
    d.pieslice([hx - hr, hy - hr - 4, hx + hr, hy + 22], start=180, end=360, fill="#5a4030")
    d.rectangle([hx - hr, hy - 14, hx + hr, hy - 2], fill="#5a4030")
    d.ellipse([hx + 14, hy + 2, hx + 23, hy + 11], fill="#241a12")  # eye (facing right)
    d.arc([hx + 8, hy + 8, hx + 34, hy + 28], start=15, end=150, fill="#8a5a40", width=3)
    d.ellipse([hx + 20, hy + 14, hx + 33, hy + 24], fill="#f2a0a0")  # blush
    # front arm + bright sword raised toward the heart
    d.line([(362, 722), (418, 696)], fill="#f0c297", width=14)
    d.line([(418, 696), (438, 684)], fill="#8a5a33", width=8)
    d.line([(430, 676), (446, 692)], fill="#d9a441", width=7)  # guard
    d.line([(442, 688), (532, 596)], fill="#dfe6ee", width=11)
    d.line([(444, 690), (524, 604)], fill="#ffffff", width=4)
    d.polygon([(532, 596), (514, 610), (534, 616)], fill="#dfe6ee")
    # sparkle at sword tip
    sx, sy = 540, 588
    for dx, dy in [(-14, 0), (14, 0), (0, -14), (0, 14)]:
        d.line([(sx, sy), (sx + dx, sy + dy)], fill="#ffe27a", width=4)

    # titles
    outlined_text(d, (512, 58), "HABIT QUEST", font(88), "#fff5f7", "#7a1f3d", 5)
    outlined_text(d, (512, 160), "ROAD TO THE PRINCESS", font(38), "#8e2450", "#ffe5ec", 3)
    outlined_text(d, (512, 940), "VALENTINE EDITION", font(44), "#fff5f7", "#7a1f3d", 4)

    img = img.resize((2048, 2048), Image.LANCZOS)
    img.save(OUT)
    print(f"cover written: {OUT} ({OUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
