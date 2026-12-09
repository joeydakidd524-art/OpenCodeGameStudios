---
id: 3
title: "Playtest bots must guard panel actions by game state before clicking"
status: open
type: internal
skill: [godot-gdscript-headless-testing]
proposes_skill: []
target_file: []
siblings_checked: "family headless testing, evaluated godot-gdscript-headless-testing (runners and exit codes covered, state-guarded UI clicking not covered, included) and the local bot_playtest harness (first version clicked Give In while dismissing, included as evidence)"
area: "Automated playtest bots and UI automation"
date: 2026-12-09
session_context: "Bot playtest development for Habit Quest v0.4 to v0.6"
parked_until:
resolved:
resolution:
reference:
commands_verified: "first bot version clicked GIVE IN during its dismiss helper dropping HP 100 to 80 and derailing the route into LESSON state (run 2026-12-09); after state guards were added integration passed 71/71 then 74/74 and bot runs passed 13/13 (run 2026-12-09)"
next_actor:
use_evidence:
escalated:
---

## Evidence

The first Habit Quest bot version had a `_dismiss_panel_button()` helper
that clicked the first enabled button in the encounter panel body. When an
encounter was open instead of a lesson card, that first button was GIVE IN:
the bot gave in unintentionally (-20 HP, 100 to 80) and the route derailed
into LESSON state, cascading into failures in later legs.

Fix applied in the harness: dismiss helpers first check the game state is
LESSON or CARD, encounter resolution goes through the genuine solve path,
and navigation helpers handle en-route encounters instead of clicking
through them. Bot8 then passed 13/13 with 1 stuck event.

## Generalisation

Automated UI drivers that click by position or first-enabled-button will
eventually click a destructive action when an unexpected panel is open.
Guard every click by asserting the expected game state (and ideally the
expected button label) first; treat a mismatch as a stop, not a click.

## Proposed change (awaiting approval)

Add a state-guard rule to the godot-gdscript-headless-testing skill: bot
UI actions must assert current game/panel state before clicking, and
dismiss/confirm helpers must match by state plus label, never first-enabled.
Nothing is modified until approved.
