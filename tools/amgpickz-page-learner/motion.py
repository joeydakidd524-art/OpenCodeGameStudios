#!/usr/bin/env python3
"""AMGPICKZ Motion - short vertical video stings rendered with PIL + ffmpeg.

  motion.py sting            # 6s logo reveal -> drafts/cards/amgpickz-sting.mp4
  motion.py sting --hold 2   # longer hold at the end

Frames are piped straight into ffmpeg (no frame files on disk), so it stays
light on the phone. Output is 1080x1350 H.264 - uploadable as a Facebook
video / reel.
"""
import argparse
import math
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

import postcard as pc

W, H = 1080, 1350
FPS = 24
OUT = Path(__file__).resolve().parent / "drafts" / "cards"
EXPORT = Path("/sdcard/Download/amgpickz-drafts/cards")
LETTERS = "AMGPICKZ"
LETTER_COLS = ["#67e8f9", "#22d3ee", "#38bdf8", "#818cf8", "#a78bfa", "#c084fc", "#e879f9", "#f472b6"]


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def text_mask(text, f, tracking=0.0):
    adv = sum(f.getlength(c) for c in text) + tracking * f.size * max(0, len(text) - 1)
    asc, desc = f.getmetrics()
    m = Image.new("L", (int(math.ceil(adv)) + 4, asc + desc), 0)
    md = ImageDraw.Draw(m)
    x = 0
    for c in text:
        md.text((x, 0), c, font=f, fill=255)
        x += f.getlength(c) + tracking * f.size
    return m


def build_layers():
    base = pc.obsidian(W, H).convert("RGBA")

    # expanding rings (static geometry, animated alpha)
    rings = []
    for i in range(6):
        r = 260 + i * 110
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(ov).ellipse([W / 2 - r, H * .47 - r, W / 2 + r, H * .47 + r],
                                  outline=pc.wave_color(i / 6) + (46,), width=2)
        rings.append(ov)

    # the A mark
    A = pc.a_mark(330)

    # wordmark, one letter at a time for the light-up
    f = pc.font(pc.ORB, 66, 900)
    track = .10
    widths = [f.getlength(c) for c in LETTERS]
    total = sum(widths) + track * f.size * (len(LETTERS) - 1)
    x = (W - total) / 2
    y = H * .50
    letters = []
    for i, ch in enumerate(LETTERS):
        m = text_mask(ch, f)
        t = Image.new("RGBA", m.size, pc.hexrgb(LETTER_COLS[i]) + (255,))
        t.putalpha(m)
        glow = Image.new("RGBA", m.size, pc.hexrgb(LETTER_COLS[i]) + (0,))
        glow.putalpha(m.filter(ImageFilter.GaussianBlur(9)).point(lambda v: int(v * .8)))
        letters.append({"img": t, "glow": glow, "x": x, "y": y})
        x += widths[i] + track * f.size

    # tagline
    tf = pc.font(pc.RAJ_M, 90)
    tm = text_mask("SPORTS PICKS  ·  PLAYER STATS  ·  LIVE", tf, .34)
    tg = Image.new("RGBA", tm.size, pc.MUT + (255,))
    tg.putalpha(tm)
    tg = tg.resize((560, int(tg.height * 560 / tg.width)), Image.LANCZOS)
    tg_pos = (int(W / 2 - tg.width / 2), int(y + 96))

    # slogan
    fs = pc.font(pc.RAJ_M, 40)
    sl = text_mask("Where the players live.", fs, .12)
    slf = Image.new("RGBA", sl.size, pc.TXT + (225,))
    slf.putalpha(sl)
    sl_pos = (int(W / 2 - slf.width / 2), int(y + 156))

    # sparkle field
    spark = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(spark)
    for i in range(26):
        sx = (i * 397) % W
        sy = (i * 613) % H
        sr = 1.5 + (i % 3)
        sd.ellipse([sx, sy, sx + sr, sy + sr], fill=(220, 240, 255, 120 + (i % 4) * 30))

    return {"base": base, "rings": rings, "A": A, "letters": letters, "tagline": tg,
            "tagline_pos": tg_pos, "slogan": slf, "slogan_pos": sl_pos, "sparks": spark,
            "A_pos": (W / 2, H * .33)}


def frame(t, L, dur):
    im = L["base"].copy()
    # breathing rings
    for i, ring in enumerate(L["rings"]):
        ph = (t * .35 + i * .16) % 1.0
        a = int(70 * (1 - abs(ph * 2 - 1)) * (1 - i / 8))
        if a <= 2:
            continue
        r = ring.copy()
        alpha = r.getchannel("A").point(lambda v: int(v * a / 46) if v else 0)
        r.putalpha(alpha)
        im.alpha_composite(r)
    # sparkles twinkle
    sp = L["sparks"].copy()
    sp.putalpha(sp.getchannel("A").point(lambda v: int(v * (.55 + .45 * math.sin(t * 2.2)))))
    im.alpha_composite(sp)

    # A mark: scale-in with a glow pulse
    p = ease((t - .15) / .9)
    if p > 0:
        A = L["A"]
        s = .86 + .14 * p
        img = A.resize((int(A.width * s), int(A.height * s)), Image.LANCZOS)
        if p < 1:
            img.putalpha(img.getchannel("A").point(lambda v: int(v * p)))
        ax, ay = L["A_pos"]
        halo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        hd = ImageDraw.Draw(halo)
        hr = 230 + 18 * math.sin(t * 2.4)
        hd.ellipse([ax - hr, ay - hr * .9, ax + hr, ay + hr * .9], fill=pc.wave_color(.5) + (int(70 * p),))
        im.alpha_composite(halo.filter(ImageFilter.GaussianBlur(60)))
        im.alpha_composite(img, (int(ax - img.width / 2), int(ay - img.height / 2)))

    # letters light up one by one
    for i, lt in enumerate(L["letters"]):
        start = .95 + i * .11
        a = ease((t - start) / .30)
        if a <= 0:
            continue
        flash = max(0.0, 1 - (t - start - .30) / .5) if t > start + .30 else 1.0
        g = lt["glow"].copy()
        g.putalpha(g.getchannel("A").point(lambda v: int(v * a * max(.25, flash))))
        im.alpha_composite(g, (int(lt["x"]), int(lt["y"])))
        l = lt["img"].copy()
        l.putalpha(l.getchannel("A").point(lambda v: int(v * a)))
        im.alpha_composite(l, (int(lt["x"]), int(lt["y"])))

    # tagline + slogan
    ta = ease((t - 2.05) / .5)
    if ta > 0:
        tg = L["tagline"].copy()
        tg.putalpha(tg.getchannel("A").point(lambda v: int(v * ta)))
        im.alpha_composite(tg, L["tagline_pos"])
    sa = ease((t - 2.35) / .5)
    if sa > 0:
        sl = L["slogan"].copy()
        sl.putalpha(sl.getchannel("A").point(lambda v: int(v * sa)))
        im.alpha_composite(sl, L["slogan_pos"])

    # end fade
    fade = 1.0 - ease((t - (dur - .45)) / .45)
    if fade < 1:
        ov = Image.new("RGBA", (W, H), (4, 5, 13, int(255 * (1 - fade))))
        im = Image.alpha_composite(im, ov)
    return im.convert("RGB")


def render_sting(hold=1.0):
    dur = 4.2 + hold
    L = build_layers()
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / "amgpickz-sting.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = int(dur * FPS)
    for i in range(n):
        proc.stdin.write(frame(i / FPS, L, dur).tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        sys.exit("ffmpeg failed")
    try:
        EXPORT.mkdir(parents=True, exist_ok=True)
        (EXPORT / out.name).write_bytes(out.read_bytes())
    except Exception:
        pass
    print(f"Video: {out} ({dur:.1f}s, {W}x{H}, {FPS}fps)")
    return out


def main():
    ap = argparse.ArgumentParser(description="AMGPICKZ Motion")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("sting")
    p.add_argument("--hold", type=float, default=1.0, help="extra seconds on the end card")
    args = ap.parse_args()
    render_sting(args.hold)


if __name__ == "__main__":
    main()
