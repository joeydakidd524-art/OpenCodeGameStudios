"""Hyperparameter sweep for the walk-forward backtest."""

from __future__ import annotations

from dataclasses import replace
from itertools import product

import pandas as pd

from .backtest.run import BacktestConfig, run_backtest, summarize

DEFAULT_GRID: dict[str, list] = {
    "elo_k": [14.0, 20.0, 28.0],
    "ema_alpha": [0.03, 0.06, 0.12],
    "l2": [0.5, 1.0, 2.0],
    "margin_cap": [None, 18.0],
}


def sweep(
    games: pd.DataFrame,
    grid: dict[str, list] | None = None,
    base: BacktestConfig | None = None,
) -> pd.DataFrame:
    """Evaluate every grid combination and rank by walk-forward log loss."""
    grid = grid or DEFAULT_GRID
    base = base or BacktestConfig()
    names = list(grid)
    rows = []
    for combo in product(*(grid[n] for n in names)):
        params = dict(zip(names, combo))
        summary = summarize(run_backtest(games, replace(base, **params)))
        rows.append(
            {
                **params,
                "log_loss": summary.get("model_log_loss"),
                "market_log_loss": summary.get("market_log_loss"),
                "brier": summary.get("model_brier"),
            }
        )
    return pd.DataFrame(rows).sort_values("log_loss").reset_index(drop=True)
