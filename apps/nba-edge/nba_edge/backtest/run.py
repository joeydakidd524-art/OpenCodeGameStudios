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


@dataclass
class BacktestResult:
    """Everything the report needs after a run."""

    games: pd.DataFrame
    predictions: pd.DataFrame
    bets: pd.DataFrame
    bankroll_path: list[float] = field(default_factory=list)
    config: BacktestConfig = field(default_factory=BacktestConfig)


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


def run_backtest(games: pd.DataFrame, config: BacktestConfig | None = None) -> BacktestResult:
    """Run a chronological walk-forward backtest over the games table."""
    config = config or BacktestConfig()
    records = records_from_frame(games)

    builder = FeatureBuilder()
    train_X: list[list[float]] = []
    train_y: list[int] = []
    predictions: list[dict] = []
    bets: list[dict] = []
    bankroll = config.starting_bankroll
    bankroll_path = [bankroll]

    model: LogisticModel | None = None
    next_refit = dt.date.min

    for game in records:
        day = dt.date.fromisoformat(game.date)
        features = builder.features_for(game)

        if model is not None and game.home_ml is not None and game.away_ml is not None:
            p_home = float(model.predict_proba(np.array([[features[n] for n in FEATURE_NAMES]]))[0])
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
                    "market_p_home": fair_home,
                    "market_p_away": fair_away,
                    "home_ml": game.home_ml,
                    "away_ml": game.away_ml,
                }
            )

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
        train_X.append([features[n] for n in FEATURE_NAMES])
        train_y.append(game.home_win)

        if len(train_y) >= config.min_train_games and day >= next_refit:
            model = LogisticModel(l2=1.0).fit(np.array(train_X), np.array(train_y))
            next_refit = day + dt.timedelta(days=config.refit_every_days)

    return BacktestResult(
        games=games,
        predictions=pd.DataFrame(predictions),
        bets=pd.DataFrame(bets),
        bankroll_path=bankroll_path,
        config=config,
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
