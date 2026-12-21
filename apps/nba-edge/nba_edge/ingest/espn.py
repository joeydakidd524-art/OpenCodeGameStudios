"""ESPN public endpoints ingest: schedules, scores and closing moneylines.

Uses only free, unauthenticated endpoints:

* scoreboard: ``site.api.espn.com/.../scoreboard?dates=YYYYMMDD`` for games,
  teams, scores and completion status.
* odds: ``sports.core.api.espn.com/.../events/{id}/competitions/{id}/odds`` for
  per-game moneylines (typically DraftKings closing lines).
"""

from __future__ import annotations

import datetime as dt
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass

from ..http import HttpClient

SITE_BASE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
CORE_BASE = "https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba"


@dataclass(frozen=True)
class GameRecord:
    """One completed NBA game with its closing moneyline (when available)."""

    event_id: str
    date: str  # ISO date (UTC tipoff date)
    season: str  # e.g. "2025-26"
    home: str
    away: str
    home_score: int
    away_score: int
    home_win: int
    home_ml: float | None
    away_ml: float | None
    provider: str | None
    details: str | None

    def to_row(self) -> dict:
        """Flat dict for the games table."""
        return asdict(self)


def season_label(day: dt.date) -> str:
    """NBA season string for a date ("2025-26" for Oct 2025 - Jun 2026)."""
    start = day.year if day.month >= 10 else day.year - 1
    return f"{start}-{str(start + 1)[2:]}"


def _iter_days(start: dt.date, end: dt.date) -> list[dt.date]:
    return [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]


def _parse_event(event: dict, completed_only: bool = True) -> dict | None:
    comp = (event.get("competitions") or [None])[0]
    if not comp:
        return None
    completed = bool(event.get("status", {}).get("type", {}).get("completed"))
    if completed_only and not completed:
        return None
    competitors = comp.get("competitors") or []
    if len(competitors) != 2:
        return None
    home = next((c for c in competitors if c.get("homeAway") == "home"), None)
    away = next((c for c in competitors if c.get("homeAway") == "away"), None)
    if home is None or away is None:
        return None
    try:
        return {
            "event_id": str(event["id"]),
            "competition_id": str(comp.get("id") or event["id"]),
            "date": str(event.get("date", ""))[:10],
            "home": home["team"]["abbreviation"],
            "away": away["team"]["abbreviation"],
            "home_score": int(home.get("score") or 0),
            "away_score": int(away.get("score") or 0),
            "completed": completed,
        }
    except (KeyError, TypeError, ValueError):
        return None


def _extract_moneyline(odds_payload: dict) -> dict:
    items = odds_payload.get("items") or []
    chosen = None
    for item in items:
        home_ml = (item.get("homeTeamOdds") or {}).get("moneyLine")
        away_ml = (item.get("awayTeamOdds") or {}).get("moneyLine")
        if home_ml is None or away_ml is None:
            continue
        provider = (item.get("provider") or {}).get("name")
        if chosen is None or provider == "DraftKings":
            chosen = {
                "home_ml": float(home_ml),
                "away_ml": float(away_ml),
                "provider": provider,
                "details": item.get("details"),
            }
        if provider == "DraftKings":
            break
    return chosen or {"home_ml": None, "away_ml": None, "provider": None, "details": None}


def fetch_games(
    client: HttpClient,
    start: dt.date,
    end: dt.date,
    include_odds: bool = True,
    workers: int = 8,
    completed_only: bool = True,
    cache: bool = True,
) -> list[GameRecord]:
    """Fetch games in ``[start, end]`` with closing moneylines.

    With ``completed_only`` false, scheduled and in-progress games are
    included too (used by the forward snapshot collector). With ``cache``
    false the responses are always refetched (snapshots want fresh lines).
    Odds requests run in parallel; all responses are cached on disk by the
    client otherwise, so repeated runs are cheap.
    """
    raw: list[dict] = []
    for day in _iter_days(start, end):
        url = f"{SITE_BASE}/scoreboard?dates={day:%Y%m%d}"
        payload = client.get_json(url, cache=cache)
        for event in payload.get("events") or []:
            parsed = _parse_event(event, completed_only=completed_only)
            if parsed is not None:
                raw.append(parsed)

    if include_odds and raw:
        def fetch_odds(game: dict) -> dict:
            url = (
                f"{CORE_BASE}/events/{game['event_id']}"
                f"/competitions/{game['competition_id']}/odds"
            )
            try:
                payload = client.get_json(url, allow_404=True, cache=cache)
            except (urllib.error.HTTPError, RuntimeError):
                payload = None
            return _extract_moneyline(payload or {})

        with ThreadPoolExecutor(max_workers=workers) as pool:
            odds = list(pool.map(fetch_odds, raw))
    else:
        odds = [{"home_ml": None, "away_ml": None, "provider": None, "details": None}] * len(raw)

    games: list[GameRecord] = []
    for game, line in zip(raw, odds):
        day = dt.date.fromisoformat(game["date"])
        games.append(
            GameRecord(
                event_id=game["event_id"],
                date=game["date"],
                season=season_label(day),
                home=game["home"],
                away=game["away"],
                home_score=game["home_score"],
                away_score=game["away_score"],
                home_win=int(game["home_score"] > game["away_score"]),
                home_ml=line["home_ml"],
                away_ml=line["away_ml"],
                provider=line["provider"],
                details=line["details"],
            )
        )
    games.sort(key=lambda g: (g.date, g.event_id))
    return games
