"""Forward data collection: daily injury and line snapshots.

Availability (who plays) and opening lines cannot be reconstructed from
history, so they are recorded going forward: each run appends today's injury
report and the current moneylines for games today..+2 days. Future backtests
can then join these by event id (first snapshot = opening proxy, last before
tipoff = closing proxy).
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pandas as pd

from .config import DATA_DIR
from .http import HttpClient
from .ingest.espn import SITE_BASE, fetch_games

SNAPSHOT_DIR = DATA_DIR / "snapshots"
LINES_CSV = SNAPSHOT_DIR / "lines.csv"
INJURIES_CSV = SNAPSHOT_DIR / "injuries.csv"

LINES_COLUMNS = [
    "snapshot_date", "snapshot_ts", "event_id", "tipoff", "home", "away",
    "provider", "home_ml", "away_ml",
]
INJURY_COLUMNS = ["snapshot_date", "team", "player", "status", "detail"]


def fetch_injury_rows(client: HttpClient, day: dt.date) -> pd.DataFrame:
    """Today's injury report as flat rows (all teams)."""
    rows = []
    try:
        payload = client.get_json(f"{SITE_BASE}/injuries", cache=False)
    except RuntimeError:
        payload = {}
    for team in (payload or {}).get("injuries") or []:
        for item in team.get("injuries") or []:
            athlete = item.get("athlete") or {}
            rows.append(
                {
                    "snapshot_date": day.isoformat(),
                    "team": team.get("displayName") or "",
                    "player": athlete.get("displayName") or "",
                    "status": item.get("status") or "",
                    "detail": (item.get("detail") or item.get("shortComment") or "")[:120],
                }
            )
    return pd.DataFrame(rows, columns=INJURY_COLUMNS)


def take_snapshot(
    client: HttpClient, day: dt.date | None = None, days_ahead: int = 2
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Current lines (today..+days_ahead) and injuries for one day."""
    day = day or dt.date.today()
    games = fetch_games(
        client, day, day + dt.timedelta(days=days_ahead), include_odds=True,
        completed_only=False, cache=False,
    )
    stamp = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    lines = pd.DataFrame(
        [
            {
                "snapshot_date": day.isoformat(),
                "snapshot_ts": stamp,
                "event_id": g.event_id,
                "tipoff": g.date,
                "home": g.home,
                "away": g.away,
                "provider": g.provider,
                "home_ml": g.home_ml,
                "away_ml": g.away_ml,
            }
            for g in games
            if g.home_ml is not None
        ],
        columns=LINES_COLUMNS,
    )
    return lines, fetch_injury_rows(client, day)


def _append(path: Path, frame: pd.DataFrame, dedupe: list[str]) -> int:
    if frame.empty:
        return 0
    if path.exists():
        old = pd.read_csv(path, dtype={"event_id": str})
        merged = pd.concat([old, frame], ignore_index=True)
        merged = merged.drop_duplicates(subset=dedupe, keep="last")
    else:
        merged = frame
    path.parent.mkdir(parents=True, exist_ok=True)
    merged.to_csv(path, index=False)
    return len(frame)


def append_snapshot(lines: pd.DataFrame, injuries: pd.DataFrame) -> tuple[int, int]:
    """Persist a snapshot, replacing any earlier rows for the same day/entity."""
    n_lines = _append(LINES_CSV, lines, ["snapshot_date", "event_id", "provider"])
    n_injuries = _append(INJURIES_CSV, injuries, ["snapshot_date", "team", "player"])
    return n_lines, n_injuries
