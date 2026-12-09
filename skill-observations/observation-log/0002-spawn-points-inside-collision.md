---
id: 2
title: "Validate spawn points against solid footprints before placing pickups"
status: open
type: internal
skill: [procedural-gen]
proposes_skill: []
target_file: []
siblings_checked: "family procedural generation, evaluated procedural-gen (no spawn-vs-collision validation rule found, included) and godot-2d-movement (movement only, excluded), godot-physics assumed excluded not read"
area: "Procedural placement and pickup spawning"
date: 2026-12-09
session_context: "Bot playtest of Habit Quest v0.4 to v0.6"
parked_until:
resolved:
resolution:
reference:
commands_verified: "bot5 playtest reproduced a trickle apple at (357,1311) inside the Schoolhouse footprint with 10 stuck events against its walls (run 2026-12-09); after the _apple_spawn_blocked fix the integration spawn checks passed and bot6/bot7/bot8 completed (run 2026-12-09)"
next_actor:
use_evidence:
escalated:
---

## Evidence

The Habit Quest bot playtest (bot5) targeted a trickle-spawned apple at
(357, 1311) — inside the Schoolhouse footprint (x 300-560, y 1255-1425).
The bot queued against the building walls with 10 stuck/sidestep events
and never reached it. The same bug class existed in a second place: an
orchard spawn point sat inside the Workshop footprint.

Fix applied in game code: `_apple_spawn_blocked()` rejects candidates
inside building footprints (expanded 18px), the pond rect, and the castle
rect; spawn points were corrected; regression checks added to
integration_test.gd (rejected inside Schoolhouse, allowed on open road).
Bot6 then passed 13/13.

## Generalisation

Any spawner that places pickups, enemies or decorations from a point list
plus jitter can land entities inside solid geometry — unreachable at best,
soft-locking at worst. Validation belongs at spawn time (cheap rect
tests), not in level data alone, because jitter moves points after authoring.

## Proposed change (awaiting approval)

Add a spawn-validation rule to the procedural-gen skill: every spawn
candidate is tested against solid footprints (with a small margin) at
spawn time, and a regression check asserts no spawn point and no jitter
extreme lands inside geometry. Nothing is modified until approved.
