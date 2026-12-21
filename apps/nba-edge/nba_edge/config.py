"""Static configuration and on-disk locations for nba-edge."""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
CACHE_DIR = DATA_DIR / "cache"
GAMES_CSV = DATA_DIR / "games.csv"
PLAYERS_CSV = DATA_DIR / "players.csv"

# NBA home-court advantage in points, used when adjusting margins for team strength.
HOME_COURT_POINTS = 2.5

USER_AGENT = "nba-edge/0.1 (research; free public ESPN endpoints)"
