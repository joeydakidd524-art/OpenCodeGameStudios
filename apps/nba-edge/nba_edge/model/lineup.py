"""Lineup-aware team strength from player boxscores (ridge APM).

Player value is estimated by ridge regression of team scoring margin on
minutes shares (``margin ~ sum_p share_p * beta_p``), the classic
adjusted-plus-minus idea at game granularity. Ratings are refit periodically
using only earlier games, so downstream features stay walk-forward clean.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..config import HOME_COURT_POINTS

TARGET_CAP = 20.0


class MinutesShareEMA:
    """Exponential moving average of each player's share of team minutes."""

    def __init__(self, alpha: float = 0.10) -> None:
        self.alpha = alpha
        self.values: dict[str, float] = {}
        self.last_team: dict[str, str] = {}

    def get(self, player_id: str) -> float:
        return self.values.get(player_id, 0.0)

    def update(self, player_id: str, team: str, share: float) -> None:
        current = self.get(player_id)
        self.values[player_id] = current + self.alpha * (share - current)
        self.last_team[player_id] = team


class LineupRatings:
    """Ridge APM over player minutes shares, fit on accumulated team-games."""

    def __init__(self, ridge: float = 50.0) -> None:
        self.ridge = ridge
        self.rows: list[dict[int, float]] = []
        self.targets: list[float] = []
        self.index: dict[str, int] = {}
        self.beta: np.ndarray = np.zeros(0)

    def _index(self, player_id: str) -> int:
        if player_id not in self.index:
            self.index[player_id] = len(self.index)
        return self.index[player_id]

    def add_team_game(self, shares: dict[str, float], adjusted_margin: float) -> None:
        """Accumulate one team-game: minutes shares vs adjusted margin."""
        capped = max(-TARGET_CAP, min(TARGET_CAP, adjusted_margin))
        row = {self._index(pid): share for pid, share in shares.items() if share > 0}
        if not row:
            return
        self.rows.append(row)
        self.targets.append(capped)

    def fit(self) -> None:
        """Solve the ridge normal equations over everything accumulated so far."""
        n = len(self.index)
        if n == 0 or not self.rows:
            return
        gram = np.zeros((n, n))
        rhs = np.zeros(n)
        for row, target in zip(self.rows, self.targets):
            items = list(row.items())
            for i, x_i in items:
                rhs[i] += x_i * target
                for j, x_j in items:
                    gram[i, j] += x_i * x_j
        gram[np.diag_indices(n)] += self.ridge
        try:
            self.beta = np.linalg.solve(gram, rhs)
        except np.linalg.LinAlgError:
            self.beta = np.linalg.lstsq(gram, rhs, rcond=None)[0]

    def value(self, player_id: str) -> float:
        """Current estimated points-per-game value of a player (0 if unseen)."""
        i = self.index.get(player_id)
        if i is None or i >= len(self.beta):
            return 0.0
        return float(self.beta[i])


def _team_strength(
    ratings: LineupRatings, shares: MinutesShareEMA, team: str
) -> float:
    """Expected adjusted margin contributed by a team's likely rotation."""
    total = 0.0
    for player_id, last_team in shares.last_team.items():
        if last_team != team:
            continue
        total += max(0.0, shares.get(player_id)) * ratings.value(player_id)
    return total


def build_lineup_features(
    games: pd.DataFrame,
    players: pd.DataFrame,
    ridge: float = 50.0,
    refit_every: int = 300,
    ema_alpha: float = 0.10,
) -> pd.DataFrame:
    """Per-game lineup strength columns, computed strictly walk-forward."""
    ratings = LineupRatings(ridge=ridge)
    shares = MinutesShareEMA(alpha=ema_alpha)
    by_event = {eid: group for eid, group in players.groupby("event_id")}
    rows: list[dict] = []
    games_since_fit = 0

    ordered = games.sort_values(["date", "event_id"])
    for game in ordered.itertuples(index=False):
        home = _team_strength(ratings, shares, game.home)
        away = _team_strength(ratings, shares, game.away)
        rows.append(
            {
                "event_id": game.event_id,
                "lineup_home": home,
                "lineup_away": away,
                "lineup_diff": home - away,
            }
        )

        group = by_event.get(game.event_id)
        if group is None:
            continue
        margin = game.home_score - game.away_score
        for team, adjusted in (
            (game.home, margin - HOME_COURT_POINTS),
            (game.away, -margin + HOME_COURT_POINTS),
        ):
            team_rows = group[group["team"] == team]
            total_minutes = float(team_rows["minutes"].sum())
            if total_minutes <= 0:
                continue
            share_map = {
                pid: float(minutes) / total_minutes
                for pid, minutes in zip(team_rows["player_id"], team_rows["minutes"])
            }
            ratings.add_team_game(share_map, adjusted)
            for player_id, share in share_map.items():
                shares.update(player_id, team, share)
        games_since_fit += 1
        if games_since_fit >= refit_every:
            ratings.fit()
            games_since_fit = 0

    return pd.DataFrame(rows)
