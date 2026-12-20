#!/usr/bin/env python3
"""Ephemeral drafts - what the bots made for you expires if you never use it.

Every artifact a bot writes (the day's draft file, card images and captions,
their /sdcard mirrors) is tracked with an 8-minute life. The check runs at the
start of each bot run, so no extra daemon is needed:

  - you touched the file since the bot wrote it (edited it by hand)
    -> it is kept for good and stops being tracked
  - nothing touched it and 8 minutes passed since the bot's last write
    -> the file and its mirror are deleted
  - the bot wrote again before the deadline -> the window restarts, because
    there is fresh content you have not seen yet

Reading or copying a file does not change it on Android (access times are
usually disabled), so a read-only glance cannot be detected - edit or move
the file if you want to keep it.

  python3 ephemeral.py check    # run the expiry check now
  python3 ephemeral.py list     # what is currently tracked
"""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REGISTRY = HERE / "data" / "ephemeral.json"
TTL_MINUTES = 8


def _load():
    try:
        entries = json.loads(REGISTRY.read_text(encoding="utf-8"))
        if isinstance(entries, list):
            return [e for e in entries if isinstance(e, dict) and e.get("path")]
    except Exception:
        pass
    return []


def _save(entries):
    REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY.write_text(json.dumps(entries, indent=1), encoding="utf-8")


def _snapshot(path):
    try:
        st = path.stat()
        return [st.st_mtime_ns, st.st_size]
    except OSError:
        return None


def _touched(entry, path):
    """True when the file changed since the bot last wrote it (so: you used it)."""
    snap = _snapshot(path)
    if snap is not None and snap != entry.get("snap"):
        return True
    mirror = entry.get("mirror")
    if mirror and entry.get("msnap"):
        msnap = _snapshot(Path(mirror))
        if msnap is not None and msnap != entry.get("msnap"):
            return True
    return False


def track(path, mirror=None):
    """Remember an artifact the bot just wrote. Call right after writing it."""
    path = Path(path)
    snap = _snapshot(path)
    if snap is None:
        return path
    mirror = Path(mirror) if mirror else None
    entries = _load()
    now = time.time()
    for e in entries:
        if e.get("path") == str(path):
            # the bot wrote again - new delivery, restart the 8-minute window
            e["snap"] = snap
            e["created"] = now
            if mirror:
                e["mirror"] = str(mirror)
                e["msnap"] = _snapshot(mirror)
            _save(entries)
            return path
    entries.append({"path": str(path), "mirror": str(mirror) if mirror else "",
                    "created": now, "snap": snap,
                    "msnap": _snapshot(mirror) if mirror else None})
    _save(entries)
    return path


def expire(ttl_minutes=TTL_MINUTES, verbose=False):
    """Delete tracked artifacts the bot made that you never touched in time.

    Returns (deleted, kept) lists of paths.
    """
    entries = _load()
    keep, deleted, kept = [], [], []
    now = time.time()
    cards_gone = False
    for e in entries:
        path = Path(e["path"])
        if not path.exists() or _touched(e, path):
            kept.append(str(path))    # moved away or edited - yours, leave it alone
            continue
        if now - float(e.get("created") or now) < ttl_minutes * 60:
            keep.append(e)
            continue
        for target in (path, Path(e["mirror"]) if e.get("mirror") else None):
            if target is None:
                continue
            try:
                target.unlink(missing_ok=True)
            except OSError:
                pass
        if path.parent.name == "cards":
            cards_gone = True
        deleted.append(str(path))
    if keep != entries:
        _save(keep)
    if cards_gone:
        _refresh_gallery()
    if verbose or deleted or kept:
        for p in deleted:
            print("expired: " + p)
        for p in kept:
            print("kept (you used it): " + p)
    return deleted, kept


def _refresh_gallery():
    """Keep the cards gallery from linking deleted images (best effort)."""
    try:
        import breaking
        breaking.update_gallery()
    except Exception:
        pass


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    if cmd == "list":
        entries = _load()
        if not entries:
            print("(nothing tracked)")
            return
        for e in entries:
            left = TTL_MINUTES - (time.time() - float(e.get("created") or 0)) / 60
            print(f"{Path(e['path']).name}  ({max(0.0, left):.0f} min left)")
        return
    if cmd == "check":
        deleted, kept = expire(verbose=True)
        if not deleted and not kept:
            print("nothing to expire")
        return
    sys.exit("usage: ephemeral.py [check|list]")


if __name__ == "__main__":
    main()
