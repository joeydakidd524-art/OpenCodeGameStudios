"""Bet opportunity selection."""

import unittest

from nba_edge.edge.signals import evaluate_moneyline


class SignalTests(unittest.TestCase):
    def test_positive_edge_home(self):
        # Both sides at even money: fair market 0.5. Model says home 60%.
        bet = evaluate_moneyline(0.60, 2.0, 2.0, min_edge=0.02)
        self.assertIsNotNone(bet)
        self.assertEqual(bet.side, "home")
        self.assertAlmostEqual(bet.edge, 0.10, places=6)
        self.assertGreater(bet.ev, 0.0)
        self.assertGreater(bet.kelly, 0.0)

    def test_positive_edge_away(self):
        bet = evaluate_moneyline(0.40, 2.0, 2.0, min_edge=0.02)
        self.assertIsNotNone(bet)
        self.assertEqual(bet.side, "away")
        self.assertAlmostEqual(bet.edge, 0.10, places=6)

    def test_no_edge_no_bet(self):
        self.assertIsNone(evaluate_moneyline(0.50, 2.0, 2.0, min_edge=0.02))

    def test_threshold_filters_small_edges(self):
        self.assertIsNone(evaluate_moneyline(0.52, 2.0, 2.0, min_edge=0.05))
        self.assertIsNotNone(evaluate_moneyline(0.52, 2.0, 2.0, min_edge=0.01))

    def test_any_returned_bet_has_positive_ev(self):
        for model_p in (0.3, 0.5, 0.7):
            for home, away in ((1.5, 3.0), (2.0, 2.0), (1.6, 2.6), (3.0, 1.5)):
                bet = evaluate_moneyline(model_p, home, away, min_edge=0.0)
                if bet is not None:
                    self.assertGreater(bet.ev, 0.0)
                    self.assertGreaterEqual(bet.edge, 0.0)

    def test_market_price_matters(self):
        # Model agrees with an even market: no bet.
        self.assertIsNone(evaluate_moneyline(0.50, 2.0, 2.0, min_edge=0.02))
        # Model says 50% while the market makes home a favorite: away is the value side.
        bet = evaluate_moneyline(0.50, 1.6, 2.5, min_edge=0.02)
        self.assertIsNotNone(bet)
        self.assertEqual(bet.side, "away")


if __name__ == "__main__":
    unittest.main()
