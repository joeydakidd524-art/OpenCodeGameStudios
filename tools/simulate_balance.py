#!/usr/bin/env python3
"""Monte-Carlo balance simulation / self-playtest-by-numbers (repo root).

Models a typical player: per-encounter give-in chance, per-tier solve success
probabilities, streak multiplier, scripture stacking, zone tier weights.
Estimates encounters + minutes to each HBP gate. Assumption-driven QA aid —
tune the constants by editing this file, then re-run after balance changes.

Run: python3 tools/simulate_balance.py
"""

import json
import random
import statistics
from pathlib import Path

BAL = json.loads(Path("src/data/balance_v0.1.json").read_text())
GATES = [("Zone 2 (Wisdom Quarter)", BAL["gates"]["zone2_hbp"]),
         ("Zone 3 (Castle Hill)", BAL["gates"]["zone3_hbp"]),
         ("Castle (350 HBP total)", BAL["gates"]["castle_hbp"])]

# Player model assumptions
GIVEIN_P = 0.08                     # chooses GIVE IN
SOLVE_P = {1: 0.88, 2: 0.72, 3: 0.58}  # success given SOLVE, by tier
TIER_WEIGHTS = {1: (0.70, 0.30, 0.0), 2: (0.40, 0.35, 0.25), 3: (0.0, 0.40, 0.60)}
SEC_PER_ENCOUNTER = (55, 75)        # travel + panel, optimistic/pessimistic
SCRIPTURE_EVERY = 6                 # encounters per scripture found (exploring)


def tier_for_zone(zone: int, rng: random.Random) -> int:
    r = rng.random()
    w = TIER_WEIGHTS[zone]
    if r < w[0]:
        return 1
    if r < w[0] + w[1]:
        return 2
    return 3


def run_once(rng: random.Random, max_encounters: int = 400) -> dict:
    base = BAL["scoring"]["base_hbp"]
    step = BAL["scoring"]["streak_step"]
    cap = BAL["scoring"]["streak_cap"]
    scr_pct = BAL["scoring"]["scripture_hbp_bonus_pct"]
    hbp = streak = scriptures = 0
    diff_mult = {1: 1.0, 2: 1.5, 3: 2.0}
    reached = {}
    for enc in range(1, max_encounters + 1):
        if enc % SCRIPTURE_EVERY == 0:
            scriptures += 1
        zone = 1 if hbp < GATES[0][1] else (2 if hbp < GATES[1][1] else 3)
        tier = tier_for_zone(zone, rng)
        if rng.random() < GIVEIN_P:
            streak = 0
        elif rng.random() < SOLVE_P[tier]:
            streak += 1
            mult = min(1.0 + step * streak, cap) * (1.0 + scr_pct * scriptures)
            hbp += round(base * diff_mult[tier] * mult)
        else:
            streak = max(0, streak - 2)
        for name, need in GATES:
            if name not in reached and hbp >= need:
                reached[name] = enc
        if len(reached) == len(GATES):
            break
    return reached


def main() -> None:
    rng = random.Random(42)
    results = {name: [] for name, _ in GATES}
    for _ in range(4000):
        r = run_once(rng)
        for name, _ in GATES:
            if name in r:
                results[name].append(r[name])
    print("Balance simulation — 4000 simulated runs (seed 42)")
    print(f"Assumptions: give-in {GIVEIN_P:.0%}, solve success T1/T2/T3 "
          f"{SOLVE_P[1]:.0%}/{SOLVE_P[2]:.0%}/{SOLVE_P[3]:.0%}, "
          f"scripture every {SCRIPTURE_EVERY} encounters")
    print()
    for name, _ in GATES:
        vals = sorted(results[name])
        if not vals:
            print(f"{name}: never reached")
            continue
        med = statistics.median(vals)
        p25 = vals[len(vals) // 4]
        p75 = vals[(3 * len(vals)) // 4]
        mins = [f"{med * s / 60:.1f} min" for s in SEC_PER_ENCOUNTER]
        print(f"{name}: median {int(med)} encounters (p25 {p25} / p75 {p75}) "
              f"≈ {mins[0]} @55s or {mins[1]} @75s per encounter")
    print("\nDesign targets: Zone2 ~5–8 min · Zone3 ~12–18 min · full castle ~25–40 min")


if __name__ == "__main__":
    main()
