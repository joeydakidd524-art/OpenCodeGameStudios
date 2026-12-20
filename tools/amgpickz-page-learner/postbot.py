#!/usr/bin/env python3
"""AMGPICKZ Post Bot.

Collects the day's ESPN drafts (slate, finals, wire) for every sport into one
markdown file you can copy from, and prints it.

  postbot.py today            # write drafts/<date>.md and show it
  postbot.py today --open     # only print the path + first draft
  postbot.py list             # drafts already saved

It never posts to Facebook itself - Facebook posting needs a developer
account and API access, which this setup deliberately does not use - so the
bot prepares the posts and you upload them from the Facebook app.
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
DRAFTS = HERE / "drafts"
STATE = HERE / "data" / "bot_state.json"
EXPORT = Path("/sdcard/Download/amgpickz-drafts")


def export(path):
    """Mirror the day's drafts into shared storage so any file manager finds them."""
    try:
        EXPORT.mkdir(parents=True, exist_ok=True)
        target = EXPORT / path.name
        target.write_bytes(path.read_bytes())
        return str(target)
    except Exception:
        return ""

import content  # noqa: E402  (same folder)
import ephemeral  # noqa: E402

ORDER = ["nba", "nfl", "mlb", "nhl", "wnba", "ncaab", "ncaaf", "ufc"]
APP_URL = "https://joeydakidd524-art.github.io/OpenCodeGameStudios/"
TOPIC_EMOJI = [
    ("trade", "🔁"), ("injur", "🚑"), ("record", "🏆"), ("career", "🚀"),
    ("season-high", "🚀"), ("sign", "✍️"), ("waive", "✂️"), ("coach", "🧠"),
    ("draft", "📋"), ("playoff", "🎯"), ("buzzer", "🚨"), ("clutch", "🥶"),
    ("comeback", "🔄"), ("overtime", "⏱️"), ("upset", "😱"), ("blowout", "💥"),
    ("history", "📜"), ("streak", "🔥"), ("mvp", "👑"), ("all-star", "⭐"),
    ("suspend", "🟥"), ("win", "✅"), ("beat", "✅"), ("loss", "❌"),
]


def topic_emoji(text):
    return next((e for k, e in TOPIC_EMOJI if k in (text or "").lower()), "")


def load_state(day):
    try:
        st = json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        st = {}
    if st.get("date") != day:
        st = {"date": day, "done": []}
    return st


def save_state(st):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    st["done"] = st.get("done", [])[-600:]
    STATE.write_text(json.dumps(st, indent=1), encoding="utf-8")


def queue_items(sports, wire_limit=8):
    """Every postable item today, as (key, sport, kind, text)."""
    items = []
    for sport in sports:
        tag = content.SPORTS[sport][0]
        try:
            data = content.scoreboard(sport)
        except Exception:
            data = {"events": []}
        games = content.games_of(data)
        for g in games:
            sides = g["sides"]
            away = next((x for x in sides if not x["home"]), sides[0])
            home = next((x for x in sides if x["home"]), sides[1])
            if g["state"] == "post":
                try:
                    sa, sh = int(away["score"]), int(home["score"])
                    margin, total = abs(sa - sh), sa + sh
                    stat = f"📊 margin {margin} · combined {total}"
                except Exception:
                    stat = ""
                text = (f"🏁 {tag} FINAL\n{away['abbr']} {away['score']} · {home['abbr']} {home['score']}\n"
                        f"{stat}\n#AMGPICKZ #{tag}")
                items.append((f"{sport}|final|{g['id'] or away['abbr'] + home['abbr']}", sport, "final", text))
            elif g["state"] == "pre":
                when = content.local_time(g["date"])
                text = (f"⏰ {tag} TONIGHT · {when}\n{away['abbr']} @ {home['abbr']}\n"
                        f"📎 boards + medians: {APP_URL}\n#AMGPICKZ #{tag}")
                items.append((f"{sport}|slate|{g['id'] or away['abbr'] + home['abbr']}", sport, "slate", text))
        try:
            arts = content.news(sport, wire_limit)
        except Exception:
            arts = []
        for a in arts:
            hl = a["headline"]
            text = (f"📰 {tag} WIRE\n{hl}\n📎 {a['url']}\n#AMGPICKZ #{tag}")
            items.append((f"{sport}|wire|{a['url']}", sport, "wire", text))
    return items


def decorate(item):
    """Add a topical emoji (trade, injury, record...) after the leading emoji."""
    key, sport, kind, text = item
    te = topic_emoji(text)
    if not te:
        return text
    first, sep, rest = text.partition("\n")
    head, _, tail = first.partition(" ")
    return head + te + ((" " + tail) if tail else "") + sep + rest


def interleave(items, sports):
    """Round-robin across sports so the feed never repeats one league."""
    by_sport = {}
    for it in items:
        by_sport.setdefault(it[1], []).append(it)
    kind_rank = {"wire": 0, "final": 1, "slate": 2}
    for s in by_sport:
        by_sport[s].sort(key=lambda it: kind_rank.get(it[2], 9))
    out = []
    rounds = max((len(v) for v in by_sport.values()), default=0)
    for i in range(rounds):
        for s in sports:
            lst = by_sport.get(s) or []
            if i < len(lst):
                out.append(lst[i])
    return out


def collect(sports, wire_limit=3):
    sections = []
    for sport in sports:
        try:
            data = content.scoreboard(sport)
        except Exception:
            data = {"events": []}
        try:
            arts = content.news(sport, 8)
        except Exception:
            arts = []
        for title, text in (
            ("Slate", content.draft_slate(sport, data)),
            ("Finals", content.draft_recap(sport, data)),
            ("Wire", content.draft_wire(sport, arts, wire_limit)),
        ):
            if text:
                sections.append((sport, title, text))
    return sections


def main():
    ap = argparse.ArgumentParser(description="AMGPICKZ Post Bot")
    ap.add_argument("cmd", nargs="?", default="today", choices=["today", "tick", "batch", "list", "show"])
    ap.add_argument("--sports", default="all", help="comma list (nba,nfl,...) or all")
    ap.add_argument("--date", default="", help="draft date for show, default today")
    ap.add_argument("--wire-limit", type=int, default=3)
    ap.add_argument("--count", type=int, default=0, help="for batch: how many to queue (0 = all)")
    ap.add_argument("--dry-run", action="store_true", help="for tick: show the next post without saving it")
    args = ap.parse_args()

    ephemeral.expire()          # files the bots made and you never used
    DRAFTS.mkdir(parents=True, exist_ok=True)
    day = args.date or datetime.now().astimezone().strftime("%Y-%m-%d")

    if args.cmd == "list":
        files = sorted(DRAFTS.glob("*.md"))
        print("\n".join(f.name for f in files) if files else "(no drafts yet)")
        return

    path = DRAFTS / (day + ".md")          # the queue inbox (append-only)
    if args.cmd == "show":
        if not path.exists():
            sys.exit(f"no draft for {day} - run 'postbot.py today' first")
        print(path.read_text(encoding="utf-8"))
        return
    digest_path = DRAFTS / ("digest-" + day + ".md")

    sports = ORDER if args.sports == "all" else [s.strip() for s in args.sports.split(",") if s.strip() in content.SPORTS]
    if not sports:
        sys.exit("no known sport in --sports")

    if args.cmd == "batch":
        st = load_state(day)
        done = set(st.get("done") or [])
        items = interleave([it for it in queue_items(sports) if it[0] not in done], sports)
        picked = items[:args.count] if args.count > 0 else items
        if not picked:
            print("queue already full - no new ESPN content")
            return
        stamp = datetime.now().astimezone().strftime("%-I:%M %p")
        with path.open("a", encoding="utf-8") as f:
            for it in picked:
                f.write(f"## {stamp} · {content.SPORTS[it[1]][0]} · {it[2]}\n\n{decorate(it)}\n\n---\n\n")
                st.setdefault("done", []).append(it[0])
        save_state(st)
        print(f"queued {len(picked)} posts -> {path}")
        mirror = export(path)
        ephemeral.track(path, EXPORT / path.name if mirror else None)
        if mirror:
            print(f"mirrored -> {EXPORT / path.name}")
        return

    if args.cmd == "tick":
        st = load_state(day)
        done = set(st.get("done") or [])
        items = interleave([it for it in queue_items(sports) if it[0] not in done], sports)
        if not items:
            print("queue empty - no new ESPN content since the last post")
            return
        item = items[0]
        text = decorate(item)
        if not args.dry_run:
            stamp = datetime.now().astimezone().strftime("%-I:%M %p")
            with path.open("a", encoding="utf-8") as f:
                f.write(f"## {stamp} · {content.SPORTS[item[1]][0]} · {item[2]}\n\n{text}\n\n---\n\n")
            st.setdefault("done", []).append(item[0])
            save_state(st)
        print(text)
        if not args.dry_run:
            mirror = export(path)
            ephemeral.track(path, EXPORT / path.name if mirror else None)
            print(f"\nSaved: {path}  ({len(items) - 1} items still queued)")
        return

    stamp = datetime.now().astimezone().strftime("%A, %B %-d %Y · %-I:%M %p")
    sections = collect(sports, args.wire_limit)
    lines = [f"# AMGPICKZ post drafts · {stamp}", "",
             "Copy a block into Facebook. Scores and facts only; headlines link to ESPN.", ""]
    for sport, title, text in sections:
        lines += [f"## {content.SPORTS[sport][0]} · {title}", "", text, "", "---", ""]
    if not sections:
        lines += ["(No games or headlines today.)", ""]
    body = "\n".join(lines)
    digest_path.write_text(body, encoding="utf-8")
    print(body)
    print(f"\nSaved: {digest_path}")
    mirror = export(digest_path)
    ephemeral.track(digest_path, EXPORT / digest_path.name if mirror else None)
    if mirror:
        print(f"Mirrored: {EXPORT / digest_path.name}")


if __name__ == "__main__":
    main()
