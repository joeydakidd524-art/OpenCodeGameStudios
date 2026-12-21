"""Turning model probabilities and market prices into bet opportunities."""

from __future__ import annotations

from dataclasses import dataclass

from ..market.odds import (
    edge as prob_edge,
    expected_value,
    kelly_fraction,
    market_fair_probs,
)


@dataclass(frozen=True)
class BetOpportunity:
    """One side of a moneyline with positive edge over the fair market line."""

    side: str  # "home" or "away"
    model_prob: float
    market_prob: float  # de-vigged fair probability
    price_decimal: float
    edge: float  # model_prob - market_prob
    ev: float  # expected profit per unit staked at the real price
    kelly: float  # full-Kelly fraction of bankroll


def evaluate_moneyline(
    model_p_home: float,
    home_decimal: float,
    away_decimal: float,
    min_edge: float = 0.02,
    devig: str = "multiplicative",
) -> BetOpportunity | None:
    """Pick the best side of a two-way moneyline when its edge clears ``min_edge``."""
    p_home, p_away = market_fair_probs(home_decimal, away_decimal, method=devig)
    model_p_home = min(max(model_p_home, 1e-6), 1.0 - 1e-6)

    candidates = [
        BetOpportunity(
            side="home",
            model_prob=model_p_home,
            market_prob=p_home,
            price_decimal=home_decimal,
            edge=prob_edge(model_p_home, p_home),
            ev=expected_value(model_p_home, home_decimal),
            kelly=kelly_fraction(model_p_home, home_decimal),
        ),
        BetOpportunity(
            side="away",
            model_prob=1.0 - model_p_home,
            market_prob=p_away,
            price_decimal=away_decimal,
            edge=prob_edge(1.0 - model_p_home, p_away),
            ev=expected_value(1.0 - model_p_home, away_decimal),
            kelly=kelly_fraction(1.0 - model_p_home, away_decimal),
        ),
    ]
    best = max(candidates, key=lambda c: c.edge)
    if best.edge < min_edge or best.ev <= 0.0:
        return None
    return best
