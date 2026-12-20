#!/usr/bin/env python3
"""AMGPICKZ Post Cards - turn an ESPN wire story into a branded image + caption.

  postcard.py make --sport nba            # newest unused NBA story
  postcard.py make --sport nfl --index 2
  postcard.py make --sport nba --art path/to/art.png
  postcard.py list

The card is 1080x1350 (4:5, the best feed size) in the obsidian / 2029-wave
identity: kicker, big headline, a sourced quote card (real ESPN text, never
invented), brand block and URL. The caption is a paragraph-form hook plus a
question and the link. Output goes to drafts/cards/ and is mirrored to
/sdcard/Download/amgpickz-drafts/cards/.
"""
import argparse
import json
import math
import re
import sys
import textwrap
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = Path(__file__).resolve().parent
import content  # noqa: E402

CARDS = HERE / "drafts" / "cards"
EXPORT = Path("/sdcard/Download/amgpickz-drafts/cards")
FONT_DIR = HERE.parent.parent / "mobile" / "player-props-board" / "store-assets"
ORB = FONT_DIR / "orbitron.ttf"
RAJ_B = FONT_DIR / "rajdhani-bold.ttf"
RAJ_M = FONT_DIR / "rajdhani-medium.ttf"
W, H = 1080, 1350
WAVE = ["#67e8f9", "#22d3ee", "#818cf8", "#a78bfa", "#e879f9", "#f472b6"]
BG = (4, 5, 13)
TXT = (234, 246, 255)
MUT = (142, 166, 200)
STATE = HERE / "data" / "postcard_state.json"


# ------------------------------------------------------------------ helpers
def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lerp(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def wave_color(t):
    t = max(0.0, min(1.0, t)) * (len(WAVE) - 1)
    i = min(int(t), len(WAVE) - 2)
    return lerp(hexrgb(WAVE[i]), hexrgb(WAVE[i + 1]), t - i)


def hgrad(w, h=1):
    g = Image.new("RGB", (w, 1))
    px = g.load()
    for x in range(w):
        px[x, 0] = wave_color(x / max(1, w - 1))
    return g.resize((w, h), Image.BILINEAR)


def radial_mask(w, h, power=2.4, res=160):
    m = Image.new("L", (res, res))
    px = m.load()
    cx = cy = res / 2
    for y in range(res):
        for x in range(res):
            dx, dy = (x - cx) / cx, (y - cy) / cy
            d = math.sqrt(dx * dx + dy * dy)
            px[x, y] = int(255 * (max(0.0, 1.0 - d) ** power))
    return m.resize((w, h), Image.BILINEAR)


def glow(base, box, color, strength=1.0):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        return
    m = radial_mask(w, h).point(lambda v: int(v * strength))
    layer = Image.new("RGB", base.size, color)
    mask = Image.new("L", base.size, 0)
    mask.paste(m, (x0, y0))
    from PIL import ImageChops
    base.paste(ImageChops.screen(base, Image.composite(layer, Image.new("RGB", base.size, (0, 0, 0)), mask)), (0, 0))


def font(path, size, weight=None):
    f = ImageFont.truetype(str(path), size)
    if weight is not None:
        try:
            f.set_variation_by_axes([weight])
        except Exception:
            pass
    return f


def obsidian(w, h, grid=True):
    im = Image.new("RGB", (w, h), BG)
    glow(im, (-int(w * .30), -int(h * .25), int(w * .55), int(h * .50)), hexrgb("#22d3ee"), .32)
    glow(im, (int(w * .55), -int(h * .20), int(w * 1.25), int(h * .50)), hexrgb("#a78bfa"), .30)
    glow(im, (int(w * .20), int(h * .65), int(w * .90), int(h * 1.25)), hexrgb("#f472b6"), .18)
    if grid:
        ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        step = 46
        for x in range(0, w, step):
            d.line([(x, 0), (x, h)], fill=(103, 210, 255, 11))
        for y in range(0, h, step):
            d.line([(0, y), (w, y)], fill=(167, 139, 250, 9))
        im = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")
    return im


def wrap(draw, text, fnt, maxw):
    words = str(text).split()
    lines, line = [], ""
    for w in words:
        t = (line + " " + w).strip()
        if draw.textlength(t, font=fnt) <= maxw:
            line = t
        else:
            if line:
                lines.append(line)
            line = w
    if line:
        lines.append(line)
    return lines


def fit_text(draw, text, path, maxw, maxh, hi, lo, weight=None, max_lines=99):
    for size in range(hi, lo - 1, -2):
        f = font(path, size, weight)
        lines = wrap(draw, text, f, maxw)
        lh = int(size * 1.12)
        if len(lines) <= max_lines and lh * len(lines) <= maxh:
            return f, lines, lh
    f = font(path, lo, weight)
    lines = wrap(draw, text, f, maxw)[:max_lines]
    return f, lines, int(lo * 1.12)


def gradient_layer(size, text_draw):
    """Render text through a callback into a mask, return gradient-filled RGBA."""
    m = Image.new("L", size, 0)
    text_draw(ImageDraw.Draw(m))
    fill = hgrad(size[0], size[1]).convert("RGBA")
    fill.putalpha(m)
    return fill


def spaced(draw, xy, text, fnt, fill, tracking=0):
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=fnt, fill=fill)
        x += draw.textlength(ch, font=fnt) + tracking


def spaced_w(draw, text, fnt, tracking=0):
    return sum(draw.textlength(c, font=fnt) for c in text) + tracking * max(0, len(text) - 1)


# ------------------------------------------------------------------ card
def draw_card(sport, art, out_path, hero=None):
    tag = content.SPORTS[sport][0]
    emoji = content.SPORTS[sport][1]
    im = obsidian(W, H)
    if hero:
        hero = hero.convert("RGB")
        # drop the bottom strip (generator watermark lives there)
        hero = hero.crop((0, 0, hero.width, int(hero.height * .93)))
        scale = max(W / hero.width, H / hero.height)
        hero = hero.resize((int(hero.width * scale) + 1, int(hero.height * scale) + 1), Image.LANCZOS)
        left, top = (hero.width - W) // 2, (hero.height - H) // 2
        im.paste(hero.crop((left, top, left + W, top + H)), (0, 0))
        # obsidian gradient so text stays readable over the art
        grad = Image.new("L", (1, H))
        for yy in range(H):
            grad.putpixel((0, yy), int(140 + 100 * (yy / (H - 1))))
        ov = Image.new("RGBA", (W, H), (4, 5, 13, 255))
        ov.putalpha(grad.resize((W, H)))
        im = Image.alpha_composite(im.convert("RGBA"), ov)
    else:
        im = im.convert("RGBA")
    d = ImageDraw.Draw(im)

    # wave arcs, bottom right
    arcs = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ad = ImageDraw.Draw(arcs)
    for i, rr in enumerate(range(240, 900, 90)):
        ad.arc([W * .86 - rr, H * .92 - rr, W * .86 + rr, H * .92 + rr], 200, 330,
               fill=wave_color(i / 7) + (38,), width=2)
    im = Image.alpha_composite(im, arcs)
    d = ImageDraw.Draw(im)

    # kicker
    kf = font(ORB, 30, 700)
    kimg = gradient_layer((W, 60), lambda md: spaced(md, (0, 6), "AMGPICKZ WIRE", kf, 255, 2))
    im.alpha_composite(kimg, (58, 92))
    d = ImageDraw.Draw(im)
    xw = 58 + spaced_w(d, "AMGPICKZ WIRE", kf, 2) + 22
    d.text((xw, 94), "· " + tag, font=font(RAJ_B, 30), fill=MUT)
    d.line([(60, 148), (W - 60, 148)], fill=wave_color(.3) + (110,), width=2)

    # headline
    y = 200
    hf, lines, lh = fit_text(d, art["headline"], RAJ_B, W - 120, 400, 92, 58, max_lines=5)
    for ln in lines:
        d.text((60, y), ln, font=hf, fill=TXT)
        y += lh
    y += 22

    # source meta
    dt = ""
    try:
        dt = datetime.fromisoformat(str(art.get("published") or "").replace("Z", "+00:00")).astimezone().strftime("%b %-d · %-I:%M %p")
    except Exception:
        pass
    d.text((60, y), ("ESPN WIRE" + (" · " + dt if dt else "")), font=font(RAJ_B, 28), fill=wave_color(.5) + (255,))
    y += 52

    # context card - real ESPN text only
    desc = (art.get("description") or "").strip()
    if desc:
        pf = font(RAJ_M, 36)
        plines = wrap(d, desc, pf, W - 200)[:5]
        ph = 74 + len(plines) * 46
        card = Image.new("RGBA", (W - 120, ph), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        cd.rounded_rectangle([0, 0, card.width - 1, ph - 1], radius=26, fill=(13, 20, 42, 205),
                             outline=wave_color(.55) + (110,), width=2)
        cd.rectangle([0, 26, 5, ph - 26], fill=wave_color(.4) + (255,))
        ef = font(ORB, 18, 600)
        spaced(cd, (30, 20), "VIA ESPN", ef, MUT, 3)
        yy = 56
        for ln in plines:
            cd.text((30, yy), ln, font=pf, fill=(207, 227, 255))
            yy += 46
        im.alpha_composite(card, (60, y))

    # sport line-art motif fills the lower half
    draw_motif(im, sport)

    # big final score when the headline is clearly a result
    ys = max(y + 40, int(H * .56))
    if ys + 220 < H - 250:
        draw_scoreline(im, art["headline"], ys)

    # brand block
    A = a_mark(96)
    im.alpha_composite(A, (60, H - 190))
    bf = font(ORB, 52, 900)
    bimg = gradient_layer((W, 70), lambda md: spaced(md, (0, 0), "AMGPICKZ", bf, 255, 2))
    im.alpha_composite(bimg, (176, H - 192))
    d = ImageDraw.Draw(im)
    d.text((60, H - 96), "joeydakidd524-art.github.io/OpenCodeGameStudios", font=font(RAJ_M, 26), fill=MUT)

    # bottom wave line
    line = hgrad(W, 4).convert("RGBA")
    line.putalpha(150)
    im.alpha_composite(line, (0, H - 4))

    im.convert("RGB").save(out_path, quality=92)
    return out_path


def draw_scoreline(im, headline, y):
    """Big final-score block, only when the headline is clearly a result."""
    low = (headline or "").lower()
    m = re.search(r"\b(\d{1,3})-(\d{1,3})\b", headline or "")
    if not m or not re.search(r"\b(win|beat|loss|defeat)\b", low):
        return None
    a, b = m.group(1), m.group(2)
    d = ImageDraw.Draw(im)
    panel = Image.new("RGBA", (W - 120, 200), (0, 0, 0, 0))
    pd = ImageDraw.Draw(panel)
    pd.rounded_rectangle([0, 0, panel.width - 1, 199], radius=28, fill=(8, 12, 26, 150),
                         outline=wave_color(.5) + (80,), width=2)
    fA = font(ORB, 118, 900)
    fDash = font(ORB, 70, 500)
    fLbl = font(ORB, 20, 600)
    wa = pd.textlength(a, font=fA)
    wd = pd.textlength("–", font=fDash)
    wb = pd.textlength(b, font=fA)
    total = wa + wd + wb + 60
    x = (panel.width - total) / 2
    ga = gradient_layer(panel.size, lambda md: md.text((x, 22), a, font=fA, fill=255))
    panel.alpha_composite(ga)
    pd.text((x + wa + 30, 48), "–", font=fDash, fill=MUT)
    gb = gradient_layer(panel.size, lambda md: md.text((x + wa + wd + 60, 22), b, font=fA, fill=255))
    panel.alpha_composite(gb)
    pd.text((28, 20), "FINAL", font=fLbl, fill=wave_color(.5) + (255,))
    im.alpha_composite(panel, (60, y))
    return y + 220


def draw_motif(im, sport):
    """Sport-specific line art, low alpha, so the card reads sports at a glance."""
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    col = wave_color(.45) + (66,)
    col2 = wave_color(.72) + (40,)
    cx, cy, R = W * .70, H * .64, 280
    if sport in ("nba", "wnba", "ncaab"):
        d.arc([cx - R, cy - R, cx + R, cy + R], 180, 360, fill=col, width=3)
        d.rectangle([cx - 95, cy - 60, cx + 95, cy + 130], outline=col2, width=3)
        d.ellipse([cx - 20, cy + 8, cx + 20, cy + 48], outline=col, width=3)
        d.line([cx, cy - 60, cx, cy + 8], fill=col, width=3)
    elif sport in ("nfl", "ncaaf"):
        for i in range(-4, 5):
            yy = cy + i * 48
            d.line([cx - R, yy, cx + R, yy], fill=(col if i == 0 else col2), width=2)
        d.arc([cx - R, cy - 50, cx + R, cy + 50], 180, 360, fill=col, width=2)
    elif sport == "mlb":
        pts = [(cx, cy - R * .72), (cx + R * .72, cy), (cx, cy + R * .72), (cx - R * .72, cy)]
        d.polygon(pts, outline=col, width=3)
        d.ellipse([cx - 9, cy + R * .72 - 9, cx + 9, cy + R * .72 + 9], fill=col)
        d.arc([cx - R * .30, cy - R * .30, cx + R * .30, cy + R * .30], 0, 360, fill=col2, width=2)
    elif sport == "nhl":
        d.ellipse([cx - R, cy - R * .74, cx + R, cy + R * .74], outline=col, width=3)
        d.ellipse([cx - 76, cy - 76, cx + 76, cy + 76], outline=col2, width=2)
        d.line([cx, cy - 76, cx, cy + 76], fill=col2, width=2)
    else:
        d.ellipse([cx - R * .78, cy - R * .78, cx + R * .78, cy + R * .78], outline=col, width=3)
        d.line([cx - R * .5, cy - R * .5, cx + R * .5, cy + R * .5], fill=col2, width=2)
        d.line([cx - R * .5, cy + R * .5, cx + R * .5, cy - R * .5], fill=col2, width=2)
    im.alpha_composite(ov)


def a_mark(S):
    ss = 4
    Wm = S * ss
    m = Image.new("L", (Wm, Wm), 0)
    d = ImageDraw.Draw(m)
    apex, bl, br = (0.5 * Wm, 0.05 * Wm), (0.05 * Wm, 0.95 * Wm), (0.95 * Wm, 0.95 * Wm)
    ia, il, ir = (0.5 * Wm, 0.36 * Wm), (0.335 * Wm, 0.95 * Wm), (0.665 * Wm, 0.95 * Wm)
    d.polygon([apex, br, ir, ia, il, bl], fill=255)
    cy, bh = 0.655 * Wm, 0.072 * Wm
    d.polygon([(0.30 * Wm, cy), (0.62 * Wm, cy), (0.64 * Wm, cy + bh), (0.32 * Wm, cy + bh)], fill=255)
    m = m.resize((S, S), Image.LANCZOS)
    fill = hgrad(S, S).convert("RGBA")
    fill.putalpha(m)
    return fill


# ------------------------------------------------------------------ caption
QUESTION = [
    ("trade", "Would you make that move?"),
    ("injur", "How much does this change the matchup?"),
    ("record", "What's your read on this one?"),
    ("sign", "Good signing or not?"),
    ("coach", "Right call by the coach?"),
    ("draft", "Who wins this pick?"),
    ("playoff", "Who's your pick now?"),
    ("win", "Did you see this coming?"),
    ("beat", "Did you see this coming?"),
]


def question_for(text):
    low = (text or "").lower()
    for k, q in QUESTION:
        if k in low:
            return q
    return "What's your take?"


REACTION = [
    (r"\bwin\b|\bbeat\b|\bedge\b|\bclinch", "Statement win."),
    (r"trade", "Roster shake-up."),
    (r"injur", "Injury news always moves the board."),
    (r"record|career|history", "History made."),
    (r"sign", "New home, new chapter."),
]


def caption_for(sport, art):
    """Paragraph-form caption built only from the story's own facts."""
    tag = content.SPORTS[sport][0]
    hl = art["headline"].rstrip(" .")
    desc = (art.get("description") or "").strip()
    low = (hl + " " + desc).lower()
    react = next((r for pat, r in REACTION if re.search(pat, low)), "")
    q = question_for(low)
    para = hl + "." + (" " + react if react else "")
    lines = [f"🚨 {para}", ""]
    if desc:
        lines += [desc, ""]
    lines += [q, "", f"Full story: {art['url']}", f"#AMGPICKZ #{tag}"]
    return "\n".join(lines)


# ------------------------------------------------------------------ state
def load_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return {"used": []}


def save_state(st):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    st["used"] = st.get("used", [])[-400:]
    STATE.write_text(json.dumps(st, indent=1), encoding="utf-8")


# ------------------------------------------------------------------ cli
def cmd_make(args):
    sport = args.sport
    arts = content.news(sport, 12)
    if not arts:
        sys.exit(f"no ESPN wire stories for {content.SPORTS[sport][0]} right now")
    # stories beat video clips; a "Game Highlights" item has no substance to write about
    stories = [a for a in arts if "highlight" not in a["headline"].lower()]
    arts = stories or arts
    st = load_state()
    used = set(st.get("used") or [])
    fresh = [a for a in arts if a["url"] not in used]
    pool = fresh or arts
    art = pool[max(0, min(args.index, len(pool) - 1))]
    day = datetime.now().astimezone().strftime("%Y-%m-%d")
    CARDS.mkdir(parents=True, exist_ok=True)
    out = CARDS / f"{day}-{sport}-{args.index}.jpg"
    hero = None
    if args.art:
        try:
            hero = Image.open(args.art)
        except Exception as e:
            sys.exit(f"can't open --art {args.art}: {e}")
    draw_card(sport, art, out, hero)
    cap = caption_for(sport, art)
    cap_path = out.with_suffix(".txt")
    cap_path.write_text(cap, encoding="utf-8")
    st.setdefault("used", []).append(art["url"])
    save_state(st)
    try:
        EXPORT.mkdir(parents=True, exist_ok=True)
        for p in (out, cap_path):
            (EXPORT / p.name).write_bytes(p.read_bytes())
    except Exception:
        pass
    print(cap)
    print(f"\nCard: {out}")
    print(f"Caption: {cap_path}")


def cmd_list(args):
    files = sorted(CARDS.glob("*.jpg")) if CARDS.exists() else []
    print("\n".join(f.name for f in files) if files else "(no cards yet)")


def main():
    ap = argparse.ArgumentParser(description="AMGPICKZ Post Cards")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("make")
    p.add_argument("--sport", default="nba", choices=list(content.SPORTS))
    p.add_argument("--index", type=int, default=0)
    p.add_argument("--art", default="", help="optional background image")
    p.set_defaults(fn=cmd_make)
    p = sub.add_parser("list")
    p.set_defaults(fn=cmd_list)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
