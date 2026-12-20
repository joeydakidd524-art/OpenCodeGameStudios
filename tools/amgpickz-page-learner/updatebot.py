#!/usr/bin/env python3
"""AMGPICKZ Update Bot - what ships in this repo becomes a Facebook post.

The page learner learns from posts and the post bot drafts ESPN content, but
nothing told the page about the app itself. This bot walks the git history of
the app (mobile/player-props-board), turns user-facing commits into a short
Facebook post, and can publish it to the page when a page token is set up.

  updatebot.py draft            # new app commits -> post drafts (saved + printed)
  updatebot.py draft --dry-run  # show what would be drafted, save nothing
  updatebot.py draft --since <sha>
  updatebot.py pending          # drafts waiting to be posted
  updatebot.py publish          # post pending drafts to the Facebook page
  updatebot.py publish --dry-run
  updatebot.py posted           # you posted them by hand - clear the queue

Posting needs a Meta app + page token (never in this repo):
  mkdir -p ~/.amgpickz && printf '%s' 'YOUR_PAGE_TOKEN' > ~/.amgpickz/fb_token
  chmod 600 ~/.amgpickz/fb_token
and the page id in config.json ("page_id", see config.example.json).
Without a token everything still works as drafts you paste into the
Facebook app yourself.
"""
import argparse
import json
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime
from pathlib import Path

import ephemeral

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
STATE = HERE / "data" / "update_state.json"
DRAFTS = HERE / "drafts"
TOKEN_FILE = Path.home() / ".amgpickz" / "fb_token"
CONFIG = HERE / "config.json"
APP_PATHS = ["mobile/player-props-board"]
APP_URL = "https://joeydakidd524-art.github.io/OpenCodeGameStudios/"
FIRST_RUN_COMMITS = 5      # how much recent history the first draft covers
MAX_LINES_PER_POST = 6

# Only what a follower would notice. Chores, docs, tests and refactors are skipped.
KINDS = {
    "feat": ("\u2728", "New"),
    "fix": ("\U0001f6e0\ufe0f", "Fixed"),
    "perf": ("\u26a1", "Faster"),
}
SKIP_WORDS = ("revert", "merge", "wip")


# ------------------------------------------------------------------ git
def git(*args):
    out = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit("git " + " ".join(args) + " failed: " + out.stderr.strip())
    return out.stdout


def app_commits():
    """(sha, date, subject) for every commit that touched the app, newest first."""
    raw = git("log", "--date=short", "--format=%H%x09%ad%x09%s", "--", *APP_PATHS)
    rows = []
    for line in raw.splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3:
            rows.append(tuple(parts))
    return rows


# ------------------------------------------------------------------ state
def load_state():
    try:
        st = json.loads(STATE.read_text(encoding="utf-8"))
        if isinstance(st, dict):
            st.setdefault("last", "")
            st.setdefault("pending", [])
            return st
    except Exception:
        pass
    return {"last": "", "pending": []}


def save_state(st):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, indent=1), encoding="utf-8")


# ------------------------------------------------------------------ drafting
def clean_subject(subject):
    """'feat(player-props-board): add the Play tab' -> ('feat', 'Add the Play tab')."""
    kind, _, rest = subject.partition(":")
    kind = kind.split("(")[0].strip().lower()
    text = rest.strip() or subject.strip()
    text = text[0].upper() + text[1:] if text else text
    return kind, text.rstrip(".")


def postable(subject):
    kind, text = clean_subject(subject)
    if kind not in KINDS:
        return None
    low = text.lower()
    if not text or any(w in low for w in SKIP_WORDS):
        return None
    emoji, _ = KINDS[kind]
    return emoji + " " + text


def new_commits(st, since=None):
    commits = app_commits()
    if not commits:
        return []
    last = since or st.get("last") or ""
    if not last:
        # First run: cover the most recent updates instead of the whole history.
        last = commits[min(FIRST_RUN_COMMITS, len(commits) - 1)][0]
    shas = [c[0] for c in commits]
    if last not in shas:
        return commits[:FIRST_RUN_COMMITS]
    fresh = commits[:shas.index(last)]
    fresh.reverse()  # oldest first, so a post reads in ship order
    return fresh


def build_posts(lines):
    posts = []
    for i in range(0, len(lines), MAX_LINES_PER_POST):
        chunk = lines[i:i + MAX_LINES_PER_POST]
        posts.append("\U0001f4f1 AMGPICKZ update\n" + "\n".join(chunk) +
                     "\n\nOpen the app \u2192 " + APP_URL + "\n#AMGPICKZ")
    return posts


def append_drafts(posts):
    DRAFTS.mkdir(parents=True, exist_ok=True)
    path = DRAFTS / (date.today().isoformat() + ".md")
    stamp = datetime.now().strftime("%H:%M")
    with path.open("a", encoding="utf-8") as f:
        for p in posts:
            f.write("\n---\n" + stamp + " app update\n\n" + p + "\n")
    return path


def cmd_draft(args):
    ephemeral.expire()          # files the bots made and you never used
    st = load_state()
    commits = new_commits(st, args.since)
    lines = [line for line in (postable(c[2]) for c in commits) if line]
    # Advance the marker past skipped chores too, so they never come back.
    if commits and not args.since:
        st["last"] = app_commits()[0][0]
    posts = build_posts(lines)
    if not posts:
        print("Nothing new to post - no user-facing app commits since the last draft.")
        if commits and not args.dry_run:
            save_state(st)
        return 0
    for p in posts:
        print(p + "\n")
    if args.dry_run:
        print("(dry run - nothing saved)")
        return 0
    st["pending"] = st.get("pending", []) + [{"id": "up" + str(int(datetime.now().timestamp())), "text": p, "ts": datetime.now().isoformat(timespec="seconds")} for p in posts]
    save_state(st)
    path = append_drafts(posts)
    ephemeral.track(path)
    print("Saved to " + str(path) + " and queued " + str(len(posts)) + " post(s) for publishing.")
    return 0


# ------------------------------------------------------------------ publishing
def page_credentials():
    page_id = ""
    version = "v23.0"
    try:
        cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
        page_id = str(cfg.get("page_id") or "")
        version = str(cfg.get("graph_version") or version)
    except Exception:
        pass
    token = ""
    try:
        token = TOKEN_FILE.read_text(encoding="utf-8").strip()
    except Exception:
        pass
    return page_id, token, version


def post_to_page(text, page_id, token, version):
    body = urllib.parse.urlencode({"message": text, "access_token": token}).encode()
    req = urllib.request.Request(f"https://graph.facebook.com/{version}/{page_id}/feed", data=body, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def cmd_publish(args):
    st = load_state()
    pending = st.get("pending", [])
    if not pending:
        print("Nothing pending - run `updatebot.py draft` first.")
        return 0
    page_id, token, version = page_credentials()
    if not page_id or not token:
        missing = "config.json page_id" if not page_id else ""
        missing += (" and " if missing else "") + ("~/.amgpickz/fb_token" if not token else "")
        print("Can't post yet - missing " + missing + ".")
        print("The drafts are in " + str(DRAFTS) + " - post them from the Facebook app, or set up the token (see the README) and run publish again.")
        return 1
    for item in list(pending):
        if args.dry_run:
            print("[dry run] would post:\n" + item["text"] + "\n")
            continue
        try:
            res = post_to_page(item["text"], page_id, token, version)
        except Exception as e:
            print("Post failed: " + str(e))
            save_state(st)
            return 1
        print("Posted: " + str(res.get("id", "(no id)")))
        pending.remove(item)
        st["pending"] = pending
        save_state(st)
    return 0


def cmd_pending(args):
    pending = load_state().get("pending", [])
    if not pending:
        print("Nothing pending.")
        return 0
    for i, item in enumerate(pending, 1):
        print("#" + str(i) + "  " + item.get("ts", "") + "\n" + item.get("text", "") + "\n")
    return 0


def cmd_posted(args):
    st = load_state()
    n = len(st.get("pending", []))
    st["pending"] = []
    save_state(st)
    print("Cleared " + str(n) + " pending post(s) - marked as posted by hand.")
    return 0


# ------------------------------------------------------------------ main
def main(argv=None):
    ap = argparse.ArgumentParser(description="Turn shipped app updates into Facebook posts.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("draft", help="draft posts for new app commits")
    d.add_argument("--since", help="git sha to start after (default: last draft)")
    d.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("publish", help="post pending drafts to the page")
    p.add_argument("--dry-run", action="store_true")
    sub.add_parser("pending", help="show pending drafts")
    sub.add_parser("posted", help="clear pending drafts after posting by hand")
    args = ap.parse_args(argv)
    return {"draft": cmd_draft, "publish": cmd_publish, "pending": cmd_pending, "posted": cmd_posted}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
