#!/usr/bin/env python3
"""AMGPICKZ Posters - broadcast-style graphics built from real ESPN data.

  poster.py score --sport nba            # hero final + the rest of the slate
  poster.py score --sport nfl --game 2   # pick a specific final
  poster.py breaking --sport nba        # giant stacked headline over art
  poster.py breaking --sport nba --art art.jpg

No invented facts and no copied photos: scores come from the ESPN scoreboard,
headlines from the ESPN wire, art is generated. Output goes to
drafts/cards/ and mirrors to /sdcard/Download/amgpickz-drafts/cards/.
"""
import argparse
import math
import sys
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import content
import postcard as pc

W, H = 1080, 1350
OUT = Path(__file__).resolve().parent / "drafts" / "cards"
EXPORT = Path("/sdcard/Download/amgpickz-drafts/cards")
ART = Path(__file__).resolve().parent / "assets" / "art"


def sport_art(sport):
    p = ART / (sport + ".jpg")
    return str(p) if p.exists() else ""


def save(im, name):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / name
    im.convert("RGB").save(path, quality=93)
    try:
        EXPORT.mkdir(parents=True, exist_ok=True)
        (EXPORT / path.name).write_bytes(path.read_bytes())
    except Exception:
        pass
    print(f"Poster: {path}")
    return path


def base(w=W, h=H, art=None):
    im = pc.obsidian(w, h)
    if art:
        hero = Image.open(art).convert("RGB")
        hero = hero.crop((0, 0, hero.width, int(hero.height * .93)))  # drop generator watermark
        scale = max(w / hero.width, h / hero.height)
        hero = hero.resize((int(hero.width * scale) + 1, int(hero.height * scale) + 1), Image.LANCZOS)
        left, top = (hero.width - w) // 2, (hero.height - h) // 2
        im.paste(hero.crop((left, top, left + w, top + h)), (0, 0))
        grad = Image.new("L", (1, h))
        for y in range(h):
            grad.putpixel((0, y), int(150 + 100 * (y / (h - 1)) ** 1.2))
        ov = Image.new("RGBA", (w, h), (4, 5, 13, 255))
        ov.putalpha(grad.resize((w, h)))
        im = Image.alpha_composite(im.convert("RGBA"), ov)
        return im
    return im.convert("RGBA")


def hero_panel(im, sport, box, art=None):
    """Photo-style panel: generated art when available, sport line-art otherwise."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if art:
        hero = Image.open(art).convert("RGB")
        hero = hero.crop((0, 0, hero.width, int(hero.height * .93)))  # drop generator watermark
        scale = max(w / hero.width, h / hero.height)
        hero = hero.resize((int(hero.width * scale) + 1, int(hero.height * scale) + 1), Image.LANCZOS)
        left, top = (hero.width - w) // 2, (hero.height - h) // 2
        panel = hero.crop((left, top, left + w, top + h))
    else:
        full = pc.obsidian(W, H)
        pc.draw_motif(full, sport)
        panel = full.convert("RGB").crop(box)
    # darken the top so the kicker stays readable over the image
    grad = Image.new("L", (1, h))
    for y in range(h):
        grad.putpixel((0, y), int(220 * max(0.0, 1 - y / (h * .55)) ** 1.4))
    ov = Image.new("RGBA", (w, h), (4, 5, 13, 255))
    ov.putalpha(grad.resize((w, h)))
    panel = Image.alpha_composite(panel.convert("RGBA"), ov)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=30, fill=255)
    im.paste(panel, (x0, y0), mask)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([x0, y0, x1 - 1, y1 - 1], radius=30, outline=pc.wave_color(.5) + (90,), width=2)


def kicker(im, text, sub=""):
    d = ImageDraw.Draw(im)
    kf = pc.font(pc.ORB, 30, 700)
    g = pc.gradient_layer((W, 60), lambda md: pc.spaced(md, (0, 6), text, kf, 255, 2))
    im.alpha_composite(g, (58, 92))
    d = ImageDraw.Draw(im)
    x = 58 + pc.spaced_w(d, text, kf, 2) + 22
    if sub:
        d.text((x, 94), "· " + sub, font=pc.font(pc.RAJ_B, 30), fill=pc.MUT)
    d.line([(60, 148), (W - 60, 148)], fill=pc.wave_color(.3) + (110,), width=2)


def brand(im):
    A = pc.a_mark(96)
    im.alpha_composite(A, (60, H - 160))
    bf = pc.font(pc.ORB, 52, 900)
    img = pc.gradient_layer((W, 70), lambda md: pc.spaced(md, (0, 0), "AMGPICKZ", bf, 255, 2))
    im.alpha_composite(img, (176, H - 162))
    line = pc.hgrad(W, 4).convert("RGBA")
    line.putalpha(150)
    im.alpha_composite(line, (0, H - 4))


def abbr_badge(im, abbr, cx, cy, r=78, winner=False):
    d = ImageDraw.Draw(im)
    ring = pc.wave_color(.5) if winner else (103, 210, 255, 90)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(9, 14, 30, 230), outline=ring + (220,) if len(ring) == 3 else ring, width=3)
    f = pc.font(pc.ORB, int(r * .72), 900)
    tw = d.textlength(abbr, font=f)
    d.text((cx - tw / 2, cy - r * .58), abbr, font=f, fill=pc.TXT)


def big_number(im, num, cx, cy, size=230, winner=False):
    f = pc.font(pc.ORB, size, 900)
    d = ImageDraw.Draw(im)
    tw = d.textlength(str(num), font=f)
    x, y = cx - tw / 2, cy - size * .58
    if winner:
        g = pc.gradient_layer(im.size, lambda md: md.text((x, y), str(num), font=f, fill=255))
        im.alpha_composite(g)
    else:
        d.text((x, y), str(num), font=f, fill=pc.TXT)


def ribbon(im, text, y, h=96):
    skew = 26
    poly = [(0, y + skew), (W, y), (W, y + h), (0, y + h + skew)]
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).polygon(poly, fill=255)
    grad = pc.hgrad(W, H).convert("RGBA")
    grad.putalpha(mask)
    im.alpha_composite(grad)
    d = ImageDraw.Draw(im)
    f = pc.font(pc.RAJ_B, int(h * .62))
    tw = d.textlength(text, font=f)
    d.text(((W - tw) / 2, y + h * .20 - skew / 2), text, font=f, fill=(4, 12, 24))


def cmd_score(args):
    data = content.scoreboard(args.sport)
    finals = [g for g in content.games_of(data) if g["state"] == "post"]
    if not finals:
        sys.exit(f"no finals yet for {content.SPORTS[args.sport][0]} today")
    finals.sort(key=lambda g: abs(int(g["sides"][0]["score"] or 0) - int(g["sides"][1]["score"] or 0)))
    hero = finals[max(0, min(args.game, len(finals) - 1))]
    im = base()
    art = args.art or sport_art(args.sport)
    hero_panel(im, args.sport, (60, 60, W - 60, 560), art)
    kicker(im, "AMGPICKZ SCOREBOARD", content.SPORTS[args.sport][0])
    a, b = hero["sides"][0], hero["sides"][1]
    try:
        sa, sb = int(a["score"]), int(b["score"])
    except Exception:
        sa, sb = 0, 0
    aw, bw = sa >= sb, sb >= sa
    ROW = 700
    abbr_badge(im, a["abbr"], 100, ROW, r=48, winner=aw)
    abbr_badge(im, b["abbr"], W - 100, ROW, r=48, winner=bw)
    d0 = ImageDraw.Draw(im)
    fsz = 150
    f0 = pc.font(pc.ORB, fsz, 900)
    wa = d0.textlength(str(sa), font=f0)
    wb = d0.textlength(str(sb), font=f0)
    big_number(im, sa, 168 + wa / 2, ROW, size=fsz, winner=aw)
    big_number(im, sb, W - 168 - wb / 2, ROW, size=fsz, winner=bw)
    # final chip under the numbers
    d = ImageDraw.Draw(im)
    chip = Image.new("RGBA", (240, 72), (0, 0, 0, 0))
    cd = ImageDraw.Draw(chip)
    cd.rounded_rectangle([0, 0, 239, 71], radius=20, fill=(8, 12, 26, 210), outline=pc.wave_color(.5) + (130,), width=2)
    lf = pc.font(pc.RAJ_B, 36)
    label = f"FINAL · by {abs(sa - sb)}"
    cd.text(((240 - cd.textlength(label, font=lf)) / 2, 13), label, font=lf, fill=pc.TXT)
    im.alpha_composite(chip, (int(W / 2 - 120), 810))
    win = a["abbr"] if aw else b["abbr"]
    ribbon(im, f"{win} TAKES IT {max(sa, sb)}-{min(sa, sb)}", 905, h=86)
    # the rest of the slate
    y = 1030
    rest = [g for g in finals if g is not hero][:3]
    for g in rest:
        x, z = g["sides"][0], g["sides"][1]
        row = f"{x['abbr']} {x['score']}   ·   {z['abbr']} {z['score']}"
        d.text((60, y), row, font=pc.font(pc.RAJ_B, 36), fill=(190, 210, 235))
        y += 48
    brand(im)
    return save(im, f"{args.sport}-score-{datetime.now().strftime('%H%M')}.jpg")


def cmd_breaking(args):
    arts = content.news(args.sport, 12)
    stories = [a for a in arts if "highlight" not in a["headline"].lower()]
    arts = stories or arts
    if not arts:
        sys.exit(f"no ESPN wire stories for {content.SPORTS[args.sport][0]} right now")
    art = arts[max(0, min(args.index, len(arts) - 1))]
    im = base(art=args.art or sport_art(args.sport) or None)
    kicker(im, "AMGPICKZ WIRE", content.SPORTS[args.sport][0])
    hl = art["headline"].rstrip(" .")
    d = ImageDraw.Draw(im)
    # giant stacked headline, white with the last word in the wave
    words = hl.split()
    lines = []
    cur = ""
    f = pc.font(pc.RAJ_B, 118)
    for wd in words:
        t = (cur + " " + wd).strip()
        if d.textlength(t, font=f) <= W - 130 or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    f, lines, lh = pc.fit_text(d, " ".join(lines), pc.RAJ_B, W - 130, 420, 118, 64, max_lines=4)
    y = 260
    for i, ln in enumerate(lines):
        last = i == len(lines) - 1
        if last:
            g = pc.gradient_layer(im.size, lambda md: md.text((62, y), ln, font=f, fill=255))
            im.alpha_composite(g)
        else:
            d.text((62, y), ln, font=f, fill=pc.TXT)
        y += lh
    # breaking chip
    chip = Image.new("RGBA", (330, 86), (0, 0, 0, 0))
    cd = ImageDraw.Draw(chip)
    cd.polygon([(0, 16), (330, 0), (330, 86), (0, 70)], fill=(244, 63, 94, 255))
    bf = pc.font(pc.ORB, 40, 900)
    cd.text(((330 - cd.textlength("BREAKING", font=bf)) / 2, 18), "BREAKING", font=bf, fill=(255, 244, 244))
    im.alpha_composite(chip, (60, 170))
    # source line
    d = ImageDraw.Draw(im)
    d.text((60, y + 36), "VIA ESPN", font=pc.font(pc.ORB, 20, 700), fill=pc.wave_color(.5) + (255,))
    # engagement strip
    cta_y = min(y + 110, H - 330)
    band = Image.new("RGBA", (W - 120, 92), (0, 0, 0, 0))
    bd = ImageDraw.Draw(band)
    bd.rounded_rectangle([0, 0, band.width - 1, 91], radius=20, fill=(13, 20, 42, 200),
                         outline=pc.wave_color(.55) + (120,), width=2)
    bd.rectangle([0, 24, 5, 68], fill=pc.wave_color(.45) + (255,))
    cf = pc.font(pc.RAJ_B, 40)
    label = "WHAT'S YOUR TAKE?  DROP IT IN THE COMMENTS"
    bd.text(((band.width - bd.textlength(label, font=cf)) / 2, 22), label, font=cf, fill=pc.TXT)
    im.alpha_composite(band, (60, cta_y))
    brand(im)
    return save(im, f"{args.sport}-breaking-{datetime.now().strftime('%H%M')}.jpg")


def main():
    ap = argparse.ArgumentParser(description="AMGPICKZ Posters")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("score")
    p.add_argument("--sport", default="nba", choices=list(content.SPORTS))
    p.add_argument("--game", type=int, default=0)
    p.add_argument("--art", default="")
    p.set_defaults(fn=cmd_score)
    p = sub.add_parser("breaking")
    p.add_argument("--sport", default="nba", choices=list(content.SPORTS))
    p.add_argument("--index", type=int, default=0)
    p.add_argument("--art", default="")
    p.set_defaults(fn=cmd_breaking)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
