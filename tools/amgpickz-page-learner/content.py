#!/usr/bin/env python3
"""AMGPICKZ Page Content - ESPN-powered Facebook post drafts.

Pulls today's scoreboard and the ESPN news wire for a sport and formats
ready-to-post drafts (slate, finals, headlines). Facts and scores are free
to use; headlines are quoted short with a link back to ESPN - no article
text or highlight video is copied.

  content.py slate  --sport nba
  content.py recap  --sport nba
  content.py wire   --sport nba --limit 5
  content.py digest --sport nba
  content.py all
  content.py selftest
"""
import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

API = "https://site.api.espn.com/apis/site/v2/sports"
UA = "AMGPICKZ-page-tool/1.0"

SPORTS = {
    "nba": ("NBA", "🏀", "basketball/nba"),
    "wnba": ("WNBA", "🏀", "basketball/wnba"),
    "ncaab": ("NCAAB", "🏀", "basketball/mens-college-basketball"),
    "nfl": ("NFL", "🏈", "football/nfl"),
    "ncaaf": ("NCAAF", "🏈", "football/college-football"),
    "mlb": ("MLB", "⚾", "baseball/mlb"),
    "nhl": ("NHL", "🏒", "hockey/nhl"),
    "ufc": ("UFC", "🥊", "mma/ufc"),
}
ORDER = ["nba", "nfl", "mlb", "nhl", "wnba", "ncaab", "ncaaf", "ufc"]


# ------------------------------------------------------------------ http
def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def scoreboard(sport):
    return fetch(f"{API}/{SPORTS[sport][2]}/scoreboard")


def news(sport, limit=8):
    d = fetch(f"{API}/{SPORTS[sport][2]}/news?limit={int(limit)}")
    out = []
    for a in d.get("articles") or []:
        out.append({
            "headline": a.get("headline") or "",
            "published": a.get("published") or "",
            "url": (((a.get("links") or {}).get("web") or {}).get("href") or "").replace("http:", "https:"),
            "image": ((((a.get("images") or [{}])[0]) or {}).get("url")) or "",
            "description": a.get("description") or "",
            "source": "ESPN",
        })
    return [a for a in out if a["headline"] and a["url"]]


# Public RSS feeds of the big sports networks and global outlets.
# Same shape as news() so every consumer just works.
FEEDS = {
    "ESPN": "https://www.espn.com/espn/rss/news",
    "CBS Sports": "https://www.cbssports.com/rss/headlines/",
    "Yahoo Sports": "https://sports.yahoo.com/rss/",
    "MLB.com": "https://www.mlb.com/feeds/news/rss.xml",
    "BBC Sport": "https://feeds.bbci.co.uk/sport/rss.xml",
    "Guardian Sport": "https://www.theguardian.com/uk/sport/rss",
    "Sky Sports": "https://www.skysports.com/rss/12040",
    "ABC AU Sport": "https://www.abc.net.au/news/feed/45910/rss.xml",
    "DW Sport": "https://rss.dw.com/rdf/rss-en-sports",
    "Al Jazeera Sport": "https://www.aljazeera.com/xml/rss/all.xml",
    "Reuters Sports": "https://www.reutersagency.com/feed/?best-topics=sports&post_type=best",
    "France24 Sport": "https://www.france24.com/en/sport/rss",
    "Just Womens Sports": "https://justwomenssports.com/feed/",
    "FIBA": "https://www.fiba.basketball/rss",
    "ESPN WBB": "https://www.espn.com/espn/rss/ncb/news",
    "News AU Sport": "https://www.news.com.au/sport/rss",
}

# Google News RSS discovery queries - finds fascinating/global/under-the-radar
# sports stories (original angles come from our take layer).
DISCOVERY_QUERIES = [
    # women's sports / who's next
    "women's basketball rising star",
    "WNBA rookie breakout",
    "WNBA breakout player",
    "NCAA women's basketball breakout player",
    "EuroLeague women basketball star",
    "Australian WNBL star",
    "women's soccer breakout star",
    "rising star WNBA",
    # global rising stars
    "unknown athlete breakout world",
    "Australian athlete making history",
    "African athlete rising star sports",
    "European football wonderkid",
    "European wonderkid soccer",
    "Champions League breakout star",
    "Indian athlete rising star",
    "Philippines basketball rising star",
    "Japan baseball rising star",
    "Brazil football wonderkid",
    "Argentina basketball rising star",
    "teenage sports prodigy",
    "Olympics rising athlete",
    # fascinating / under-the-radar
    "sports underdog story",
    "athlete comeback story nobody knows",
    "athlete comeback story",
    "cricket rising star",
    "rugby rising star world",
    # controversial / dramatic
    "controversial sports moment",
    "controversial referee decision sports",
    "sports rivalry drama",
    "sports scandal controversy",
]

SERIES = {}

# Optional config override
def _load_sources_config():
    import json as _json, os as _os
    p = _os.path.join(_os.path.dirname(__file__), "sources.json")
    try:
        with open(p, encoding="utf-8") as f:
            cfg = _json.load(f)
        feeds = cfg.get("feeds")
        queries = cfg.get("discovery_queries")
        series = cfg.get("series")
        if isinstance(feeds, dict) and feeds:
            FEEDS.clear(); FEEDS.update(feeds)
        if isinstance(queries, list) and queries:
            DISCOVERY_QUERIES.clear(); DISCOVERY_QUERIES.extend([q for q in queries if isinstance(q, str) and q.strip()])
        if isinstance(series, dict) and series:
            SERIES.clear(); SERIES.update(series)
    except Exception:
        pass

_load_sources_config()


def rss_items(url, source, limit=20):
    import html as _html
    import re as _re
    import xml.etree.ElementTree as ET
    from email.utils import parsedate_to_datetime

    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml"})
    with urllib.request.urlopen(req, timeout=25) as r:
        root = ET.fromstring(r.read())
    out = []
    for it in root.iter("item"):
        title = _html.unescape(_html.unescape(it.findtext("title") or "")).strip()
        link = (it.findtext("link") or "").strip()
        if not title or not link:
            continue
        pub = (it.findtext("pubDate") or "").strip()
        try:
            iso = parsedate_to_datetime(pub).isoformat()
        except Exception:
            iso = pub
        desc = _html.unescape(it.findtext("description") or "")
        img = ""
        for child in it:
            tag = child.tag.split("}")[-1]
            if tag in ("content", "thumbnail", "enclosure"):
                u = child.get("url") or ""
                typ = (child.get("type") or "") + (child.get("medium") or "")
                if u and ("image" in typ or tag == "thumbnail"):
                    img = u
                    break
        if not img:
            m = _re.search(r'<img[^>]+src="([^"]+)"', desc)
            if m:
                img = m.group(1)
        out.append({
            "headline": title,
            "published": iso,
            "url": link,
            "image": img,
            "description": _re.sub(r"<[^>]+>", " ", desc).strip()[:280],
            "source": source,
        })
        if len(out) >= limit:
            break
    return out


def rss_news(source, limit=20):
    url = FEEDS.get(source)
    return rss_items(url, source, limit) if url else []


SERIES = {
    "womens-hoops": ["women's basketball rising star","WNBA rookie breakout","NCAA women's basketball breakout player","Australian WNBL star","women's soccer breakout star"],
    "rising-star": ["unknown athlete breakout world","Australian athlete making history","teenage sports prodigy","African athlete rising star sports","European football wonderkid","Champions League breakout star","Indian athlete rising star","Philippines basketball rising star","Brazil football wonderkid"],
    "underdog": ["sports underdog story","athlete comeback story nobody knows","athlete comeback story"],
    "unfiltered": ["controversial sports moment","sports rivalry drama","sports scandal controversy","controversial referee decision sports"],
}

def discovery_news(limit_per_query=5, series=None):
    """Fascinating/global sports stories from Google News RSS searches."""
    import urllib.parse as _up
    out = []
    queries = []
    if series and series in SERIES:
        for q in SERIES.get(series, []):
            queries.append((q, series))
    elif series == "all-series":
        for name, qs in SERIES.items():
            for q in qs: queries.append((q, name))
    else:
        for name, qs in SERIES.items():
            for q in qs: queries.append((q, name))
        for q in DISCOVERY_QUERIES:
            queries.append((q, ""))
    seen_q = set()
    for q, sname in queries:
        key=(q,sname)
        if key in seen_q: continue
        seen_q.add(key)
        url = ("https://news.google.com/rss/search?q=" + _up.quote(q + " when:3d")
               + "&hl=en-US&gl=US&ceid=US:en")
        try:
            items = rss_items(url, "Google News", limit_per_query)
            for it in items:
                it["discovery_query"] = q
                if sname: it["series"] = sname
            out.extend(items)
        except Exception:
            continue
    seen = set(); uniq = []
    for a in out:
        u = a.get("url")
        if not u or u in seen: continue
        seen.add(u); uniq.append(a)
    return uniq


# A story is sports news when it names a league, a sport or the vocabulary
# below. World news only gets through when it carries that sports angle
# ("Olympic committee ...", "stadium deal ..."), never plain world news.
SPORT_SIGNALS = (
    "sport", "sports", "game", "games", "match", "matches", "team", "teams",
    "player", "players", "coach", "coaches", "season", "seasons", "playoff",
    "playoffs", "postseason", "championship", "championships", "league",
    "leagues", "cup", "olympic", "olympics", "olympian", "tournament",
    "athlete", "athletes", "stadium", "arena", "draft", "trade", "traded",
    "trades", "signing", "injury", "injured", "injuries", "score", "scores",
    "scored", "win", "wins", "loss", "losses", "beat", "beats", "final",
    "finals", "bracket", "roster", "franchise", "fan", "fans", "touchdown",
    "home run", "slam", "knockout", "nba", "nfl", "mlb", "nhl", "wnba",
    "ncaa", "ncaab", "ncaaf", "ufc", "mma", "mls", "fifa", "nascar", "tennis",
    "golf", "boxing", "soccer", "football", "basketball", "baseball", "hockey",
    "cricket", "rugby",
)
_SPORT_RE = re.compile(r"\b(?:" + "|".join(re.escape(s) for s in SPORT_SIGNALS) + r")\b")


def sports_related(text):
    """True when the text is sports news - or world news with a sports angle."""
    return bool(_SPORT_RE.search((text or "").lower()))


# ------------------------------------------------------------------ format
def parse_dt(s):
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except Exception:
        return None


def local_time(s):
    dt = parse_dt(s)
    if not dt:
        return ""
    return dt.astimezone().strftime("%-I:%M %p")


def day_label():
    return datetime.now().astimezone().strftime("%A, %b %-d")


def games_of(data):
    out = []
    for ev in data.get("events") or []:
        comp = ((ev.get("competitions") or [{}])[0]) or {}
        st = ((comp.get("status") or ev.get("status") or {}).get("type")) or {}
        sides = []
        for c in comp.get("competitors") or []:
            team = c.get("team") or {}
            sides.append({
                "abbr": team.get("abbreviation") or team.get("shortDisplayName") or "",
                "name": team.get("shortDisplayName") or team.get("displayName") or "",
                "home": c.get("homeAway") == "home",
                "score": c.get("score"),
                "winner": bool(c.get("winner")),
                "color": team.get("color") or "",
                "altColor": team.get("alternateColor") or "",
                "logo": team.get("logo") or "",
                "record": next((rec.get("summary") for rec in (c.get("records") or [])
                                if (rec.get("name") or rec.get("type")) == "overall" and rec.get("summary")), ""),
            })
        if len(sides) < 2:
            continue
        out.append({"id": ev.get("id"), "date": ev.get("date"), "state": st.get("state") or "pre",
                    "detail": st.get("shortDetail") or st.get("detail") or "", "sides": sides})
    return out


def hashtags(sport):
    return f"#AMGPICKZ #{SPORTS[sport][0]}"


def draft_slate(sport, data):
    tag, emoji, _ = SPORTS[sport]
    games = [g for g in games_of(data) if g["state"] in ("pre", "in")]
    if not games:
        return ""
    lines = [f"{emoji} {tag} SLATE · {day_label()}", ""]
    for g in games:
        away = next((x for x in g["sides"] if not x["home"]), g["sides"][0])
        home = next((x for x in g["sides"] if x["home"]), g["sides"][1])
        when = "LIVE" if g["state"] == "in" else local_time(g["date"])
        lines.append(f"{away['abbr']} @ {home['abbr']} · {when}")
    lines += ["", "Boards, medians and player cards in the app.", hashtags(sport)]
    return "\n".join(lines)


def draft_recap(sport, data):
    tag, emoji, _ = SPORTS[sport]
    finals = [g for g in games_of(data) if g["state"] == "post"]
    if not finals:
        return ""
    lines = [f"{emoji} {tag} FINALS · {day_label()}", ""]
    for g in finals[:8]:
        a, b = g["sides"][0], g["sides"][1]
        lines.append(f"{a['abbr']} {a['score']} · {b['abbr']} {b['score']}")
    lines += ["", "Every box score turned into vs-opponent medians in the app.", hashtags(sport)]
    return "\n".join(lines)


def draft_wire(sport, arts, limit=5):
    tag, emoji, _ = SPORTS[sport]
    if not arts:
        return ""
    lines = [f"📰 AROUND THE {tag}", ""]
    for a in arts[:limit]:
        lines.append(f"• {a['headline']}")
    lines += ["", "Boards and box scores in AMGPICKZ", hashtags(sport)]
    return "\n".join(lines)


def draft_digest(sport, data, arts):
    parts = [draft_wire(sport, arts, 3), draft_slate(sport, data)]
    return "\n\n---\n\n".join(p for p in parts if p)


# ------------------------------------------------------------------ selftest
def selftest():
    board = {"events": [
        {"id": "1", "date": "2026-12-21T00:30:00Z", "status": {"type": {"state": "pre", "shortDetail": "7:30 PM"}},
         "competitions": [{"competitors": [
             {"homeAway": "away", "team": {"abbreviation": "LAL"}, "score": "0"},
             {"homeAway": "home", "team": {"abbreviation": "BOS"}, "score": "0"}]}]},
        {"id": "2", "date": "2026-12-20T01:00:00Z", "status": {"type": {"state": "post", "shortDetail": "Final"}},
         "competitions": [{"competitors": [
             {"homeAway": "away", "team": {"abbreviation": "NYK"}, "score": "98"},
             {"homeAway": "home", "team": {"abbreviation": "MIA"}, "score": "104"}]}]},
    ]}
    arts = [{"headline": "Trade buzz around the league", "url": "https://espn.com/x", "published": ""}]
    slate = draft_slate("nba", board)
    recap = draft_recap("nba", board)
    wire = draft_wire("nba", arts)
    checks = [
        ("slate lists the upcoming game", "LAL @ BOS" in slate),
        ("slate has the brand tag", "#AMGPICKZ #NBA" in slate),
        ("recap lists the final", "NYK 98" in recap and "MIA 104" in recap),
        ("wire quotes the headline without the link", "Trade buzz" in wire and "https://espn.com/x" not in wire),
        ("no draft when there is nothing", draft_slate("nba", {"events": []}) == ""),
        ("sports news is sports related", sports_related("Lakers beat Celtics in overtime")),
        ("world news with a sports angle is kept", sports_related("Olympic committee approves a new venue")),
        ("plain world news is dropped", not sports_related("Election results announced for the city council")),
    ]
    ok = True
    for name, cond in checks:
        print(("PASS " if cond else "FAIL ") + name)
        ok = ok and cond
    if not ok:
        sys.exit(1)
    print("selftest passed")


# ------------------------------------------------------------------ cli
def main():
    ap = argparse.ArgumentParser(description="AMGPICKZ Page Content")
    sub = ap.add_subparsers(dest="cmd", required=True)

    for name in ("slate", "recap", "wire", "digest"):
        p = sub.add_parser(name)
        p.add_argument("--sport", default="nba", choices=list(SPORTS))
        p.add_argument("--limit", type=int, default=5, help="headlines for wire/digest")
        p.add_argument("--json", action="store_true")

    p = sub.add_parser("all", help="today's slate across every sport")
    p.set_defaults(fn=cmd_all)

    p = sub.add_parser("selftest")
    p.set_defaults(fn=lambda a: selftest())

    args = ap.parse_args()
    if args.cmd == "selftest":
        selftest()
        return
    if args.cmd == "all":
        cmd_all(args)
        return
    sports = [args.sport]
    for sport in sports:
        try:
            data = scoreboard(sport)
        except Exception as e:
            data = {"events": []}
        try:
            arts = news(sport, max(8, args.limit))
        except Exception:
            arts = []
        drafts = {
            "slate": lambda: draft_slate(sport, data),
            "recap": lambda: draft_recap(sport, data),
            "wire": lambda: draft_wire(sport, arts, args.limit),
            "digest": lambda: draft_digest(sport, data, arts),
        }
        text = drafts[args.cmd]()
        if not text:
            text = f"(nothing to draft for {SPORTS[sport][0]} right now)"
        print(text)


def cmd_all(args):
    chunks = []
    for sport in ORDER:
        try:
            data = scoreboard(sport)
        except Exception:
            continue
        text = draft_slate(sport, data)
        if text:
            chunks.append(text)
    print("\n\n---\n\n".join(chunks) if chunks else "(no games today)")


if __name__ == "__main__":
    main()
