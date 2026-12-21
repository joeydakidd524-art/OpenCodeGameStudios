"""End-to-end walk-forward backtest on a synthetic games table."""

import unittest

import numpy as np

from nba_edge.backtest.run import BacktestConfig, fit_platt, run_backtest, summarize
from nba_edge.ingest.store import COLUMNS
import pandas as pd


def synthetic_games(n_teams=8, rounds=20, seed=3):
    """A round-robin-ish schedule where better teams win more often."""
    rng = np.random.default_rng(seed)
    teams = [f"T{i}" for i in range(n_teams)]
    strength = {team: i for i, team in enumerate(teams)}
    rows = []
    event = 0
    day = 0
    for _ in range(rounds):
        order = rng.permutation(teams)
        for i in range(0, n_teams, 2):
            home, away = order[i], order[i + 1]
            day += 1
            margin = (strength[home] - strength[away]) * 2 + 3 + rng.normal(0, 6)
            home_score = int(round(105 + margin / 2))
            away_score = int(round(105 - margin / 2))
            if home_score == away_score:
                home_score += 1
            rows.append(
                {
                    "event_id": str(event),
                    "date": f"2025-{(day // 28) + 1:02d}-{(day % 28) + 1:02d}",
                    "season": "2024-25",
                    "home": home,
                    "away": away,
                    "home_score": home_score,
                    "away_score": away_score,
                    "home_win": int(home_score > away_score),
                    "home_ml": -120.0,
                    "away_ml": 100.0,
                    "provider": "DraftKings",
                    "details": None,
                }
            )
            event += 1
    return pd.DataFrame(rows, columns=COLUMNS)


class BacktestTests(unittest.TestCase):
    def test_runs_walk_forward_without_lookahead(self):
        games = synthetic_games()
        config = BacktestConfig(min_train_games=20, refit_every_days=3, min_edge=0.01)
        result = run_backtest(games, config)
        self.assertFalse(result.predictions.empty)
        preds = result.predictions
        self.assertTrue((preds["model_p_home"] > 0).all())
        self.assertTrue((preds["model_p_home"] < 1).all())
        # Predictions only start after the warm-up window.
        self.assertGreaterEqual(len(preds), len(games) - 40)

    def test_summary_keys(self):
        result = run_backtest(
            synthetic_games(), BacktestConfig(min_train_games=20, refit_every_days=3)
        )
        summary = summarize(result)
        for key in ("n_games", "model_log_loss", "market_log_loss", "model_brier"):
            self.assertIn(key, summary)

    def test_empty_predictions_when_too_few_games(self):
        result = run_backtest(synthetic_games(rounds=2), BacktestConfig(min_train_games=300))
        self.assertTrue(result.predictions.empty)
        self.assertEqual(summarize(result)["n_games"], 0)

    def test_calibration_produces_params_and_raw_column(self):
        config = BacktestConfig(
            min_train_games=20, refit_every_days=3, calibrate=True, calibration_min=10
        )
        result = run_backtest(synthetic_games(), config)
        self.assertIsNotNone(result.calibration)
        self.assertIn("model_p_home_raw", result.predictions)
        summary = summarize(result)
        self.assertIn("raw_log_loss", summary)
        self.assertIn("calibration_a", summary)

    def test_fit_platt_recovers_shrinkage(self):
        rng = np.random.default_rng(11)
        eta = rng.normal(0.0, 2.0, 4000)
        true_p = 1.0 / (1.0 + np.exp(-0.5 * eta))
        y = (rng.random(4000) < true_p).astype(int)
        a, b = fit_platt(eta, y)
        self.assertAlmostEqual(a, 0.5, delta=0.2)
        self.assertLess(abs(b), 0.3)

    def test_extra_features_are_accepted(self):
        games = synthetic_games()
        extra = pd.DataFrame({"event_id": games["event_id"], "lineup_diff": 0.0})
        result = run_backtest(
            games,
            BacktestConfig(min_train_games=20, refit_every_days=3),
            extra_features=extra,
        )
        self.assertFalse(result.predictions.empty)


if __name__ == "__main__":
    unittest.main()
