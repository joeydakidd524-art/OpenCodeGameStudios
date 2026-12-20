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
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
DRAFTS = HERE / "drafts"

import content  # noqa: E402  (same folder)

ORDER = ["nba", "nfl", "mlb", "nhl", "wnba", "ncaab", "ncaaf", "ufc"]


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
    ap.add_argument("cmd", nargs="?", default="today", choices=["today", "list", "show"])
    ap.add_argument("--sports", default="all", help="comma list (nba,nfl,...) or all")
    ap.add_argument("--date", default="", help="draft date for show, default today")
    ap.add_argument("--wire-limit", type=int, default=3)
    args = ap.parse_args()

    DRAFTS.mkdir(parents=True, exist_ok=True)
    day = args.date or datetime.now().astimezone().strftime("%Y-%m-%d")

    if args.cmd == "list":
        files = sorted(DRAFTS.glob("*.md"))
        print("\n".join(f.name for f in files) if files else "(no drafts yet)")
        return

    path = DRAFTS / (day + ".md")
    if args.cmd == "show":
        if not path.exists():
            sys.exit(f"no draft for {day} - run 'postbot.py today' first")
        print(path.read_text(encoding="utf-8"))
        return

    sports = ORDER if args.sports == "all" else [s.strip() for s in args.sports.split(",") if s.strip() in content.SPORTS]
    if not sports:
        sys.exit("no known sport in --sports")

    stamp = datetime.now().astimezone().strftime("%A, %B %-d %Y · %-I:%M %p")
    sections = collect(sports, args.wire_limit)
    lines = [f"# AMGPICKZ post drafts · {stamp}", "",
             "Copy a block into Facebook. Scores and facts only; headlines link to ESPN.", ""]
    for sport, title, text in sections:
        lines += [f"## {content.SPORTS[sport][0]} · {title}", "", text, "", "---", ""]
    if not sections:
        lines += ["(No games or headlines today.)", ""]
    body = "\n".join(lines)
    path.write_text(body, encoding="utf-8")
    print(body)
    print(f"\nSaved: {path}")


if __name__ == "__main__":
    main()
