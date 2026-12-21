"""Reference features/predictions from the Python model for the JS parity test.

Usage: python3 tests/parity_reference.py <games.json> <model.json>

Reads a list of {home, away, date} games and prints, for each, the feature
vector and home win probability computed by the real Python implementation
hydrated from the exported snapshot.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "apps" / "nba-edge"))

import numpy as np  # noqa: E402

from nba_edge.export import builder_from_snapshot, model_from_snapshot  # noqa: E402
from nba_edge.ingest.espn import GameRecord  # noqa: E402
from nba_edge.model.features import FEATURE_NAMES  # noqa: E402


def main(games_path: str, model_path: str) -> None:
    snapshot = json.loads(Path(model_path).read_text(encoding="utf-8"))
    games = json.loads(Path(games_path).read_text(encoding="utf-8"))
    builder = builder_from_snapshot(snapshot)
    model = model_from_snapshot(snapshot)
    results = []
    for index, g in enumerate(games):
        game = GameRecord(
            event_id=str(index),
            date=g["date"],
            season="parity",
            home=g["home"],
            away=g["away"],
            home_score=0,
            away_score=0,
            home_win=0,
            home_ml=None,
            away_ml=None,
            provider=None,
            details=None,
        )
        features = builder.features_for(game)
        eta = float(model.decision_function(np.array([[features[n] for n in FEATURE_NAMES]]))[0])
        calibration = snapshot["model"].get("calibration")
        if calibration:
            eta = calibration["a"] * eta + calibration["b"]
        p_home = 1.0 / (1.0 + np.exp(-max(-30.0, min(30.0, eta))))
        results.append({"features": features, "p_home": p_home})
    print(json.dumps(results))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
