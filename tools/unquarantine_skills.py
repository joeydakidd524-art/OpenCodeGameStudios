#!/usr/bin/env python3
"""Promote valuable skills from external-skills/ (quarantine downloads)
into the live .agents/skills/ catalog.

Rules:
  - Walk external-skills/<repo>/**/SKILL.md; the skill dir is its parent.
  - Skill name from SKILL.md frontmatter `name:` (fallback: dir name),
    sanitized to [a-z0-9-_].
  - Skip if .agents/skills/<name> already exists (live skill wins) or the
    same name was already promoted earlier in this run (first repo wins;
    repos processed in star order via download-report.json when present).
  - Skip stubs (<300 bytes SKILL.md).
  - Copy only the skill directory (SKILL.md + its scripts/references).
Writes external-skills/UNQUARANTINED.json + .md. Idempotent: re-running
after more downloads promotes only the newly arrived skills.
"""

import json
import re
import shutil
from pathlib import Path

SRC_ROOT = Path("external-skills")
DST_ROOT = Path(".agents/skills")
MIN_BYTES = 300


def skill_name(md_path: Path) -> str:
    name = ""
    try:
        lines = md_path.read_text(encoding="utf-8", errors="ignore").splitlines()[:30]
        for line in lines:
            m = re.match(r"^name:\s*(.+)$", line.strip())
            if m:
                name = m.group(1).strip().strip('"').strip("'")
                break
    except Exception:
        pass
    if not name:
        name = md_path.parent.name
    name = name.lower()
    name = re.sub(r"[^a-z0-9\-_]+", "-", name).strip("-_")
    return name[:64] or md_path.parent.name


def repo_order() -> list[str]:
    report = SRC_ROOT / "download-report.json"
    order = []
    if report.exists():
        try:
            for e in json.loads(report.read_text()):
                order.append(e.get("repo", "").replace("/", "__"))
        except Exception:
            pass
    known = {d.name for d in SRC_ROOT.iterdir() if d.is_dir()} if SRC_ROOT.exists() else set()
    return [r for r in order if r in known] + sorted(known - set(order))


def main() -> None:
    DST_ROOT.mkdir(parents=True, exist_ok=True)
    promoted: list[dict] = []
    skipped_dup_live: list[str] = []
    skipped_dup_batch: list[str] = []
    skipped_stub: list[str] = []
    seen_batch: set[str] = set()

    for repo_dir_name in repo_order():
        repo_dir = SRC_ROOT / repo_dir_name
        for md in sorted(repo_dir.rglob("SKILL.md")):
            skill_dir = md.parent
            if ".git" in skill_dir.parts:
                continue
            try:
                size = md.stat().st_size
            except OSError:
                continue
            if size < MIN_BYTES:
                skipped_stub.append(f"{repo_dir_name}:{md}")
                continue
            name = skill_name(md)
            target = DST_ROOT / name
            if name in seen_batch:
                skipped_dup_batch.append(name)
                continue
            if target.exists():
                skipped_dup_live.append(name)
                continue
            seen_batch.add(name)
            shutil.copytree(skill_dir, target)
            promoted.append({"name": name, "repo": repo_dir_name, "source": str(md)})

    by_repo: dict[str, int] = {}
    for p in promoted:
        by_repo[p["repo"]] = by_repo.get(p["repo"], 0) + 1

    report = {
        "promoted_count": len(promoted),
        "by_repo": by_repo,
        "skipped_dup_live_count": len(skipped_dup_live),
        "skipped_dup_batch_count": len(skipped_dup_batch),
        "skipped_stub_count": len(skipped_stub),
        "promoted": promoted,
    }
    (SRC_ROOT / "UNQUARANTINED.json").write_text(json.dumps(report, indent=2))
    lines = [
        "# Unquarantined skills report",
        "",
        f"Promoted **{len(promoted)}** new skills into `.agents/skills/` "
        f"(duplicates of live skills skipped: {len(set(skipped_dup_live))}, "
        f"batch duplicates skipped: {len(skipped_dup_batch)}, stubs <{MIN_BYTES}B skipped: {len(skipped_stub)}).",
        "",
        "## Promoted by source repo",
        "",
    ]
    for repo, count in sorted(by_repo.items(), key=lambda kv: -kv[1]):
        lines.append(f"- `{repo}`: {count}")
    lines += ["", "## Names promoted", ""]
    lines += [f"- `{p['name']}` (from `{p['repo']}`)" for p in promoted]
    (SRC_ROOT / "UNQUARANTINED.md").write_text("\n".join(lines) + "\n")

    print(f"promoted={len(promoted)} dup_live={len(set(skipped_dup_live))} "
          f"dup_batch={len(skipped_dup_batch)} stub={len(skipped_stub)}")
    for repo, count in sorted(by_repo.items(), key=lambda kv: -kv[1]):
        print(f"  {count:>4}  {repo}")


if __name__ == "__main__":
    main()
