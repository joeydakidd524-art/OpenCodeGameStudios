"""Player boxscore ingest from ESPN game summaries.

Summary payloads are large (~450 KB) and are deliberately *not* cached raw;
only the extracted per-player rows are persisted (data/players.csv).
"""

from __future__ import annotations

import urllib.error
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass

import pandas as pd

from ..http import HttpClient

SUMMARY_URL = (
    "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={event_id}"
)


@dataclass(frozen=True)
class PlayerStat:
    """One player's line in one game."""

    event_id: str
    team: str
    player_id: str
    player_name: str
    minutes: float
    plus_minus: int
    points: int

    def to_row(self) -> dict:
        return asdict(self)


def parse_minutes(value: object) -> float:
    """Parse ESPN minutes ("32", "32:14", None) into a float."""
    if value is None:
        return 0.0
    text = str(value).strip()
    if not text:
        return 0.0
    if ":" in text:
        parts = text.split(":")
        try:
            return int(parts[0]) + int(parts[1]) / 60.0
        except (ValueError, IndexError):
            return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def _to_int(value: object) -> int:
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return 0


def parse_summary(event_id: str, payload: dict) -> list[PlayerStat]:
    """Extract per-player rows from a game summary payload."""
    rows: list[PlayerStat] = []
    groups = (payload.get("boxscore") or {}).get("players") or []
    for group in groups:
        team = (group.get("team") or {}).get("abbreviation") or ""
        stats = (group.get("statistics") or [{}])[0]
        names = stats.get("names") or []
        index = {name: i for i, name in enumerate(names)}
        i_min = index.get("MIN", 0)
        i_pm = index.get("+/-")
        i_pts = index.get("PTS")
        for athlete in stats.get("athletes") or []:
            if athlete.get("didNotPlay"):
                continue
            values = athlete.get("stats") or []
            if not values:
                continue
            info = athlete.get("athlete") or {}
            player_id = str(info.get("id") or "")
            if not player_id:
                continue
            rows.append(
                PlayerStat(
                    event_id=event_id,
                    team=team,
                    player_id=player_id,
                    player_name=str(info.get("displayName") or ""),
                    minutes=parse_minutes(values[i_min]) if i_min < len(values) else 0.0,
                    plus_minus=_to_int(values[i_pm]) if i_pm is not None and i_pm < len(values) else 0,
                    points=_to_int(values[i_pts]) if i_pts is not None and i_pts < len(values) else 0,
                )
            )
    return rows


def fetch_player_stats(
    client: HttpClient,
    event_ids: list[str],
    workers: int = 10,
) -> list[PlayerStat]:
    """Fetch and parse player boxscores for ``event_ids`` (parallel, uncached)."""

    def fetch_one(event_id: str) -> list[PlayerStat]:
        url = SUMMARY_URL.format(event_id=event_id)
        try:
            payload = client.get_json(url, allow_404=True, cache=False)
        except (urllib.error.HTTPError, RuntimeError):
            return []
        if not payload:
            return []
        return parse_summary(event_id, payload)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(fetch_one, event_ids))
    return [row for rows in results for row in rows]


def players_frame(rows: list[PlayerStat]) -> pd.DataFrame:
    """DataFrame of player rows with dedupe by (event, player)."""
    frame = pd.DataFrame([row.to_row() for row in rows])
    if frame.empty:
        return frame
    return frame.drop_duplicates(subset=["event_id", "player_id"], keep="last")
