"""Odds math: conversions, de-vig methods, EV and Kelly."""

import unittest

from nba_edge.market.odds import (
    DEVIG_METHODS,
    american_to_decimal,
    american_to_prob,
    decimal_to_american,
    devig_two_way,
    expected_value,
    kelly_fraction,
    market_fair_probs,
)


class ConversionTests(unittest.TestCase):
    def test_american_to_decimal(self):
        self.assertAlmostEqual(american_to_decimal(+100), 2.0)
        self.assertAlmostEqual(american_to_decimal(-100), 2.0)
        self.assertAlmostEqual(american_to_decimal(+150), 2.5)
        self.assertAlmostEqual(american_to_decimal(-200), 1.5)
        self.assertAlmostEqual(american_to_decimal(+139), 2.39)

    def test_decimal_to_american_roundtrip(self):
        for american in (-400, -165, -110, +100, +139, +250):
            decimal = american_to_decimal(american)
            self.assertAlmostEqual(decimal_to_american(decimal), american, places=6)

    def test_zero_american_rejected(self):
        with self.assertRaises(ValueError):
            american_to_decimal(0)

    def test_implied_prob(self):
        self.assertAlmostEqual(american_to_prob(-110), 110 / 210)


class DevigTests(unittest.TestCase):
    HOME = 1 / american_to_decimal(-165)
    AWAY = 1 / american_to_decimal(+139)

    def test_all_methods_sum_to_one_and_keep_favorite(self):
        for method in DEVIG_METHODS:
            home, away = devig_two_way(self.HOME, self.AWAY, method=method)
            self.assertAlmostEqual(home + away, 1.0, places=9, msg=method)
            self.assertGreater(home, away, msg=method)
            self.assertGreater(home, 0.5, msg=method)  # favorite stays above a coin flip
            self.assertLess(home, self.HOME, msg=method)  # vig removed lowers both raw probs

    def test_coinflip_market_is_symmetric(self):
        for method in DEVIG_METHODS:
            home, away = devig_two_way(0.52, 0.52, method=method)
            self.assertAlmostEqual(home, 0.5, places=6, msg=method)
            self.assertAlmostEqual(away, 0.5, places=6, msg=method)

    def test_multiplicative_proportional(self):
        home, away = devig_two_way(self.HOME, self.AWAY, method="multiplicative")
        self.assertAlmostEqual(home / away, self.HOME / self.AWAY)

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            devig_two_way(1.2, 0.4)
        with self.assertRaises(ValueError):
            devig_two_way(0.5, 0.5, method="magic")

    def test_market_fair_probs_from_decimal(self):
        home, away = market_fair_probs(1.606, 2.39)
        self.assertAlmostEqual(home + away, 1.0, places=9)


class StakeTests(unittest.TestCase):
    def test_ev_zero_at_fair_price(self):
        self.assertAlmostEqual(expected_value(0.5, 2.0), 0.0)

    def test_ev_positive_with_edge(self):
        self.assertGreater(expected_value(0.55, 2.0), 0.0)
        self.assertLess(expected_value(0.45, 2.0), 0.0)

    def test_kelly_zero_without_edge(self):
        self.assertEqual(kelly_fraction(0.5, 2.0), 0.0)
        self.assertEqual(kelly_fraction(0.4, 2.0), 0.0)

    def test_kelly_positive_with_edge(self):
        fraction = kelly_fraction(0.55, 2.0)
        self.assertAlmostEqual(fraction, 0.1)


if __name__ == "__main__":
    unittest.main()
