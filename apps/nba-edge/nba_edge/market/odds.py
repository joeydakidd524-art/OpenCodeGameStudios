"""Odds mathematics: conversions, de-vigging, expected value and Kelly staking.

All probabilities are the *fair* (de-vigged) probabilities unless noted.
Prices are decimal odds (payout multiplier including stake) internally;
American moneylines are only used at the API boundary.
"""

from __future__ import annotations

import math

DEVIG_METHODS = ("multiplicative", "additive", "power", "shin")


def american_to_decimal(american: float) -> float:
    """Convert an American moneyline (e.g. -165, +139) to decimal odds."""
    if american == 0:
        raise ValueError("American odds cannot be zero")
    if american > 0:
        return 1.0 + american / 100.0
    return 1.0 + 100.0 / (-american)


def decimal_to_american(decimal: float) -> float:
    """Convert decimal odds back to an American moneyline."""
    if decimal <= 1.0:
        raise ValueError(f"Decimal odds must exceed 1.0, got {decimal}")
    if decimal >= 2.0:
        return (decimal - 1.0) * 100.0
    return -100.0 / (decimal - 1.0)


def american_to_prob(american: float) -> float:
    """Raw (vig-included) implied probability of an American moneyline."""
    return 1.0 / american_to_decimal(american)


def prob_to_decimal(prob: float) -> float:
    """Fair decimal odds for a probability (no vig)."""
    if not 0.0 < prob <= 1.0:
        raise ValueError(f"Probability must be in (0, 1], got {prob}")
    return 1.0 / prob


def _devig_power(p_home: float, p_away: float) -> tuple[float, float]:
    """Power method: find k with p_home^k + p_away^k = 1 by bisection."""
    low, high = 1.0, 4.0

    def total(k: float) -> float:
        return p_home**k + p_away**k

    if total(low) <= 1.0:
        return p_home, p_away
    if total(high) >= 1.0:
        return p_home / (p_home + p_away), p_away / (p_home + p_away)
    for _ in range(100):
        mid = (low + high) / 2.0
        if total(mid) > 1.0:
            low = mid
        else:
            high = mid
    k = (low + high) / 2.0
    return p_home**k, p_away**k


def _devig_shin(p_home: float, p_away: float) -> tuple[float, float]:
    """Shin model de-vig with bisection on the insider proportion z."""
    booksum = p_home + p_away

    def probs(z: float) -> tuple[float, float]:
        denom = 2.0 * (1.0 - z)
        ph = (math.sqrt(z * z + 4.0 * (1.0 - z) * p_home * p_home / booksum) - z) / denom
        pa = (math.sqrt(z * z + 4.0 * (1.0 - z) * p_away * p_away / booksum) - z) / denom
        return ph, pa

    def excess(z: float) -> float:
        ph, pa = probs(z)
        return ph + pa - 1.0

    low, high = 0.0, 0.5
    if excess(low) <= 0.0:
        return probs(0.0)
    if excess(high) >= 0.0:
        return p_home / booksum, p_away / booksum
    for _ in range(100):
        mid = (low + high) / 2.0
        if excess(mid) > 0.0:
            low = mid
        else:
            high = mid
    return probs((low + high) / 2.0)


def devig_two_way(
    p_home: float, p_away: float, method: str = "multiplicative"
) -> tuple[float, float]:
    """Remove the bookmaker vig from a two-way market.

    ``p_home``/``p_away`` are raw implied probabilities (each 1/decimal odds).
    Returns fair probabilities that sum to one.
    """
    for p in (p_home, p_away):
        if not 0.0 < p < 1.0:
            raise ValueError(f"Raw implied probability must be in (0, 1), got {p}")
    if method == "multiplicative":
        total = p_home + p_away
        return p_home / total, p_away / total
    if method == "additive":
        excess = p_home + p_away - 1.0
        return p_home - excess / 2.0, p_away - excess / 2.0
    if method == "power":
        return _devig_power(p_home, p_away)
    if method == "shin":
        return _devig_shin(p_home, p_away)
    raise ValueError(f"Unknown de-vig method {method!r}; expected one of {DEVIG_METHODS}")


def market_fair_probs(
    home_decimal: float, away_decimal: float, method: str = "multiplicative"
) -> tuple[float, float]:
    """Fair home/away win probabilities from a two-way moneyline market."""
    return devig_two_way(1.0 / home_decimal, 1.0 / away_decimal, method=method)


def expected_value(prob: float, decimal_odds: float) -> float:
    """Expected profit per unit staked at ``decimal_odds`` with true ``prob``."""
    return prob * (decimal_odds - 1.0) - (1.0 - prob)


def kelly_fraction(prob: float, decimal_odds: float) -> float:
    """Full-Kelly stake fraction of bankroll (never negative)."""
    b = decimal_odds - 1.0
    if b <= 0.0:
        return 0.0
    return max(0.0, (prob * decimal_odds - 1.0) / b)


def edge(model_prob: float, market_prob: float) -> float:
    """Model probability minus fair market probability."""
    return model_prob - market_prob
