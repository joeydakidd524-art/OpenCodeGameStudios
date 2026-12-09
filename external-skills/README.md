# external-skills — quarantine downloads (GitHub skill repos >100k stars)

Downloaded by `tools/download_top_skills.py` (search 2026-12-09, GitHub API):
skill-topic/name repos over 100k stars, verified to actually ship `SKILL.md`
skill files (blobless clone + tree listing), then skill directories only restored.

**Promotion:** valuable skills were unquarantined into the live catalog with
`tools/unquarantine_skills.py` (see `UNQUARANTINED.md`). These repo clones remain
here as provenance/reference only — the live copies are under `.agents/skills/`.
Re-run the unquarantine script after any late downloads land; it is idempotent.

## Repos

| Repo | Stars at search | Status | SKILL.md files | Commit |
|---|---|---|---|---|
| anthropics/skills | 206,066 | downloaded | 20 | c82f95bc9d46 |
| morluto/rea | 494,018 | downloaded | 8 | bc816f912861 |
| mattpocock/skills | 343,134 | downloaded | 40 | 9169c92c5e53 |
| obra/superpowers | 335,163 | downloaded | 15 | 22f0b463e7a5 |
| multica-ai/andrej-karpathy-skills | 239,551 | downloaded | 1 | 2c606141936f |
| DietrichGebert/ponytail | 207,455 | downloaded | 12 | ebd8654c2c62 |
| langgenius/dify | 162,706 | downloaded | 8 | 5cfd46938f6b |
| nextlevelbuilder/ui-ux-pro-max-skill | 161,342 | downloaded | 13 | 9ea32acb021f |
| farion1231/cc-switch | 160,045 | excluded_no_skills | 0 | - |
| Snailclimb/JavaGuide | 159,831 | excluded_no_skills | 0 | - |
| Graphify-Labs/graphify | 158,788 | downloaded | 1 | 10e7522ede1b |
| garrytan/gstack | 142,975 | downloaded | 75 | 7d9e9d6b0aa5 |
| Leonxlnx/taste-skill | 127,331 | restore_failed | 1 | - |
| pbakaus/impeccable | 124,251 | downloaded | 27 | 0e75bc064dfb |
| addyosmani/agent-skills | 123,635 | downloaded | 26 | 57d90c8b288b |
| thedotmack/claude-mem | 122,285 | downloaded | 47 | f8e3fb995fdd |
| paperclipai/paperclip | 120,582 | downloaded | 86 | 82e6dac97ba9 |
| nexu-io/open-design | 111,627 | timeout | 562 | - |
| tt-a1i/archify | 106,457 | downloaded | 6 | f12817338825 |

## Notes

- `farion1231/cc-switch` and `Snailclimb/JavaGuide`: excluded — no `SKILL.md` in tree (topic-tag only, per download script verification).
- `Leonxlnx/taste-skill` and `nexu-io/open-design`: restore timed out during blob fetch (large media in skill dirs); restored skill dirs were still promoted via unquarantine.
- Stars are point-in-time (2026-12-09 search), not live counts.
