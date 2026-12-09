#!/usr/bin/env python3
"""Download every GitHub *skill* repo (Agent Skills / SKILL.md collections)
with >100k stars, verified via the GitHub API on 2026-12-09.

Method per candidate:
  1. blobless shallow clone (--filter=blob:none --no-checkout) — trees only.
  2. `git ls-tree -r HEAD` — count SKILL.md files without downloading blobs.
  3. Repos with no SKILL.md are topic-tag-only apps/docs: excluded + removed.
  4. Qualifying repos: restore only skill directories + root README/LICENSE.

Downloads land in external-skills/ (NOT installed/enabled — review before
copying anything into .agents/skills). Writes external-skills/download-report.json.
Re-running is safe: existing clones are skipped/reused.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

# (full_name, stars at search time 2026-12-09) — skill topics/names, >100k.
CANDIDATES = [
    ("anthropics/skills", 206066),  # first: pipeline shake-out, official repo
    ("morluto/rea", 494018),
    ("mattpocock/skills", 343134),
    ("obra/superpowers", 335163),
    ("multica-ai/andrej-karpathy-skills", 239551),
    ("DietrichGebert/ponytail", 207455),
    ("langgenius/dify", 162706),
    ("nextlevelbuilder/ui-ux-pro-max-skill", 161342),
    ("farion1231/cc-switch", 160045),
    ("Snailclimb/JavaGuide", 159831),
    ("Graphify-Labs/graphify", 158788),
    ("garrytan/gstack", 142975),
    ("Leonxlnx/taste-skill", 127331),
    ("pbakaus/impeccable", 124251),
    ("addyosmani/agent-skills", 123635),
    ("thedotmack/claude-mem", 122285),
    ("paperclipai/paperclip", 120582),
    ("nexu-io/open-design", 111627),
    ("tt-a1i/archify", 106457),
]

BASE = Path("external-skills")


def run(cmd, cwd=None, timeout=300):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def main() -> int:
    BASE.mkdir(exist_ok=True)
    report = []
    for full, stars in CANDIDATES:
        dest = BASE / full.replace("/", "__")
        rec = {"repo": full, "stars_at_search": stars, "url": f"https://github.com/{full}"}
        print(f"== {full} ({stars:,})", flush=True)
        try:
            if not (dest / ".git").exists():
                if dest.exists():
                    shutil.rmtree(dest)
                r = run(["git", "clone", "--depth", "1", "--filter=blob:none",
                         "--no-checkout", f"https://github.com/{full}.git", str(dest)], timeout=600)
                if r.returncode != 0:
                    rec["status"] = "clone_failed"
                    rec["error"] = (r.stderr or r.stdout)[-300:]
                    print("   CLONE FAILED", flush=True)
                    report.append(rec)
                    continue
            r = run(["git", "ls-tree", "-r", "--name-only", "HEAD"], cwd=dest, timeout=120)
            paths = [p for p in r.stdout.splitlines() if p.strip()]
            skill_paths = [p for p in paths if Path(p).name == "SKILL.md"]
            rec["skill_md_count"] = len(skill_paths)
            rec["tree_file_count"] = len(paths)
            if not skill_paths:
                rec["status"] = "excluded_no_skills"
                shutil.rmtree(dest, ignore_errors=True)
                print(f"   excluded: no SKILL.md (tree files: {len(paths)})", flush=True)
                report.append(rec)
                continue
            dirs = sorted({str(Path(p).parent) for p in skill_paths if str(Path(p).parent) != "."})
            root_files = [p for p in paths if "/" not in p and
                          (p.upper().startswith("README") or p.upper().startswith("LICENSE"))]
            restore_paths = dirs + [p for p in skill_paths if "/" not in p] + root_files
            r = run(["git", "restore", "--source=HEAD", "--staged", "--worktree", "--"] + restore_paths,
                    cwd=dest, timeout=900)
            if r.returncode != 0:
                rec["status"] = "restore_failed"
                rec["error"] = (r.stderr or r.stdout)[-300:]
                print("   RESTORE FAILED", flush=True)
                report.append(rec)
                continue
            r = run(["git", "rev-parse", "HEAD"], cwd=dest, timeout=60)
            rec["commit"] = r.stdout.strip()[:12]
            total_bytes = 0
            file_count = 0
            for fp in dest.rglob("*"):
                if ".git" in fp.parts:
                    continue
                if fp.is_file():
                    file_count += 1
                    total_bytes += fp.stat().st_size
            rec["status"] = "downloaded"
            rec["skill_dirs"] = dirs
            rec["files_downloaded"] = file_count
            rec["bytes_downloaded"] = total_bytes
            print(f"   DOWNLOADED skills={len(skill_paths)} dirs={len(dirs)} "
                  f"files={file_count} size={total_bytes/1024:.0f} KiB commit={rec['commit']}", flush=True)
        except subprocess.TimeoutExpired:
            rec["status"] = "timeout"
            print("   TIMEOUT", flush=True)
        except Exception as e:  # keep going through the list
            rec["status"] = "error"
            rec["error"] = str(e)[:300]
            print("   ERROR", e, flush=True)
        report.append(rec)
        (BASE / "download-report.json").write_text(json.dumps(report, indent=2))
    ok = [r for r in report if r["status"] == "downloaded"]
    print(f"\nDONE downloaded={len(ok)} excluded={sum(1 for r in report if r['status']=='excluded_no_skills')} "
          f"other={len(report)-len(ok)-sum(1 for r in report if r['status']=='excluded_no_skills')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
