#!/usr/bin/env python3
"""Preflight check for mobile export readiness (run from repo root).

Validates that the Godot project under src/ is structurally export-ready:
project settings, export presets (Android ARM64 + iOS, package id),
data files, entry scene, and icon. It cannot build/sign binaries — that
needs desktop Godot 4.3 templates + Android SDK/JDK17 or macOS/Xcode.
Exit 0 = structurally ready, 1 = problems listed.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path("src")
failures = []


def check(cond: bool, label: str) -> None:
    print(("PASS  " if cond else "FAIL  ") + label)
    if not cond:
        failures.append(label)


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="ignore") if p.exists() else ""


def main() -> int:
    proj = read(ROOT / "project.godot")
    check("res://scenes/main.tscn" in proj, "main scene wired")
    check("viewport_width=720" in proj and "viewport_height=1280" in proj, "portrait 720x1280 design res")
    check('stretch/mode="canvas_items"' in proj, "canvas_items stretch (any aspect)")
    check("gl_compatibility" in proj, "GL Compatibility renderer (mobile)")
    check('orientation="portrait"' in proj, "portrait orientation")
    check('Balance="*res://scripts/balance.gd"' in proj, "Balance autoload registered")

    presets = read(ROOT / "export_presets.cfg")
    check('name="Android"' in presets and 'platform="Android"' in presets, "Android preset present")
    check("architectures/arm64-v8a=true" in presets, "Android ARM64 enabled")
    check("com.habitquest.roadtotheprincess" in presets, "package id set")
    check('name="iOS"' in presets and 'platform="iOS"' in presets, "iOS preset present")
    check("com.habitquest.roadtotheprincess" in presets.split('name="iOS"')[-1], "iOS bundle id set")

    check((ROOT / "icon.svg").exists(), "icon.svg present")
    main_tscn = read(ROOT / "scenes/main.tscn")
    check("res://scripts/main.gd" in main_tscn, "main.tscn -> main.gd")
    check((ROOT / "scripts/main.gd").exists(), "main.gd exists")

    try:
        bal = json.loads(read(ROOT / "data/balance_v0.1.json"))
        check(bal["apples"]["good_chance"] == 0.5, "apple odds 50/50 in balance")
        check(bal["gates"]["castle_scriptures"] == 5, "castle scripture gate = 5")
    except Exception as e:
        check(False, f"balance JSON parses ({e})")

    try:
        content = json.loads(read(ROOT / "data/content_v0.1.json"))
        check(len(content["scriptures"]) >= 12, f"scripture pool >= 12 (got {len(content['scriptures'])})")
    except Exception as e:
        check(False, f"content JSON parses ({e})")

    label2d_users = []
    for gd in (ROOT / "scripts").glob("*.gd"):
        if re.search(r"\bLabel2D\b", gd.read_text(encoding="utf-8", errors="ignore")):
            # comments mentioning it are fine; flag code usage only
            for line in gd.read_text(encoding="utf-8", errors="ignore").splitlines():
                if "Label2D" in line and not line.strip().startswith("#"):
                    label2d_users.append(gd.name)
                    break
    check(not label2d_users, f"no Label2D code usage (portability) {label2d_users or ''}")

    print("---")
    print(f"{'ALL READY' if not failures else str(len(failures)) + ' FAILURES'} — "
          "signed builds still need desktop templates/SDK/Xcode (see src/README.md)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
