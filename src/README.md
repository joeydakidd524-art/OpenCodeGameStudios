# Habit Quest: Road to the Princess — v0.1 prototype

A 2D top-down open-world game (Godot 4.3, GDScript): a well-dressed schoolboy
with a bright sword roams an open world, chooses between **giving in** to a
bad-habit character or **solving its problem**, collects Scriptures/Words of
Wisdom inside buildings, rests at Common Trees, risks 50/50 apples, and earns
his way zone-by-zone to the princess he chose.

Design + full balance math: [`../design/gdd-habit-quest-v0.1.md`](../design/gdd-habit-quest-v0.1.md)

## Play it

1. Install **Godot 4.3** (standard build, any desktop OS).
2. Open this `src/` folder as a project in the Godot editor (it contains
   `project.godot`), press **Play** (F5).
3. Pick a princess (Wisdom / Courage / Kindness), press **Start**.

No import step is needed beyond opening the project once in the editor.

### Controls

| Action | Touch | Keyboard |
|---|---|---|
| Move | Left virtual joystick | WASD / arrow keys |
| Slash sword (stun + knockback) | ⚔ SLASH button | `J` or `Space` |
| Sprint (drains stamina, refills when walking) | Push joystick to the edge | `Shift` |
| Sneak (slow + crouch, habits notice you less) | Gentle stick deflection | Hold `C` |
| Interact (read, enter, eat apple, meet princess) | ✋ USE button | `E` / `Enter` |
| Pause | ❚❚ button | `Esc` / `P` |
| Mute all sound | — (pause-menu sliders) | `M` |

### Goal of a run

- Beat bad habits by solving (Gambler = odds, Smoky = breath timing,
  Pink Slip = priority order, Junk Monger = budget fit, Doom-Scroller 📱 =
  memorize-and-repeat focus sequence, Sir Later 🐌 = mash-to-start sprint, Worry Wisp 🌀 = reframe the thought) to earn
  **Habit-Beat Points (HBP)** and grow your streak multiplier. Doom-Scrollers
  haunt Castle Hill; Sir Later naps on Zone 1–2 roads.
- Gates: **80 HBP** → Wisdom Quarter, **200 HBP** → Castle Hill,
  **350 HBP + 5 📖 Scriptures** → Castle Gate → meet your princess.
- 🌳 Common Trees: stand inside for a **15 s** habit-repel aura + healing.
- 🍎 Apples are identical and **50/50**: good = 15 s barrier (3 hits),
  bad = **frozen 6 s** while habits swarm (Shadelet blocks one hit).
- 0 Life Energy = suffocated by bad habits → wake at your last Common Tree
  with 50 HP (unlocks and Scriptures kept).

### New in v0.4 (all-upgrades pass)

- **Sir Later (Procrastination)** habit + Maker's Workshop building with 2 new
  Scriptures (Proverbs 27:1, Franklin — 14 total in-world).
- **Secret Star Fruit** east of the Chapel: sacrificing the 50/50 logic, it is
  always good and grants +50 score (`scoring.secret_bonus`).
- Animated pond (Zone 2), chimney smoke + flickering windows, drifting
  leaves, blinking habits, zone-entry banners, per-habit encounter stings,
  surface-aware footsteps (road/grass/wood), harmony note in the music loop.
- **Mobile hardening**: display safe-area aware HUD (notch/gesture insets),
  export presets bumped to version 0.4.0.
- QA tools (repo `tools/`): `check_export_ready.py` (18-point preflight) and
  `simulate_balance.py` (Monte-Carlo gate pacing: Zone 2 ≈7 min, Castle Hill
  ≈16 min, full clear ≈25–34 min at typical pace — gates in target, no retune).

### Skills-integrated v0.5/v0.6 (gamedev + mobile + ui-ux-pro-max packs)

Applied from the installed skill packs (audit: `design/v0.5-v0.6-skills-integration-audit.md`):
named InputMap actions + slash buffering, camera limits/look-ahead, atomic
versioned saves with `.bak` fallback, focus-out auto-pause + save-on-background,
Android back-button pause, haptics, 60fps mobile cap, visible gold focus rings
with keyboard/gamepad menu navigation, panel pop-in animation, 16px type
floor, ASCII-safe pause glyph, and a persisted **Reduce Motion** toggle
(pause menu) gating juice/shake/hit-stop/pop-in.

### Game feel (v0.3)

Particles/rings/floating popups for every event (slash stuns, solves +HBP,
blocks, apples, Scriptures, gates, death), brief hit-stop slow-mo on hits and
solves, camera shake, solve zoom-punch, streak-milestone celebrations,
footstep dust, habit chase/stun telegraphs (pulsing ring, orbiting stars),
a HUD damage flash with low-HP pulse, and a guided first-run tutorial that
teaches move → slash → trees/Scriptures → apples in context. All juice
timing values live in the `juice` section of `balance_v0.1.json`.

### Daily Challenge + local leaderboard (v0.2)

The title screen's **📅 DAILY CHALLENGE** button starts a run seeded by
today's date (`Balance.date_seed`): every player worldwide gets the same
encounter tiers, apples, lessons and mini-games that day, so scores are
fair to compare. Finishing any run records it on the **local leaderboard**
(this device, top-5 shown on the title screen) and stores your best score
per day; beating your all-time best flags "NEW PERSONAL BEST!" on the
ending screen. Online leaderboards are not in v0.2 — the same score formula
carries over when they land.

## Project layout

```
src/
  project.godot            Godot 4.3 project (portrait 720x1280, GL Compatibility)
  export_presets.cfg       Android + iOS presets (see "Mobile builds")
  data/
    balance_v0.1.json      ALL tuning numbers (HP, timers, gates, scoring)
    content_v0.1.json      Scriptures/quotes, habit lessons, princesses
  scripts/
    main.gd                World builder + game state machine + encounters/gates
    balance.gd             Autoload: loads the JSON files, scoring formulas
    player.gd              The schoolboy (move, sword, barrier/freeze states)
    habit.gd               The 6 bad-habit characters (patrol/chase/stun)
    pond.gd                Animated Zone-2 pond (v0.4)
    shadelet.gd            Silent purple-ghost sidekick (radar, panic orbit)
    encounter_panel.gd     Give-in vs Solve choice + 6 mini-problems + lessons
    hud.gd                 HUD, touch controls, title/pause/ending screens
    audio_manager.gd       All-procedural synthesized SFX + chiptune music
    apple_pickup.gd        Ground apples (good/bad drawn identically!)
    common_tree.gd         Common Tree aura + shrine stone
    scripture_stand.gd     Glowing book pedestals in buildings
    zone_gate.gd           Hedge/stone/castle gates with requirement signs
    building.gd            Building exteriors (interiors built by main.gd)
    princess.gd            The chosen princess (3 virtue variants)
    juice_layer.gd         Particles, rings, slash arcs, floating popups (v0.3 feel)
    world_label.gd         World-space text (Label2D-free for compatibility)
  scenes/
    main.tscn              Single entry scene (world built in code)
  tests/
    logic_test.gd          Headless balance/scoring unit tests (47 checks)
    integration_test.*     Headless play-through test (74 checks)
    bot_playtest.*         Bot plays the real route end-to-end (13 checks)
```

## Tuning without code

Edit `data/balance_v0.1.json` (numbers) or `data/content_v0.1.json` (quotes,
lessons, princess bonuses text). The game reads both at startup; no code
changes needed for balance passes. Princess *mechanics* live in the
`princesses` section of the balance file.

## Mobile builds (Android / iOS)

This v0.1 project is **export-ready**; signed store binaries must be built on
a machine with the platform toolchains (this repo environment cannot sign):

1. Desktop Godot 4.3 → **Editor > Manage Export Templates** → Download and
   Install (matching 4.3 templates).
2. **Android:** install the Android SDK + JDK 17, set the paths in
   Editor Settings > Export > Android, point signing at your upload keystore
   (one was generated for this project at `~/habit-quest-upload.keystore`,
   alias `habitquestupload`, passwords in `~/.habitquest_keystore_passwords.txt`
   — **back both files up off-device**), set Target SDK to the current year's
   API, then Project > Export > Android as an **AAB** (Play requires bundles;
   64-bit/ARM64 only is already configured).
3. **iOS:** on macOS with Xcode, set your Apple Team ID, then
   Project > Export > iOS (Xcode project export, archive/sign in Xcode).
4. `export_presets.cfg` ships starting presets (package
   `com.habitquest.roadtotheprincess`, ARM64 Android). If Godot flags them
   stale after first open, let it regenerate and re-check package/signing.

## Tests

Headless (Godot 4.3 binary, from the repo root; on this dev environment the
ARM64 Linux build runs via the Termux glibc loader):

```
godot --headless --path src --script res://tests/logic_test.gd
godot --headless --path src res://tests/integration_test.tscn
godot --headless --path src res://tests/bot_playtest.tscn
godot --headless --path src --quit-after 300   # smoke-boot the game scene
python3 tools/check_export_ready.py             # mobile export preflight
python3 tools/simulate_balance.py               # Monte-Carlo gate pacing
```

## Art upgrade path (Meshy / Mixamo / commissioned)

v0.1 art is original placeholder art drawn in code (`_draw()` in each entity
script) — readable silhouettes, zero external assets. To upgrade visuals
without touching gameplay:

- Keep each character's node/script API (`setup()`, signals, animation state
  names: idle/walk/slash/hurt/freeze/victory) and replace its `_draw()`
  with a `Sprite2D`/`AnimatedSprite2D` using your sheet, **or**
- Add sprite sheets under e.g. `assets/characters/<name>/` and load them in
  the matching entity script (`player.gd` → boy, `habit.gd` → habits,
  `shadelet.gd` → ghost, `princess.gd` → princesses).

A true 3D Meshy build would be a separate project; this 2D build is the
Pokémon-style mobile format chosen in the design doc.

## Audio

Every sound is synthesized in `audio_manager.gd` (no copyrighted audio):
footsteps, slash, hits, apple good/bad stingers, freeze/thaw, encounter
sting, solve fanfare, give-ins, Scripture chime, tree birdsong, heartbeat
while suffocating, and a looping chiptune melody whose instrumentation
shifts per zone. Replace any synthesized stream with a licensed/CC0 file of
the same name in `_build_streams()` when ready.

## v0.1 scope notes / known limits

- Local save only (`user://`): personal best, daily bests, and the local
  leaderboard (last 30 finishes). Online leaderboards and cloud save are
  future work; daily-seed mode (local, deterministic per date) and the
  Doom-Scroller habit shipped in v0.2.
- All 14 Scriptures are placed (incl. Workshop pair); still verify every
  quote attribution before store release (design doc §10 content-pass task).
