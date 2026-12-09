---
id: 1
title: "Run skills CLIs via node directly on Termux when npx shims fail"
status: open
type: internal
skill: []
proposes_skill: [termux-cli-workarounds]
target_file: []
siblings_checked: "family CLI installation, evaluated godot-export (no Termux npx shim guidance found, excluded) and input-systems (no install guidance, excluded)"
area: "CLI installation on Android Termux"
date: 2026-12-09
session_context: "Installing gamedev, mobile-games, mobile-game-dev, ui-ux-pro-max and GSD skills"
parked_until:
resolved:
resolution:
reference:
commands_verified: "node $PREFIX/lib/node_modules/mdskills/bin/mdskills.js --help returned exit 0 with full help (run 2026-12-09); npx mdskills and npx skills@latest returned sh not found for their generated shims (run 2026-12-09)"
next_actor:
use_evidence:
escalated:
---

## Evidence

Three separate CLI installs failed identically under Termux (Android)
throughout 2026-12-09:

- `npx mdskills ...` failed with `sh: 1: mdskills: not found`
- `npx skills@latest add ...` failed with `sh: 1: add-skill: not found`
- A globally installed `mdskills` executable failed with
  `bad interpreter: /usr/bin/env: no such file or directory`

In every case the workaround that worked was the same: install the package
(`npm i -g <pkg>`) and invoke its JS entry point directly with node, e.g.
`node $PREFIX/lib/node_modules/skills/bin/cli.mjs add <owner/repo> -y` and
`node $PREFIX/lib/node_modules/mdskills/bin/mdskills.js install <owner/slug> -y`.
The GSD installer was likewise run as
`node $PREFIX/lib/node_modules/@opengsd/gsd-core/bin/install.js --opencode --global`.

Root cause class: npm-generated bin shims and `#!/usr/bin/env` shebangs assume
a GNU userland; Termux has no `/usr/bin/env`.

## Generalisation

Any workflow that installs agent tooling on Android/Termux will hit this.
The fix is mechanical and repeatable, which makes it a skill candidate
rather than a one-off note.

## Proposed change (awaiting approval)

New micro-skill `termux-cli-workarounds`: when an npx/global CLI fails with
shim or interpreter errors under Termux, install globally and run the
package's JS entry point via `node <path>`; verify with `--help` before the
real command. Nothing is modified until approved.
