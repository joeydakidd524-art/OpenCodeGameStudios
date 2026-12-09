# Store Listing Draft — Habit Quest (DRAFT, pre-release)

> Status: draft prepared 2026-12-09 from the verified v0.7 build.
> Two items still need a human at a store console (see Checklist):
> title-availability search and final privacy-label answers.

## Name (proposed, verify availability first)
**Habit Quest: Road to the Princess** — placeholder title since v0.1.
The mobile-game-dev playbook §1 rule applies: search Google Play and the
App Store for this exact title and close variants *before* locking icon,
listing, and package id (package id is already fixed:
`com.habitquest.roadtotheprincess` — it cannot change after first upload,
so if the title is taken, change the display name only).

## Short description (80 chars)
Beat bad habits with your sword and wits — solve, don't give in — on the road to your princess.

## Full description (draft)
A little schoolboy with a bright shiny sword runs an open world of
temptation: the Gambler Gremlin, Smoky, Pink Slip, the Junk Monger, the
Doom-Scroller and Sir Later. Every bad habit offers a choice — give in and
pay the price, or solve its problem and earn Habit-Beat Points.

- 6 bad-habit characters, each with its own micro-problem
  (odds, breath timing, priorities, budgeting, focus memory, sprint)
- Open world: 3 zones, 5 enterable buildings, 14 Scriptures of wisdom
- Common Trees give 15s of safety; apples are a fair 50/50 gamble
- Choose your princess — Wisdom, Courage or Kindness, each with a bonus
- Daily-seed challenge + local leaderboard (same seed for everyone, daily)
- No accounts, no ads, no network — progress stays on your device

## Category / tags (draft)
Google Play: Games → Role Playing (or Adventure) · Tags: offline, single-player, casual
App Store: Games → Adventure / Puzzle

## Privacy label answers (draft — confirm in consoles)
- Data collected: **None** (no analytics, no ads SDK, no accounts, no network permission in preset)
- Data shared: **None**
- Account creation: **None** (so no account-deletion requirement)
- Tracking: **No**

## Screenshots needed (pending device/desktop capture)
1. Cover / key art (have: `downloads/habit-quest-v0.6-valentine/cover-valentine.png`)
2. Social preview (have: `downloads/social-preview/github-social-preview.jpg`, 1280×640)
3. Gameplay: boy slashing a habit in Zone 1 (desktop capture via Godot editor)
4. Encounter panel mid-solve (e.g. Gambler odds question)
5. Scripture card inside the Library
6. Castle gate / princess ending screen

## Content-rating notes for the questionnaire
- Cartoon swordplay: habits are stunned/knocked back and dissolve in
  sparkles; no blood or graphic injury.
- Gambling *theme*: the Gambler Gremlin is an educational villain — the
  game teaches real odds and house edge, has no real-money wagering,
  purchases, or loot boxes. Answer gambling questions accordingly
  (depiction-for-education, not simulated gambling for currency).
- Smoking *theme*: "Smoky" is an anti-smoking villain defeated by breath
  exercises; no smoking is glamorised. Flag for the rater narrative.
- Mild peril only (frozen by bad apples, "suffocated by bad habits"
  played for comedy with recovery at a tree).

## Pre-release checklist
- [ ] Title availability search (Play + App Store, exact + variants)
- [ ] Bump export presets version to 0.7.0 (currently 0.4.0)
- [ ] Desktop export: templates + Android SDK/JDK 17, Target API = current year, AAB with backed-up upload key
- [ ] On-device test on a low-end Android (Helio-class budget: 60fps idle, ≥55fps in effects; touch targets, safe areas, back-button pause)
- [ ] Capture the 6 screenshots above at phone resolution
- [ ] Confirm privacy labels in Play Console / App Store Connect
- [ ] Verify all 14 Scripture attributions (content pass task from design §10)
- [ ] Human closed playtest (difficulty is bot-verified only)
