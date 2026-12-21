"""Walk-forward backtest: model vs closing market, plus a betting simulation.

No lookahead: features for each game come from ``FeatureBuilder`` *before*
that game is folded in, and the logistic model is refit periodically using
only games already played.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..edge.signals import evaluate_moneyline
from ..market.odds import american_to_decimal, market_fair_probs
from ..model.features import FEATURE_NAMES, FeatureBuilder
from ..model.moneyline import LogisticModel
from ..ingest.espn import GameRecord


@dataclass
class BacktestConfig:
    """Tunables for one walk-forward run."""

    min_train_games: int = 300
    refit_every_days: int = 7
    min_edge: float = 0.03
    stake_mode: str = "flat"  # "flat" or "kelly"
    kelly_fraction: float = 0.25
    flat_stake: float = 10.0
    starting_bankroll: float = 1000.0
    devig: str = "multiplicative"
    elo_k: float = 28.0
    elo_home_advantage: float = 100.0
    ema_alpha: float = 0.12
    margin_cap: float | None = 18.0
    l2: float = 2.0
    calibrate: bool = True
    calibration_window: int = 1500
    calibration_min: int = 200
    eval_start: str | None = None  # ISO date; only score games on/after this day
    eval_end: str | None = None  # ISO date; only score games on/before this day


@dataclass
class BacktestResult:
    """Everything the report needs after a run."""

    games: pd.DataFrame
    predictions: pd.DataFrame
    bets: pd.DataFrame
    bankroll_path: list[float] = field(default_factory=list)
    config: BacktestConfig = field(default_factory=BacktestConfig)
    calibration: tuple[float, float] | None = None


def fit_platt(etas: list[float] | np.ndarray, outcomes: list[int] | np.ndarray) -> tuple[float, float]:
    """Fit a 1D logistic calibration ``p = sigmoid(a * eta + b)`` by Newton steps.

    Returns the identity ``(1, 0)`` when the sample has a single class.
    """
    x = np.asarray(etas, dtype=float)
    y = np.asarray(outcomes, dtype=float)
    if len(y) == 0 or y.min() == y.max():
        return 1.0, 0.0
    a, b = 1.0, 0.0
    l2 = 1e-3
    for _ in range(50):
        p = 1.0 / (1.0 + np.exp(-np.clip(a * x + b, -30, 30)))
        w = np.clip(p * (1.0 - p), 1e-9, None)
        grad = np.array([np.sum((y - p) * x) - l2 * a, np.sum(y - p)])
        hess = np.array(
            [[np.sum(w * x * x) + l2, np.sum(w * x)], [np.sum(w * x), np.sum(w)]]
        )
        try:
            step = np.linalg.solve(hess, grad)
        except np.linalg.LinAlgError:
            break
        a += float(step[0])
        b += float(step[1])
        if float(np.max(np.abs(step))) < 1e-9:
            break
    return a, b


def records_from_frame(frame: pd.DataFrame) -> list[GameRecord]:
    """Convert the stored games table into typed records, chronologically."""
    ordered = frame.sort_values(["date", "event_id"])
    records: list[GameRecord] = []
    for row in ordered.itertuples(index=False):
        records.append(
            GameRecord(
                event_id=str(row.event_id),
                date=str(row.date)[:10],
                season=str(row.season),
                home=str(row.home),
                away=str(row.away),
                home_score=int(row.home_score),
                away_score=int(row.away_score),
                home_win=int(row.home_win),
                home_ml=None if pd.isna(row.home_ml) else float(row.home_ml),
                away_ml=None if pd.isna(row.away_ml) else float(row.away_ml),
                provider=None if pd.isna(row.provider) else str(row.provider),
                details=None if pd.isna(row.details) else str(row.details),
            )
        )
    return records


def _log_loss(y: np.ndarray, p: np.ndarray) -> float:
    p = np.clip(p, 1e-9, 1.0 - 1e-9)
    return float(-np.mean(y * np.log(p) + (1.0 - y) * np.log(1.0 - p)))


def _brier(y: np.ndarray, p: np.ndarray) -> float:
    return float(np.mean((p - y) ** 2))


def _max_drawdown(path: list[float]) -> float:
    peak = -np.inf
    worst = 0.0
    for value in path:
        peak = max(peak, value)
        worst = max(worst, peak - value)
    return float(worst)


def _sigmoid(z: float) -> float:
    return float(1.0 / (1.0 + np.exp(-max(-30.0, min(30.0, z)))))


def run_backtest(
    games: pd.DataFrame,
    config: BacktestConfig | None = None,
    extra_features: pd.DataFrame | None = None,
) -> BacktestResult:
    """Run a chronological walk-forward backtest over the games table.

    ``extra_features`` optionally adds precomputed walk-forward columns
    (keyed by event_id) to the logistic feature vector, e.g. lineup strength.
    """
    config = config or BacktestConfig()
    records = records_from_frame(games)

    extra_cols: list[str] = []
    extra_lookup: dict[str, dict[str, float]] = {}
    if extra_features is not None and not extra_features.empty:
        extra_cols = [c for c in extra_features.columns if c != "event_id"]
        extra_lookup = extra_features.set_index("event_id")[extra_cols].to_dict("index")
    feature_names = FEATURE_NAMES + extra_cols

    builder = FeatureBuilder(
        elo_k=config.elo_k,
        elo_home_advantage=config.elo_home_advantage,
        ema_alpha=config.ema_alpha,
        margin_cap=config.margin_cap,
    )
    train_X: list[list[float]] = []
    train_y: list[int] = []
    predictions: list[dict] = []
    bets: list[dict] = []
    bankroll = config.starting_bankroll
    bankroll_path = [bankroll]
    platt: tuple[float, float] | None = None
    oof_eta: list[float] = []
    oof_y: list[int] = []

    model: LogisticModel | None = None
    next_refit = dt.date.min

    for game in records:
        day = dt.date.fromisoformat(game.date)
        features = builder.features_for(game)
        if extra_cols:
            values = extra_lookup.get(game.event_id, {})
            for name in extra_cols:
                features[name] = float(values.get(name, 0.0))
        row = np.array([[features[n] for n in feature_names]])
        in_eval = (
            (config.eval_start is None or day >= dt.date.fromisoformat(config.eval_start))
            and (config.eval_end is None or day <= dt.date.fromisoformat(config.eval_end))
        )

        if in_eval and model is not None and game.home_ml is not None and game.away_ml is not None:
            eta = float(model.decision_function(row)[0])
            p_raw = _sigmoid(eta)
            p_home = p_raw
            if config.calibrate and platt is not None:
                p_home = _sigmoid(platt[0] * eta + platt[1])
            home_dec = american_to_decimal(game.home_ml)
            away_dec = american_to_decimal(game.away_ml)
            fair_home, fair_away = market_fair_probs(home_dec, away_dec, config.devig)
            predictions.append(
                {
                    "event_id": game.event_id,
                    "date": game.date,
                    "season": game.season,
                    "home": game.home,
                    "away": game.away,
                    "home_win": game.home_win,
                    "model_p_home": p_home,
                    "model_p_home_raw": p_raw,
                    "market_p_home": fair_home,
                    "market_p_away": fair_away,
                    "home_ml": game.home_ml,
                    "away_ml": game.away_ml,
                }
            )
            oof_eta.append(eta)
            oof_y.append(game.home_win)

            opportunity = evaluate_moneyline(
                p_home, home_dec, away_dec, min_edge=config.min_edge, devig=config.devig
            )
            if opportunity is not None:
                if config.stake_mode == "kelly":
                    stake = config.kelly_fraction * opportunity.kelly * bankroll
                else:
                    stake = config.flat_stake
                stake = min(stake, bankroll)
                if stake > 0:
                    won = (
                        game.home_win == 1
                        if opportunity.side == "home"
                        else game.home_win == 0
                    )
                    profit = stake * (opportunity.price_decimal - 1.0) if won else -stake
                    bankroll += profit
                    bankroll_path.append(bankroll)
                    bets.append(
                        {
                            "event_id": game.event_id,
                            "date": game.date,
                            "season": game.season,
                            "game": f"{game.away} @ {game.home}",
                            "side": opportunity.side,
                            "team": game.home if opportunity.side == "home" else game.away,
                            "price": opportunity.price_decimal,
                            "model_prob": opportunity.model_prob,
                            "market_prob": opportunity.market_prob,
                            "edge": opportunity.edge,
                            "ev": opportunity.ev,
                            "stake": stake,
                            "won": int(won),
                            "profit": profit,
                            "bankroll": bankroll,
                        }
                    )

        # Fold the game into feature state only after predicting it.
        builder.update(game)
        train_X.append([features[n] for n in feature_names])
        train_y.append(game.home_win)

        if len(train_y) >= config.min_train_games and day >= next_refit:
            model = LogisticModel(l2=config.l2).fit(np.array(train_X), np.array(train_y))
            next_refit = day + dt.timedelta(days=config.refit_every_days)
            if config.calibrate and len(oof_y) >= config.calibration_min:
                window = slice(-config.calibration_window, None)
                platt = fit_platt(oof_eta[window], oof_y[window])

    return BacktestResult(
        games=games,
        predictions=pd.DataFrame(predictions),
        bets=pd.DataFrame(bets),
        bankroll_path=bankroll_path,
        config=config,
        calibration=platt,
    )


def summarize(result: BacktestResult) -> dict:
    """Headline metrics: model vs market skill and simulated betting returns."""
    preds = result.predictions
    summary: dict = {"n_games": int(len(preds))}
    if preds.empty:
        return summary

    y = preds["home_win"].to_numpy(dtype=float)
    model_p = preds["model_p_home"].to_numpy(dtype=float)
    market_p = preds["market_p_home"].to_numpy(dtype=float)

    summary.update(
        {
            "model_log_loss": _log_loss(y, model_p),
            "market_log_loss": _log_loss(y, market_p),
            "model_brier": _brier(y, model_p),
            "market_brier": _brier(y, market_p),
            "model_accuracy": float(np.mean((model_p > 0.5) == (y == 1))),
            "market_accuracy": float(np.mean((market_p > 0.5) == (y == 1))),
        }
    )
    if "model_p_home_raw" in preds:
        raw_p = preds["model_p_home_raw"].to_numpy(dtype=float)
        summary["raw_log_loss"] = _log_loss(y, raw_p)
        summary["raw_brier"] = _brier(y, raw_p)
    if result.calibration is not None:
        summary["calibration_a"] = result.calibration[0]
        summary["calibration_b"] = result.calibration[1]

    bets = result.bets
    if bets.empty:
        summary.update({"n_bets": 0})
        return summary

    staked = float(bets["stake"].sum())
    profit = float(bets["profit"].sum())
    summary.update(
        {
            "n_bets": int(len(bets)),
            "staked": staked,
            "profit": profit,
            "roi": profit / staked if staked else 0.0,
            "hit_rate": float(bets["won"].mean()),
            "avg_edge": float(bets["edge"].mean()),
            "avg_price": float(bets["price"].mean()),
            "final_bankroll": float(bets["bankroll"].iloc[-1]),
            "max_drawdown": _max_drawdown(result.bankroll_path),
        }
    )
    return summary


def calibration_table(predictions: pd.DataFrame, bins: int = 5) -> pd.DataFrame:
    """Model vs market calibration in equal-width probability bins."""
    if predictions.empty:
        return pd.DataFrame()
    frame = predictions.copy()
    frame["bin"] = pd.cut(
        frame["model_p_home"], bins=[i / bins for i in range(bins + 1)], include_lowest=True
    )
    grouped = frame.groupby("bin", observed=True).agg(
        n=("home_win", "size"),
        model_p=("model_p_home", "mean"),
        market_p=("market_p_home", "mean"),
        actual=("home_win", "mean"),
    )
    return grouped.reset_index(drop=True)


def format_report(result: BacktestResult) -> str:
    """Human-readable markdown report of one backtest run."""
    summary = summarize(result)
    lines = ["# NBA moneyline backtest", ""]
    if summary.get("n_games", 0) == 0:
        lines.append("No predictions were produced. Ingest more games first.")
        return "\n".join(lines)

    cfg = result.config
    lines += [
        f"Games evaluated: {summary['n_games']}",
        f"Refit every {cfg.refit_every_days} days, min train {cfg.min_train_games} games, "
        f"de-vig {cfg.devig}",
        "",
        "## Skill vs closing market",
        "",
        "| metric | model | market | better |",
        "|---|---|---|---|",
        f"| log loss | {summary['model_log_loss']:.4f} | {summary['market_log_loss']:.4f} | "
        f"{'model' if summary['model_log_loss'] < summary['market_log_loss'] else 'market'} |",
        *(
            [f"| log loss (uncalibrated) | {summary['raw_log_loss']:.4f} | - | - |"]
            if "raw_log_loss" in summary
            else []
        ),
        f"| Brier | {summary['model_brier']:.4f} | {summary['market_brier']:.4f} | "
        f"{'model' if summary['model_brier'] < summary['market_brier'] else 'market'} |",
        f"| accuracy | {summary['model_accuracy']:.3f} | {summary['market_accuracy']:.3f} | |",
        "",
    ]

    cal = calibration_table(result.predictions)
    if not cal.empty:
        lines += ["## Calibration (model probability bins)", ""]
        lines += ["| n | model p | market p | actual |", "|---|---|---|---|"]
        for row in cal.itertuples(index=False):
            lines.append(
                f"| {row.n} | {row.model_p:.3f} | {row.market_p:.3f} | {row.actual:.3f} |"
            )
        lines.append("")

    if summary.get("n_bets", 0) == 0:
        lines.append(
            f"No bets cleared the {cfg.min_edge:.1%} edge threshold."
        )
    else:
        lines += [
            f"## Betting simulation ({cfg.stake_mode} staking, min edge {cfg.min_edge:.1%})",
            "",
            f"Bets: {summary['n_bets']} · staked: {summary['staked']:.0f} · "
            f"profit: {summary['profit']:+.0f} · ROI: {summary['roi']:+.1%}",
            f"Hit rate: {summary['hit_rate']:.1%} · avg edge: {summary['avg_edge']:.1%} · "
            f"avg price: {summary['avg_price']:.2f} · final bankroll: "
            f"{summary['final_bankroll']:.0f} · max drawdown: {summary['max_drawdown']:.0f}",
        ]
    return "\n".join(lines)
