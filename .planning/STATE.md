# STATE — Habit Quest (GSD brownfield mirror)

> Hand-written minimal GSD artifact (2026-12-09). The OCGS source of truth
> remains `production/session-state/active.md` + `design/gdd-habit-quest-v0.1.md`;
> this file mirrors state for GSD workflows. GSD Core 1.24.0 is installed
> globally for OpenCode (`--opencode --global`); the archived
> `gsd-build/get-shit-done` snapshot lives in `tools/vendor/get-shit-done`.

- **Project:** Habit Quest: Road to the Princess — 2D top-down open-world
  mobile game (Godot 4.3, GDScript, portrait 720×1280, GL Compatibility).
- **Version:** 0.8.0 (dev), export presets at 0.4.0 → bump to 0.8.0 at next export.
- **Verified:** logic 47/47 · integration 79/79 · bot playtest 13/13 ·
  export preflight all-pass · `--export-pack` Android .pck boots clean · **signed debug APK built in proot** (24.5MB, `downloads/HabitQuest-v0.8-debug.apk`) · **release APK + AAB built** (23.2MB/23.1MB, upload-key signed, jarsigner/apksigner verified).
- **Signing:** upload keystore generated at `$HOME/habit-quest-upload.keystore`
  (passwords `$HOME/.habitquest_keystore_passwords.txt`) — **back up off-device**;
  never commit (outside repo by design).
- **Skills:** 80 gamedev + mobile-games + mobile-game-dev + ui-ux-pro-max suite
  installed; 509 unquarantined from >100k-star repos + 38 AI-Skills (mickpletcher) + task-observer meta-skill (observation log in skill-observations/, proposals approval-gated) + turbulenz/cocos2d-x/jMonkeyEngine vendored-reference only — see
  `design/v0.5-v0.6-skills-integration-audit.md`.

## Next actions
1. Human playtest (closed test) — difficulty/slash-window/gate pacing notes.
2. On-device build: desktop Godot 4.3 templates + Android SDK, signed AAB,
   Helio-class perf check (target 60fps, effects ≥55fps).
3. Store prep: title availability search, privacy labels (no data collected),
   screenshots at all sizes.
