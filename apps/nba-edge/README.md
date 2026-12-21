# nba-edge

NBA moneyline edge finder: free data ingest, a walk-forward team-strength model,
market de-vig comparison, and a no-lookahead backtest with betting simulation.

Built for the BallyBet-style two-way NBA moneyline market, but the odds layer is
plugged in from any source that exposes American moneylines. Live ingest uses
ESPN's free public endpoints (closing lines are typically DraftKings); BallyBet's
own prices can be compared by entering them wherever a moneyline pair is stored.

## How the edge is computed

1. **Market fair probability** – raw implied probabilities from both moneylines
   are de-vigged (multiplicative, additive, power or Shin method).
2. **Model probability** – margin-based Elo ratings plus EMA net rating, win
   percentage, rest/back-to-back and head-to-head features feed an L2-regularized
   logistic regression, refit weekly on only games already played.
3. **Edge** – `model_p - market_p` per side. A bet is emitted when the edge
   clears a threshold *and* the expected value at the real price is positive.
4. **Stake** – flat, or fractional Kelly of the current bankroll.

## Data sources (all free, no API keys)

| Data | Endpoint |
|---|---|
| Schedule, teams, scores | `site.api.espn.com/.../nba/scoreboard?dates=YYYYMMDD` |
| Closing moneylines | `sports.core.api.espn.com/.../events/{id}/competitions/{id}/odds` |

Every response is cached under `data/cache/`, so re-runs are offline and free.

## Usage

```bash
cd apps/nba-edge

# Download games + closing moneylines (idempotent; cached)
python3 -m nba_edge fetch --start 2024-10-01 --end 2025-06-30 --workers 8

# Download per-player boxscores (needed for the lineup-aware model)
python3 -m nba_edge fetch-players --workers 10

# Does lineup strength add information over team ratings?
python3 scripts/lineup_experiment.py --ridge 50 --refit 300

# Backtest: model vs closing market + betting simulation
python3 -m nba_edge backtest --start 2024-10-01 --end 2025-06-30 \
  --min-edge 0.03 --stake kelly --fraction 0.25 --devig multiplicative

# Grid-search hyperparameters by walk-forward log loss (scored on the window,
# trained on all prior history)
python3 -m nba_edge tune --start 2025-10-01 --end 2026-06-30

# Export the model snapshot used by the Android board
python3 -m nba_edge export --out ../../mobile/nba-edge-board/www/data/model.json

# Record today's injuries and lines (run daily; scheduled every 3h in this project)
python3 -m nba_edge snapshot

# Tests
python3 -m unittest discover -s tests -t .
```

Only `numpy` and `pandas` are required (both preinstalled in this environment).

## Reading the backtest report

- **log loss / Brier** – proper scoring rules. Lower is better; compare the model
  rows against the market rows. A model that cannot beat the closing line on
  these metrics has no moneyline edge, whatever the simulated ROI says.
- **calibration table** – model probability vs market probability vs actual win
  rate per bin. Model p should sit close to actual.
- **betting simulation** – ROI on bets that cleared the edge threshold. Treat
  small samples (< 500 bets) as noise, and prefer Kelly over flat stakes only
  after the model beats the market on log loss.

## Honest limitations

- Closing moneylines only: no opening lines, so no beat-close/CLV measurement yet.
- No injury, lineup or travel adjustments in v1 (rest and back-to-back only).
- The market line is a strong baseline; beating it consistently is genuinely hard.
- Betting involves risk of loss. This is a research tool, not financial advice.

## Findings

- Tuning Elo/EMA/margin-cap and adding Platt calibration improved validation log
  loss from ~0.622 to ~0.609 (market ~0.577).
- Player lineup strength (ridge APM on minutes shares, 72k player-games) did
  **not** improve walk-forward log loss over team ratings alone (0.6196 baseline
  vs 0.6200-0.6203 across ridge/EMA settings). Game-granularity APM is noisy and
  team margin already captures much of roster quality; the missing signal is
  availability (injuries), which needs forward-recorded snapshots to validate.
