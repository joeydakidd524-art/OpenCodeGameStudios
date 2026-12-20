#!/usr/bin/env python3
"""AMGPICKZ Auto Poster - keeps the Facebook page fed without manual posting.

Every tick (default: 4 minutes) it posts ONE item to the page:

  1. pending app-update posts from updatebot.py, if any
  2. otherwise the next ESPN item from postbot's queue (slate, finals, wire)

  autopost.py once              # post one item now
  autopost.py once --dry-run    # show what would be posted
  autopost.py run               # keep posting every 4 minutes
  autopost.py run --every 8     # slower
  autopost.py run --max-per-day 40
  autopost.py status            # what went out today

Run it in the background on the phone:
  nohup python3 autopost.py run >/dev/null 2>&1 &

Needs a page token (see README): ~/.amgpickz/fb_token + config.json page_id.
Without them it refuses to post and says what is missing.
"""
import argparse
import json
import time
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
import postbot  # noqa: E402  (same folder)
import updatebot  # noqa: E402
import ephemeral  # noqa: E402
import worldnews  # noqa: E402

STATE = HERE / "data" / "autopost_state.json"
LOG = HERE / "drafts" / "autopost.log"
DRAFTS = HERE / "drafts"
SPORTS = ["nba", "nfl", "mlb", "nhl", "wnba", "ncaab", "ncaaf", "ufc"]


def load_state():
    try:
        st = json.loads(STATE.read_text(encoding="utf-8"))
        if isinstance(st, dict):
            st.setdefault("posted", [])
            st.setdefault("planned", [])
            st.setdefault("day", "")
            st.setdefault("count", 0)
            return st
    except Exception:
        pass
    return {"posted": [], "planned": [], "day": "", "count": 0}


def save_state(st):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    st["posted"] = st["posted"][-800:]
    STATE.write_text(json.dumps(st, indent=1), encoding="utf-8")


def log(line):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().isoformat(timespec="seconds")
    with LOG.open("a", encoding="utf-8") as f:
        f.write(stamp + " " + line + "\n")
    print(stamp + " " + line)


def collect_items(st, limit):
    """Up to `limit` (key, text, kind): app updates, sports, then world news.

    The page is a sports page: world news is capped at one item per four
    posts, and worldnews only offers sports-related stories. When nothing
    else is left it still fills the slot, so the page never goes silent.
    """
    out = []
    done = set(st["posted"]) | set(st.get("planned", []))
    us = updatebot.load_state()
    for p in us.get("pending", []):
        key = "app|" + str(p.get("id", ""))
        if key in done:
            continue
        out.append((key, str(p.get("text", "")), "app"))
        if len(out) >= limit:
            return out
    try:
        news = worldnews.collect_items(done, limit - len(out))
    except Exception as e:
        log("could not build the world news queue: " + str(e))
        news = []
    # at most one world news item in the last four posts
    if not any(k.startswith("news|") for k in st["posted"][-3:]):
        for key, text in news[:limit - len(out)]:
            out.append((key, text, "news"))
        if len(out) >= limit:
            return out
    try:
        q = postbot.queue_items(SPORTS)
    except Exception as e:
        log("could not build the ESPN queue: " + str(e))
        q = []
    for key, sport, kind, text in q:
        if key in done:
            continue
        out.append((key, text, "espn"))
        if len(out) >= limit:
            break
    if len(out) < limit:          # nothing else left - world news fills in
        for key, text in news[:limit - len(out)]:
            out.append((key, text, "news"))
    return out


def next_item(st):
    """(key, text, kind) for the next thing worth posting, or None."""
    items = collect_items(st, 1)
    return items[0] if items else None


def post_one(dry_run=False, max_per_day=0):
    ephemeral.expire()          # files the bots made and you never used
    st = load_state()
    today = date.today().isoformat()
    if st["day"] != today:
        st["day"] = today
        st["count"] = 0
    if max_per_day and st["count"] >= max_per_day:
        log("daily cap reached (" + str(max_per_day) + ") - nothing posted")
        return 0
    item = next_item(st)
    if not item:
        log("nothing new to post")
        return 0
    key, text, kind = item
    if dry_run:
        print("[dry run] " + key + "\n" + text + "\n")
        return 0
    page_id, token, version = updatebot.page_credentials()
    if not page_id or not token:
        missing = "config.json page_id" if not page_id else ""
        missing += (" and " if missing else "") + ("~/.amgpickz/fb_token" if not token else "")
        log("cannot post - missing " + missing + " (see README). Drafts still accumulate in drafts/.")
        return 1
    try:
        res = updatebot.post_to_page(text, page_id, token, version)
    except Exception as e:
        log("post failed (" + key + "): " + str(e))
        return 1
    st["posted"].append(key)
    st["count"] += 1
    save_state(st)
    if kind == "app":
        us = updatebot.load_state()
        us["pending"] = us.get("pending", [])[1:]
        updatebot.save_state(us)
    log("posted " + key + " -> " + str((res or {}).get("id", "(no id)")))
    return 0


def cmd_once(args):
    return post_one(args.dry_run, args.max_per_day)


def cmd_run(args):
    every = max(1, args.every)
    print("Auto poster running every " + str(every) + " minute(s). Ctrl+C to stop.")
    try:
        while True:
            try:
                post_one(args.dry_run, args.max_per_day)
            except Exception as e:
                log("tick error: " + str(e))
            time.sleep(every * 60)
    except KeyboardInterrupt:
        print("stopped")
        return 0


def cmd_plan(args):
    st = load_state()
    items = collect_items(st, max(1, args.count))
    if not items:
        print("nothing to plan - the queue is empty")
        return 0
    start = datetime.now().replace(second=0, microsecond=0)
    if args.start:
        try:
            hh, mm = [int(x) for x in args.start.split(":")]
            start = start.replace(hour=hh, minute=mm)
        except Exception:
            print("bad --start, use HH:MM")
            return 1
    blocks = []
    for i, (key, text, kind) in enumerate(items):
        when = start + timedelta(minutes=i * max(1, args.every))
        blocks.append(when.strftime("%H:%M") + "\n" + text)
    DRAFTS.mkdir(parents=True, exist_ok=True)
    path = DRAFTS / ("business-suite-" + date.today().isoformat() + ".md")
    mode = "a" if path.exists() else "w"
    with path.open(mode, encoding="utf-8") as f:
        if mode == "w":
            f.write("# Schedule these in Meta Business Suite\n\n")
        f.write(("\n\n---\n\n" if mode == "a" else "") + "\n\n---\n\n".join(blocks) + "\n")
    st["planned"] = (st.get("planned", []) + [k for k, _, _ in items])[-800:]
    save_state(st)
    ephemeral.track(path)
    print("planned " + str(len(items)) + " posts -> " + str(path))
    return 0


def cmd_status(args):
    st = load_state()
    print("today (" + (st["day"] or "never") + "): " + str(st["count"]) + " posted")
    if st["posted"]:
        print("last keys:\n  " + "\n  ".join(st["posted"][-5:]))
    log_tail = []
    try:
        log_tail = LOG.read_text(encoding="utf-8").strip().splitlines()[-5:]
    except Exception:
        pass
    if log_tail:
        print("log tail:\n  " + "\n  ".join(log_tail))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Post AMGPICKZ content to the Facebook page on a timer.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("once", help="post one item now")
    o.add_argument("--dry-run", action="store_true")
    o.add_argument("--max-per-day", type=int, default=0)
    r = sub.add_parser("run", help="loop forever, posting every N minutes")
    r.add_argument("--every", type=int, default=4, help="minutes between posts (default 4)")
    r.add_argument("--max-per-day", type=int, default=0, help="stop after N posts per day (0 = no cap)")
    r.add_argument("--dry-run", action="store_true")
    sub.add_parser("status", help="what was posted today")
    pl = sub.add_parser("plan", help="write the day's posts for Meta Business Suite scheduling")
    pl.add_argument("--count", type=int, default=12, help="how many posts to plan (default 12)")
    pl.add_argument("--every", type=int, default=4, help="minutes between posts (default 4)")
    pl.add_argument("--start", default="", help="first time of day, HH:MM (default: now)")
    args = ap.parse_args(argv)
    return {"once": cmd_once, "run": cmd_run, "status": cmd_status, "plan": cmd_plan}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
