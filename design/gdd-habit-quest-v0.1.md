# Habit Quest: Road to the Princess — Game Design Document v0.1

| Field | Value |
|---|---|
| Status | APPROVED by user — v0.1–v0.6 implemented under `src/` (see `src/README.md`). Headless-verified with Godot 4.3: logic tests 47/47, integration play-through 71/71, bot playtest 13/13 |
| Engine | Godot 4.3 (project stack), GDScript |
| View | 2D top-down, Pokémon-style open world (mobile portrait-first) |
| Genre | Open-world adventure / educational choice RPG |
| Platform target | Android + iOS (export-ready from Godot; signed store builds require SDK/Xcode on a desktop/CI machine) |
| Audience | All-ages, everyday players; especially young men learning self-discipline |
| Session target | 8–15 minute runs; 30–60 minute full clear |
| Content rating intent | Tame / Everyone: bad habits are personified and defeated by knowledge, never rewarded graphically |

> **Naming note:** "Road to the Princess" is a placeholder. Renaming changes one config entry.

---

## 1. Design Pillars

1. **Choose to solve, not skip.** Every bad habit offers a visible choice: give in (quick, costly) or solve a problem (harder, rewarding). The game always teaches *why* solving was better.
2. **Knowledge is HP.** Scriptures / Words of Wisdom found in buildings are permanent power: they unlock the castle, boost scores, and give permanent small defenses.
3. **Risk is visible, consequences are fair.** Apples look identical (50/50), but effects, timers, and telegraphs are 100% legible. Nothing kills you without warning.
4. **Safe ground, dangerous roads.** "Common Trees" are rest points (15s safety). The roads between them are where habits roam — route planning *is* the gameplay.
5. **A worthy goal, chosen by you.** The player chooses which princess to journey toward. Each princess represents a virtue/path (Wisdom, Courage, Kindness). Reaching her is an achievement earned by clean habits, framed respectfully and age-appropriately — admiration of character, diligence, and kindness, never objectification.

## 2. Fantasy & Story Frame (30 seconds)

You are a small, well-dressed schoolboy — blazer, tie, satchel — carrying a bright shiny sword. Roads, schools, libraries, markets, and chapels spread before you. Bad habits are little creatures that wander those roads whispering shortcuts: *"Just one bet." "One puff relaxes you." "Skip today, spend tomorrow." "Buy it, you deserve junk."*

You may slash — but the sword only truly works when you *understand* the habit. Each encounter pauses time: give in, or solve the habit's problem. Solve it and the habit dissolves into Habit-Beat Points (HBP). Collect Scriptures from buildings, rest under Common Trees, risk the apples, and earn your way zone-by-zone to the castle gate — and the princess you chose.

## 3. Core Loop

```
Roam (joystick) → Spot habit / apple / tree / building
  → REST under tree (15s safe) OR ENTER building (Scripture + lore)
  → ENCOUNTER habit → CHOICE panel:
        [Give In]  → -Life Energy, streak reset, short slump, lesson card
        [Solve It] → timed micro-problem (10–20s)
              correct → habit defeated, +HBP × streak, lesson card, +small heal
              wrong/timeout ×3 → habit hits you, encounter ends (habit flees)
  → Spend HBP → unlock next map zone → closer to castle → reach Princess
```

**Moment-to-moment (30s):** move, read enemy telegraphs, slash (for stun/knockback + feel), pick routes through tree → building → apple clusters.
**Short-term (5 min):** beat 3–5 habits, grab 1 Scripture, unlock next gate.
**Long-term (30–60 min):** clear all 3 zones, collect 5+ Scriptures, reach chosen princess, chase S-rank score (see §13).

## 4. The Player

### 4.1 Visual identity (placeholder art → swappable)
- Small boy, ~2.5 heads tall (chibi-big-head), neat school uniform: navy blazer, white shirt, striped tie, grey shorts, polished shoes, satchel. Neat side-part hair.
- Bright shiny sword: oversized, silver blade with sparkle glint animation, short cape/scarf trail optional.
- Animation contract (for later Meshy / Mixamo / commissioned sprites): `idle, walk (4-dir), slash, hurt, freeze, victory`. 64×64 px per frame cell at prototype scale; import scale set in config.

### 4.2 Stats (all data-driven, see §15)
| Stat | v0.1 value | Notes |
|---|---|---|
| Life Energy (HP) | 100 max | 0 = "suffocated by bad habits" (see §9) |
| Move speed | 200 px/s | +10% under good-apple barrier; −30% for 4s after giving in |
| Sword slash | 0.45s cooldown, 46px arc | Stuns habit 1.2s + knockback; does NOT kill alone — solving kills. Keeps combat feel without bypassing the lesson |
| Sense radius | 120px | Shows habit awareness rings |

### 4.3 Controls
- **Mobile (primary):** left virtual joystick (dynamic origin), right buttons: **Slash** (big), **Interact** (context: enter building / pick Scripture / eat apple confirm-press), **Solve/Give-in** appear only in encounter panel (large touch targets ≥56px).
- **Desktop:** WASD/arrows to move, `J`/Space = slash, `E` = interact, `1/2` = encounter choices.
- Camera: smooth follow, look-ahead 24px toward move dir, clamped to map.

## 5. The Sidekick — "Shadelet" (original purple ghost)

A silent companion floats 36px behind/above the boy at all times. Round purple ghost body, wide grin with two fangs, stubby arms, levitating bob (sin-wave), leaves 2–4 fading sparkle particles. Never speaks (by design — a pure presence).

**Gameplay roles (v0.1):**
1. **Awareness:** Shadelet turns pale and drifts *toward* the nearest habit within 180px (early-warning radar in character form).
2. **Freeze help:** when the boy is frozen by a bad apple, Shadelet orbits and blocks the *first* habit hit (telegraphed) — fairness valve.
3. **Expression:** victory spin on solves, shiver near Common Trees (they repel habits, and Shadelet is a harmless habit-adjacent ghost — cute lore), sleepy droop at low HP.

Deliberately *not* a Pokémon asset — an original silhouette in the same family (round purple ghost) so art can be swapped freely.

## 6. Princess Selection (positive goal choice)

At run start (and changeable free at any Common Tree shrine), the player picks their princess. All three are fully implemented as the castle ending; choice changes dialogue, castle banner colors, and a small permanent virtue bonus:

| Princess | Virtue | Visual | Bonus |
|---|---|---|---|
| **Princess Aurelia** | Wisdom | Gold/blue, book crest | +10% HBP from solved problems |
| **Princess rowan-style "Briar"** → *Princess Brianna* | Courage | Green/rust, sword crest | −10% habit damage taken |
| **Princess Seraphine** | Kindness | Rose/cream, heart crest | +1 HP per Scripture collected (retroactive cap 100) |

The journey is framed as *earning an audience by becoming disciplined and wise* — meeting, conversation, and congratulations at the gate. Respectful, all-ages, no romance content beyond admiration of virtue.

## 7. Open World Layout (Pokémon-style, zone-gated)

Single continuous top-down map, 2400×1600 px world units (≈ 47×31 tiles at 51px… prototype uses 48px tiles: 50×33). Tile size, walk speed, and camera tuned for portrait phones (720×1280 design res, `canvas_items` stretch, safe-area aware).

```
┌────────────────────────────── MAP (schematic) ──────────────────────────────┐
│ ZONE 3: Castle Hill (locked 350 HBP + 5 Scriptures)                         │
│   [Common Tree]  ~~~ Castle Gate → Princess courtyard                       │
│ ─── hedge gate (350 HBP) ────────────────────────────────────────────────── │
│ ZONE 2: Wisdom Quarter (locked 200 HBP)                                     │
│   [Library ★][Chapel ★]  [Common Tree]  market road, junk-spender spawns    │
│ ─── stone gate (200 HBP) ─────────────────────────────────────────────────── │
│ ZONE 1: School Meadow (open)                                                │
│   [Schoolhouse ★] [Common Tree ×2]  apple orchard, gambler + smoky spawns   │
└─────────────────────────────────────────────────────────────────────────────┘
★ = building interior with Scripture pickup(s)
```

- **Roads** are safe-ish, fast (no slow decoration), habit patrol routes follow them.
- **Buildings** (enterable, interior scene, same art language): Schoolhouse, Library, Chapel, Market Hall. Interiors: 1–2 rooms, 1 Scripture on a lectern/pedestal, lore NPC signposts (text only), exit door. Interiors have **no habit spawns** — they are the learning reward space.
- **Locked zones** are physical gates (hedge/stone/portcullis) with a floating sign: *"Beat 200 HBP to open — you have 87."* Gates check total lifetime HBP-this-run, never decrease.
- **Common Trees:** big leafy trees (distinct from decoration trees). Standing within 90px radius triggers: habit-repel aura 15s, heal +2 HP/s (cap 100), Shadelet shivers, shrine stone for princess-switching. Aura shown as soft light circle + countdown ring. Cooldown: leaving and re-entering re-triggers after 5s outside. Trees are the respawn points.

## 8. Bad-Habit Enemies (characters)

Each habit is a small roaming character with: patrol → notice (icon `!`) → chase → encounter range (44px) → encounter panel. Slash stuns/knocks back but only solving defeats.

| Habit | Character look | Roams | Telegraph | Chase speed | Damage/hit |
|---|---|---|---|---|---|
| **Gambler Gremlin** 🎲 | Green imp, dice-pattern waistcoat, coin hat, holds two dice | Zone 1 roads | Shakes dice, "double or nothing?" icon | 120 px/s | 10 |
| **Smoky the Puff** 🌫️ | Hazy grey cloud-creature, cough puffs, sly grin, stubby cigarette-shaped tail (stylized, no brand) | Zone 1–2 | Coughs, beckons "just relax…" | 105 px/s | 10 |
| **Pink Slip (Job Loss)** 📋 | Slouching suit-figure with oversized pink slip paper for a head, briefcase chained to ankle | Zone 2 | Waves slip: "you're finished anyway" | 130 px/s | 12 |
| **Junk Monger** 🛍️ | Goblin buried in shopping bags, price tags as ears | Zone 2–3 | Tag-jingle, "sale! sale! sale!" | 115 px/s | 12 |
| **Doom-Scroller** 📱 *(v0.2 teaser, not v0.1)* | Hunched phone-face imp | Zone 3 | Buzz glow | 125 px/s | 14 |

**Spawning (v0.1):** Zone 1: 4 Gamblers, 3 Smokys, capped alive 5, respawn 20s after defeat at zone edge spawns. Zone 2: +3 Smoky, 3 Pink Slips, 3 Junk Mongers (cap 7). Zone 3: all types (cap 8). Respawn timers scale −10% per zone (pressure rises). Habits never enter buildings or Common Tree radius while aura is active.

**"Suffocated" pressure:** when ≥3 habits are within 50px of the frozen player, a suffocation meter fills over 3s → HP drains 8/s until you thaw or break free. This is the bad-apple death spiral, visualized (dark vignette + Shadelet panic orbit).

## 9. THE CHOICE — Give In vs Solve (core mechanic)

On encounter range, time freezes (habits stop, except anim bobbing), a panel rises:

```
┌──────────────────────────────────────────────┐
│ 🎲 GAMBLER GREMLIN                           │
│ "One bet and you're rich, kid."              │
│                                              │
│  [ 🎲 GIVE IN ]        [ 🧩 SOLVE IT ]       │
│  -20 HP · streak lost   +HBP · streak grows  │
└──────────────────────────────────────────────┘
```

### 9a. Give In (the lesson made mechanical)
- −20 Life Energy, streak → 0, −30% speed for 4s ("slump"), habit dissolves satisfied (+0 HBP), score −15 (floor 0 for the penalty portion).
- Lesson card (3 lines, skippable after 1s): habit-specific consequence + better path. E.g. Gambler: *"The house always wins over time. You didn't lose money — you lost your streak and your edge."*

### 9b. Solve It — the problem types (competitive angle)

Solving is a **timed 15s micro-problem**, 3 lives (hearts), themed fiction-first. Four problem archetypes rotate; difficulty tier 1–3 scales with zone + streak.

| Habit | Problem archetype | Example (Tier 1 → 3) | Skill secretly trained |
|---|---|---|---|
| Gambler Gremlin | **Odds choice** — pick the better bet / true statement | T1: "Which is more likely: heads on 1 coin, or heads-heads on 2?" T3: "Red or black on a 38-slot wheel vs a 2-slot wheel — which house edge is smaller?" | Probability intuition; house edge |
| Smoky the Puff | **Breath timing** — tap in rhythm with expanding ring (3–5 taps), T3 adds pattern | T1: tap when ring closes (120 bpm feel). T3: 5-beat pattern, shrinking window | Delay/urge-surfing: ride the wave, it passes |
| Pink Slip | **Priority order** — order 3–4 action cards (do first → last) | T1: 3 cards: "Show up on time / Panic-postonline / Ask a mentor". T3: 4 cards, decoys | Agency under setback; job-search sequence |
| Junk Monger | **Budget fit** — pick items fitting a coin budget (tap to add/remove) | T1: 3 items, budget 10. T3: 6 items, budget 47, must-use-exactly bonus | Arithmetic under temptation; wants vs needs |

**Scoring the solve:**
```
HBP_gain  = round( base(10) × difficulty(1.0 / 1.5 / 2.0) × streak_mult )
streak_mult = min( 1.0 + 0.1 × consecutive_solves , 2.0 )     # breaks on give-in or 3-strike fail
heal      = +6 HP on solve (cap 100)
answers   = wrong tap: −1 heart, screen shake, new variant offered; 0 hearts → habit hits (−12 HP), flees, streak −2 (min 0)
timeout   = same as wrong tap
```
Average HBP/solve ≈ 13–17 early (≈10–20 pts at streak 0–5, tier 1–2). Princess virtue modifiers (§6) apply after rounding.

**Why this is competitive:** score = solving fast, streaking high, refusing give-ins, collecting Scriptures, and finishing early (§13). Two players solve the same Gambler in 6s vs 14s → different streak/time outcomes. Leaderboards (local v0.1, online later) rank *discipline under pressure*, not reflexes alone — Breath-timing and budget-fit keep it skill-diverse.

### 9c. Lesson cards (the subconscious teaching)
Every encounter ends with a 2–3 line card. Pool of 3 per habit per outcome. Cards state the real-life mechanism plainly (house edge, nicotine craving wave peaks ~3 min then falls, re-employment sequence, impulse-buy half-life). Scripture review (§10) resurfaces these.

## 10. Scriptures / Words of Wisdom (b3 mix: KJV + historic quotes)

Buildings hold **Scripture stands** (glowing book on pedestal). Interact → full-screen card: text, source, one-line modern tie-in ("Ties to: Gambler Gremlin"), +20 score, +permanent perk stack:

- Each Scripture: **+2 max HP (cap 120)** and **+2% HBP** (stacking, shown in HUD). Collection gate for castle: **5 minimum** (any mix).
- **Spaced-repetition touch:** after collecting, a previously-seen Scripture reappears as a 1-screen reminder when entering a Common Tree (rotating). Learning science: retrieval in a calm context consolidates the lesson before the next road.

**Launch pool (public-domain / historic — finalize wording at content pass):**
1. Proverbs 14:12 (KJV) — "There is a way which seemeth right unto a man, but the end thereof are the ways of death." → Gambler
2. Proverbs 21:5 (KJV) — "The thoughts of the diligent tend only to plenteousness…" → Pink Slip
3. Proverbs 13:11 (KJV) — "Wealth gotten by vanity shall be diminished…" → Junk Monger
4. Ecclesiastes 7:14 (KJV) — "In the day of prosperity be joyful…" → Smoky / balance
5. Marcus Aurelius, *Meditations* — "You have power over your mind — not outside events. Realize this, and you will find strength." (public domain translation)
6. Benjamin Franklin — "An investment in knowledge pays the best interest." (attributed; verify at pass)
7. Frederick Douglass — "If there is no struggle, there is no progress."
8. Abraham Lincoln — attributed: "The best way to predict your future is to create it." (attributed; verify)
9. Aristotle (via Nicomachean Ethics, public domain translations) — "We are what we repeatedly do. Excellence, then, is not an act, but a habit." (paraphrase lineage; present as paraphrase, not direct quote)
10. Epictetus — "No man is free who is not master of himself." (public-domain translation)
11. Proverbs 16:32 (KJV) — "He that is slow to anger is better than the mighty…" → Breath encounters
12. Maya Angelou-era modern voices are *excluded* from v0.1 (copyright) unless licensed later — historic KJV + pre-1929 authors only.

> Content pass task: verify every attribution/translation before ship; mark paraphrases as paraphrases.

## 11. Apples — 50/50 Risk (exact rules)

- Orchard + scattered spawns. **Visually identical** red apples (tiny bob animation identical for both kinds — permutation bug = invalid build).
- Spawn: every 12–20s (random), max 5 on ground, prefer Zone 1/2 roadsides. Random kind: `randf() < 0.5` per apple (true per-apple 50/50, not alternating).
- **Eat (Interact) → immediate reveal:**
  - 🍎 **Good apple (50%):** Energy barrier 15s — golden bubble, blocks the next 3 habit hits (each −0 HP, spark burst), +10% speed, habits know but can't break bubble directly. HUD ring counts down.
  - 🍏→🤢 **Bad apple (50%):** **Frozen 6s** (ice block, can't move/slash), habits' awareness radius ×2.5 and speed +20% toward you, suffocation rules (§8) armed. Shadelet blocks first hit (§5). After thaw: 2s grace invulnerability.
- **Fairness:** freeze is always exactly 6.0s, thaw is telegraphed (crack anim last 1s); no habit may deal damage during the first 0.5s after reveal (reading time).
- Optimal play taught by HUD hint first run: *"Apples are a coin flip. Eat near a tree."*

## 12. Damage, Death, Respawn

| Source | Damage |
|---|---|
| Habit chase-hit (contact, 0.8s per-habit cooldown) | 10 (Zone1) / 12 (Zone2) / 14 (Zone3), −100% if barrier charge absorbs |
| Give-in | −20 flat |
| Failed solve (3 strikes) | −12 flat, habit flees 6s |
| Suffocation drain | −8/s while ≥3 habits within 50px of frozen player |

- **0 HP → "Suffocated by bad habits" screen:** boy sits down, habits pile into a giggling heap (comedy, not horror), Shadelet pulls him free. Respawn: last Common Tree touched, HP 50, score −25 (floor 0), streak → 0, zone unlocks & Scriptures kept. No permadeath — the lesson is the punishment, not the grind.

## 13. Progression Math & Competitive Scoring

### 13.1 Unlock thresholds (run-scoped HBP, lifetime-in-run, never decreases)
| Gate | HBP needed | Est. habits to reach (avg 14 HBP) | Est. time |
|---|---|---|---|
| Zone 2 (Wisdom Quarter) | **80** | ~6 solves | 5–8 min |
| Zone 3 (Castle Hill) | **200** | ~14 solves cumulative | 12–18 min |
| Castle gate → Princess | **350 HBP + 5 Scriptures** | ~22–26 solves + exploring | 25–40 min (full clear) |

Tunables in one config (§15). Thresholds deliberately require *solving* — give-ins give 0 HBP, so the gate cannot be brute-forced by weakness. Slash-only play stalls at 0 — by design.

### 13.2 Run score (leaderboard-ready)
```
Score = HBP_total
      + Scriptures × 20
      + TimeBonus            # max(0, (1800s − run_seconds)) × 0.1, only on princess reached
      − GiveIns × 15
      − Deaths × 25          # applied at respawn; score floor 0
Ranks:  S ≥ 600 · A ≥ 450 · B ≥ 300 · C ≥ 150 · D otherwise  (revisit after playtest)
```
Best score persisted locally (Godot `user://` save). Daily-seeded challenge (same seed for all players that day, different habit order/apples) is v0.2 — same formula enables fair comparison.

### 13.3 Difficulty scaling summary
Zone ↑ → habit speed +8%/zone, damage +2, solve tier cap ↑ (Z1: T1–2, Z2: T1–3, Z3: T2–3), timer 15s → 12s in Z3. Streak multiplier rewards mastery instead of punishing beginners.

## 14. Audio (all coded/procedural-placeholder, no copyrighted audio)

Godot `AudioStreamPlayer` buses: `Master / Music / SFX / UI`. All clips generated or CC0 placeholders in v0.1; swap-in path documented for licensed tracks.

| Sound | Trigger | Implementation plan |
|---|---|---|
| Footsteps | walk cycle (alternating) | Soft thock synth / CC0 tile taps; grass vs road pitch variant |
| Sword slash | Slash button | Noise-sweep whoosh (procedural) + sparkle glint |
| Habit hit / barrier pop | contact / blocked | Thunk / glass-pop synth |
| Apple good | eat good | Bright major arpeggio blip + bubble hum loop while barrier active |
| Apple bad + freeze | eat bad | Sour descending slide + ice-crack loop; thaw crack cue at 5s |
| Encounter open | in range | Short dramatic sting (2 notes) |
| Solve correct | each correct tap | Rising pluck; full solve = 4-note fanfare |
| Give-in | give in | Sad trombone-lite (2 descending tones, gentle) |
| Scripture pickup | collect | Warm choir-pad swell (synth) |
| Tree aura | enter radius | Peaceful bell + birdsong loop while inside (fades out on leave) |
| Suffocation | meter filling | Rising heartbeat + muffled drone |
| Princess reached | ending | Original chiptune melody (composed in-code / CC0 loop) |
| Music | zones | One looping chiptune folk loop per zone (3 loops), identical melody, instrumentation shifts by zone |

Accessibility: subtitle/caption icons for every meaningful cue; mute + separate Music/SFX sliders in pause menu.

## 15. Data-Driven Configuration (single source of truth)

All tuning lives in `src/data/balance_v0.1.json` (loaded by an autoload `Balance`); code reads, never hardcodes numbers:

```jsonc
{
  "player":  { "max_hp": 100, "speed": 200, "slash_cooldown_s": 0.45 },
  "apples":  { "good_chance": 0.5, "freeze_s": 6.0, "barrier_s": 15.0, "barrier_charges": 3 },
  "trees":   { "aura_radius_px": 90, "aura_s": 15.0, "heal_per_s": 2.0 },
  "scoring": { "base_hbp": 10, "streak_step": 0.1, "streak_cap": 2.0,
               "scripture_score": 20, "givein_penalty": 15, "death_penalty": 25 },
  "gates":   { "zone2_hbp": 80, "zone3_hbp": 200, "castle_hbp": 350, "castle_scriptures": 5 },
  "habits":  { "gambler": {"hp_damage": 10, "speed": 120}, "smoky": {...}, ... }
}
```

## 16. Mobile / Export Plan

- Godot 4.3 export presets: Android (ARM64, portrait, touch), iOS (requires macOS/Xcode — export preset committed, build run on Mac/CI later).
- Design resolution 720×1280 portrait, `stretch/mode=canvas_items`, aspect `expand` guarded by safe-area layout; HUD anchored, joystick bottom-left, buttons bottom-right.
- Performance budget: ≤60fps on mid-range Android, texture atlas ≤ 2048px pages, ≤8 habits + 5 apples + particles capped, no per-frame allocations in `_process` hot paths. Pixel-art filtering `nearest` where sprites are pixel style.
- This environment cannot produce signed APK/IPA (no Android SDK/Xcode here) — v0.1 deliverable is the export-ready project; store build is a desktop/CI step (§18).

## 17. Art Pipeline (placeholder → Meshy/Mixamo-grade)

v0.1 ships **original placeholder sprites drawn in code/atlas form** (simple, readable silhouettes) with a strict swap contract:
- One folder per character: `assets/characters/<name>/` with named animations above (§4.1), same frame grid.
- `CharacterVisual` component loads whatever atlas is present — gameplay code never references art paths directly.
- Later: drop Meshy-generated sprite sheets / Mixamo animations (2D) or commissioned art into the same folders; zero gameplay rewrite. 3D Meshy models would require a separate 3D build — not v0.1 (2D chosen for mobile perf + Pokémon-style readability).

## 18. v0.1 Scope (buildable prototype) & Exclusions

**In v0.1:** full loop above — boy + sword, Shadelet, 3 princesses, 3 zones, 4 habits (+panel solves/give-ins/lesson cards), apples, Common Trees, 4 buildings w/ ≥8 Scriptures, gates, HUD, pause/mute, local best-score save, procedural-placeholder audio, touch + keyboard, Android/iOS export presets.

**Explicitly later (v0.2+):** online leaderboards, daily-seed mode, Doom-Scroller habit + Zone 3 full content pass, Meshy/Mixamo art swap, cloud save, account system, store publishing/signing, localization beyond English.

**Acceptance criteria (v0.1 done = all true):**
1. New player can go title → pick princess → roam → solve a Gambler → earn HBP → open Zone 2 gate, unassisted, on touch controls.
2. Good/bad apple outcomes each observed at ~50% over 40 test eats (statistical sanity check script).
3. Frozen 6s + suffocation drain demonstrable; Common Tree aura visibly repels habits for 15s.
4. 5 Scriptures collectable; castle gate refuses at 4, opens at 5 (+350 HBP); reaching chosen princess shows rank + score breakdown.
5. Runs headless test script with zero script errors; exports Android preset from a desktop Godot 4.3.

## 19. Open Decisions for Approval

1. **Title:** keep "Habit Quest: Road to the Princess" placeholder, or rename now?
2. **Princess bonus tuning** (§6) — accept as drafted?
3. **Quote pass:** approve starting pool (§10) with verification task, or swap/remove entries?
4. **Portrait-first** (720×1280) confirmed for v0.1?

*On approval of this doc (with any edits), next step is the v0.1 codebase under `src/` — no code written before that approval.*

---

## 20. v0.2 Additions (implemented)

1. **Doom-Scroller 📱** (Zone 3, Castle Hill): hunched phone-faced habit (damage 14, speed 125). Mini-problem — **Focus Sequence**: a 3/4/5-symbol sequence flashes, then the player taps the symbols back in order. Wrong taps cost hearts; the next symbol is hinted after a miss so younger players can still finish.
2. **Daily Challenge**: title-screen mode seeded by `Balance.date_seed("YYYY-MM-DD")` (djb2). Main, panel, and per-habit RNGs are reseeded, so encounter tiers, apples, lessons, and mini-game content are identical for every player that day. Score formula unchanged (§13.2) for fair comparison.
3. **Local leaderboard polish**: finished runs (normal or daily) are recorded locally (last 30) with mode/date/princess/score/rank/stats; top-5 + today's daily best show on the title screen; per-day bests persist; "NEW PERSONAL BEST!" flags on the ending screen. Online boards remain future work — same formula.
4. **Spare Scriptures placed**: `aristotle_1` → Library (4th stand), `lincoln_1` → Chapel (4th stand). All 12 pool entries are now collectible in-world; castle still requires any 5.

Verification: headless Godot 4.3 test suites extended for all of the above (`src/tests/`).

---

## 21. v0.3 Game Feel & Juice (implemented)

Goal: same systems, dramatically better moment-to-moment feel.

- **JuiceLayer** (`src/scripts/juice_layer.gd`): pooled particles (bursts, dust, rising sparkles), expanding rings, slash swoosh arcs, floating popups (`+17 HBP`, `BLOCKED!`, `🧊 FROZEN!`, streak milestones). Hard caps keep mobile draw cheap.
- **Hit-stop**: brief `Engine.time_scale = 0.07` freezes on slash hits (0.04s), hurt (0.05s), solves (0.12s), death (0.10s) — budgeted in real seconds, auto-restored, reset on title/pause.
- **Camera**: damage/solve shake (data-driven px in `balance_v0.1.json` → `juice`), zoom-punch on streak milestones and solve-gate celebrations, smooth follow (existing).
- **Telegraphs**: pulsing red ring around chasing habits, orbiting stars over stunned habits, faint slash-ready arc in the player's facing direction, HUD red damage flash + pulsing low-HP (<35%) warning vignette.
- **Guided first-run tutorial**: contextual one-line lessons in order — move → slash/stun → trees & Scriptures → apples — triggered by doing, not reading walls. First encounter panel adds a solve-vs-give-in tip.
- **Audio**: `streak_up` arpeggio on every 5-streak; existing footstep dust puffs tie movement to the world.
- Tuning: all durations/magnitudes in the `juice` balance section (no code changes needed for feel passes).

Verification: logic tests cover juice config sanity (38 checks); integration play-through covers bursts/popups/arcs, hit-stop engage+restore, shake arming, HUD flash, and tutorial advancement (47 checks).

---

## 22. v0.4 All-Upgrades Pass (implemented)

Four tracks in one version (app version bumped to 0.4.0 in export presets):

**A. Visual & audio upgrade**
- Animated pond in Zone 2 (ripples, lily pads, glints; blocks movement), chimney smoke + flickering windows on all buildings, drifting ambient leaves around the player, habit blink cycles, per-habit accessory animation (dice, scrolling feed, clock hands creeping), princess/zone art unchanged in contract.
- Audio: harmony fifth in the music loop every other bar, leaf-rustle on tree activation, surface-aware footsteps (road/grass/interior wood pitch), per-habit encounter sting pitch, zone-entry banners with bell.

**B. New content**
- **Sir Later (Procrastination)**: pajama-knight + clock shield + snail squire, Zone 1–2 roads. Mini-problem **Countdown Sprint**: mash START NOW (10/14/18 taps by tier) while momentum decays — idle loses hearts. Damage 10, speed 100.
- **Maker's Workshop** (Zone 1 east): 5th enterable building; +2 Scriptures (Prov 27:1, Franklin) → **14 total** stands.
- **Secret Star Fruit**: golden apple hidden east of the Chapel (always good; +50 score via `scoring.secret_bonus`, included in final score and leaderboard entries; discoverable via a subtle world hint).

**C. Mobile/export polish**
- HUD respects display safe area (top bar and bottom touch controls shift by notch/gesture insets; no-op on desktop).
- `tools/check_export_ready.py`: 18-point structural preflight (settings, presets, package id, ARM64, data, portability). Signed builds still need desktop templates/SDK/Xcode (see `src/README.md`).

**D. Self-playtest / balance QA**
- `tools/simulate_balance.py` Monte-Carlo (4,000 runs): Zone 2 median 8 encounters ≈7–10 min; Castle Hill 17 ≈16–21 min; castle 350 HBP at 27 encounters ≈25–34 min — all within design targets, so **no gate retune** was applied.
- Integration test hardened against patrol-drift races (habit isolation + stale-encounter resolution) — a test-only fix that also documented a real gameplay truth: roaming spawns can ambush teleports, by design.

Verification: logic 47/47, integration 58/58 (Godot 4.3 headless); export preflight all-pass; balance simulation captured in README.

---

## 23. v0.5/v0.6 Skills-Integrated Remediation (implemented)

Full audit: `design/v0.5-v0.6-skills-integration-audit.md`. Headlines:

- **Input (input-systems):** named InputMap actions defined at startup,
  `Input.get_vector` radial deadzone, no raw key reads in gameplay code;
  0.15s game-time slash buffering.
- **Camera (camera-systems):** per-area limits (world/interior rects),
  +16px movement look-ahead with exponential smoothing, shake composed on
  top of look-ahead, smoothing reset on teleports.
- **Save (save-systems):** versioned (v2) atomic writes (tmp → `.bak` →
  rename) with `.bak` fallback load and newer-version refusal; save flushed
  on backgrounding; reduce-motion preference persisted.
- **Mobile (mobile-games + mobile-game-dev):** focus-out auto-pause,
  Android back-button pause, haptics (damage/bad apple/solve, mobile only),
  60fps mobile cap (120Hz drain guard), ≥48pt touch targets, widened
  breath-timing windows, upload signing key generated outside the repo.
- **UI/UX (ui-ux-pro-max priorities 1/2/6/7):** visible gold focus rings,
  grabbed initial focus on menus/panels with release on hide, 16px type
  floor, 0.18s panel pop-in, reduced-motion accessibility toggle gating
  juice/shake/hit-stop/pop-in.
- **Verification (godot-export + headless-testing):** logic 47/47,
  integration 71/71, bot playthrough 13/13 (both apple outcomes observed
  across runs), `--export-pack` Android `.pck` (195,136 bytes) boots
  300 frames from the pack with zero script errors.
- **Deferred explicitly:** TileMapLayer/Resource migration (verified
  code-drawn world + JSON retained), full SVG icon set replacing
  text-paired emoji (v0.7 art pass), on-device perf/store submission
  (needs desktop + phone; checklist in `src/README.md`).

---

## 24. v0.7 Skills Remake (implemented)

- **Unity-3D-Character-Controller transfers (GDScript ports, MIT clone in
  `tools/vendor/`, not copied code):** sprint with stamina + exhaustion
  lockout (Shift / full stick), sneak/crouch (C / low stick: 0.55× speed,
  habit awareness ×0.55, crouch pose), movement-state flags driving
  footstep pitch. Camera-limit concept was already implemented in v0.5.
- **Mobile-WuWa-Config transfer (concept only):** pause-menu Graphics
  quality presets — Performance (30fps, 0.5× juice, 0.8 mobile scale) /
  Balanced / Pretty — persisted in save. WuWa patcher/configs/CVars target
  a different game+engine and were not integrated or copied.
- **Art direction from user reference image:** deep-blue ribbon bow + hair
  streak on the boy; Valentine cover rebuilt supersampled at 2048px.
  AI image generation attempted 3× — Invalid credential in this
  environment every time; supersampled cover shipped instead (honest
  fallback, bundle updated).
- **Verification:** logic 47/47 · integration 74/74 (sneak/sprint/preset
  checks) · bot playthrough 13/13 · export-pack re-exported and re-bundled.

---

## 25. v0.8 Content Drop (implemented)

- **Worry Wisp** (7th habit, Zones 2–3): trembling wisp with spiral eyes and
  magnifying glass; mini-game **Reframe** — pick the grounded response to a
  catastrophising thought (6 authored scenarios). Damage 11, speed 112.
- **Observatory** (Zone 3, 6th enterable building): +2 Scriptures
  (Psalm 19:1, Proverbs 4:23) → **16 stands** total; castle gate still
  requires any 5.
- **Bot-report tuning applied:** slash range 58→66px (F5: slash-first
  window was ~0.1s at closing speed) and building-door interact radius
  50→58px (F2: shrine prompt masked the door at the threshold edge).
  Both remain candidates for confirmation in the human playtest.
- **Cover:** AI generation attempted 3× (Invalid credential in this
  environment); shipped cover is the 2048px supersampled render.
- **Verification:** logic 52/52 · integration 79/79 · bot 13/13 ·
  export-pack re-exported (198 KB .pck) and Valentine bundle re-zipped.

---

## 26. On-Device APK Build (implemented)

- **Toolchain assembled on the phone:** Ubuntu via proot-distro with
  OpenJDK 17.0.21 (host JDK 21 and glibc-loader JDK 17 both failed Android
  tooling), Godot 4.3 export templates installed into the container,
  Android SDK platform 34 + build-tools 34.0.0, licenses accepted.
- **Build route:** Godot prebuilt-template debug export (no Gradle):
  `--export-debug "Android"` splices the verified game data into the
  `android_debug.apk` template and signs with the debug keystore.
  Output: `downloads/HabitQuest-v0.8-debug.apk` (24,529,985 bytes);
  AndroidManifest.xml, classes.dex and arm64 `libgodot_android.so`
  verified in the archive; `apksigner verify` passes
  (CN=Android Debug certificate).
- **Turbulenz check:** `turbulenz/turbulenz_engine` is an MIT TypeScript
  HTML5 engine with no SKILL.md files; vendored for reference only, not
  integrated (different engine; skills CLI: no valid skills found).
- **Release AAB built (follow-up):** `HabitQuest-v0.8-release.aab`
  (23,107,035 bytes) via QEMU-emulated x86_64 `aapt2` (Maven and SDK
  aapt2 are x86_64-only; amd64 userspace libs installed via apt
  multiarch in proot, SDK `aapt2` wrapped through `qemu-x86_64`).
  `jarsigner -verify` passes. Upload-key-signed release APK also built
  (`downloads/HabitQuest-v0.8-release.apk`, 23,170,160 bytes,
  apksigner CN=Habit Quest).
- **Still pending:** on-device smoke test of the APK/AAB by a human,
  human closed playtest.
