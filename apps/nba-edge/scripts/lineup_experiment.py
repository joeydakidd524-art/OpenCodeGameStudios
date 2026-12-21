"""Compare the walk-forward backtest with and without lineup strength.

Run from apps/nba-edge after `python3 -m nba_edge fetch-players`:

    python3 scripts/lineup_experiment.py [--ridge 50] [--refit 300] [--alpha 0.10]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nba_edge.backtest.run import BacktestConfig, run_backtest, summarize  # noqa: E402
from nba_edge.config import GAMES_CSV, PLAYERS_CSV  # noqa: E402
from nba_edge.ingest.store import load_games, load_players  # noqa: E402
from nba_edge.model.lineup import build_lineup_features  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ridge", type=float, default=50.0)
    parser.add_argument("--refit", type=int, default=300)
    parser.add_argument("--alpha", type=float, default=0.10)
    parser.add_argument("--start", type=str, default=None)
    parser.add_argument("--end", type=str, default=None)
    args = parser.parse_args()

    games = load_games(GAMES_CSV)
    players = load_players(PLAYERS_CSV)
    if games.empty or players.empty:
        print("Need games and player boxscores first (fetch + fetch-players).")
        return 1

    config = BacktestConfig(eval_start=args.start, eval_end=args.end)
    lineup = build_lineup_features(
        games, players, ridge=args.ridge, refit_every=args.refit, ema_alpha=args.alpha
    )
    base = summarize(run_backtest(games, config))
    enhanced = summarize(run_backtest(games, config, extra_features=lineup))

    print(f"games evaluated: {base['n_games']} · market log loss: {base['market_log_loss']:.4f}")
    for label, summary in (("baseline", base), ("with lineup", enhanced)):
        print(
            f"{label:12s} log loss {summary['model_log_loss']:.4f} · "
            f"Brier {summary['model_brier']:.4f} · "
            f"accuracy {summary['model_accuracy']:.3f}"
        )
    delta = enhanced["model_log_loss"] - base["model_log_loss"]
    print(f"lineup improvement: {-delta:+.4f} log loss ({'better' if delta < 0 else 'worse'})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
