#!/usr/bin/env python3
"""AMGPICKZ Reels - turn a post card into a 10s+ vertical video.

Facebook shares every video as a Reel and a monetizable Reel must be at
least 10 seconds long, so the default is 12 seconds of slow push-in on the
card, padded to 1080x1920, with a fade in and out.

  reel.py make --card drafts/cards/news-abc123-feed.jpg
  reel.py make --card card.jpg --seconds 15 --audio track.mp3
  reel.py batch --count 3          # newest cards -> reels

Output lands next to the cards (drafts/cards/) and mirrors to
/sdcard/Download/amgpickz-drafts/cards/ so the posts app lists it.
Needs ffmpeg on PATH.
"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

import ephemeral

HERE = Path(__file__).resolve().parent
CARDS = HERE / "drafts" / "cards"
OUT = CARDS
EXPORT = Path("/sdcard/Download/amgpickz-drafts/cards")
W, H = 1080, 1920
FPS = 30


def ffmpeg():
    exe = shutil.which("ffmpeg")
    if not exe:
        sys.exit("ffmpeg not found - install it (pkg install ffmpeg) and try again")
    return exe


def make(card, out=None, seconds=12, audio=None, zoom=1.15):
    card = Path(card)
    if not card.exists():
        sys.exit("no such card: " + str(card))
    seconds = max(10, seconds)
    out = Path(out) if out else OUT / (card.stem + "-reel.mp4")
    out.parent.mkdir(parents=True, exist_ok=True)
    frames = seconds * FPS
    step = (zoom - 1.0) / frames

    vf = (
        f"scale={W}:{H}:force_original_aspect_ratio=decrease,"
        f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=0x04050d,"
        f"zoompan=z='min(zoom+{step:.6f},{zoom})'"
        f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS},"
        f"fade=t=in:st=0:d=0.6,fade=t=out:st={seconds - 0.9:.2f}:d=0.9,"
        f"format=yuv420p"
    )
    cmd = [ffmpeg(), "-y", "-loop", "1", "-i", str(card)]
    if audio:
        cmd += ["-i", str(audio)]
    cmd += ["-t", str(seconds), "-vf", vf,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-movflags", "+faststart"]
    if audio:
        cmd += ["-c:a", "aac", "-shortest"]
    cmd.append(str(out))
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode:
        print(res.stderr[-1500:], file=sys.stderr)
        sys.exit("ffmpeg failed on " + card.name)
    try:
        EXPORT.mkdir(parents=True, exist_ok=True)
        (EXPORT / out.name).write_bytes(out.read_bytes())
        ephemeral.track(out, EXPORT / out.name)
    except Exception:
        pass
    print(f"Reel: {out}")
    return out


def newest_cards(count, fmt=""):
    if not CARDS.exists():
        return []
    cards = sorted(CARDS.glob("*.jpg"), key=lambda p: p.stat().st_mtime, reverse=True)
    if fmt:
        cards = [c for c in cards if c.stem.endswith("-" + fmt)]
    return cards[:count]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Card -> vertical video.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make", help="one card -> one reel")
    m.add_argument("--card", required=True)
    m.add_argument("--out", default="")
    m.add_argument("--seconds", type=int, default=12)
    m.add_argument("--audio", default="")
    b = sub.add_parser("batch", help="newest cards -> reels")
    b.add_argument("--count", type=int, default=3)
    b.add_argument("--format", choices=["", "feed", "reel"], default="")
    b.add_argument("--seconds", type=int, default=12)
    args = ap.parse_args(argv)
    if args.cmd == "make":
        make(args.card, args.out or None, args.seconds, args.audio or None)
        return 0
    cards = newest_cards(max(1, args.count), args.format)
    if not cards:
        print("no cards yet - run breaking.py make first")
        return 0
    made = 0
    for c in cards:
        out = OUT / (c.stem + "-reel.mp4")
        if out.exists() and out.stat().st_mtime >= c.stat().st_mtime:
            continue                      # this card already has a fresh reel
        make(c, seconds=args.seconds)
        made += 1
    if made:
        try:
            import breaking
            breaking.update_gallery()
        except Exception:
            pass
    print(f"{made} new reel(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
