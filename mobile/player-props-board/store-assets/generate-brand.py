#!/usr/bin/env python3
"""AMGPICKZ brand asset generator.

Draws the AMGPICKZ identity in the app's "2029 color wave" palette
(cyan -> indigo -> violet -> fuchsia on obsidian black) and writes every
store / PWA / Android asset. Pure Pillow, no external services.

Usage: python3 generate-brand.py
Fonts: expects orbitron.ttf + rajdhani-*.ttf next to this file (downloaded
from Google Fonts, OFL licensed).
"""
import os, math
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "amgpickz")
BG = (4, 5, 13)  # #04050d - the app's obsidian

WAVE = ["#67e8f9", "#22d3ee", "#818cf8", "#a78bfa", "#e879f9", "#f472b6"]
MUT = (142, 166, 200)
WHITE = (234, 246, 255)

F_ORB = os.path.join(HERE, "orbitron.ttf")
F_RAJ_B = os.path.join(HERE, "rajdhani-bold.ttf")
F_RAJ_M = os.path.join(HERE, "rajdhani-medium.ttf")


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lerp(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def wave_color(t):
    """Sample the 2029 wave at t in [0,1]."""
    t = max(0.0, min(1.0, t)) * (len(WAVE) - 1)
    i = min(int(t), len(WAVE) - 2)
    return lerp(hexrgb(WAVE[i]), hexrgb(WAVE[i + 1]), t - i)


def hgrad(w, stops=None, h=1):
    stops = stops or WAVE
    g = Image.new("RGB", (w, 1))
    px = g.load()
    for x in range(w):
        t = x / max(1, w - 1)
        c = wave_color(t) if stops is WAVE else None
        if c is None:
            tt = t * (len(stops) - 1)
            i = min(int(tt), len(stops) - 2)
            c = lerp(hexrgb(stops[i]), hexrgb(stops[i + 1]), tt - i)
        px[x, 0] = c
    return g.resize((w, h), Image.BILINEAR)


def vgrad(w, h, stops):
    g = Image.new("RGB", (1, h))
    px = g.load()
    for y in range(h):
        t = y / max(1, h - 1)
        tt = t * (len(stops) - 1)
        i = min(int(tt), len(stops) - 2)
        px[0, y] = lerp(hexrgb(stops[i]), hexrgb(stops[i + 1]), tt - i)
    return g.resize((w, h), Image.BILINEAR)


def radial_mask(w, h, power=2.4, res=192):
    """Smooth elliptical falloff that reaches exactly 0 at the edge (no seams)."""
    m = Image.new("L", (res, res))
    px = m.load()
    cx, cy = res / 2, res / 2
    for y in range(res):
        for x in range(res):
            dx = (x - cx) / cx
            dy = (y - cy) / cy
            d = math.sqrt(dx * dx + dy * dy)
            px[x, y] = int(255 * (max(0.0, 1.0 - d) ** power))
    return m.resize((w, h), Image.BILINEAR)


def glow(base, box, color, strength=1.0, falloff=1.0):
    """Add a soft radial glow (screen-like) into an RGB image."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        return
    m = radial_mask(w, h, power=2.4 * falloff).point(lambda v: int(v * strength))
    layer = Image.new("RGB", base.size, color)
    mask = Image.new("L", base.size, 0)
    mask.paste(m, (x0, y0))
    base.paste(ImageChops.screen(base, Image.composite(layer, Image.new("RGB", base.size, (0, 0, 0)), mask)), (0, 0))


def obsidian(w, h, glows=True, grid=False):
    im = Image.new("RGB", (w, h), BG)
    if glows:
        glow(im, (-int(w * .30), -int(h * .30), int(w * .55), int(h * .55)), hexrgb("#22d3ee"), .30, 1.4)
        glow(im, (int(w * .55), -int(h * .25), int(w * 1.25), int(h * .55)), hexrgb("#a78bfa"), .28, 1.4)
        glow(im, (int(w * .25), int(h * .70), int(w * .85), int(h * 1.30)), hexrgb("#f472b6"), .18, 1.5)
    if grid:
        ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        step = max(28, w // 34)
        for x in range(0, w, step):
            d.line([(x, 0), (x, h)], fill=(103, 210, 255, 16), width=1)
        for y in range(0, h, step):
            d.line([(0, y), (w, y)], fill=(167, 139, 250, 13), width=1)
        im = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")
    return im


def a_mark(S, glow_strength=.55):
    """Geometric 'A' monogram - sharp mountain apex, detached crossbar, spark."""
    ss = 4
    W = S * ss
    m = Image.new("L", (W, W), 0)
    d = ImageDraw.Draw(m)
    apex, bl, br = (0.5 * W, 0.05 * W), (0.05 * W, 0.95 * W), (0.95 * W, 0.95 * W)
    ia, il, ir = (0.5 * W, 0.36 * W), (0.335 * W, 0.95 * W), (0.665 * W, 0.95 * W)
    d.polygon([apex, br, ir, ia, il, bl], fill=255)
    cy, bh = 0.655 * W, 0.072 * W
    d.polygon([(0.30 * W, cy), (0.62 * W, cy), (0.64 * W, cy + bh), (0.32 * W, cy + bh)], fill=255)
    m = m.resize((S, S), Image.LANCZOS)
    fill = hgrad(S, WAVE, S).convert("RGBA")
    fill.putalpha(m)
    if glow_strength:
        gm = m.filter(ImageFilter.GaussianBlur(max(3, S * .03)))
        g = Image.new("RGBA", (S, S), wave_color(.45) + (0,))
        g.putalpha(gm.point(lambda v: int(v * glow_strength)))
        fill = Image.alpha_composite(g, fill)
    return fill


def spark(S, sr, color="#f472b6"):
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = cy = S / 2
    pts = []
    for k in range(8):
        ang = math.radians(k * 45 - 90)
        rr = sr if k % 2 == 0 else sr * .26
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    d.polygon(pts, fill=hexrgb(color) + (255,))
    halo = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(halo).polygon(pts, fill=hexrgb(color) + (150,))
    return Image.alpha_composite(halo.filter(ImageFilter.GaussianBlur(S * .06)), im)


def load(font_path, size, weight=None):
    f = ImageFont.truetype(font_path, size)
    if weight is not None:
        try:
            f.set_variation_by_axes([weight])
        except Exception:
            pass
    return f


def text_size(text, font, tracking=0.0):
    adv = sum(font.getlength(ch) for ch in text) + tracking * font.size * (len(text) - 1)
    b = font.getbbox(text)
    return int(math.ceil(adv)), b[3] - b[1]


def text_mask(text, font, tracking=0.0, pad=0):
    w, h = text_size(text, font, tracking)
    asc, desc = font.getmetrics()
    m = Image.new("L", (w + pad * 2, asc + desc + pad * 2), 0)
    d = ImageDraw.Draw(m)
    x = pad
    for ch in text:
        d.text((x, pad), ch, font=font, fill=255)
        x += font.getlength(ch) + tracking * font.size
    return m


def gradient_text(text, font, tracking=0.0, stops=None, glow_color=None, glow_strength=0, glow_radius=None):
    stops = stops or WAVE
    mask = text_mask(text, font, tracking)
    w, h = mask.size
    fill = hgrad(w, stops, h).convert("RGBA")
    fill.putalpha(mask)
    if glow_strength:
        r = glow_radius if glow_radius is not None else max(6, font.size * 0.22)
        gm = mask.filter(ImageFilter.GaussianBlur(r))
        gc = hexrgb(glow_color) if glow_color else wave_color(.55)
        g = Image.new("RGBA", (w, h), gc + (0,))
        a = gm.point(lambda v: int(v * glow_strength))
        g.putalpha(a)
        fill = Image.alpha_composite(g, fill)
    return fill


def paste_center(canvas, img, cx, cy):
    canvas.alpha_composite(img, (int(cx - img.width / 2), int(cy - img.height / 2)))


def rounded_mask(size, radius):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, size[0] - 1, size[1] - 1], radius=radius, fill=255)
    return m


def ring_gradient(size, width, cx=None, cy=None, r=None, alpha=255, stops=None):
    """Gradient circle ring drawn as short arc segments."""
    stops = stops or WAVE
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = size[0] / 2 if cx is None else cx
    cy = size[1] / 2 if cy is None else cy
    r = min(size) * .42 if r is None else r
    steps = 240
    for i in range(steps):
        a0 = i / steps * 360
        a1 = a0 + 360 / steps + 1.2
        t = i / steps
        d.arc([cx - r, cy - r, cx + r, cy + r], a0, a1, fill=wave_color(t) + (alpha,), width=width)
    return im


# ---------------------------------------------------------------- app icon
def make_icon_master(S=1024):
    im = obsidian(S, S)
    m = rounded_mask((S, S), int(S * .225))
    im = Image.composite(im, Image.new("RGB", (S, S), BG), m).convert("RGBA")
    # faint hex grid inside
    ov = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    hexr = S * .085
    for row in range(-1, 12):
        for col in range(-1, 9):
            cx = col * hexr * 1.74 + (hexr * .87 if row % 2 else 0)
            cy = row * hexr * 1.5
            pts = [(cx + hexr * math.cos(math.radians(60 * k + 30)), cy + hexr * math.sin(math.radians(60 * k + 30))) for k in range(6)]
            d.polygon(pts, outline=(103, 210, 255, 12))
    im = Image.alpha_composite(im, ov)
    # gradient ring
    im.alpha_composite(ring_gradient((S, S), int(S * .012), r=S * .40, alpha=200))
    # A monogram
    A = a_mark(int(S * .64))
    paste_center(im, A, S / 2, S * .50)
    sp = spark(int(S * .17), S * .048)
    im.alpha_composite(sp, (int(S * .64), int(S * .22)))
    return im


def make_adaptive_foreground(S=1024):
    """Android adaptive icon foreground: content inside the 66% safe zone."""
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    A = a_mark(int(S * .46))
    paste_center(im, A, S / 2, S / 2)
    sp = spark(int(S * .11), S * .032)
    im.alpha_composite(sp, (int(S * .59), int(S * .34)))
    return im


# ---------------------------------------------------------------- wordmark
def wordmark(target_w, weight=900, tracking=.09):
    f = load(F_ORB, 200, weight)
    t = gradient_text("AMGPICKZ", f, tracking, glow_color="#818cf8", glow_strength=.45, glow_radius=14)
    return t.resize((target_w, int(t.height * target_w / t.width)), Image.LANCZOS)


def tagline(text, target_w, color=MUT, tracking=.34, font_path=F_RAJ_M):
    f = load(font_path, 90)
    m = text_mask(text, f, tracking)
    fill = Image.new("RGBA", m.size, color + (255,))
    fill.putalpha(m)
    return fill.resize((target_w, int(fill.height * target_w / fill.width)), Image.LANCZOS)


# ---------------------------------------------------------------- compositions
def badge(size):
    b = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(b)
    r = int(size * .24)
    d.rounded_rectangle([2, 2, size - 3, size - 3], radius=r, fill=(7, 10, 24, 225), outline=(103, 210, 255, 80), width=max(2, size // 90))
    A = a_mark(int(size * .72))
    paste_center(b, A, size / 2, size * .52)
    sp = spark(int(size * .20), size * .055)
    b.alpha_composite(sp, (int(size * .60), int(size * .18)))
    return b


def sport_ticker(im, W, H, y, items="NBA  ·  NFL  ·  MLB  ·  NHL  ·  UFC  ·  NCAA"):
    f = load(F_RAJ_B, max(16, int(H * .034)))
    m = text_mask(items, f, .38)
    if m.width > W * .86:
        m = m.resize((int(W * .86), int(m.height * W * .86 / m.width)), Image.LANCZOS)
    t = Image.new("RGBA", m.size, MUT + (150,))
    t.putalpha(m)
    paste_center(im, t, W / 2, y)
    line = hgrad(int(W * .5), WAVE, 1).convert("RGBA")
    line.putalpha(70)
    im.alpha_composite(line, (int(W * .25), int(y + H * .035)))


def wave_arcs(im, W, H, cx, cy, r0, r1, step, alpha=55, a0=200, a1=340):
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    radii = list(range(int(r0), int(r1), int(step)))
    for i, rr in enumerate(radii):
        d.arc([cx - rr, cy - rr, cx + rr, cy + rr], a0, a1, fill=wave_color(i / max(1, len(radii) - 1)) + (alpha,), width=2)
    return Image.alpha_composite(im, ov)


def make_facebook_cover(W=1640, H=624):
    im = obsidian(W, H, grid=True).convert("RGBA")
    im = wave_arcs(im, W, H, W * .5, H * .98, H * .55, H * 1.35, H * .11, alpha=45, a0=200, a1=340)
    # stacked lockup, centered (safe for the mobile crop and the profile picture)
    bg = badge(120)
    im.alpha_composite(bg, (int(W / 2 - 60), int(H * .10)))
    wm = wordmark(700)
    im.alpha_composite(wm, (int(W / 2 - wm.width / 2), int(H * .335)))
    tg = tagline("SPORTS PICKS  ·  PLAYER STATS  ·  LIVE", 620)
    im.alpha_composite(tg, (int(W / 2 - tg.width / 2), int(H * .335) + wm.height + 22))
    sport_ticker(im, W, H, H * .895)
    return im.convert("RGB")


def make_app_cover(W=720, H=1280):
    im = obsidian(W, H).convert("RGBA")
    im = wave_arcs(im, W, H, W * .5, H * .52, W * .40, W * 1.15, W * .10, alpha=40, a0=0, a1=360)
    bg = badge(150)
    im.alpha_composite(bg, (int(W / 2 - 75), int(H * .255)))
    wm = wordmark(int(W * .84))
    im.alpha_composite(wm, (int(W * .08), int(H * .365)))
    tg = tagline("SPORTS PICKS  ·  PLAYER STATS  ·  LIVE", int(W * .66))
    im.alpha_composite(tg, (int(W / 2 - tg.width / 2), int(H * .365) + wm.height + 22))
    f = load(F_RAJ_M, 40)
    sl = text_mask("Where the players live.", f, .12)
    slf = Image.new("RGBA", sl.size, WHITE + (225,))
    slf.putalpha(sl)
    paste_center(im, slf, W / 2, H * .55)
    sport_ticker(im, W, H, H * .88)
    line = hgrad(W, WAVE, 3).convert("RGBA")
    line.putalpha(140)
    im.alpha_composite(line, (0, H - 3))
    return im.convert("RGB")


def make_og(W=1200, H=630):
    im = obsidian(W, H, grid=True).convert("RGBA")
    im = wave_arcs(im, W, H, W * .5, H * 1.05, H * .5, H * 1.4, H * .12, alpha=45)
    wm = wordmark(640)
    paste_center(im, wm, W / 2, H * .44)
    tg = tagline("SPORTS PICKS  ·  PLAYER STATS  ·  LIVE", 540)
    paste_center(im, tg, W / 2, H * .44 + wm.height / 2 + 28)
    sport_ticker(im, W, H, H * .89)
    line = hgrad(W, WAVE, 2).convert("RGBA")
    line.putalpha(110)
    im.alpha_composite(line, (0, H - 2))
    return im.convert("RGB")


def make_feature(W=1024, H=500):
    im = obsidian(W, H, grid=True).convert("RGBA")
    im = wave_arcs(im, W, H, W * .5, H * 1.2, H * .45, H * 1.5, H * .12, alpha=40)
    wm = wordmark(560)
    paste_center(im, wm, W / 2, H * .45)
    tg = tagline("SPORTS PICKS  ·  PLAYER STATS  ·  LIVE", 470)
    paste_center(im, tg, W / 2, H * .45 + wm.height / 2 + 24)
    return im.convert("RGB")


def make_splash_preview(W=720, H=1280):
    """Faithful mock of the in-app splash after the rebrand."""
    im = obsidian(W, H).convert("RGBA")
    letters = "AMGPICKZ"
    cols = ["#67e8f9", "#22d3ee", "#38bdf8", "#818cf8", "#a78bfa", "#c084fc", "#e879f9", "#f472b6"]
    f = load(F_ORB, 58, 900)
    tracking = .12
    tw = sum(f.getlength(c) for c in letters) + tracking * f.size * (len(letters) - 1)
    x = (W - tw) / 2
    y = H * .42
    for ch, col in zip(letters, cols):
        m = text_mask(ch, f)
        t = Image.new("RGBA", m.size, hexrgb(col) + (255,))
        t.putalpha(m)
        glow_m = m.filter(ImageFilter.GaussianBlur(9)).point(lambda v: int(v * .55))
        g = Image.new("RGBA", m.size, hexrgb(col) + (0,))
        g.putalpha(glow_m)
        im.alpha_composite(g, (int(x), int(y)))
        im.alpha_composite(t, (int(x), int(y)))
        x += f.getlength(ch) + tracking * f.size
    # progress bar
    bw = min(340, W * .78)
    bx, by = (W - bw) / 2, y + 110
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([bx, by, bx + bw, by + 7], radius=99, fill=(10, 16, 34, 235), outline=(103, 210, 255, 40))
    d.rounded_rectangle([bx, by, bx + bw * .62, by + 7], radius=99, fill=wave_color(.55) + (255,))
    # loading text
    fs = load(F_RAJ_M, 30)
    sm = text_mask("Loading latest board", fs, .04)
    sf = Image.new("RGBA", sm.size, MUT + (255,))
    sf.putalpha(sm)
    paste_center(im, sf, W / 2, by + 42)
    # slogan
    fc = load(F_RAJ_B, 34)
    cm = text_mask("Where the players live.", fc, .22)
    cf = Image.new("RGBA", cm.size, (236, 229, 211) + (255,))
    cf.putalpha(cm)
    paste_center(im, cf, W / 2, by + 92)
    return im.convert("RGB")


def make_splash(W, H):
    """Native splash screen in the brand language."""
    im = obsidian(W, H).convert("RGBA")
    im = wave_arcs(im, W, H, W * .5, H * .5, min(W, H) * .30, min(W, H) * .85, min(W, H) * .09, alpha=35, a0=0, a1=360)
    short = min(W, H)
    bg = badge(int(short * .17))
    im.alpha_composite(bg, (int(W / 2 - bg.width / 2), int(H * .34)))
    wm = wordmark(int(min(W * .58, H * .62)))
    im.alpha_composite(wm, (int(W / 2 - wm.width / 2), int(H * .34) + bg.height + int(short * .035)))
    tg = tagline("SPORTS PICKS  ·  PLAYER STATS  ·  LIVE", int(min(W * .46, H * .5)))
    im.alpha_composite(tg, (int(W / 2 - tg.width / 2), int(H * .34) + bg.height + int(short * .035) + wm.height + int(short * .03)))
    return im


def save_tree(im, rel):
    path = os.path.join(HERE, "..", rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.save(path)


def main():
    os.makedirs(OUT, exist_ok=True)
    icon = make_icon_master(1024)
    save = lambda im, name: im.save(os.path.join(OUT, name))
    save(icon, "icon-1024.png")
    save(icon.resize((512, 512), Image.LANCZOS), "icon-512.png")
    save(icon.resize((192, 192), Image.LANCZOS), "icon-192.png")
    save(make_adaptive_foreground(1024), "adaptive-foreground-1024.png")
    save(make_facebook_cover(), "facebook-cover-1640x624.png")
    save(make_app_cover(), "app-cover-720x1280.png")
    save(make_og(), "og-image-1200x630.png")
    save(make_feature(), "feature-graphic-1024x500.png")
    save(make_splash_preview(), "splash-preview-720x1280.png")
    # transparent logo exports for reuse
    wm = wordmark(1400)
    lock = Image.new("RGBA", (wm.width + 260, max(wm.height, 240)), (0, 0, 0, 0))
    mark = a_mark(230)
    lock.alpha_composite(mark, (0, (lock.height - mark.height) // 2))
    lock.alpha_composite(wm, (260, (lock.height - wm.height) // 2))
    save(lock, "logo-lockup-transparent.png")
    save(a_mark(1024), "mark-only-transparent.png")

    # ---- write into the app shell ----
    icon512 = icon.resize((512, 512), Image.LANCZOS)
    icon192 = icon.resize((192, 192), Image.LANCZOS)
    save_tree(icon512, "www/icon-512.png")
    save_tree(icon192, "www/icon-192.png")
    save_tree(make_app_cover(), "www/cover.png")
    save_tree(make_og(), "www/og-image.png")
    save_tree(icon512.convert("RGB"), "store-assets/icon-512.png")
    save_tree(make_feature(), "store-assets/feature-graphic-1024x500.png")
    save_tree(make_facebook_cover(), "store-assets/amgpickz/facebook-cover-1640x624.png")

    # legacy + adaptive Android icons
    fg = make_adaptive_foreground(1024)
    for dpi, legacy, fgsize in [("mdpi", 48, 108), ("hdpi", 72, 162), ("xhdpi", 96, 216), ("xxhdpi", 144, 324), ("xxxhdpi", 192, 432)]:
        base = f"android/app/src/main/res/mipmap-{dpi}"
        ic = icon.resize((legacy, legacy), Image.LANCZOS)
        save_tree(ic, f"{base}/ic_launcher.png")
        rmask = Image.new("L", (legacy, legacy), 0)
        ImageDraw.Draw(rmask).ellipse([0, 0, legacy - 1, legacy - 1], fill=255)
        rnd = ic.copy()
        rnd.putalpha(rmask)
        save_tree(rnd, f"{base}/ic_launcher_round.png")
        save_tree(fg.resize((fgsize, fgsize), Image.LANCZOS), f"{base}/ic_launcher_foreground.png")

    # native splashes - keep every existing size
    import glob
    for f in glob.glob(os.path.join(HERE, "..", "android/app/src/main/res/drawable*/splash.png")):
        w, h = Image.open(f).size
        Image.open(f).close()
        rel = os.path.relpath(f, os.path.join(HERE, ".."))
        save_tree(make_splash(w, h), rel)

    # iOS icon (opaque, iOS applies the rounded mask) + splash
    ios_icon = obsidian(1024, 1024).convert("RGBA")
    A = a_mark(700)
    paste_center(ios_icon, A, 512, 512)
    sp = spark(150, 52)
    ios_icon.alpha_composite(sp, (620, 250))
    save_tree(ios_icon.convert("RGB"), "ios/App/App/Assets.xcassets/AppIcon.appiconset/AppIcon-512@2x.png")
    for f in glob.glob(os.path.join(HERE, "..", "ios/App/App/Assets.xcassets/Splash.imageset/splash-*.png")):
        w, h = Image.open(f).size
        Image.open(f).close()
        rel = os.path.relpath(f, os.path.join(HERE, ".."))
        save_tree(make_splash(w, h), rel)

    print("wrote", OUT, "and app shell assets")


if __name__ == "__main__":
    main()
