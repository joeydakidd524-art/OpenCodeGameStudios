"""Ratings and no-lookahead feature construction."""

import unittest

from nba_edge.ingest.espn import GameRecord
from nba_edge.model.features import FEATURE_NAMES, FeatureBuilder
from nba_edge.model.ratings import EloRatings, ExponentialForm


def make_game(
    event_id="1",
    date="2025-01-01",
    home="BOS",
    away="LAL",
    home_score=110,
    away_score=100,
    home_ml=-150.0,
    away_ml=130.0,
):
    return GameRecord(
        event_id=event_id,
        date=date,
        season="2024-25",
        home=home,
        away=away,
        home_score=home_score,
        away_score=away_score,
        home_win=int(home_score > away_score),
        home_ml=home_ml,
        away_ml=away_ml,
        provider="DraftKings",
        details="BOS -3.5",
    )


class EloTests(unittest.TestCase):
    def test_home_advantage_initial_prediction(self):
        elo = EloRatings()
        self.assertGreater(elo.expected_home_win_prob("BOS", "LAL"), 0.5)
        self.assertGreater(elo.expected_margin("BOS", "LAL"), 0.0)

    def test_update_moves_winner_up_loser_down_zero_sum(self):
        elo = EloRatings()
        before_total = elo.rating("BOS") + elo.rating("LAL")
        elo.update("BOS", "LAL", 110, 100)
        self.assertGreater(elo.rating("BOS"), 1500)
        self.assertLess(elo.rating("LAL"), 1500)
        self.assertAlmostEqual(elo.rating("BOS") + elo.rating("LAL"), before_total)

    def test_upset_moves_more(self):
        elo = EloRatings()
        for _ in range(5):
            elo.update("BOS", "LAL", 120, 100)
        strong = elo.rating("BOS")
        weak = elo.rating("LAL")
        elo.update("LAL", "BOS", 120, 100)  # weak team wins on the road
        self.assertGreater(elo.rating("LAL"), weak)
        self.assertLess(elo.rating("BOS"), strong)


class EMATests(unittest.TestCase):
    def test_ema_converges(self):
        ema = ExponentialForm(alpha=0.5)
        for _ in range(40):
            ema.update("BOS", 10.0)
        self.assertAlmostEqual(ema.get("BOS"), 10.0, places=6)
        self.assertEqual(ema.get("UNKNOWN"), 0.0)


class NoLookaheadTests(unittest.TestCase):
    def test_features_ignore_the_upcoming_game_result(self):
        history = [
            make_game(event_id="1", date="2025-01-01", home_score=110, away_score=100),
            make_game(event_id="2", date="2025-01-03", home="LAL", away="BOS",
                      home_score=105, away_score=99),
        ]
        upcoming_a = make_game(event_id="3", date="2025-01-05", home_score=130, away_score=80)
        upcoming_b = make_game(event_id="3", date="2025-01-05", home_score=80, away_score=130)

        def features_after(history_games, upcoming):
            builder = FeatureBuilder()
            for game in history_games:
                builder.features_for(game)
                builder.update(game)
            return builder.features_for(upcoming)

        self.assertEqual(features_after(history, upcoming_a), features_after(history, upcoming_b))

    def test_feature_vector_is_complete_and_finite(self):
        builder = FeatureBuilder()
        features = builder.features_for(make_game())
        self.assertEqual(set(features), set(FEATURE_NAMES))
        for value in features.values():
            self.assertEqual(value, value)  # not NaN

    def test_rest_days_reflect_schedule(self):
        builder = FeatureBuilder()
        first = make_game(event_id="1", date="2025-01-01")
        builder.features_for(first)
        builder.update(first)
        second = make_game(event_id="2", date="2025-01-02")
        features = builder.features_for(second)
        self.assertEqual(features["rest_home"], 1.0)
        self.assertEqual(features["b2b_home"], 1.0)

    def test_margin_cap_limits_rating_swing(self):
        capped = FeatureBuilder(margin_cap=10.0)
        uncapped = FeatureBuilder()
        blowout = make_game(home_score=140, away_score=90)
        for builder in (capped, uncapped):
            builder.features_for(blowout)
            builder.update(blowout)
        self.assertLess(capped.net.get("BOS"), uncapped.net.get("BOS"))
        self.assertAlmostEqual(capped.net.get("BOS"), 0.06 * (10.0 - 2.5))

    def test_custom_elo_params_change_predictions(self):
        default = FeatureBuilder().features_for(make_game())
        custom = FeatureBuilder(elo_home_advantage=0.0, elo_k=40.0).features_for(make_game())
        self.assertEqual(default["elo_diff"], 100.0)
        self.assertEqual(custom["elo_diff"], 0.0)


if __name__ == "__main__":
    unittest.main()
