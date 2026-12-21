"""Player boxscore parsing."""

import unittest

from nba_edge.ingest.players import PlayerStat, parse_minutes, parse_summary, players_frame


def fake_summary() -> dict:
    return {
        "boxscore": {
            "players": [
                {
                    "team": {"abbreviation": "BOS"},
                    "statistics": [
                        {
                            "names": ["MIN", "PTS", "+/-"],
                            "athletes": [
                                {
                                    "athlete": {"id": "1", "displayName": "Star Guy"},
                                    "stats": ["36:30", "28", "+12"],
                                    "didNotPlay": False,
                                },
                                {
                                    "athlete": {"id": "2", "displayName": "Bench Guy"},
                                    "stats": ["12", "3", "-4"],
                                    "didNotPlay": False,
                                },
                                {
                                    "athlete": {"id": "3", "displayName": "Hurt Guy"},
                                    "stats": ["0", "0", "0"],
                                    "didNotPlay": True,
                                },
                            ],
                        }
                    ],
                }
            ]
        }
    }


class MinutesTests(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(parse_minutes("32"), 32.0)
        self.assertAlmostEqual(parse_minutes("32:30"), 32.5)
        self.assertEqual(parse_minutes(None), 0.0)
        self.assertEqual(parse_minutes(""), 0.0)
        self.assertEqual(parse_minutes("junk"), 0.0)


class SummaryParseTests(unittest.TestCase):
    def test_extracts_played_players_only(self):
        rows = parse_summary("evt1", fake_summary())
        self.assertEqual(len(rows), 2)
        star = rows[0]
        self.assertEqual(star.team, "BOS")
        self.assertEqual(star.player_id, "1")
        self.assertEqual(star.player_name, "Star Guy")
        self.assertAlmostEqual(star.minutes, 36.5)
        self.assertEqual(star.plus_minus, 12)
        self.assertEqual(star.points, 28)
        self.assertEqual(rows[1].plus_minus, -4)

    def test_empty_payload(self):
        self.assertEqual(parse_summary("evt1", {}), [])

    def test_frame_dedupes(self):
        rows = [
            PlayerStat("e1", "BOS", "1", "A", 30.0, 5, 10),
            PlayerStat("e1", "BOS", "1", "A", 31.0, 6, 11),
        ]
        frame = players_frame(rows)
        self.assertEqual(len(frame), 1)
        self.assertEqual(frame.iloc[0]["minutes"], 31.0)


if __name__ == "__main__":
    unittest.main()
