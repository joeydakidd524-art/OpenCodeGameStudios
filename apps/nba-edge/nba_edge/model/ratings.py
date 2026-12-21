"""Walk-forward team strength estimators: margin-based Elo and EMA form."""

from __future__ import annotations

from dataclasses import dataclass, field


class EloRatings:
    """Margin-of-victory Elo for NBA teams with a home-court bonus.

    Ratings are only ever updated *after* a game is processed by the caller,
    so pre-game features never see the game's own result.
    """

    def __init__(
        self,
        k: float = 20.0,
        home_advantage: float = 100.0,
        base: float = 1500.0,
        scale: float = 400.0,
    ) -> None:
        self.k = k
        self.home_advantage = home_advantage
        self.base = base
        self.scale = scale
        self.ratings: dict[str, float] = {}

    def rating(self, team: str) -> float:
        """Current rating for ``team`` (base rating if unseen)."""
        return self.ratings.get(team, self.base)

    def elo_diff(self, home: str, away: str) -> float:
        """Home-minus-away rating difference including home advantage."""
        return self.rating(home) - self.rating(away) + self.home_advantage

    def expected_home_win_prob(self, home: str, away: str) -> float:
        """Logistic win probability for the home team."""
        return 1.0 / (1.0 + 10.0 ** (-self.elo_diff(home, away) / self.scale))

    def expected_margin(self, home: str, away: str, points_per_elo: float = 28.0) -> float:
        """Expected home scoring margin in points."""
        return self.elo_diff(home, away) / points_per_elo

    def update(self, home: str, away: str, home_score: int, away_score: int) -> None:
        """Apply one game result to both teams' ratings."""
        home_won = 1.0 if home_score > away_score else 0.0
        expected = self.expected_home_win_prob(home, away)
        margin = abs(home_score - away_score)
        mov = ((margin + 3.0) ** 0.8) / (7.5 + 0.006 * abs(self.elo_diff(home, away)))
        delta = self.k * mov * (home_won - expected)
        self.ratings[home] = self.rating(home) + delta
        self.ratings[away] = self.rating(away) - delta


class ExponentialForm:
    """Exponential moving average of a per-game value, one series per team."""

    def __init__(self, alpha: float = 0.06, initial: float = 0.0) -> None:
        self.alpha = alpha
        self.initial = initial
        self.values: dict[str, float] = {}

    def get(self, team: str) -> float:
        """Current EMA for ``team``."""
        return self.values.get(team, self.initial)

    def update(self, team: str, value: float) -> None:
        """Fold one new observation into the team's EMA."""
        current = self.get(team)
        self.values[team] = current + self.alpha * (value - current)
