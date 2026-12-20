#!/usr/bin/env python3
"""AMGPICKZ Breaking - fresh sports news -> a Facebook post with a real photo.

  breaking.py list  --hours 3            # fresh stories with their photo source
  breaking.py make  --hours 3            # newest unseen story -> poster + caption
  breaking.py watch --hours 1            # every unseen fresh story (bounded)
  breaking.py post  --sport nba --index 0 --photo photo.jpg

Detection: the ESPN wire for every sport, filtered to stories published in the
last N hours (or unseen since the last run). Photo: the story's own ESPN image
when it is a real photo, otherwise the headshot of the player named in the
headline (ESPN search), otherwise the sport art. Never a random web image -
Google Images blocks automation and its results are not free to reuse.
"""
import argparse
import hashlib
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

import content
import poster as po
import postcard as pc

W, H = po.W, po.H
PHOTOS = Path(__file__).resolve().parent / "assets" / "photos"
STATE = Path(__file__).resolve().parent / "data" / "breaking_state.json"
OUT = Path(__file__).resolve().parent / "drafts" / "cards"
EXPORT = Path("/sdcard/Download/amgpickz-drafts/cards")
UA = "AMGPICKZ-breaking/1.0"

QUESTIONS = [
    (r"trade|traded|acquire", "Good trade or bad trade?"),
    (r"injur|surgery|torn|fractur|out for|sidelined", "Does this change the playoff picture?"),
    (r"sign|contract|extension|deal|waive", "Upgrade or overpay?"),
    (r"record|history|first|youngest|oldest|career-high", "Legit or overrated?"),
    (r"win|beat|upset|comeback|buzzer|topping|tops|edge|outlast|rout|sweep", "Statement win or lucky break?"),
    (r"coach|fired|hire|bench", "Right call?"),
    (r"draft|pick|prospect", "Steal or bust?"),
]


def question_for(text):
    low = (text or "").lower()
    for pat, q in QUESTIONS:
        if re.search(pat, low):
            return q
    return "Agree or disagree?"


def get_json(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def download(url, timeout=30):
    if not url:
        return ""
    PHOTOS.mkdir(parents=True, exist_ok=True)
    ext = ".png" if ".png" in url.lower() else ".jpg"
    p = PHOTOS / (hashlib.sha1(url.encode()).hexdigest()[:16] + ext)
    if p.exists() and p.stat().st_size > 0:
        return str(p)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            p.write_bytes(r.read())
        return str(p) if p.stat().st_size else ""
    except Exception:
        return ""


def parse_pub(s):
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except Exception:
        return None


def fresh(sports, hours):
    cutoff = datetime.now(timezone.utc).timestamp() - hours * 3600
    out = []
    for s in sports:
        try:
            arts = content.news(s, 20)
        except Exception:
            continue
        for a in arts:
            dt = parse_pub(a.get("published"))
            if not dt or dt.timestamp() < cutoff:
                continue
            if "highlight" in a["headline"].lower():
                continue
            out.append({**a, "sport": s, "ts": dt.timestamp()})
    out.sort(key=lambda a: a["ts"], reverse=True)
    return out


def name_candidates(text):
    """Capitalized 2-3 word sequences, longest first - likely people."""
    found = re.findall(r"[A-Z][a-z'\-]+(?:\s+[A-Z][a-z'\-]+){1,2}", text or "")
    out = []
    for f in found:
        if f not in out:
            out.append(f)
    out.sort(key=lambda x: -len(x.split()))
    return out[:4]


def athlete_for(text):
    """Top ESPN player result for a name in the text, guarded by last name."""
    low = (text or "").lower()
    for cand in name_candidates(text):
        try:
            d = get_json("https://site.web.api.espn.com/apis/search/v2?query=" +
                         urllib.parse.quote(cand) + "&limit=5")
        except Exception:
            continue
        for group in d.get("results") or []:
            for item in group.get("contents") or []:
                if item.get("type") != "player":
                    continue
                name = item.get("displayName") or ""
                last = name.split()[-1].lower() if name else ""
                if last and last in low:
                    return {"name": name, "head": ((item.get("image") or {}).get("default") or "")}
    return None


def story_photo(story):
    """Return (local_path, credit) - real photo first, headshot second."""
    url = story.get("image") or ""
    if url and "stitcher" not in url and "espncdn.com/photo" in url:
        p = download(url)
        if p:
            return p, "ESPN"
    ath = athlete_for(story.get("headline") or "")
    if ath and ath.get("head"):
        p = download(ath["head"])
        if p:
            return p, "ESPN headshot"
    return "", ""


def panel(im, box, src):
    """Rounded photo panel; transparent headshots get a designed backdrop."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    img = Image.open(src)
    has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
    if has_alpha:
        img = img.convert("RGBA")
        back = po.base(w, h)
        scale = min(w * .9 / img.width, h * .92 / img.height)
        img = img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)
        gx, gy = int(w / 2 - img.width / 2), int(h - img.height - h * .02)
        halo = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        hd = ImageDraw.Draw(halo)
        hd.ellipse([w * .18, h * .22, w * .82, h * .95], fill=pc.wave_color(.5) + (70,))
        back = Image.alpha_composite(back, halo.filter(ImageFilter.GaussianBlur(40)))
        back.alpha_composite(img, (gx, gy))
        panel_img = back
    else:
        img = img.convert("RGB")
        img = img.crop((0, 0, img.width, int(img.height * .93)))
        scale = max(w / img.width, h / img.height)
        img = img.resize((int(img.width * scale) + 1, int(img.height * scale) + 1), Image.LANCZOS)
        left, top = (img.width - w) // 2, (img.height - h) // 2
        panel_img = img.crop((left, top, left + w, top + h)).convert("RGBA")
    # top gradient for the kicker
    grad = Image.new("L", (1, h))
    for y in range(h):
        grad.putpixel((0, y), int(220 * max(0.0, 1 - y / (h * .5)) ** 1.4))
    ov = Image.new("RGBA", (w, h), (4, 5, 13, 255))
    ov.putalpha(grad.resize((w, h)))
    panel_img = Image.alpha_composite(panel_img, ov)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=30, fill=255)
    im.paste(panel_img, (x0, y0), mask)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([x0, y0, x1 - 1, y1 - 1], radius=30, outline=pc.wave_color(.5) + (90,), width=2)


def compose(story, photo, out):
    sport = story["sport"]
    tag = content.SPORTS[sport][0]
    im = po.base()
    if photo:
        panel(im, (60, 60, W - 60, 620), photo)
    else:
        po.hero_panel(im, sport, (60, 60, W - 60, 620), po.sport_art(sport))
    po.kicker(im, "AMGPICKZ BREAKING", tag)
    # breaking ribbon overlapping the panel edge
    rib = Image.new("RGBA", (360, 88), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rib)
    rd.polygon([(0, 16), (360, 0), (360, 88), (0, 72)], fill=(244, 63, 94, 255))
    bf = pc.font(pc.ORB, 40, 900)
    rd.text(((360 - rd.textlength("BREAKING", font=bf)) / 2, 20), "BREAKING", font=bf, fill=(255, 244, 244))
    im.alpha_composite(rib, (60, 576))
    d = ImageDraw.Draw(im)
    hl = (story.get("headline") or "").rstrip(" .")
    # leave room for the question band (max y = H - 350)
    f, lines, lh = pc.fit_text(d, hl, pc.RAJ_B, W - 130, 250, 96, 46, max_lines=4)
    y = 700
    for ln in lines:
        d.text((60, y), ln, font=f, fill=pc.TXT)
        y += lh
    # the question that invites a take
    q = question_for(hl)
    band = Image.new("RGBA", (W - 120, 96), (0, 0, 0, 0))
    bd = ImageDraw.Draw(band)
    bd.rounded_rectangle([0, 0, band.width - 1, 95], radius=20, fill=(13, 20, 42, 205),
                         outline=pc.wave_color(.55) + (120,), width=2)
    bd.rectangle([0, 26, 5, 70], fill=pc.wave_color(.45) + (255,))
    qf = pc.font(pc.RAJ_B, 44)
    bd.text(((band.width - bd.textlength(q, font=qf)) / 2, 22), q, font=qf, fill=pc.TXT)
    band_y = min(y + 40, H - 350)
    im.alpha_composite(band, (60, band_y))
    d = ImageDraw.Draw(im)
    d.text((60, band_y + 124), "VIA ESPN", font=pc.font(pc.ORB, 20, 700), fill=pc.wave_color(.5) + (255,))
    po.brand(im)
    OUT.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(out, quality=93)
    try:
        EXPORT.mkdir(parents=True, exist_ok=True)
        (EXPORT / out.name).write_bytes(out.read_bytes())
    except Exception:
        pass
    return out


def caption_for(story):
    tag = content.SPORTS[story["sport"]][0]
    hl = (story.get("headline") or "").rstrip(" .")
    q = question_for(hl)
    lines = [f"🚨 {hl}", ""]
    desc = (story.get("description") or "").strip()
    if desc:
        lines += [desc, ""]
    lines += [q + " 👇", "", f"Full story: {story.get('url') or ''}", f"#AMGPICKZ #{tag}"]
    return "\n".join(lines)


def load_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return {"seen": []}


def save_state(st):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    st["seen"] = st.get("seen", [])[-800:]
    STATE.write_text(json.dumps(st, indent=1), encoding="utf-8")


def pick(args):
    sports = list(content.SPORTS) if args.sport == "all" else [args.sport]
    items = fresh(sports, args.hours)
    if not items:
        sys.exit(f"nothing fresh in the last {args.hours}h")
    return items


def cmd_list(args):
    st = load_state()
    seen = set(st.get("seen") or [])
    for i, a in enumerate(pick(args)):
        photo, credit = story_photo(a)
        print(f"[{i}] {content.SPORTS[a['sport']][1]} {content.SPORTS[a['sport']][0]} · {a['published']}")
        print(f"    {a['headline']}")
        print(f"    photo: {credit or 'sport art'} · {a['url']}")


def cmd_make(args):
    st = load_state()
    seen = set(st.get("seen") or [])
    items = [a for a in pick(args) if a["url"] not in seen] or pick(args)
    story = items[min(args.index, len(items) - 1)]
    photo, credit = story_photo(story)
    stamp = datetime.now().strftime("%H%M")
    out = OUT / f"{story['sport']}-news-{stamp}.jpg"
    compose(story, photo, out)
    cap = caption_for(story)
    (out.with_suffix(".txt")).write_text(cap, encoding="utf-8")
    st.setdefault("seen", []).append(story["url"])
    save_state(st)
    print(cap)
    print(f"\nPoster: {out}\nPhoto: {credit or 'sport art'}")


def cmd_watch(args):
    st = load_state()
    seen = set(st.get("seen") or [])
    made = 0
    for story in fresh(list(content.SPORTS), args.hours):
        if story["url"] in seen or made >= args.max:
            continue
        photo, credit = story_photo(story)
        stamp = datetime.now().strftime("%H%M%S")
        out = OUT / f"{story['sport']}-news-{stamp}.jpg"
        compose(story, photo, out)
        (out.with_suffix(".txt")).write_text(caption_for(story), encoding="utf-8")
        st.setdefault("seen", []).append(story["url"])
        made += 1
        print(f"made {out.name} · {story['headline'][:70]}")
    save_state(st)
    print(f"{made} new post(s)")


def main():
    ap = argparse.ArgumentParser(description="AMGPICKZ Breaking")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("list", cmd_list), ("make", cmd_make), ("watch", cmd_watch)):
        p = sub.add_parser(name)
        p.add_argument("--sport", default="all", choices=["all"] + list(content.SPORTS))
        p.add_argument("--hours", type=float, default=3)
        p.add_argument("--index", type=int, default=0)
        p.add_argument("--max", type=int, default=3)
        p.set_defaults(fn=fn)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
