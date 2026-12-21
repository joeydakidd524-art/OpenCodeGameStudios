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


def fit_final(
    games: pd.DataFrame, config: BacktestConfig | None = None
) -> tuple[LogisticModel, FeatureBuilder]:
    """Replay all games and fit one model on the complete history.

    State and weights reflect everything known up to and including the last
    stored game, which is what the app needs to price *upcoming* games.
    """
    config = config or BacktestConfig()
    builder = FeatureBuilder(
        elo_k=config.elo_k,
        elo_home_advantage=config.elo_home_advantage,
        ema_alpha=config.ema_alpha,
        margin_cap=config.margin_cap,
    )
    rows: list[list[float]] = []
    outcomes: list[int] = []
    for game in records_from_frame(games):
        features = builder.features_for(game)
        rows.append([features[name] for name in FEATURE_NAMES])
        outcomes.append(game.home_win)
        builder.update(game)
    model = LogisticModel(l2=config.l2).fit(np.array(rows), np.array(outcomes))
    return model, builder


def player_shares(
    players: pd.DataFrame, games: pd.DataFrame, alpha: float = 0.10, limit: int = 14
) -> dict[str, list[dict]]:
    """Latest minutes-share EMA per player, grouped by (last) team.

    The app combines this with live injury reports to project a team's
    expected starters and bench for tonight.
    """
    from .model.lineup import MinutesShareEMA

    merged = players.merge(games[["event_id", "date"]], on="event_id", how="left")
    merged = merged.sort_values(["date", "event_id"])
    totals = merged.groupby(["event_id", "team"])["minutes"].transform("sum")
    merged["share"] = merged["minutes"] / totals.replace(0, pd.NA)
    ema = MinutesShareEMA(alpha=alpha)
    names: dict[str, str] = {}
    for row in merged.itertuples(index=False):
        if pd.isna(row.share):
            continue
        ema.update(row.player_id, row.team, float(row.share))
        names[row.player_id] = row.player_name
    by_team: dict[str, list[dict]] = {}
    for player_id, team in ema.last_team.items():
        by_team.setdefault(team, []).append(
            {"name": names.get(player_id, player_id), "share": round(max(0.0, ema.get(player_id)), 4)}
        )
    for team in by_team:
        by_team[team].sort(key=lambda p: -p["share"])
        del by_team[team][limit:]
    return by_team


def snapshot(
    games: pd.DataFrame,
    backtest: dict | None = None,
    calibration: tuple[float, float] | None = None,
    config: BacktestConfig | None = None,
    players: pd.DataFrame | None = None,
) -> dict:
    """Full JSON-serializable snapshot consumed by the mobile app."""
    model, builder = fit_final(games, config)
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
            "calibration": (
                {"a": float(calibration[0]), "b": float(calibration[1])}
                if calibration is not None
                else None
            ),
        },
        "state": {
            "elo": {team: float(r) for team, r in builder.elo.ratings.items()},
            "net": dict(builder.net.values),
            "win_pct": dict(builder.win_pct.values),
            "last_date": {team: day.isoformat() for team, day in builder.last_date.items()},
            "h2h": h2h,
            "players": (
                player_shares(players, games)
                if players is not None and not players.empty
                else {}
            ),
        },
        "home_advantage_elo": float(builder.elo.home_advantage),
        "backtest": backtest or {},
    }


def export_model_json(
    games: pd.DataFrame,
    out_path: Path,
    config: BacktestConfig | None = None,
    include_backtest: bool = True,
    players: pd.DataFrame | None = None,
) -> dict:
    """Write the snapshot to ``out_path``; returns it."""
    config = config or BacktestConfig(calibrate=True)
    backtest_summary: dict = {}
    calibration: tuple[float, float] | None = None
    if include_backtest:
        result = run_backtest(games, config)
        backtest_summary = summarize(result)
        calibration = result.calibration
    payload = snapshot(games, backtest_summary, calibration, config, players)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    return payload
