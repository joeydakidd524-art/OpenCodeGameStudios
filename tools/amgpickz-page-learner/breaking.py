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
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

import content
import ephemeral
import poster as po
import postcard as pc
import spin

W, H = po.W, po.H
PHOTOS = Path(__file__).resolve().parent / "assets" / "photos"
STATE = Path(__file__).resolve().parent / "data" / "breaking_state.json"
OUT = Path(__file__).resolve().parent / "drafts" / "cards"
EXPORT = Path("/sdcard/Download/amgpickz-drafts/cards")
UA = "AMGPICKZ-breaking/1.0"
_series_filter = None

QUESTIONS = [
    (r"trade|traded|acquire", ["Good trade or bad trade?", "Who won this trade?", "Would you make that move?"]),
    (r"injur|surgery|torn|fractur|out for|sidelined", ["Does this change the playoff picture?", "How big is this loss?", "Next man up or real problem?"]),
    (r"sign|contract|extension|deal|waive", ["Upgrade or overpay?", "Good signing?", "How many years is too many?"]),
    (r"record|history|youngest|oldest|career-high|all-time", ["Legit or overrated?", "Where does this rank all-time?", "Best ever or best right now?"]),
    (r"offseason|what.s next|questions|needs|upgrade", ["What should they do first?", "Biggest need this offseason?", "What would you fix first?"]),
    (r"win|beat|upset|comeback|buzzer|topping|tops|edge|outlast|rout|sweep", ["Statement win or lucky break?", "Did they get lucky?", "Who was the difference?"]),
    (r"coach|fired|hire|bench", ["Right call?", "Should the coach go?", "Who would you hire?"]),
    (r"draft|pick|prospect", ["Steal or bust?", "Best pick in the draft?", "Would you take him first?"]),
]
DEFAULT_QUESTIONS = ["What's your read?", "Who's right here?", "How would you call it?", "What would you do?", "Where do you stand?"]


def _nick(names):
    return "|".join(r"\b" + n + r"\b" for n in names)


SPORT_HINTS = [
    ("wnba", r"\bwnba\b"),
    ("nba", r"\bnba\b|" + _nick(["lakers", "celtics", "warriors", "knicks", "bulls", "mavericks", "hawks", "magic", "nuggets", "bucks", "76ers", "heat", "clippers", "suns", "thunder", "spurs"])),
    ("nfl", r"\bnfl\b|" + _nick(["bills", "chiefs", "cowboys", "eagles", "49ers", "packers", "bears", "patriots", "steelers", "ravens", "commanders", "seahawks", "rams", "vikings", "lions"])),
    ("ncaaf", r"\bcfp\b|college football|\bcfb\b|" + _nick(["hurricanes", "longhorns"]) + r"|\bsec\b|big ten"),
    ("ncaab", r"\bncaa\b|march madness|college basketball|ap poll"),
    ("mlb", r"\bmlb\b|" + _nick(["yankees", "dodgers", "red sox", "cubs", "mets", "braves", "astros", "orioles", "phillies"])),
    ("nhl", r"\bnhl\b|hockey|" + _nick(["canadiens", "maple leafs", "rangers", "penguins", "bruins", "oilers"])),
    ("ufc", r"\bufc\b|\bmma\b|octagon|heavyweight|middleweight"),
]
# a feed about one league is trusted over keyword guessing
FEED_SPORT = {"MLB.com": "mlb"}


URL_SPORT = [
    ("ncaaf", "/college-football/"), ("ncaab", "/college-basketball/"),
    ("nba", "/nba/"), ("wnba", "/wnba/"), ("nfl", "/nfl/"), ("mlb", "/mlb/"),
    ("nhl", "/nhl/"), ("ufc", "/mma/"), ("ufc", "/ufc/"),
]


def guess_sport(story):
    url = (story.get("url") or "").lower()
    for s, frag in URL_SPORT:
        if frag in url:
            return s
    hay = ((story.get("headline") or "") + " " + (story.get("description") or "")).lower()
    for s, pat in SPORT_HINTS:
        if re.search(pat, hay):
            return s
    return ""


def meta(sport):
    return content.SPORTS.get(sport) or ("SPORTS", "🏟️", "")


def question_for(text, st=None):
    """Pick an opinion question; with state, rotate so none repeats recently."""
    low = (text or "").lower()
    pool = []
    for pat, qs in QUESTIONS:
        if re.search(pat, low):
            pool.extend(qs)
    pool = pool or list(DEFAULT_QUESTIONS)
    if st is None:
        return pool[0]
    recent = set(st.get("recentQ") or [])
    fresh = [q for q in pool if q not in recent]
    q = (fresh or pool)[0]
    st["recentQ"] = (st.get("recentQ") or []) + [q]
    st["recentQ"] = st["recentQ"][-24:]
    return q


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
        with Image.open(p) as im:   # reject tracking pixels and icons
            if im.width < 240 or im.height < 160:
                p.unlink(missing_ok=True)
                return ""
        return str(p)
    except Exception:
        return ""


def parse_pub(s):
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except Exception:
        return None


JUNK_RE = re.compile(
    r"promo code|best bets?|\bodds\b|\bpicks\b|\bbets?\b|prediction|parlay|betting|"
    r"\bbonus\b|dfs |daily fantasy|fantasy|how to bet|line movement|sportsbook|"
    r"\brumou?rs?\b|power rankings|mock draft|trade talk",
    re.I,
)

# Serious breaking news: death, major injury, firing, suspension, historic
# moments, blockbuster moves. These jump the regular posting gap.
URGENT_RE = re.compile(
    r"\bbreaking\b(?!\s+down)|just in|"
    r"\bdies?\b|\bdead\b|passed away|killed|"
    r"torn \w+|achilles|season-ending|out for the season|major surgery|"
    r"hospitalized|in critical condition|"
    r"\b(fire|fires|fired)\b\s+(?!\d)|resigns?\b|steps down|suspended|arrested|"
    r"no-hitter|perfect game|walk-off|buzzer[- ]beater|"
    r"blockbuster|record[- ]breaking|"
    r"\btraded? to\b|won'?t return|ruled out for",
    re.I,
)


def is_urgent(a):
    """A serious ESPN breaking story - the override for the posting gap."""
    src = (a.get("source") or "").strip()
    if src and src.upper() != "ESPN":
        return False
    return bool(URGENT_RE.search(a.get("headline") or ""))


_STOP = set("""the a an of to in on for with and or at by from is are was were be been
as its it this that after before over under vs his her their he she they you your
about into than then now just new next last""".split())


def _sig(text):
    """Significant words of a headline - the fingerprint for near-duplicate stories."""
    return {w for w in re.findall(r"[a-z0-9']+", (text or "").lower())
            if w not in _STOP and len(w) > 2}


def _same_event(a, b):
    """True when two headlines are probably the same story from different wires."""
    if not a or not b:
        return False
    return len(a & b) / max(1, min(len(a), len(b))) >= 0.6


def fresh(sports, hours, source="all", series=None):
    cutoff = datetime.now(timezone.utc).timestamp() - hours * 3600
    specific = len(sports) < len(content.SPORTS)
    out, seen, sigs = [], set(), []

    def take(a, sport):
        dt = parse_pub(a.get("published"))
        if not dt or dt.timestamp() < cutoff or not a.get("url") or a["url"] in seen:
            return
        headline = a.get("headline") or ""
        if "highlight" in headline.lower():
            return
        if JUNK_RE.search(headline + " " + (a.get("url") or "")):
            return
        sig = _sig(headline)
        if any(_same_event(sig, s) for s in sigs):
            return
        # sports first: a story with no sport and no sports angle is world news
        if not sport and not content.sports_related((a.get("headline") or "") + " " + (a.get("description") or "")):
            return
        seen.add(a["url"])
        sigs.append(sig)
        out.append({**a, "sport": sport or "sports", "ts": dt.timestamp()})

    if source in ("all", "espn"):
        for s in sports:
            try:
                arts = content.news(s, 20)
            except Exception:
                continue
            for a in arts:
                take(a, s)

    if source in ("all", "feeds"):
        for name in content.FEEDS:
            try:
                items = content.rss_news(name, 20)
            except Exception:
                continue
            for a in items:
                s = FEED_SPORT.get(name) or guess_sport(a)
                if specific and s not in sports:
                    continue
                take(a, s)

    if source in ("all", "discovery", "feeds"):
        try:
            series = getattr(sys.modules[__name__], '_series_filter', None)
            for a in content.discovery_news(limit_per_query=4, series=series):
                s = guess_sport(a)
                if specific and s and s not in sports:
                    continue
                take(a, s)
        except Exception:
            pass

    out.sort(key=lambda a: a["ts"], reverse=True)
    if series and series != "" and series != "all-series":
        tagged = [a for a in out if a.get("series") == series]
        other_tagged = [a for a in out if a.get("series") and a.get("series") != series]
        # strict: only series/discovery stories, no regular ESPN drift
        out = tagged + other_tagged
    elif series == "all-series":
        tagged = [a for a in out if a.get("series")]
        untagged = [a for a in out if not a.get("series")]
        out = tagged + untagged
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
    if url and "stitcher" not in url:
        p = download(url)
        if p:
            return p, story.get("source") or "ESPN"
    ath = athlete_for((story.get("hook") or story.get("headline")) or "")
    if ath and ath.get("head"):
        p = download(ath["head"])
        if p:
            return p, "ESPN headshot"
    return "", ""


def fit_photo(img, w, h, focus=0.35):
    """Fit a photo in a w×h panel without an extreme zoom-crop.

    Landscape photos fill the panel with a top-biased crop (faces sit above
    the middle); portrait and square photos keep the whole subject over a
    blurred, darkened copy of themselves instead of a zoomed fragment.
    """
    img = img.convert("RGB")
    src_ar, box_ar = img.width / img.height, w / h
    if src_ar >= box_ar * 0.85:
        scale = max(w / img.width, h / img.height)
        big = img.resize((max(w, round(img.width * scale)), max(h, round(img.height * scale))), Image.LANCZOS)
        left = (big.width - w) // 2
        top = round((big.height - h) * focus)
        out = big.crop((left, top, left + w, top + h))
    else:
        scale = max(w / img.width, h / img.height)
        back = img.resize((max(w, round(img.width * scale)), max(h, round(img.height * scale))), Image.LANCZOS)
        left, top = (back.width - w) // 2, (back.height - h) // 2
        back = back.crop((left, top, left + w, top + h)).filter(ImageFilter.GaussianBlur(30))
        back = Image.blend(back, Image.new("RGB", (w, h), (4, 5, 13)), 0.6)
        scale = min(w / img.width, h / img.height)
        fg = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS)
        # feather the sides so the photo melts into its own blurred backdrop
        fade = max(1, min(28, fg.width // 6))
        mask = Image.new("L", (fg.width, fg.height), 255)
        md = ImageDraw.Draw(mask)
        for i in range(fade):
            v = int(255 * i / fade)
            md.line([(i, 0), (i, fg.height)], fill=v)
            md.line([(fg.width - 1 - i, 0), (fg.width - 1 - i, fg.height)], fill=v)
        back.paste(fg, ((w - fg.width) // 2, (h - fg.height) // 2), mask)
        out = back
    # upscaled wire photos go soft - bring the edges back a little
    return out.filter(ImageFilter.UnsharpMask(radius=2, percent=70, threshold=3))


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
        panel_img = fit_photo(img, w, h).convert("RGBA")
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
    tag = meta(sport)[0]
    age_h = (datetime.now(timezone.utc).timestamp() - story.get("ts", 0)) / 3600
    ribbon = story.get("series_label") or ("HOT TAKE" if age_h <= 1.5 else "BREAKDOWN")
    im = po.base()
    if photo:
        panel(im, (60, 60, W - 60, 620), photo)
    else:
        po.hero_panel(im, sport, (60, 60, W - 60, 620), po.sport_art(sport))
    po.kicker(im, "AMGPICKZ " + ribbon, tag)
    # ribbon overlapping the panel edge
    rib_w = 360 if ribbon == "BREAKING" else 400
    rib = Image.new("RGBA", (rib_w, 88), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rib)
    col = (244, 63, 94, 255) if ribbon == "BREAKING" else (129, 140, 248, 255)
    rd.polygon([(0, 16), (rib_w, 0), (rib_w, 88), (0, 72)], fill=col)
    bf = pc.font(pc.ORB, 40, 900)
    rd.text(((rib_w - rd.textlength(ribbon, font=bf)) / 2, 20), ribbon, font=bf, fill=(255, 244, 244))
    im.alpha_composite(rib, (60, 576))
    d = ImageDraw.Draw(im)
    hl = (story.get("hook") or story.get("headline") or "").rstrip(" .")
    # leave room for the question band (max y = H - 350)
    f, lines, lh = pc.fit_text(d, hl, pc.RAJ_B, W - 130, 250, 96, 46, max_lines=4)
    y = 700
    for ln in lines:
        d.text((60, y), ln, font=f, fill=pc.TXT)
        y += lh
    # the question that invites a take
    q = story.get("question") or question_for(hl)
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
    po.brand(im)
    OUT.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(out, quality=93)
    try:
        EXPORT.mkdir(parents=True, exist_ok=True)
        (EXPORT / out.name).write_bytes(out.read_bytes())
    except Exception:
        pass
    return out

REEL_W, REEL_H = 1080, 1920
REEL_SECS = 7


def pick_template(story):
    """Choose a reel template based on the story."""
    text = ((story.get("headline") or "") + " " + (story.get("description") or "")).lower()
    if re.search(r"vs\.?|versus|matchup|who wins|prediction|odds|favorite", text):
        return "vote"
    if re.search(r"record|career-high|history|most|first|points|yards|goals|touchdown|triple-double|double-double|stats?", text):
        return "stat"
    if re.search(r"trade|traded|sign|signed|fired|hire|injur|out for|ruled out|suspend", text):
        return "vote"
    return "breaking"


def _reel_bg(photo, sport):
    """Full-frame background photo/art for a vertical reel."""
    src = photo or po.sport_art(sport) or ""
    if src:
        try:
            img = Image.open(src).convert("RGB")
            img = img.crop((0, 0, img.width, int(img.height * .93)))
            # cover crop
            scale = max(REEL_W / img.width, REEL_H / img.height)
            bg = img.resize((max(REEL_W, int(img.width * scale)), max(REEL_H, int(img.height * scale))), Image.LANCZOS)
            left, top = (bg.width - REEL_W) // 2, int((bg.height - REEL_H) * .3)
            top = max(0, min(top, bg.height - REEL_H))
            return bg.crop((left, top, left + REEL_W, top + REEL_H)).convert("RGBA")
        except Exception:
            pass
    return po.base(REEL_W, REEL_H).convert("RGBA")


VOICE = "en-US-GuyNeural"  # ESPN-style male, natural (not robotic)
SETTINGS = EXPORT.parent / "settings.json"

def load_settings():
    try:
        return json.loads(SETTINGS.read_text(encoding="utf-8"))
    except Exception:
        return {}

def get_voice():
    s = load_settings()
    v = (s.get("voice") or "").strip()
    return v or VOICE

def narration_text(story):
    """Short ESPN-style narration script (no robotic filler)."""
    hl = (story.get("hook") or story.get("headline") or "").strip()
    hl = re.sub(r"\s+", " ", hl).rstrip(" .")
    q = (story.get("question") or question_for(hl)).strip().rstrip("?")
    series = (story.get("series") or "").strip()
    if series == "womens-hoops":
        lead = "AMG Pickz women's hoops watch."
    elif series == "rising-star":
        lead = "AMG Pickz rising star alert."
    elif series == "underdog":
        lead = "AMG Pickz underdog story."
    elif series == "unfiltered":
        lead = "AMG Pickz unfiltered."
    else:
        lead = "AMG Pickz take."
    # keep it tight
    if len(hl) > 140:
        hl = hl[:137].rsplit(" ",1)[0] + "..."
    return f"{lead} {hl}. {q}? Drop your take."

def make_narration(story, out_mp3, voice=None):
    """Generate natural neural narration with edge-tts."""
    import subprocess
    voice = voice or get_voice()
    text = narration_text(story)
    cmd = ["edge-tts", "--voice", voice, "--rate=+3%", "--pitch=-1Hz", "--text", text, "--write-media", str(out_mp3)]
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    return r.returncode == 0 and os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 1000

def _audio_duration(path):
    import subprocess
    try:
        r = subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(path)],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
        return float(r.stdout.decode().strip())
    except Exception:
        return 0.0

def _make_audio_bed(out_wav, secs=REEL_SECS, mood="pulse"):
    """Simple royalty-free beat bed via ffmpeg. moods: pulse|hype|chill."""
    import subprocess
    mood = (mood or "pulse").lower()
    if mood == "hype":
        cmd = [
            "ffmpeg","-y",
            "-f","lavfi","-i",f"sine=frequency=60:sample_rate=44100:duration={secs},volume=0.2,alimiter=limit=0.25",
            "-f","lavfi","-i",f"anoisesrc=color=pink:sample_rate=44100:amplitude=0.03:duration={secs},highpass=f=200,lowpass=f=2200,volume=0.14,tremolo=f=4:d=0.9",
            "-f","lavfi","-i",f"sine=frequency=1200:sample_rate=44100:duration={secs},volume=0.04,tremolo=f=8:d=0.7",
            "-filter_complex","[0:a][1:a][2:a]amix=inputs=3:normalize=0,afade=t=in:st=0:d=0.15,afade=t=out:st=%0.2f:d=0.4[a]" % (secs-0.4),
            "-map","[a]","-c:a","aac","-b:a","128k",str(out_wav)
        ]
    elif mood == "chill":
        cmd = [
            "ffmpeg","-y",
            "-f","lavfi","-i",f"sine=frequency=110:sample_rate=44100:duration={secs},volume=0.1",
            "-f","lavfi","-i",f"anoisesrc=color=brown:sample_rate=44100:amplitude=0.015:duration={secs},lowpass=f=700,volume=0.10",
            "-filter_complex","[0:a][1:a]amix=inputs=2:normalize=0,afade=t=in:st=0:d=0.5,afade=t=out:st=%0.2f:d=0.8[a]" % (secs-0.8),
            "-map","[a]","-c:a","aac","-b:a","128k",str(out_wav)
        ]
    else:  # pulse
        cmd = [
            "ffmpeg","-y",
            "-f","lavfi","-i",f"sine=frequency=55:sample_rate=44100:duration={secs},volume=0.18,alimiter=limit=0.2",
            "-f","lavfi","-i",f"anoisesrc=color=brown:sample_rate=44100:amplitude=0.02:duration={secs},highpass=f=120,lowpass=f=900,volume=0.12",
            "-f","lavfi","-i",f"sine=frequency=880:sample_rate=44100:duration={secs},volume=0.03,tremolo=f=2:d=0.8",
            "-filter_complex","[0:a][1:a][2:a]amix=inputs=3:normalize=0,afade=t=in:st=0:d=0.3,afade=t=out:st=%0.2f:d=0.5[a]" % (secs-0.5),
            "-map","[a]","-c:a","aac","-b:a","128k",str(out_wav)
        ]
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    return r.returncode == 0


def compose_reel(story, photo, out, template=None):
    """Render a vertical 9:16 reel (mp4) with a slow zoom, branded overlay, and audio bed."""
    import subprocess, tempfile
    sport = story["sport"]
    tag = meta(sport)[0]
    age_h = (datetime.now(timezone.utc).timestamp() - story.get("ts", 0)) / 3600
    ribbon = "HOT TAKE" if age_h <= 1.5 else "BREAKDOWN"
    template = template or pick_template(story)

    bg = _reel_bg(photo, sport)
    # darken for legibility (top and bottom)
    grad = Image.new("L", (1, REEL_H))
    for y in range(REEL_H):
        t = y / (REEL_H - 1)
        topfade = 170 * max(0.0, 1 - t / 0.28) ** 1.3
        botfade = 235 * max(0.0, (t - 0.35) / 0.65) ** 1.15
        grad.putpixel((0, y), int(min(255, topfade + botfade)))
    ov = Image.new("RGBA", (REEL_W, REEL_H), (4, 5, 13, 255))
    ov.putalpha(grad.resize((REEL_W, REEL_H)))
    bg = Image.alpha_composite(bg, ov)

    # template accents
    if template == "vote":
        accent = (56, 189, 248, 255)   # cyan
        cta = "DROP YOUR PICK 👇"
        hook = "WHAT'S YOUR CALL?"
    elif template == "stat":
        accent = (250, 204, 21, 255)   # gold
        cta = "DID YOU SEE THIS? 👇"
        hook = "STAT ALERT"
    else:
        accent = pc.wave_color(.45) + (255,)
        cta = "DROP YOUR TAKE 👇"
        hook = (story.get("series_label") or "AMGPICKZ TAKE")[:22]

    layer = Image.new("RGBA", (REEL_W, REEL_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    # kicker
    kf = pc.font(pc.ORB, 34, 700)
    kicker_text = "AMGPICKZ " + ribbon
    ktw = pc.spaced_w(d, kicker_text, kf, 2)
    g = pc.gradient_layer((REEL_W, 70), lambda md: pc.spaced(md, (0, 6), kicker_text, kf, 255, 2))
    layer.alpha_composite(g, (70, 120))
    d = ImageDraw.Draw(layer)
    d.text((70 + ktw + 22, 126), "· " + tag, font=pc.font(pc.RAJ_B, 34), fill=pc.MUT)
    d.line([(70, 190), (REEL_W - 70, 190)], fill=pc.wave_color(.35) + (140,), width=2)

    # ribbon
    rib_w = 420
    rib = Image.new("RGBA", (rib_w, 92), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rib)
    col = (244, 63, 94, 255) if template == "breaking" else ((56,189,248,255) if template == "vote" else (250, 204, 21, 255))
    rd.polygon([(0, 16), (rib_w, 0), (rib_w, 92), (0, 76)], fill=col)
    bf = pc.font(pc.ORB, 42, 900)
    rd.text(((rib_w - rd.textlength(hook, font=bf)) / 2, 20), hook, font=bf, fill=(10, 12, 20))
    layer.alpha_composite(rib, (70, 220))

    # headline
    hl = (story.get("hook") or story.get("headline") or "").rstrip(" .")
    # matchup hint (A vs B)
    vs_names = []
    m = re.split(r"\s+(?:vs\.?|versus|at|over|beats?)\s+", hl, flags=re.I)
    if len(m) == 2:
        def clean_side(x):
            x = re.sub(r"^.*?:\s*", "", x).strip()
            words = re.findall(r"[A-Z][A-Za-z']+|[0-9]+", x)
            return " ".join(words[:3]).strip()
        a,b = clean_side(m[0]), clean_side(m[1])
        if a and b and a.lower()!=b.lower():
            vs_names=[a,b]
    extra = 0
    if template == "vote" and vs_names:
        extra = 120
    f, lines, lh = pc.fit_text(d, hl, pc.RAJ_B, REEL_W - 140, 360, 96, 48, max_lines=4)
    total_h = len(lines) * lh + extra
    y = REEL_H - 620 - total_h
    # shadow for readability
    for ln in lines:
        d.text((72, y+2), ln, font=f, fill=(0,0,0,180))
        d.text((70, y), ln, font=f, fill=pc.TXT)
        y += lh
    if template == "vote" and vs_names:
        y += 20
        vf = pc.font(pc.ORB, 46, 900)
        left,right = vs_names[0], vs_names[1]
        vs = "VS"
        lw = d.textlength(left, font=vf)
        rw = d.textlength(right, font=vf)
        vw = d.textlength(vs, font=pc.font(pc.ORB, 34, 900))
        total = lw + vw + rw + 60
        sx = (REEL_W-total)/2
        d.text((sx, y), left, font=vf, fill=(103,232,249))
        d.text((sx+lw+30, y+8), vs, font=pc.font(pc.ORB, 34, 900), fill=(255,255,255))
        d.text((sx+lw+30+vw+30, y), right, font=vf, fill=(244,114,182))
        y += 90

    # CTA/question band
    q = story.get("question") or question_for(hl)
    band = Image.new("RGBA", (REEL_W - 140, 170), (0, 0, 0, 0))
    bd = ImageDraw.Draw(band)
    bd.rounded_rectangle([0, 0, band.width - 1, 169], radius=24, fill=(13, 20, 42, 225),
                         outline=pc.wave_color(.55) + (150,), width=2)
    bd.rectangle([0, 30, 7, 140], fill=accent)
    qf = pc.font(pc.RAJ_B, 46)
    bd.text(((band.width - bd.textlength(q, font=qf)) / 2, 24), q, font=qf, fill=pc.TXT)
    cf = pc.font(pc.RAJ_B, 34)
    bd.text(((band.width - bd.textlength(cta, font=cf)) / 2, 96), cta, font=cf, fill=(200,235,255))
    band_y = min(y + 40, REEL_H - 500)
    layer.alpha_composite(band, (70, band_y))

    # brand
    A = pc.a_mark(110)
    layer.alpha_composite(A, (70, REEL_H - 210))
    bf2 = pc.font(pc.ORB, 58, 900)
    bimg = pc.gradient_layer((REEL_W, 80), lambda md: pc.spaced(md, (0, 0), "AMGPICKZ", bf2, 255, 2))
    layer.alpha_composite(bimg, (200, REEL_H - 212))
    d = ImageDraw.Draw(layer)
    d.text((202, REEL_H - 140), "THE LINE BEFORE THE LINEUP", font=pc.font(pc.RAJ_B, 28), fill=pc.MUT)
    line = pc.hgrad(REEL_W, 5).convert("RGBA")
    line.putalpha(170)
    layer.alpha_composite(line, (0, REEL_H - 5))

    OUT.mkdir(parents=True, exist_ok=True)
    tmpdir = Path(tempfile.mkdtemp(prefix="amg-reel-"))
    bg_path = tmpdir / "bg.png"
    ov_path = tmpdir / "ov.png"
    aud_path = tmpdir / "bed.m4a"
    bg.save(bg_path)
    layer.save(ov_path)

    mood = {'vote':'hype','stat':'pulse','breaking':'chill'}.get(template,'pulse')
    narr_path = tmpdir / "narr.mp3"
    has_narr = False
    try:
        has_narr = make_narration(story, narr_path)
    except Exception:
        has_narr = False
    narr_dur = _audio_duration(narr_path) if has_narr else 0.0
    reel_secs = REEL_SECS
    if has_narr and narr_dur > 0:
        reel_secs = max(REEL_SECS, min(15, int(narr_dur + 1.5)))

    has_bed = _make_audio_bed(aud_path, reel_secs, mood=mood)

    vf = (
        f"[0:v]scale={REEL_W*2}:{REEL_H*2},"
        f"zoompan=z='min(zoom+0.0006,1.08)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d={reel_secs*30}:s={REEL_W}x{REEL_H}:fps=30,format=rgba[bg];"
        f"[1:v]format=rgba,fade=in:0:12[ov];"
        f"[bg][ov]overlay=0:0,format=yuv420p[v]"
    )
    cmd = ["ffmpeg", "-y", "-loop", "1", "-i", str(bg_path), "-loop", "1", "-i", str(ov_path)]
    audio_filter = None
    if has_bed and has_narr:
        cmd += ["-i", str(aud_path), "-i", str(narr_path)]
        audio_filter = "[2:a]volume=0.18[bed];[3:a]volume=1.0[narr];[bed][narr]amix=inputs=2:duration=longest[a]"
    elif has_narr:
        cmd += ["-i", str(narr_path)]
        audio_filter = "[2:a]volume=1.0[a]"
    elif has_bed:
        cmd += ["-i", str(aud_path)]
        audio_filter = "[2:a]volume=0.30[a]"

    if audio_filter:
        cmd += ["-filter_complex", vf + ";" + audio_filter, "-map", "[v]", "-map", "[a]", "-c:a", "aac"]
    else:
        cmd += ["-filter_complex", vf, "-map", "[v]"]
    cmd += ["-t", str(reel_secs), "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-movflags", "+faststart", "-pix_fmt", "yuv420p", str(out)]
    try:
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
        if r.returncode != 0:
            # fallback: simple still-to-video
            cmd2 = ["ffmpeg", "-y", "-loop", "1", "-i", str(bg_path), "-i", str(ov_path)]
            af2 = None
            if has_bed and has_narr:
                cmd2 += ["-i", str(aud_path), "-i", str(narr_path)]
                af2 = "[2:a]volume=0.18[bed];[3:a]volume=1.0[narr];[bed][narr]amix=inputs=2:duration=longest[a]"
            elif has_narr:
                cmd2 += ["-i", str(narr_path)]
                af2 = "[2:a]volume=1.0[a]"
            elif has_bed:
                cmd2 += ["-i", str(aud_path)]
                af2 = "[2:a]volume=0.30[a]"
            v2 = "[0:v]scale=1080:1920,format=rgba[bg];[1:v]format=rgba[ov];[bg][ov]overlay=0:0,format=yuv420p[v]"
            if af2:
                cmd2 += ["-filter_complex", v2 + ";" + af2, "-map", "[v]", "-map", "[a]", "-c:a", "aac"]
            else:
                cmd2 += ["-filter_complex", v2, "-map", "[v]"]
            cmd2 += ["-t", str(reel_secs), "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                     "-movflags", "+faststart", "-pix_fmt", "yuv420p", str(out)]
            r = subprocess.run(cmd2, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
            if r.returncode != 0:
                raise RuntimeError(r.stderr.decode(errors='ignore')[-400:])
        try:
            EXPORT.mkdir(parents=True, exist_ok=True)
            (EXPORT / out.name).write_bytes(out.read_bytes())
        except Exception:
            pass
    finally:
        for p in (bg_path, ov_path, aud_path, narr_path):
            try: p.unlink()
            except Exception: pass
        try: tmpdir.rmdir()
        except Exception: pass
    return out

TAG_STOP = set("""the a an and or but if of to in on for with at by from as is are was were be its
it this that after before over under vs win wins won lose loses lost beat beats edge edges top tops
new next last best first report sources source breaking update live final finals tonight today
tomorrow sunday monday tuesday wednesday thursday friday saturday coach head star former
nba nfl mlb nhl wnba ncaa ncaab ncaaf ufc espn cbs yahoo sports week day game games
""".split())


def topic_tags(text, sport):
    """Up to two proper nouns from the headline for extra hashtags (#Bills, #BuckyIrving)."""
    tags = []
    for w in re.findall(r"\b[A-Z][a-zA-Z]{3,}\b", text or ""):
        if w.lower() in TAG_STOP or w in tags:
            continue
        tags.append(w)
    return tags[:2]


def original_take(story):
    """Build a short original AMGPICKZ angle from the story (no invented facts)."""
    cats = spin.categories(story)
    cat = cats[0] if cats else "general"
    text = ((story.get("headline") or "") + " " + (story.get("description") or "")).lower()
    controversial = bool(re.search(r"controvers|backlash|furious|blast|slam|accus|scandal|drama|feud|ban|suspend|arrest|cheat|rigged|shock|outrag|disrespect|snub", text))
    # category-specific angles (opinion/framing, not fake facts)
    angles = {
        "injury": ("Why it matters:", "This changes the rotation and the matchup. Next man up gets real minutes now.", "The real question:", "Who benefits in props and usage if this absence sticks?"),
        "trade": ("Why it matters:", "Fit matters more than the name. Roles, touches, and chemistry all move.", "The real question:", "Who actually won this move long-term?"),
        "signing": ("Why it matters:", "The contract is the headline, but the role is the real story.", "The real question:", "Does the depth chart actually have room for this?"),
        "legal": ("Why it matters:", "The ruling is one thing — the roster impact is what changes games.", "The real question:", "Does the punishment actually fit, or is this too much?"),
        "coaching": ("Why it matters:", "A coaching shakeup changes schemes, rotations, and trust fast.", "The real question:", "Right call or panic move?"),
        "draft": ("Why it matters:", "Potential is nice, but fit and opportunity decide who really wins.", "The real question:", "Steal or reach?"),
        "playoffs": ("Why it matters:", "Every possession gets heavier now — margins and matchups decide everything.", "The real question:", "Who cracks under pressure first?"),
        "record": ("Why it matters:", "Big moment, but the context matters more than the headline number.", "The real question:", "All-time great or perfect situation?"),
        "offseason": ("Why it matters:", "The right move fixes a real hole; the wrong one just makes noise.", "The real question:", "What should they do first?"),
        "result": ("Why it matters:", "One game is a signal, not the whole story — but the way it happened matters.", "The real question:", "Statement win or fool's gold?"),
        "general": ("Why it matters:", "Most people will scroll past this — but there's a real story here.", "The real question:", "Are we sleeping on this?"),
    }
    a1, t1, a2, t2 = angles.get(cat, angles["general"])
    if controversial:
        a1, t1 = "Why this is wild:", "This one has people split — and the fallout could be bigger than the headline."
        a2, t2 = "The real question:", "Fair or foul? Who's actually in the wrong here?"
    return [f"{a1} {t1}", f"{a2} {t2}"]


def caption_for(story):
    emoji, tag = meta(story["sport"])[1], meta(story["sport"])[0]
    sp = spin.story(story)
    q = story.get("question") or question_for(sp["title"])
    take = original_take(story)
    text = ((story.get("headline") or "") + " " + (story.get("description") or "")).lower()
    controversial = bool(re.search(r"controvers|backlash|furious|blast|slam|accus|scandal|drama|feud|ban|suspend|arrest|cheat|rigged|shock|outrag|disrespect|snub", text))
    series_label = story.get("series_label") or ""
    if series_label:
        label = series_label
    elif controversial:
        label = "AMGPICKZ UNFILTERED"
    else:
        label = "AMGPICKZ TAKE"
    head = f"{emoji} {label}: {sp['title']}"
    lines = [head, ""]
    # short original angle
    for t in take:
        lines.append("• " + t)
    # include a brief fact line from wire summary when available (attribution implied by link)
    summ = spin.summary(story)
    if summ:
        # keep it short
        summ = summ.split("\n")[0]
        if len(summ) > 180:
            summ = summ[:177].rsplit(" ",1)[0] + "..."
        lines += ["", f"Context: {summ}"]
    lines += ["", q, "Drop your take 👇", ""]
    if story.get("url"):
        lines += [f"Source: {story['url']}", ""]
    lines += [f"#AMGPICKZ #{tag} #SportsTalk" + "".join(" #" + t for t in topic_tags(sp["title"], story["sport"]))]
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


GALLERY = EXPORT / "index.html"

GALLERY_JS = r"""
const toast = (msg) => {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.classList.add('show');
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.remove('show'), 3200);
};
const copyText = async (text) => {
  if (!text) return false;
  try { await navigator.clipboard.writeText(text); return true; } catch (e) {}
  const ta = document.createElement('textarea');
  ta.value = text;
  ta.style.position = 'fixed';
  ta.style.top = '0';
  ta.style.opacity = '0';
  document.body.appendChild(ta);
  ta.focus();
  ta.select();
  ta.setSelectionRange(0, text.length);
  let ok = false;
  try { ok = document.execCommand('copy'); } catch (e) {}
  ta.remove();
  return ok;
};
const openEditor = (card, onDone) => {
  const old = document.getElementById('capEditor');
  if (old) old.remove();
  const wrap = document.createElement('div');
  wrap.id='capEditor';
  wrap.style.cssText='position:fixed;inset:0;background:rgba(4,5,13,.88);z-index:999;display:flex;align-items:flex-end;justify-content:center;padding:12px;';
  wrap.innerHTML = '<div style="width:min(760px,100%);background:#0f1730;border:1px solid rgba(103,210,255,.28);border-radius:18px;padding:14px;box-shadow:0 20px 60px rgba(0,0,0,.5)">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px"><b style="font:700 14px system-ui;color:#eaf6ff">Edit caption before posting</b>'
    + '<button id="capClose" style="background:none;border:0;color:#8ea6c8;font:700 20px system-ui">×</button></div>'
    + '<textarea id="capText" style="width:100%;min-height:180px;background:#081022;color:#eaf6ff;border:1px solid rgba(103,210,255,.2);border-radius:12px;padding:12px;font:14px/1.45 system-ui;box-sizing:border-box"></textarea>'
    + '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px">'
    + '<button id="capPost" class="btn post" style="appearance:none;border:1px solid rgba(232,121,249,.6);background:rgba(70,23,92,.6);color:#eaf6ff;border-radius:10px;padding:10px 14px;font:700 13px system-ui">📲 Copy & Post</button>'
    + '<button id="capCopy" class="btn copy" style="appearance:none;border:1px solid rgba(103,210,255,.28);background:rgba(21,30,60,.6);color:#eaf6ff;border-radius:10px;padding:10px 14px;font:700 13px system-ui">⧉ Copy only</button>'
    + '</div></div>';
  document.body.appendChild(wrap);
  const ta = wrap.querySelector('#capText');
  ta.value = card.getAttribute('data-cap') || '';
  wrap.querySelector('#capClose').onclick = () => wrap.remove();
  wrap.addEventListener('click', (e)=>{ if(e.target===wrap) wrap.remove(); });
  wrap.querySelector('#capCopy').onclick = async () => {
    const t = ta.value;
    card.setAttribute('data-cap', t);
    toast(await copyText(t) ? 'Caption copied' : 'Could not copy');
  };
  wrap.querySelector('#capPost').onclick = async () => {
    const t = ta.value;
    card.setAttribute('data-cap', t);
    wrap.remove();
    onDone(t);
  };
};

const doPostFlow = async (card, text) => {
  const media = card.querySelector('a.shot');
  const img = card.querySelector('img');
  const vid = card.querySelector('video');
  const name = media ? (media.getAttribute('href') || '') : (img ? img.getAttribute('src') : '');
  if (window.AndroidPosts) {
    if (name) window.AndroidPosts.post(name, text);
    else window.AndroidPosts.shareText(text);
    return;
  }
  const copied = text ? await copyText(text) : false;
  if (!name) {
    if (navigator.share) { try { await navigator.share({ text }); return; } catch (e) {} }
    toast(copied ? 'Caption copied - paste it in Facebook' : 'Could not copy - open the post text and select it');
    return;
  }
  try {
    const res = await fetch(name);
    const blob = await res.blob();
    const file = new File([blob], name, { type: blob.type || (name.endsWith('.mp4') ? 'video/mp4' : 'image/jpeg') });
    if (navigator.canShare && navigator.canShare({ files: [file] })) {
      await navigator.share({ files: [file], text });
      return;
    }
  } catch (e) {}
  const save = card.querySelector('a.save');
  if (save) save.click();
  toast(copied ? 'Caption copied, file saved - attach it in Facebook' : 'File saved - attach it in Facebook');
  setTimeout(function(){
    try { location.href = 'intent://#Intent;scheme=fb;package=com.facebook.katana;S.browser_fallback_url=' + encodeURIComponent('https://m.facebook.com/') + ';end'; }
    catch (e) { try { location.href = 'https://m.facebook.com/'; } catch (e2) {} }
  }, 700);
};

const VOICES = [
  ['en-US-GuyNeural','Guy (ESPN style)'],
  ['en-US-ChristopherNeural','Christopher'],
  ['en-US-AndrewNeural','Andrew'],
  ['en-US-EricNeural','Eric'],
  ['en-US-DavisNeural','Davis'],
  ['en-US-BrianNeural','Brian']
];
const openVoicePicker = () => {
  const old = document.getElementById('voicePicker'); if (old) old.remove();
  const cur = (window.AndroidPosts && window.AndroidPosts.getSetting) ? window.AndroidPosts.getSetting('voice') : (localStorage.getItem('amg_voice')||'en-US-GuyNeural');
  const wrap = document.createElement('div'); wrap.id='voicePicker';
  wrap.style.cssText='position:fixed;inset:0;background:rgba(4,5,13,.88);z-index:999;display:flex;align-items:flex-end;justify-content:center;padding:12px;';
  let html = '<div style="width:min(760px,100%);background:#0f1730;border:1px solid rgba(103,210,255,.28);border-radius:18px;padding:14px;box-shadow:0 20px 60px rgba(0,0,0,.5)">';
  html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px"><b style="font:700 15px system-ui;color:#eaf6ff">Narrator voice</b><button id="voiceClose" style="background:none;border:0;color:#8ea6c8;font:700 20px system-ui">×</button></div>';
  html += '<p style="color:#8ea6c8;font:12px system-ui;margin:0 0 10px">Natural male voice for video narration (not robotic). Applied to new reels.</p>';
  VOICES.forEach(v => {
    const sel = (cur===v[0] || (!cur && v[0]==='en-US-GuyNeural'));
    html += '<button data-voice="'+v[0]+'" style="display:block;width:100%;text-align:left;margin:6px 0;padding:12px 14px;border-radius:12px;border:1px solid '+(sel?'rgba(103,232,249,.7)':'rgba(103,210,255,.2)')+';background:'+(sel?'rgba(21,60,80,.7)':'rgba(21,30,60,.45)')+';color:#eaf6ff;font:600 14px system-ui">'+v[1]+' <span style="color:#8ea6c8;font-weight:400">('+v[0]+')</span>'+(sel?' ✓':'')+'</button>';
  });
  html += '</div>';
  wrap.innerHTML = html;
  document.body.appendChild(wrap);
  wrap.querySelector('#voiceClose').onclick = ()=>wrap.remove();
  wrap.addEventListener('click', (e)=>{ if(e.target===wrap) wrap.remove(); });
  wrap.querySelectorAll('[data-voice]').forEach(btn => {
    btn.onclick = () => {
      const v = btn.getAttribute('data-voice');
      localStorage.setItem('amg_voice', v);
      if (window.AndroidPosts && window.AndroidPosts.setVoice) window.AndroidPosts.setVoice(v);
      else toast('Voice saved: ' + v);
      wrap.remove();
    };
  });
};

document.addEventListener('click', async (ev) => {
  if (ev.target && ev.target.id === 'updateAppBtn') {
    if (window.AndroidPosts && window.AndroidPosts.updateApp) { window.AndroidPosts.updateApp(); }
    else { toast('Update available in the AMGPICKZ Posts app.'); }
    return;
  }
  if (ev.target && ev.target.id === 'voiceBtn') { openVoicePicker(); return; }
  if (window.AndroidPosts) {
    const shot = ev.target.closest('a.shot');
    if (shot) {
      ev.preventDefault();
      const card = shot.closest('article');
      openEditor(card, (text) => window.AndroidPosts.post(shot.getAttribute('href') || '', text));
      return;
    }
    const save = ev.target.closest('a.save');
    if (save) {
      ev.preventDefault();
      window.AndroidPosts.save(save.getAttribute('download') || save.getAttribute('href') || '');
      return;
    }
  }
  const btn = ev.target.closest('button.btn');
  if (!btn) return;
  const card = btn.closest('article');
  const text = card.getAttribute('data-cap') || '';
  if (btn.classList.contains('posted') || btn.classList.contains('skip')) {
    const status = btn.classList.contains('posted') ? 'posted' : 'skipped';
    const name = card.getAttribute('data-name') || (card.querySelector('a.shot')||{}).getAttribute && card.querySelector('a.shot').getAttribute('href') || '';
    card.setAttribute('data-status', status);
    const meta = card.querySelector('.meta span');
    if (meta) {
      meta.querySelectorAll('.status').forEach(n=>n.remove());
      const pill=document.createElement('span'); pill.className='status '+status; pill.textContent=status.toUpperCase(); meta.appendChild(pill);
    }
    if (window.AndroidPosts && window.AndroidPosts.mark) window.AndroidPosts.mark(name, status);
    toast(status === 'posted' ? 'Marked posted' : 'Marked skipped');
    return;
  }
  if (btn.classList.contains('copy')) {
    openEditor(card, async (t) => { toast(await copyText(t) ? 'Caption copied' : 'Could not copy'); });
    return;
  }
  if (btn.classList.contains('post')) {
    openEditor(card, (t) => doPostFlow(card, t));
    return;
  }
});
"""


def write_caption(out, text):
    """Write the post text next to the card and mirror it to the export folder."""
    cap = out.with_suffix(".txt")
    cap.write_text(text, encoding="utf-8")
    try:
        EXPORT.mkdir(parents=True, exist_ok=True)
        (EXPORT / cap.name).write_bytes(cap.read_bytes())
    except Exception:
        pass
    return cap


def card_caption(f):
    """The caption for a card image: export folder first, then the drafts."""
    for base in (EXPORT, OUT):
        cap = base / (f.stem + ".txt")
        if cap.exists():
            try:
                return cap.read_text(encoding="utf-8").strip()
            except Exception:
                continue
    return ""


def _load_statuses():
    statuses = {}
    for name in ("posted.log", "status.log"):
        p = EXPORT.parent / name
        if not p.exists():
            continue
        try:
            for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
                line=line.strip()
                if not line: continue
                try:
                    obj=json.loads(line)
                    n=obj.get("name"); st=obj.get("status") or ("posted" if name=="posted.log" else "")
                    if n and st: statuses[n]=st
                except Exception:
                    continue
        except Exception:
            pass
    return statuses


def update_gallery():
    """Rewrite the cards-folder gallery: image/reel, post text, one-tap save/share."""
    import html as _html
    try:
        # mirror captions next to any media
        for f in list(EXPORT.glob("*.jpg")) + list(EXPORT.glob("*.mp4")):
            if not (EXPORT / (f.stem + ".txt")).exists():
                src = OUT / (f.stem + ".txt")
                if src.exists():
                    (EXPORT / src.name).write_bytes(src.read_bytes())
        statuses = _load_statuses()
        # collect both images and reels (newest first)
        media = list(EXPORT.glob("*.jpg")) + list(EXPORT.glob("*.mp4"))
        entries = [(f, card_caption(f)) for f in media]
        entries.sort(key=lambda e: e[0].stat().st_mtime, reverse=True)
        rows = []
        for f, text in entries[:80]:
            is_img = f.suffix.lower() == ".jpg"
            is_vid = f.suffix.lower() == ".mp4"
            lines = [ln for ln in text.splitlines() if ln.strip()]
            head = lines[0] if lines else f.stem
            desc = lines[1].strip() if len(lines) > 1 else ""
            when = datetime.fromtimestamp(f.stat().st_mtime).strftime("%b %-d · %-I:%M %p")
            kind = "REEL" if is_vid else "IMAGE"
            status = statuses.get(f.name, "")
            row = '<article data-cap="' + _html.escape(text or "", quote=True) + '" data-kind="' + kind.lower() + '" data-name="' + _html.escape(f.name, quote=True) + '" data-status="' + _html.escape(status, quote=True) + '">'
            if is_img:
                row += ('<a class="shot" href="' + f.name + '" download="' + f.name + '">'
                        '<img src="' + f.name + '" loading="lazy" alt=""></a>')
            elif is_vid:
                row += ('<a class="shot video" href="' + f.name + '" download="' + f.name + '">'
                        '<video src="' + f.name + '" playsinline controls preload="metadata"></video>'
                        '<span class="badge">REEL</span></a>')
            status_html = f'<span class="status { _html.escape(status) }">{_html.escape(status.upper())}</span>' if status else ''
            row += ('<div class="meta"><b>' + _html.escape(head) + '</b><span>' + when + ' · ' + kind + ' ' + status_html + '</span></div>')
            if desc:
                row += '<p class="desc">' + _html.escape(desc) + '</p>'
            row += '<div class="actions">'
            if is_img:
                row += ('<a class="btn save" href="' + f.name + '" download="' + f.name + '">⬇ Save image</a>')
            elif is_vid:
                row += ('<a class="btn save" href="' + f.name + '" download="' + f.name + '">⬇ Save reel</a>')
            row += '<button class="btn post" type="button">📲 Post to Facebook</button>'
            if text:
                row += '<button class="btn copy" type="button">⧉ Copy caption</button>'
            row += '<button class="btn posted" type="button">✅ Posted</button>'
            row += '<button class="btn skip" type="button">⏭ Skip</button>'
            row += '</div>'
            rows.append(row + '</article>')
        doc = ('<!doctype html><html><head><meta charset="utf-8">'
               '<meta name="viewport" content="width=device-width,initial-scale=1">'
               '<meta name="theme-color" content="#04050d"><title>AMGPICKZ posts</title><style>'
               ':root{color-scheme:dark}body{margin:0;background:#04050d;color:#eaf6ff;'
               'font:15px/1.45 system-ui,sans-serif;padding:14px 12px 60px}'
               'header{display:flex;align-items:center;gap:10px;margin:4px 2px 16px}'
               'header b{font-size:19px;letter-spacing:.04em;background:linear-gradient(90deg,#67e8f9,#818cf8,#e879f9,#f472b6);'
               '-webkit-background-clip:text;background-clip:text;color:transparent}'
               'header span{color:#8ea6c8;font-size:12px}'
               'article{margin:0 0 18px;border:1px solid rgba(103,210,255,.16);border-radius:16px;overflow:hidden;'
               'background:linear-gradient(160deg,rgba(21,30,60,.55),rgba(7,10,24,.7))}'
               'img,video{display:block;width:100%;height:auto;background:#000}.shot{display:block;position:relative}'
               '.badge{position:absolute;left:10px;top:10px;background:rgba(244,63,94,.92);color:#fff;'
               'font:800 11px/1 system-ui;padding:6px 10px;border-radius:999px;letter-spacing:.06em}'
               '.meta{padding:9px 12px 4px;display:flex;flex-direction:column;gap:2px}'
               '.meta b{font-size:13px}.meta span{color:#8ea6c8;font-size:11px}'
               '.desc{margin:0;padding:2px 12px 8px;color:#cfe3ff;font-size:13px}'
               '.actions{display:flex;flex-wrap:wrap;gap:8px;padding:2px 12px 12px}'
               '.btn{appearance:none;border:1px solid rgba(103,210,255,.28);background:rgba(21,30,60,.6);'
               'color:#eaf6ff;border-radius:10px;padding:8px 12px;font:600 12px system-ui;text-decoration:none;cursor:pointer}'
               '.btn.save{border-color:rgba(103,232,249,.55);background:rgba(21,60,80,.55)}'
               '.btn.post{border-color:rgba(232,121,249,.6);background:rgba(70,23,92,.6)}'
               '.btn.posted{border-color:rgba(74,222,128,.45);background:rgba(20,60,30,.6)}'
               '.btn.skip{border-color:rgba(251,191,36,.35);background:rgba(60,40,10,.5)}'
               '.status{display:inline-block;margin-left:8px;padding:2px 8px;border-radius:999px;font:800 10px system-ui;vertical-align:middle}'
               '.status.posted{background:rgba(74,222,128,.18);color:#86efac;border:1px solid rgba(74,222,128,.35)}'
               '.status.skipped{background:rgba(251,191,36,.14);color:#fcd34d;border:1px solid rgba(251,191,36,.3)}'
               '.btn:active{transform:scale(.97)}'
               '#toast{position:fixed;left:50%;bottom:24px;max-width:86vw;padding:10px 16px;border-radius:12px;'
               'background:#111a33;border:1px solid rgba(103,210,255,.35);color:#eaf6ff;font-size:13px;'
               'text-align:center;opacity:0;transform:translate(-50%,80px);transition:.25s;pointer-events:none}'
               '#toast.show{opacity:1;transform:translate(-50%,0)}'
               '.hint{color:#8ea6c8;font-size:12px;margin:-6px 2px 16px}'
               '.update-btn{margin-left:auto;appearance:none;border:1px solid rgba(103,232,249,.4);background:rgba(21,60,80,.45);color:#eaf6ff;border-radius:10px;padding:8px 12px;font:700 12px system-ui;cursor:pointer}'
               '</style></head><body><header><b>AMGPICKZ</b><span>posts · newest first</span><button class="update-btn" id="voiceBtn" type="button">🎙 Voice</button><button class="update-btn" id="updateAppBtn" type="button">⬇ Update app</button></header>'
               '<p class="hint">Post to Facebook copies the caption and opens the share sheet with the image or reel - pick Facebook, attach it, long-press the text box and paste. If this browser cannot share files, the file is saved and Facebook opens instead.</p>'
               + "".join(rows) + '<div id="toast"></div><script>' + GALLERY_JS + '</script></body></html>')
        EXPORT.mkdir(parents=True, exist_ok=True)
        GALLERY.write_text(doc, encoding="utf-8")
    except Exception:
        pass


def pick(args):
    sports = list(content.SPORTS) if args.sport == "all" else [args.sport]
    series = getattr(args, "series", None) or ""
    if series == "rotate":
        rot = ["womens-hoops","rising-star","unfiltered","underdog"]
        st0 = load_state()
        i = int(st0.get("series_idx", 0)) % len(rot)
        series = rot[i]
        st0["series_idx"] = i + 1
        save_state(st0)
        print(f"series: {series}")
    args.series = series
    items = fresh(sports, args.hours, getattr(args, "source", "all"), series)
    if not items:
        sys.exit(f"nothing fresh in the last {args.hours}h")
    return items


def cmd_list(args):
    st = load_state()
    seen = set(st.get("seen") or [])
    for i, a in enumerate(pick(args)):
        photo, credit = story_photo(a)
        print(f"[{i}] {meta(a['sport'])[1]} {meta(a['sport'])[0]} · {a['published']} · {a.get('source') or 'ESPN'}")
        print(f"    {a['headline']}")
        print(f"    photo: {credit or 'sport art'} · {a['url']}")


def make_card(story, st, text_only=False):
    """Render one story into a card + caption (and a reel), export and mark seen."""
    story["question"] = question_for(story.get("hook") or story.get("headline") or "", st)
    stamp = datetime.now().strftime("%H%M%S")
    base = OUT / f"{story['sport']}-news-{stamp}"
    cap = caption_for(story)
    if text_only:               # headline + our read, no card image
        cap_path = write_caption(base.with_suffix(".jpg"), cap)
        ephemeral.track(cap_path, EXPORT / cap_path.name)
        line = f"Text post: {cap_path}"
    else:
        photo, credit = story_photo(story)
        if not photo:
            # Do not label a card complete without a real pulled photo.
            print(f"skipped (no photo pulled): {story.get('headline','')[:90]}")
            return None
        out = base.with_suffix(".jpg")
        compose(story, photo, out)
        cap_path = write_caption(out, cap)
        ephemeral.track(out, EXPORT / out.name)
        ephemeral.track(cap_path, EXPORT / cap_path.name)
        line = f"Poster: {out}\nPhoto: {credit or 'sport art'}"
        # also make a reel (mp4) - fail soft so the image draft still lands
        reel_path = base.with_suffix(".mp4")
        try:
            tmpl = getattr(st, '_template', None) or pick_template(story)
            compose_reel(story, photo, reel_path, template=tmpl)
            ephemeral.track(reel_path, EXPORT / reel_path.name)
            line += f"\nReel: {reel_path} ({tmpl})"
        except Exception as e:
            print(f"reel skipped: {e}")
    st.setdefault("seen", []).append(story["url"])
    st["recentHeads"] = ((st.get("recentHeads") or []) + [story.get("headline") or ""])[-80:]
    st["last_card"] = datetime.now(timezone.utc).timestamp()
    save_state(st)
    update_gallery()
    print(cap)
    print(f"\n{line}")
    return cap_path


def _rotate_series(st):
    keys = list((content.SERIES or {}).keys())
    if not keys:
        return None
    i = int(st.get("series_idx") or 0) % len(keys)
    st["series_idx"] = i + 1
    return keys[i]


def cmd_make(args):
    ephemeral.expire()          # files the bots made and you never used
    st = load_state()
    global _series_filter
    if not _series_filter and getattr(args, 'series', 'all') == 'all' and content.SERIES:
        _series_filter = _rotate_series(st)
    items = pick(args)          # same order as `list`, so --index matches
    if args.index < 0:          # automation default: newest story not posted yet
        seen = set(st.get("seen") or [])
        cands = [a for a in items if a["url"] not in seen] or items
        # real photo first; never complete an article without a pulled photo
        with_img = [a for a in cands if a.get("image") and "stitcher" not in a["image"]]
        ordered = with_img + [a for a in cands if a not in with_img]
        for story in ordered:
            if getattr(args, "hook", ""):
                story = {**story, "hook": args.hook}
            result = make_card(story, st, args.text_only)
            if result or args.text_only:
                return
        sys.exit("no story with a pullable photo found")
    else:
        story = items[min(args.index, len(items) - 1)]
        if getattr(args, "hook", ""):
            story = {**story, "hook": args.hook}
        result = make_card(story, st, args.text_only)
        if not result and not args.text_only:
            sys.exit("photo could not be pulled for this article; not marking it completed")


def cmd_auto(args):
    """Automation entry: serious ESPN breaking news first, else one card every --gap minutes."""
    ephemeral.expire()
    st = load_state()
    global _series_filter
    if not _series_filter and getattr(args, 'series', 'all') == 'all' and content.SERIES:
        _series_filter = _rotate_series(st)
    seen = set(st.get("seen") or [])
    now = datetime.now(timezone.utc).timestamp()
    last_card = float(st.get("last_card") or 0)
    last_urgent = float(st.get("last_urgent") or 0)

    items = fresh(list(content.SPORTS), args.hours, getattr(args, 'source','all'), getattr(args,'series',None))
    urgent_cut = now - args.urgent_hours * 3600
    urgent = [a for a in items
              if a["url"] not in seen and a["ts"] >= urgent_cut and is_urgent(a)]
    if urgent and now - last_urgent >= args.cooldown * 60:
        with_img = [a for a in urgent if a.get("image") and "stitcher" not in a["image"]]
        ordered = with_img + [a for a in urgent if a not in with_img]
        for story in ordered:
            result = make_card(story, st, args.text_only)
            if result or args.text_only:
                st["last_urgent"] = now
                save_state(st)
                print("urgent:", story["headline"])
                return
        print("urgent stories found but no photo could be pulled; not marking completed")
        return
    if now - last_card < args.gap * 60:
        wait = int((args.gap * 60 - (now - last_card)) / 60) + 1
        print(f"next card in ~{wait} min (nothing urgent)")
        return
    seen = set(st.get("seen") or [])
    recent = [_sig(h) for h in (st.get("recentHeads") or [])]
    cands = [a for a in items if a["url"] not in seen
             and not any(_same_event(_sig(a["headline"]), r) for r in recent)]
    if not cands:
        print("nothing fresh")
        return
    with_img = [a for a in cands if a.get("image") and "stitcher" not in a["image"]]
    ordered = with_img + [a for a in cands if a not in with_img]
    for story in ordered:
        result = make_card(story, st, args.text_only)
        if result or args.text_only:
            return
    print("fresh stories found but no photo could be pulled; not marking completed")


def cmd_watch(args):
    ephemeral.expire()          # files the bots made and you never used
    st = load_state()
    seen = set(st.get("seen") or [])
    made = 0
    for story in fresh(list(content.SPORTS), args.hours, getattr(args,'source','all'), getattr(args,'series',None)):
        if story["url"] in seen or made >= args.max:
            continue
        story["question"] = question_for(story.get("headline") or "", st)
        stamp = datetime.now().strftime("%H%M%S")
        base = OUT / f"{story['sport']}-news-{stamp}"
        if args.text_only:
            cap_path = write_caption(base.with_suffix(".jpg"), caption_for(story))
            ephemeral.track(cap_path, EXPORT / cap_path.name)
        else:
            photo, credit = story_photo(story)
            if not photo:
                # Do not mark an article completed when its photo could not be pulled.
                print(f"skipped (no photo pulled): {story.get('headline','')[:90]}")
                continue
            out = base.with_suffix(".jpg")
            compose(story, photo, out)
            cap_path = write_caption(out, caption_for(story))
            ephemeral.track(out, EXPORT / out.name)
            ephemeral.track(cap_path, EXPORT / cap_path.name)
        st.setdefault("seen", []).append(story["url"])
        made += 1
        print(f"made {cap_path.name} · {story['headline'][:70]}")
    save_state(st)
    update_gallery()
    print(f"{made} new post(s)")


def main():
    ap = argparse.ArgumentParser(description="AMGPICKZ Breaking")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("list", cmd_list), ("make", cmd_make), ("watch", cmd_watch), ("auto", cmd_auto)):
        p = sub.add_parser(name)
        p.add_argument("--sport", default="all", choices=["all"] + list(content.SPORTS))
        p.add_argument("--hours", type=float, default=3)
        p.add_argument("--index", type=int, default=-1, help="-1 = newest unseen")
        p.add_argument("--max", type=int, default=3)
        p.add_argument("--source", default="all", choices=["all", "espn", "feeds", "discovery"],
                       help="espn API, RSS feeds, global discovery (Google News), or all")
        p.add_argument("--series", default="", choices=["","womens-hoops","rising-star","underdog","unfiltered","all-series","rotate"], help="focus on a story series")
        p.add_argument("--voice", default="", help="edge-tts voice name (e.g. en-US-GuyNeural)")
        p.add_argument("--hook", default="", help="our own headline to use instead of the wire's")
        p.add_argument("--text-only", action="store_true", help="write just the caption, no card image")
        p.add_argument("--template", default="auto", choices=["auto","breaking","vote","stat"], help="reel template style")
        p.add_argument("--gap", type=float, default=10, help="auto: minutes between regular cards")
        p.add_argument("--cooldown", type=float, default=5, help="auto: minutes between urgent cards")
        p.add_argument("--urgent-hours", type=float, default=0.75,
                       help="auto: only stories this fresh can count as urgent")
        p.set_defaults(fn=fn)
    args = ap.parse_args()
    # stash template/series choice
    global _series_filter
    if getattr(args, 'series', 'all') and args.series != 'all':
        _series_filter = args.series
    else:
        _series_filter = None
    args.fn(args)


if __name__ == "__main__":
    main()
