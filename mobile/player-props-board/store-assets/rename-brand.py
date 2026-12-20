#!/usr/bin/env python3
"""One-off brand rename: CONGO -> AMGPICKZ, protecting technical identifiers."""
import re, sys

PROTECT = [
    "CongoNative",
    "com.congoappdev.app",
    "__congoAC",
    "__congoReward",
    "congo-voice-",
    "congo-ranked-board-v1",
    "congo-psa10-editions-v1",
    "congo-inbox-",
    "congo-chat-",
    "congo-call-in-",
    "congo-badge-market-v1",
    "congo-audio",
    "congo-card-registry-v1",
    "congo-apk-",
    "congo-upload",
    ".congo-update-signing.pem",
    "congo_book_view_v2",
    "congo_live_widget",
    "congo_widget_bg",
    "CongoApplication",
    "CongoLiveWidget",
    "congo-registry",
    "CONGO_NTFY_BASE",
    "deploy-congo-pages.yml",
    "congo_avatar.jpg",
    "congo-update.apk",
    "Pictures/CONGO",
    "congoMobileFix",
    '"congo-"',
]

def protect(text):
    for i, tok in enumerate(PROTECT):
        text = text.replace(tok, f"@@KEEP{i}@@")
    return text

def restore(text):
    for i, tok in enumerate(PROTECT):
        text = text.replace(f"@@KEEP{i}@@", tok)
    return text

def rename(text):
    text = protect(text)
    text = text.replace("CONGO", "AMGPICKZ").replace("Congo", "Amgpickz").replace("congo", "amgpickz")
    return restore(text)

if __name__ == "__main__":
    total = 0
    for path in sys.argv[1:]:
        with open(path, encoding="utf-8") as f:
            src = f.read()
        out = rename(src)
        if out != src:
            with open(path, "w", encoding="utf-8") as f:
                f.write(out)
            n = sum(1 for a, b in zip(src.splitlines(), out.splitlines()) if a != b)
            total += n
            print(f"updated {path}")
    print("done, changed lines:", total)
