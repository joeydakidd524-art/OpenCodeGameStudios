"""Local persistence for the games table (CSV, deduped by event id)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

COLUMNS = [
    "event_id",
    "date",
    "season",
    "home",
    "away",
    "home_score",
    "away_score",
    "home_win",
    "home_ml",
    "away_ml",
    "provider",
    "details",
]

PLAYER_COLUMNS = [
    "event_id",
    "team",
    "player_id",
    "player_name",
    "minutes",
    "plus_minus",
    "points",
]


def load_players(path: Path) -> pd.DataFrame:
    """Load the player boxscore table, returning an empty frame when missing."""
    if not path.exists():
        return pd.DataFrame(columns=PLAYER_COLUMNS)
    frame = pd.read_csv(path, dtype={"event_id": str, "player_id": str, "team": str})
    return frame[PLAYER_COLUMNS]


def merge_players(existing: pd.DataFrame, fresh: pd.DataFrame) -> pd.DataFrame:
    """Merge player rows, keeping the newest row per (event, player)."""
    if existing.empty:
        merged = fresh
    elif fresh.empty:
        merged = existing
    else:
        merged = pd.concat([existing, fresh], ignore_index=True)
        merged = merged.drop_duplicates(subset=["event_id", "player_id"], keep="last")
    return merged.reset_index(drop=True)


def save_players(path: Path, frame: pd.DataFrame) -> None:
    """Write the player table to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)


def load_games(path: Path) -> pd.DataFrame:
    """Load the games table, returning an empty frame when missing."""
    if not path.exists():
        return pd.DataFrame(columns=COLUMNS)
    frame = pd.read_csv(path, dtype={"event_id": str, "details": str, "provider": str})
    return frame[COLUMNS]


def merge_games(existing: pd.DataFrame, new_rows: list[dict]) -> pd.DataFrame:
    """Merge new game rows into the table, keeping the newest row per event."""
    fresh = pd.DataFrame(new_rows, columns=COLUMNS)
    if existing.empty:
        merged = fresh
    elif fresh.empty:
        merged = existing
    else:
        merged = pd.concat([existing, fresh], ignore_index=True)
        merged = merged.drop_duplicates(subset="event_id", keep="last")
    if merged.empty:
        return merged
    return merged.sort_values(["date", "event_id"]).reset_index(drop=True)


def save_games(path: Path, frame: pd.DataFrame) -> None:
    """Write the games table to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)
