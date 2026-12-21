"""Lineup-aware ratings and their walk-forward feature builder."""

import unittest

import pandas as pd

from nba_edge.model.lineup import (
    LineupRatings,
    MinutesShareEMA,
    build_lineup_features,
)


def games_frame(rows):
    return pd.DataFrame(
        rows,
        columns=["event_id", "date", "home", "away", "home_score", "away_score"],
    )


def players_frame(rows):
    return pd.DataFrame(rows, columns=["event_id", "team", "player_id", "minutes"])


class RatingsTests(unittest.TestCase):
    def test_better_player_gets_higher_value(self):
        ratings = LineupRatings(ridge=1.0)
        # Star plays most minutes for a team that always wins by 10.
        for _ in range(10):
            ratings.add_team_game({"star": 0.8, "role": 0.2}, 10.0)
            ratings.add_team_game({"bench": 0.8, "scrub": 0.2}, -10.0)
        ratings.fit()
        self.assertGreater(ratings.value("star"), ratings.value("bench"))
        self.assertGreater(ratings.value("star"), 0.0)

    def test_unknown_player_is_zero(self):
        self.assertEqual(LineupRatings().value("nobody"), 0.0)

    def test_ema_tracks_share_and_team(self):
        ema = MinutesShareEMA(alpha=0.5)
        self.assertEqual(ema.get("p1"), 0.0)
        ema.update("p1", "BOS", 0.6)
        self.assertAlmostEqual(ema.get("p1"), 0.3)
        self.assertEqual(ema.last_team["p1"], "BOS")


class LineupFeatureTests(unittest.TestCase):
    def test_no_lookahead_future_result_does_not_change_features(self):
        games_a = games_frame(
            [
                ("e1", "2025-01-01", "BOS", "LAL", 110, 100),
                ("e2", "2025-01-03", "BOS", "LAL", 120, 90),
            ]
        )
        games_b = games_a.copy()
        games_b.loc[1, "home_score"] = 90
        games_b.loc[1, "away_score"] = 120
        players = players_frame(
            [
                ("e1", "BOS", "p1", 36), ("e1", "BOS", "p2", 12),
                ("e1", "LAL", "p3", 36), ("e1", "LAL", "p4", 12),
                ("e2", "BOS", "p1", 36), ("e2", "BOS", "p2", 12),
                ("e2", "LAL", "p3", 36), ("e2", "LAL", "p4", 12),
            ]
        )
        fa = build_lineup_features(games_a, players, refit_every=1)
        fb = build_lineup_features(games_b, players, refit_every=1)
        self.assertEqual(fa.loc[1, "lineup_diff"], fb.loc[1, "lineup_diff"])
        # Game 1 has no history at all.
        self.assertEqual(fa.loc[0, "lineup_home"], 0.0)
        self.assertEqual(fa.loc[0, "lineup_away"], 0.0)

    def test_features_columns(self):
        games = games_frame([("e1", "2025-01-01", "BOS", "LAL", 110, 100)])
        players = players_frame([("e1", "BOS", "p1", 36), ("e1", "LAL", "p3", 36)])
        frame = build_lineup_features(games, players)
        self.assertEqual(
            list(frame.columns), ["event_id", "lineup_home", "lineup_away", "lineup_diff"]
        )


class PlayerShareTests(unittest.TestCase):
    def test_groups_by_team_sorted_by_share(self):
        from nba_edge.export import player_shares

        games = pd.DataFrame(
            [{"event_id": "e1", "date": "2025-01-01"}, {"event_id": "e2", "date": "2025-01-03"}]
        )
        players = pd.DataFrame(
            [
                {"event_id": e, "team": "BOS", "player_id": "1", "player_name": "Big Man", "minutes": m}
                for e, m in (("e1", 36), ("e2", 36))
            ]
            + [
                {"event_id": e, "team": "BOS", "player_id": "2", "player_name": "Small Guard", "minutes": m}
                for e, m in (("e1", 12), ("e2", 12))
            ]
        )
        result = player_shares(players, games)
        self.assertIn("BOS", result)
        self.assertEqual(result["BOS"][0]["name"], "Big Man")
        self.assertGreater(result["BOS"][0]["share"], result["BOS"][1]["share"])

    def test_limit_trims_roster(self):
        from nba_edge.export import player_shares

        games = pd.DataFrame([{"event_id": "e1", "date": "2025-01-01"}])
        players = pd.DataFrame(
            [
                {"event_id": "e1", "team": "BOS", "player_id": str(i), "player_name": f"P{i}", "minutes": 10}
                for i in range(20)
            ]
        )
        result = player_shares(players, games, limit=12)
        self.assertEqual(len(result["BOS"]), 12)


if __name__ == "__main__":
    unittest.main()
