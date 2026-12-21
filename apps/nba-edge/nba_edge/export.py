"""Export the trained model + feature state as JSON for the mobile app.

The web app re-implements :class:`FeatureBuilder` and the logistic inference in
JavaScript; this module guarantees both sides see the same numbers by shipping
the exact weights, scaler and post-history state as data.
"""

from __future__ import annotations

import datetime as dt
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from .backtest.run import BacktestConfig, records_from_frame, run_backtest, summarize
from .model.features import FEATURE_NAMES, FeatureBuilder
from .model.moneyline import LogisticModel


def builder_from_snapshot(snapshot: dict) -> FeatureBuilder:
    """Rebuild ``FeatureBuilder`` state from an exported snapshot.

    Used by the JS/Python parity test so both sides start from identical state.
    """
    builder = FeatureBuilder()
    builder.elo.home_advantage = float(
        snapshot.get("home_advantage_elo", builder.elo.home_advantage)
    )
    builder.elo.ratings = {t: float(r) for t, r in snapshot["state"]["elo"].items()}
    builder.net.values = {t: float(v) for t, v in snapshot["state"]["net"].items()}
    builder.win_pct.values = {t: float(v) for t, v in snapshot["state"]["win_pct"].items()}
    builder.last_date = {
        t: dt.date.fromisoformat(d) for t, d in snapshot["state"]["last_date"].items()
    }
    builder.h2h = defaultdict(int)
    for key, wins in snapshot["state"]["h2h"].items():
        home, away = key.split("|")
        builder.h2h[(home, away)] = int(wins)
    return builder


def model_from_snapshot(snapshot: dict) -> LogisticModel:
    """Rebuild a fitted ``LogisticModel`` from an exported snapshot."""
    model = LogisticModel()
    model.mean_ = np.array(snapshot["model"]["mean"], dtype=float)
    model.std_ = np.array(snapshot["model"]["std"], dtype=float)
    model.coef_ = np.array(snapshot["model"]["coef"], dtype=float)
    model.intercept_ = float(snapshot["model"]["intercept"])
    return model


def fit_final(games: pd.DataFrame) -> tuple[LogisticModel, FeatureBuilder]:
    """Replay all games and fit one model on the complete history.

    State and weights reflect everything known up to and including the last
    stored game, which is what the app needs to price *upcoming* games.
    """
    builder = FeatureBuilder()
    rows: list[list[float]] = []
    outcomes: list[int] = []
    for game in records_from_frame(games):
        features = builder.features_for(game)
        rows.append([features[name] for name in FEATURE_NAMES])
        outcomes.append(game.home_win)
        builder.update(game)
    model = LogisticModel(l2=1.0).fit(np.array(rows), np.array(outcomes))
    return model, builder


def snapshot(games: pd.DataFrame, backtest: dict | None = None) -> dict:
    """Full JSON-serializable snapshot consumed by the mobile app."""
    model, builder = fit_final(games)
    assert model.coef_ is not None and model.mean_ is not None and model.std_ is not None
    h2h = {f"{home}|{away}": int(wins) for (home, away), wins in builder.h2h.items()}
    return {
        "generated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "features": FEATURE_NAMES,
        "model": {
            "mean": [float(v) for v in model.mean_],
            "std": [float(v) for v in model.std_],
            "coef": [float(v) for v in model.coef_],
            "intercept": float(model.intercept_),
        },
        "state": {
            "elo": {team: float(r) for team, r in builder.elo.ratings.items()},
            "net": dict(builder.net.values),
            "win_pct": dict(builder.win_pct.values),
            "last_date": {team: day.isoformat() for team, day in builder.last_date.items()},
            "h2h": h2h,
        },
        "home_advantage_elo": float(builder.elo.home_advantage),
        "backtest": backtest or {},
    }


def export_model_json(
    games: pd.DataFrame,
    out_path: Path,
    config: BacktestConfig | None = None,
    include_backtest: bool = True,
) -> dict:
    """Write the snapshot to ``out_path``; returns it."""
    backtest_summary: dict = {}
    if include_backtest:
        result = run_backtest(games, config or BacktestConfig())
        backtest_summary = summarize(result)
    payload = snapshot(games, backtest_summary)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    return payload
