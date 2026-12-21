"""Odds math: conversions, de-vigging, EV and Kelly staking."""

from .odds import (
    DEVIG_METHODS,
    american_to_decimal,
    american_to_prob,
    decimal_to_american,
    devig_two_way,
    edge,
    expected_value,
    kelly_fraction,
    market_fair_probs,
    prob_to_decimal,
)

__all__ = [
    "DEVIG_METHODS",
    "american_to_decimal",
    "american_to_prob",
    "decimal_to_american",
    "devig_two_way",
    "edge",
    "expected_value",
    "kelly_fraction",
    "market_fair_probs",
    "prob_to_decimal",
]
