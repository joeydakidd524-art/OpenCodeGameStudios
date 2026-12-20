#!/usr/bin/env python3
"""AMGPICKZ World News - worldwide headlines into ready-to-post drafts.

Pulls public RSS/Atom feeds from every region (Africa, Europe, the Americas,
Asia, the Middle East, California, plus tech / business / entertainment /
sport), keeps only fresh stories, never repeats one, and writes an
own-voice caption plus a branded card for each.

  worldnews.py sources                  # every feed it reads
  worldnews.py fetch --hours 12         # fresh stories, newest first
  worldnews.py tick                     # one story -> caption + card + draft
  worldnews.py tick --dry-run           # show the caption, write nothing
  worldnews.py batch --count 6          # six stories at once
  worldnews.py batch --count 3 --reel   # cards plus 12s vertical reels
  worldnews.py status                  # what is queued / seen

The caption quotes the headline as the factual hook, then adds our own read
and a question - the outlet's article text is never copied, only linked.
Output goes to drafts/ and drafts/cards/, mirrored to
/sdcard/Download/amgpickz-drafts/cards/.
"""
import argparse
import concurrent.futures
import hashlib
import html as htmlmod
import json
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from PIL import ImageDraw

import content
import ephemeral
import postcard as pc

HERE = Path(__file__).resolve().parent
DRAFTS = HERE / "drafts"
CARDS = DRAFTS / "cards"
EXPORT = Path("/sdcard/Download/amgpickz-drafts/cards")
STATE = HERE / "data" / "worldnews_state.json"
CACHE = HERE / "data" / "worldnews_cache.json"
UA = "AMGPICKZ-worldnews/1.0 (+https://joeydakidd524-art.github.io/OpenCodeGameStudios/)"
CACHE_MINUTES = 10

# ------------------------------------------------------------------ feeds
# key, outlet, region, url. Regions drive the card chip, the hashtags and the
# round-robin so one chatty feed cannot crowd out the rest of the world.
FEEDS = [
    {"key": "bbc-world", "name": "BBC News", "region": "World", "url": "https://feeds.bbci.co.uk/news/world/rss.xml"},
    {"key": "bbc-africa", "name": "BBC Africa", "region": "Africa", "url": "https://feeds.bbci.co.uk/news/world/africa/rss.xml"},
    {"key": "aljazeera", "name": "Al Jazeera", "region": "Middle East", "url": "https://www.aljazeera.com/xml/rss/all.xml"},
    {"key": "dw-world", "name": "DW", "region": "Europe", "url": "https://rss.dw.com/rdf/rss-en-world"},
    {"key": "france24", "name": "France 24", "region": "Europe", "url": "https://www.france24.com/en/rss"},
    {"key": "euronews", "name": "Euronews", "region": "Europe", "url": "https://www.euronews.com/rss?level=theme&name=news"},
    {"key": "guardian-world", "name": "The Guardian", "region": "World", "url": "https://www.theguardian.com/world/rss"},
    {"key": "npr", "name": "NPR", "region": "Americas", "url": "https://feeds.npr.org/1001/rss.xml"},
    {"key": "nyt-world", "name": "New York Times", "region": "Americas", "url": "https://rss.nytimes.com/services/xml/rss/nyt/World.xml"},
    {"key": "wapo-world", "name": "Washington Post", "region": "Americas", "url": "https://feeds.washingtonpost.com/rss/world"},
    {"key": "lat-world", "name": "LA Times", "region": "Americas", "url": "https://www.latimes.com/world-nation/rss2.0.xml"},
    {"key": "lat-california", "name": "LA Times", "region": "California", "url": "https://www.latimes.com/california/rss2.0.xml"},
    {"key": "allafrica", "name": "AllAfrica", "region": "Africa", "url": "https://allafrica.com/tools/headlines/rdf/latest/headlines.rdf"},
    {"key": "africareport", "name": "The Africa Report", "region": "Africa", "url": "https://www.theafricareport.com/feed/"},
    {"key": "premiumtimes", "name": "Premium Times", "region": "Africa", "url": "https://www.premiumtimesng.com/feed"},
    {"key": "iol", "name": "IOL", "region": "Africa", "url": "https://www.iol.co.za/rss"},
    {"key": "africanews", "name": "Africanews", "region": "Africa", "url": "https://www.africanews.com/feed/rss"},
    {"key": "japantimes", "name": "Japan Times", "region": "Asia", "url": "https://www.japantimes.co.jp/feed/"},
    {"key": "scmp", "name": "SCMP", "region": "Asia", "url": "https://www.scmp.com/rss/91/feed"},
    {"key": "toi", "name": "Times of India", "region": "Asia", "url": "https://timesofindia.indiatimes.com/rssfeedstopstories.cms"},
    {"key": "abc-au", "name": "ABC Australia", "region": "Oceania", "url": "https://www.abc.net.au/news/feed/51120/rss.xml"},
    {"key": "espn", "name": "ESPN", "region": "Sport", "url": "https://www.espn.com/espn/rss/news"},
    {"key": "skysports", "name": "Sky Sports", "region": "Sport", "url": "https://www.skysports.com/rss/12040"},
    {"key": "verge", "name": "The Verge", "region": "Tech", "url": "https://www.theverge.com/rss/index.xml"},
    {"key": "ars", "name": "Ars Technica", "region": "Tech", "url": "https://feeds.arstechnica.com/arstechnica/index"},
    {"key": "cnbc", "name": "CNBC", "region": "Business", "url": "https://www.cnbc.com/id/100003114/device/rss/rss.html"},
    {"key": "variety", "name": "Variety", "region": "Entertainment", "url": "https://variety.com/feed/"},
]

# region -> (accent color, emoji, hashtag)
REGION_STYLE = {
    "World": ("#22d3ee", "🌍", "WorldNews"),
    "Africa": ("#f59e0b", "🌍", "Africa"),
    "Europe": ("#818cf8", "🌍", "Europe"),
    "Americas": ("#34d399", "🌎", "Americas"),
    "California": ("#f472b6", "🌴", "California"),
    "Asia": ("#fb7185", "🌏", "Asia"),
    "Oceania": ("#38bdf8", "🌏", "Oceania"),
    "Middle East": ("#e879f9", "🌍", "MiddleEast"),
    "Sport": ("#facc15", "🏆", "Sports"),
    "Tech": ("#a78bfa", "💻", "Tech"),
    "Business": ("#4ade80", "📈", "Business"),
    "Entertainment": ("#c084fc", "🎬", "Entertainment"),
}

# ------------------------------------------------------------------ topics
TOPICS = [
    ("conflict", ("war", "strike", "attack", "missile", "troops", "military", "conflict",
                  "ceasefire", "invasion", "bomb", "killed", "shelling", "offensive",
                  "drone", "drones", "bridge")),
    ("politics", ("election", "vote", "president", "parliament", "minister", "government",
                  "senate", "congress", "policy", "court", "ruling", "party", "campaign",
                  "trump", "putin", "xi ", "prime minister", "governor", "mayor")),
    ("economy", ("market", "stocks", "economy", "inflation", "rate", "bank", "oil", "price",
                 "trade", "tariff", "jobs", "gdp", "dollar", "bitcoin", "crypto", "layoff")),
    ("climate", ("climate", "storm", "flood", "fire", "earthquake", "drought", "hurricane",
                 "wildfire", "heat", "weather", "volcano", "cyclone", "eruption",
                 "temperature", "snow", "rain", "met office")),
    ("tech", ("ai ", "artificial intelligence", "google", "apple", "microsoft", "meta ",
              "chip", "nvidia", "openai", "tech", "robot", "spacex", "nasa", "iphone")),
    ("sport", ("match", "league", "cup", "final", "team", "player", "coach", "nba", "nfl",
               "mlb", "nhl", "fifa", "olympic", "formula", "f1", "ufc", "boxing", "cricket",
               "rugby", "tennis", "goal", "transfer", "victory", "defeat", "wicket",
               "innings", "runs", "derby", "championship")),
    ("entertainment", ("movie", "film", "music", "album", "actor", "actress", "series",
                       "netflix", "oscar", "grammy", "celebrity", "tv ", "concert")),
    ("health", ("health", "hospital", "disease", "virus", "outbreak", "vaccine", "cancer",
                "drug", "medical", "mental")),
    ("justice", ("police", "arrest", "trial", "guilty", "sentence", "murder", "fraud",
                 "charged", "prison", "protest", "shooting", "lawsuit")),
    ("energy", ("energy", "solar", "nuclear", "gas", "power", "electric", "battery",
                "renewable", "grid")),
]

TOPIC_STYLE = {
    "conflict": ("🚨", "Conflict"),
    "politics": ("🏛️", "Politics"),
    "economy": ("📈", "Economy"),
    "climate": ("🌪️", "Climate"),
    "tech": ("💻", "Tech"),
    "sport": ("🏆", "Sport"),
    "entertainment": ("🎬", "Entertainment"),
    "health": ("🩺", "Health"),
    "justice": ("⚖️", "Justice"),
    "energy": ("⚡", "Energy"),
    "news": ("📰", "News"),
}

# Our own read of a story - never the outlet's text. Keyed by topic, so the
# line fits the kind of story without pretending to know details we don't.
READS = {
    "conflict": [
        "Stories like this move fast and the first version rarely survives the week - the map, the numbers and even the parties often change by morning.",
        "Worth watching the next 48 hours: what started as one incident can pull in neighbors, markets and aid agencies before anyone agrees on what happened.",
    ],
    "politics": [
        "Policy and election stories like this tend to ripple further than the headline - budgets, markets and the next round of negotiations all move with it.",
        "The headline is the easy part. The real question is what actually changes on the ground after the speeches are over.",
    ],
    "economy": [
        "Money stories are everyone's story: this eventually shows up in prices, jobs or the cost of borrowing, even if the connection is not obvious yet.",
        "Markets react first and explain later - worth keeping an eye on the follow-through once the initial move settles.",
    ],
    "climate": [
        "Nature does not negotiate, and stories like this usually get worse before the numbers stabilize. Recovery is where the real test starts.",
        "The immediate damage is only half of it - infrastructure, insurance and relief money tend to be the longer story.",
    ],
    "tech": [
        "Tech moves fast enough that today's headline is next quarter's default - worth understanding now rather than after it is everywhere.",
        "The interesting part is rarely the product itself, but who controls the data and the pricing behind it.",
    ],
    "sport": [
        "Form, fitness and fixtures decide more than the pundits do - the next few games will tell if this is real.",
        "Sports stories age quickly, so enjoy the debate while the numbers still say what they say.",
    ],
    "entertainment": [
        "The business behind the art is usually the more interesting story - who gets paid, who gets canceled, and what gets greenlit next.",
        "Culture moves in cycles, and this one says a lot about what audiences are paying for right now.",
    ],
    "health": [
        "Health stories deserve a slower read than the headline - look for the study size, the population and who funded it.",
        "What matters is what changes for ordinary people: access, cost, and whether the advice is actionable.",
    ],
    "justice": [
        "Courts and police stories are written in the first draft and rewritten by the evidence - the details will matter more than the initial charge.",
        "Worth following the paperwork, not just the announcement: charges, rulings and appeals each tell a different story.",
    ],
    "energy": [
        "Energy is the quiet input to everything else - prices here show up in food, transport and manufacturing later.",
        "The transition argument is settled in boardrooms and grid operators more than in press releases.",
    ],
    "news": [
        "Early reports are just the opening bid - the picture usually gets clearer, and sometimes very different, within a day.",
        "No spin needed: this is one to keep half an eye on and see what holds up after the follow-ups.",
    ],
}

QUESTIONS = {
    "conflict": ["Does this change your view of where the region is heading?", "What would you watch next here?"],
    "politics": ["Would this change your vote or your plans?", "Do you think this actually changes anything?"],
    "economy": ["Has this hit your wallet yet?", "Do you read this as a blip or a trend?"],
    "climate": ["What would you have done differently?", "How ready is your area for this?"],
    "tech": ["Would you use this - or avoid it?", "Is this progress, or just another product cycle?"],
    "sport": ["Who do you have in this one?", "Does the result match your read?"],
    "entertainment": ["Is this one on your list?", "Deserved, or overhyped?"],
    "health": ["Would this change what you do?", "What would make this advice trustworthy to you?"],
    "justice": ["Does the outcome feel right to you?", "Fair call or not?"],
    "energy": ["Would you back this where you live?", "What is the real cost you see?"],
    "news": ["What do you make of this?", "Does this match what you are seeing where you are?"],
}


# ------------------------------------------------------------------ helpers
def now_utc():
    return datetime.now(timezone.utc)


def log(msg):
    print(msg, flush=True)


def fetch_raw(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def text_of(el):
    if el is None:
        return ""
    return "".join(el.itertext())


def clean_html(s):
    s = htmlmod.unescape(str(s or ""))
    s = re.sub(r"<script.*?</script>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<style.*?</style>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def parse_date(s):
    s = (s or "").strip()
    if not s:
        return None
    try:
        dt = parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        pass
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def parse_feed(raw, feed):
    """RSS 2.0, RSS 1.0 (RDF) or Atom -> a list of story dicts."""
    root = ET.fromstring(raw)
    items = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
    stories = []
    for it in items:
        title = clean_html(text_of(it.find("title")))
        link = ""
        el = it.find("link")
        if el is not None:
            link = (el.text or el.get("href") or "").strip()
        if not link:
            for a in it.findall("{http://www.w3.org/2005/Atom}link"):
                if a.get("rel") in (None, "alternate") and a.get("href"):
                    link = a.get("href")
                    break
        if not link:
            link = clean_html(text_of(it.find("guid")))
        if not link:
            link = clean_html(text_of(it.find("{http://www.w3.org/2005/Atom}id")))
        if not title or not link:
            continue
        # clips and video pages cannot be turned into a written post
        if re.search(r"/(video|videos|watch)(/|$)", link, re.I) or re.match(r"^(video|watch)\b", title, re.I):
            continue
        summary = ""
        for tag in ("description", "summary",
                    "{http://www.w3.org/2005/Atom}summary",
                    "{http://www.w3.org/2005/Atom}content",
                    "{http://purl.org/rss/1.0/modules/content/}encoded"):
            summary = clean_html(text_of(it.find(tag)))
            if summary:
                break
        published = None
        for tag in ("pubDate", "published", "updated", "{http://purl.org/dc/elements/1.1/}date",
                    "{http://www.w3.org/2005/Atom}published", "{http://www.w3.org/2005/Atom}updated"):
            published = parse_date(text_of(it.find(tag)))
            if published:
                break
        key = hashlib.sha1((link or title).encode("utf-8")).hexdigest()[:16]
        stories.append({
            "key": key,
            "title": title,
            "link": link,
            "summary": summary[:400],
            "published": (published or now_utc()).isoformat(),
            "source": feed["name"],
            "region": feed["region"],
            "feed": feed["key"],
        })
    return stories


def load_cache():
    try:
        c = json.loads(CACHE.read_text(encoding="utf-8"))
        if isinstance(c, dict):
            return c
    except Exception:
        pass
    return {}


def save_cache(c):
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(c), encoding="utf-8")


def gather(refresh=False):
    """All feed items, cached for CACHE_MINUTES so autopost can tick cheaply."""
    cache = load_cache()
    age = time.time() - float(cache.get("at") or 0)
    if not refresh and cache.get("items") and age < CACHE_MINUTES * 60:
        return cache["items"], cache.get("failed", [])

    items, failed = [], []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        jobs = {ex.submit(fetch_raw, f["url"]): f for f in FEEDS}
        for job in concurrent.futures.as_completed(jobs):
            feed = jobs[job]
            try:
                items.extend(parse_feed(job.result(), feed))
            except Exception as e:
                failed.append({"feed": feed["key"], "error": str(e)[:120]})
    save_cache({"at": time.time(), "items": items, "failed": failed})
    return items, failed


def topic_of(title):
    t = (title or "").lower()
    for name, words in TOPICS:
        if any(re.search(r"\b" + re.escape(w.strip()) + r"\b", t) for w in words):
            return name
    return "news"


def tokens(title):
    return {w for w in re.findall(r"[a-z0-9]+", (title or "").lower()) if len(w) > 3}


def similar(a, b):
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return False
    return len(ta & tb) / len(ta | tb) >= 0.6


def interleave(stories):
    """Round-robin by region so one feed cannot crowd the queue."""
    order = {r: [] for r in REGION_STYLE}
    for s in sorted(stories, key=lambda x: x["published"], reverse=True):
        order.setdefault(s["region"], []).append(s)
    out = []
    while any(order.values()):
        for region in list(order):
            if order[region]:
                out.append(order[region].pop(0))
    return out


def collect(hours=24, refresh=False):
    """Fresh, deduped, region-balanced stories from the last `hours`."""
    items, _ = gather(refresh=refresh)
    cutoff = now_utc() - timedelta(hours=max(1, hours))
    fresh = []
    for s in items:
        try:
            if datetime.fromisoformat(s["published"]) >= cutoff:
                fresh.append(s)
        except Exception:
            continue
    fresh.sort(key=lambda x: x["published"], reverse=True)
    out = []
    for s in fresh:
        if any(similar(s["title"], o["title"]) for o in out):
            continue
        out.append(s)
    return interleave(out)


def load_state():
    try:
        st = json.loads(STATE.read_text(encoding="utf-8"))
        if isinstance(st, dict):
            st.setdefault("seen", {})
            return st
    except Exception:
        pass
    return {"seen": {}}


def save_state(st):
    seen = st.get("seen", {})
    if len(seen) > 1500:
        keep = sorted(seen.items(), key=lambda kv: kv[1])[-1500:]
        st["seen"] = dict(keep)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, indent=1), encoding="utf-8")


def unseen(stories, st, extra=()):
    done = set(extra)
    return [s for s in stories if s["key"] not in st["seen"] and s["key"] not in done]


# ------------------------------------------------------------------ words
def headline(s):
    t = re.sub(r"^(breaking|update|live|watch|report|exclusive)\s*[:\-]\s*", "", (s or "").strip(), flags=re.I)
    t = re.sub(r"\s*[-|]\s*(" + "|".join(re.escape(f["name"]) for f in FEEDS) + r")\s*$", "", t, flags=re.I)
    return t.strip() or (s or "").strip()


def pick(options, seed):
    if not options:
        return ""
    h = int(hashlib.sha1(seed.encode("utf-8")).hexdigest(), 16)
    return options[h % len(options)]


def caption(story):
    topic = topic_of(story["title"])
    emoji, _ = TOPIC_STYLE[topic]
    accent, region_emoji, region_tag = REGION_STYLE.get(story["region"], REGION_STYLE["World"])
    hl = headline(story["title"])
    read = pick(READS[topic], story["link"] + "r")
    q = pick(QUESTIONS[topic], story["link"] + "q")
    _, topic_tag = TOPIC_STYLE[topic]
    tags = " ".join(dict.fromkeys(["#AMGPICKZ", "#" + region_tag, "#" + topic_tag]))
    return (f"{emoji} {story['region'].upper()} · {story['source']}\n\n"
            f"{hl}\n\n{read}\n\n{q}\n\n"
            f"📎 Full story: {story['link']}\n{tags}")


# ------------------------------------------------------------------ card
def draw_card(story, out, w=1080, h=1350):
    im = pc.obsidian(w, h)
    d = ImageDraw.Draw(im)
    m = int(w * 0.075)
    topic = topic_of(story["title"])
    accent_hex, region_emoji, region_tag = REGION_STYLE.get(story["region"], REGION_STYLE["World"])
    accent = pc.hexrgb(accent_hex)
    hl = headline(story["title"])

    # brand line
    f_brand = pc.font(pc.ORB, max(18, int(w * 0.030)))
    pc.spaced(d, (m, int(h * 0.055)), "AMGPICKZ", f_brand, pc.TXT, tracking=int(w * 0.004))
    f_sub = pc.font(pc.RAJ_M, max(16, int(w * 0.026)))
    sub = "WORLD NEWS"
    d.text((w - m - d.textlength(sub, font=f_sub), int(h * 0.060)), sub, font=f_sub, fill=pc.MUT)

    # region chip
    f_chip = pc.font(pc.RAJ_B, max(18, int(w * 0.028)))
    chip = story["region"].upper()
    cw = d.textlength(chip, font=f_chip) + int(w * 0.045)
    ch = int(w * 0.052)
    cy = int(h * 0.135)
    d.rounded_rectangle([m, cy, m + cw, cy + ch], radius=ch // 2, fill=(8, 10, 20), outline=accent, width=2)
    d.text((m + int(w * 0.0225), cy + ch // 2), chip, font=f_chip, fill=accent, anchor="lm")

    # headline
    top = cy + ch + int(h * 0.045)
    avail_h = int(h * 0.50)
    f, lines, lh = pc.fit_text(d, hl, pc.RAJ_B, w - 2 * m, avail_h,
                              hi=int(w * 0.095), lo=int(w * 0.050), max_lines=8)
    y = top
    for line in lines:
        d.text((m, y), line, font=f, fill=pc.TXT)
        y += lh

    # accent rule
    y = min(y + int(h * 0.03), top + avail_h + int(h * 0.02))
    d.rectangle([m, y, m + int(w * 0.16), y + 5], fill=accent)

    # source + time
    f_meta = pc.font(pc.RAJ_M, max(16, int(w * 0.024)))
    when = datetime.fromisoformat(story["published"]).astimezone().strftime("%b %d · %H:%M")
    meta = f"{story['source']} · {when}"
    d.text((m, y + int(h * 0.022)), meta, font=f_meta, fill=pc.MUT)

    # our read, short
    read = pick(READS[topic], story["link"] + "r")
    f_read = pc.font(pc.RAJ_M, max(15, int(w * 0.023)))
    ry = y + int(h * 0.075)
    for line in pc.wrap(d, read, f_read, w - 2 * m)[:3]:
        d.text((m, ry), line, font=f_read, fill=pc.MUT)
        ry += int(w * 0.030)

    # the question that drives comments
    q = pick(QUESTIONS[topic], story["link"] + "q")
    f_q = pc.font(pc.RAJ_B, max(16, int(w * 0.025)))
    qy = ry + int(h * 0.018)
    for line in pc.wrap(d, q, f_q, w - 2 * m)[:2]:
        d.text((m, qy), line, font=f_q, fill=pc.TXT)
        qy += int(w * 0.032)

    # footer
    fy = h - int(h * 0.105)
    d.line([m, fy - int(h * 0.02), w - m, fy - int(h * 0.02)], fill=(255, 255, 255, 28), width=1)
    f_foot = pc.font(pc.RAJ_B, max(15, int(w * 0.022)))
    d.text((m, fy), "FOLLOW AMGPICKZ", font=f_foot, fill=pc.TXT)
    f_url = pc.font(pc.RAJ_M, max(13, int(w * 0.018)))
    url = "joeydakidd524-art.github.io/OpenCodeGameStudios"
    d.text((w - m - d.textlength(url, font=f_url), fy + int(h * 0.004)), url, font=f_url, fill=pc.MUT)

    CARDS.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(out, quality=93)
    try:
        EXPORT.mkdir(parents=True, exist_ok=True)
        (EXPORT / out.name).write_bytes(out.read_bytes())
    except Exception:
        pass
    ephemeral.track(out, EXPORT / out.name)
    return out


def card_for(story, fmt="feed"):
    if fmt == "reel":
        w, h = 1080, 1920
    else:
        w, h = 1080, 1350
    out = CARDS / (f"news-{story['key']}-{fmt}.jpg")
    return draw_card(story, out, w, h)


# ------------------------------------------------------------------ commands
def draft_file():
    DRAFTS.mkdir(parents=True, exist_ok=True)
    return DRAFTS / ("world-" + datetime.now().strftime("%Y-%m-%d") + ".md")


def write_draft(story, cap, card_path):
    path = draft_file()
    block = (f"\n\n---\n\n## {headline(story['title'])}\n\n"
             f"`{card_path}`\n\n```\n{cap}\n```\n")
    with path.open("a", encoding="utf-8") as f:
        f.write(block)
    ephemeral.track(path)
    return path


def write_caption(card, text):
    """The post text next to the card, so the gallery can share it."""
    cap = card.with_suffix(".txt")
    cap.write_text(text, encoding="utf-8")
    mirror = EXPORT / cap.name
    try:
        EXPORT.mkdir(parents=True, exist_ok=True)
        mirror.write_bytes(cap.read_bytes())
    except Exception:
        mirror = None
    ephemeral.track(cap, mirror)
    return cap


def cmd_sources(args):
    for f in FEEDS:
        print(f"{f['key']:16} {f['region']:12} {f['name']:20} {f['url']}")
    return 0


def cmd_fetch(args):
    stories = collect(args.hours, args.refresh)
    if args.region:
        stories = [s for s in stories if s["region"].lower() == args.region.lower()]
    st = load_state()
    for s in stories[:args.limit]:
        mark = "" if s["key"] in st["seen"] else " *"
        when = datetime.fromisoformat(s["published"]).astimezone().strftime("%m-%d %H:%M")
        print(f"{when} [{s['region']}/{s['source']}]{mark} {headline(s['title'])}")
        print(f"    {s['link']}")
    print(f"\n{len(stories)} fresh stories ({len(st['seen'])} already seen)")
    return 0


def take(stories, st, count, fmt, dry_run):
    picked = unseen(stories, st)[:count]
    if not picked:
        log("nothing new - all fresh stories are already seen")
        return 0
    for s in picked:
        cap = caption(s)
        if dry_run:
            log("=" * 70)
            log(cap)
            continue
        card = card_for(s, fmt)
        write_caption(card, cap)
        path = write_draft(s, cap, card)
        st["seen"][s["key"]] = now_utc().isoformat()
        save_state(st)
        log("=" * 70)
        log(cap)
        log(f"\ncard: {card}\ndraft: {path}")
    return 0


def cmd_tick(args):
    st = load_state()
    return take(collect(args.hours, args.refresh), st, 1, args.format, args.dry_run)


def cmd_batch(args):
    st = load_state()
    rc = take(collect(args.hours, args.refresh), st, max(1, args.count), args.format, args.dry_run)
    if not args.dry_run and args.reel:
        import subprocess
        reels = subprocess.run([sys.executable, str(HERE / "reel.py"), "batch", "--count", str(args.count)],
                               capture_output=True, text=True)
        print(reels.stdout.strip())
        if reels.returncode:
            print(reels.stderr.strip(), file=sys.stderr)
    return rc


def cmd_status(args):
    st = load_state()
    cache = load_cache()
    items = cache.get("items", [])
    print(f"seen: {len(st['seen'])} stories")
    print(f"cached: {len(items)} items from {len({i['feed'] for i in items})} feeds "
          f"({int((time.time() - float(cache.get('at') or 0)) // 60)} min old)")
    if cache.get("failed"):
        print("failing feeds: " + ", ".join(f["feed"] for f in cache["failed"]))
    path = draft_file()
    print(f"today's draft: {path} ({'exists' if path.exists() else 'empty'})")
    return 0


# autopost hook ------------------------------------------------------------
def sports_related(story):
    """True for sports news - a Sport feed, or a world story with a sports angle.

    The page is a sports page, so plain world news never goes into its queue;
    world news is only used when the story itself is about sport.
    """
    if story.get("region") == "Sport":
        return True
    return content.sports_related((story.get("title") or "") + " " + (story.get("summary") or ""))


def collect_items(done, limit):
    """(key, text) items for autopost - no cards, no state changes."""
    if limit <= 0:
        return []
    st = load_state()
    out = []
    for s in collect(hours=24):
        if not sports_related(s):
            continue
        key = "news|" + s["key"]
        if s["key"] in st["seen"] or key in done:
            continue
        out.append((key, caption(s)))
        if len(out) >= limit:
            break
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Worldwide headlines into AMGPICKZ posts.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sources", help="list every feed")
    f = sub.add_parser("fetch", help="list fresh stories")
    f.add_argument("--hours", type=int, default=24)
    f.add_argument("--limit", type=int, default=30)
    f.add_argument("--region", default="")
    f.add_argument("--refresh", action="store_true")
    for name, helptext in (("tick", "one story -> caption + card + draft"),
                          ("batch", "N stories -> captions + cards + drafts")):
        p = sub.add_parser(name, help=helptext)
        p.add_argument("--hours", type=int, default=24)
        p.add_argument("--refresh", action="store_true")
        p.add_argument("--format", choices=["feed", "reel"], default="feed")
        p.add_argument("--dry-run", action="store_true")
        if name == "batch":
            p.add_argument("--count", type=int, default=5)
            p.add_argument("--reel", action="store_true", help="also render a 12s vertical video per card")
    sub.add_parser("status", help="queue / feed health")
    args = ap.parse_args(argv)
    return {"sources": cmd_sources, "fetch": cmd_fetch, "tick": cmd_tick,
            "batch": cmd_batch, "status": cmd_status}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
