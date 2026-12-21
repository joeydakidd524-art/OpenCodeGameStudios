"""Pre-game feature construction with strict no-lookahead guarantees.

``FeatureBuilder.features_for`` reads only state produced by *earlier* games;
``FeatureBuilder.update`` folds a finished game into that state. The backtest
loop calls them in exactly that order.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict, deque

from ..config import HOME_COURT_POINTS
from ..ingest.espn import GameRecord
from .ratings import EloRatings, ExponentialForm

FEATURE_NAMES = [
    "elo_diff",
    "net_diff",
    "win_pct_diff",
    "rest_home",
    "rest_away",
    "b2b_home",
    "b2b_away",
    "h2h_diff",
]

_RECENT_RESULTS = 10
_MAX_REST = 7


class FeatureBuilder:
    """Streaming feature state over games in chronological order."""

    def __init__(
        self,
        elo_k: float = 20.0,
        elo_home_advantage: float = 100.0,
        ema_alpha: float = 0.06,
        margin_cap: float | None = None,
    ) -> None:
        self.elo = EloRatings(k=elo_k, home_advantage=elo_home_advantage)
        self.net = ExponentialForm(alpha=ema_alpha)
        self.win_pct = ExponentialForm(alpha=ema_alpha)
        self.margin_cap = margin_cap
        self.last_date: dict[str, dt.date] = {}
        self.recent: dict[str, deque[int]] = defaultdict(lambda: deque(maxlen=_RECENT_RESULTS))
        self.h2h: dict[tuple[str, str], int] = defaultdict(int)

    @staticmethod
    def _date(game: GameRecord) -> dt.date:
        return dt.date.fromisoformat(game.date)

    def _rest_days(self, team: str, day: dt.date) -> int:
        last = self.last_date.get(team)
        if last is None:
            return 3
        return min(max((day - last).days, 0), _MAX_REST)

    def _h2h_diff(self, home: str, away: str) -> float:
        home_wins = self.h2h[(home, away)]
        away_wins = self.h2h[(away, home)]
        total = home_wins + away_wins
        if total == 0:
            return 0.0
        return (home_wins - away_wins) / total

    def features_for(self, game: GameRecord) -> dict[str, float]:
        """Pre-game features, computed strictly from prior games."""
        day = self._date(game)
        rest_home = self._rest_days(game.home, day)
        rest_away = self._rest_days(game.away, day)
        return {
            "elo_diff": self.elo.elo_diff(game.home, game.away),
            "net_diff": self.net.get(game.home) - self.net.get(game.away),
            "win_pct_diff": self.win_pct.get(game.home) - self.win_pct.get(game.away),
            "rest_home": float(rest_home),
            "rest_away": float(rest_away),
            "b2b_home": float(rest_home <= 1),
            "b2b_away": float(rest_away <= 1),
            "h2h_diff": self._h2h_diff(game.home, game.away),
        }

    def update(self, game: GameRecord) -> None:
        """Fold a finished game into the state. Call only after features_for."""
        day = self._date(game)
        margin = game.home_score - game.away_score
        if self.margin_cap is not None:
            margin = max(-self.margin_cap, min(self.margin_cap, margin))
        self.elo.update(game.home, game.away, game.home_score, game.away_score)
        self.net.update(game.home, margin - HOME_COURT_POINTS)
        self.net.update(game.away, -margin + HOME_COURT_POINTS)
        home_won = 1.0 if game.home_win else 0.0
        self.win_pct.update(game.home, home_won)
        self.win_pct.update(game.away, 1.0 - home_won)
        self.last_date[game.home] = day
        self.last_date[game.away] = day
        self.recent[game.home].append(int(game.home_win))
        self.recent[game.away].append(int(not game.home_win))
        self.h2h[(game.home, game.away)] += int(game.home_win)
