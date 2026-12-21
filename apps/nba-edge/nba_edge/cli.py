"""Command line interface: ``python -m nba_edge {fetch,backtest}``."""

from __future__ import annotations

import argparse
import datetime as dt

from pathlib import Path

from .backtest.run import BacktestConfig, format_report, run_backtest
from .config import CACHE_DIR, GAMES_CSV, PLAYERS_CSV
from .export import export_model_json
from .http import HttpClient
from .ingest.espn import fetch_games
from .ingest.players import fetch_player_stats, players_frame
from .ingest.store import (
    load_games,
    load_players,
    merge_games,
    merge_players,
    save_games,
    save_players,
)


def _date(text: str) -> dt.date:
    return dt.date.fromisoformat(text)


def cmd_fetch(args: argparse.Namespace) -> int:
    client = HttpClient(CACHE_DIR)
    print(f"Fetching NBA games {args.start} → {args.end} (odds: {not args.no_odds})")
    games = fetch_games(
        client, args.start, args.end, include_odds=not args.no_odds, workers=args.workers
    )
    existing = load_games(GAMES_CSV)
    merged = merge_games(existing, [g.to_row() for g in games])
    save_games(GAMES_CSV, merged)
    with_odds = int(merged["home_ml"].notna().sum()) if not merged.empty else 0
    print(f"Fetched {len(games)} games · table now {len(merged)} games ({with_odds} with moneylines)")
    print(f"Stored at {GAMES_CSV}")
    return 0


def cmd_fetch_players(args: argparse.Namespace) -> int:
    games = load_games(GAMES_CSV)
    if games.empty:
        print("No games stored yet. Run `python -m nba_edge fetch ...` first.")
        return 1
    if args.start:
        games = games[games["date"] >= args.start.isoformat()]
    if args.end:
        games = games[games["date"] <= args.end.isoformat()]
    existing = load_players(PLAYERS_CSV)
    done = set(existing["event_id"]) if not existing.empty else set()
    pending = [eid for eid in games["event_id"] if eid not in done]
    if args.limit:
        pending = pending[: args.limit]
    print(f"Fetching player boxscores for {len(pending)} games ({len(done)} already stored)")
    if not pending:
        return 0
    client = HttpClient(CACHE_DIR)
    rows = fetch_player_stats(client, pending, workers=args.workers)
    merged = merge_players(existing, players_frame(rows))
    save_players(PLAYERS_CSV, merged)
    print(f"Parsed {len(rows)} player rows · table now {len(merged)} rows")
    print(f"Stored at {PLAYERS_CSV}")
    return 0


def cmd_snapshot(args: argparse.Namespace) -> int:
    from .snapshot import append_snapshot, take_snapshot

    client = HttpClient(CACHE_DIR)
    day = args.date or dt.date.today()
    lines, injuries = take_snapshot(client, day, days_ahead=args.days_ahead)
    n_lines, n_injuries = append_snapshot(lines, injuries)
    print(f"Snapshot {day}: {n_lines} line rows, {n_injuries} injury rows")
    return 0


def cmd_tune(args: argparse.Namespace) -> int:
    games = load_games(GAMES_CSV)
    if games.empty:
        print("No games stored yet. Run `python -m nba_edge fetch ...` first.")
        return 1
    from .tuning import sweep

    base = BacktestConfig(
        min_train_games=args.min_train,
        eval_start=args.start.isoformat() if args.start else None,
        eval_end=args.end.isoformat() if args.end else None,
    )
    results = sweep(games, base=base)
    print(results.head(args.top).to_string(index=False))
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    games = load_games(GAMES_CSV)
    if games.empty:
        print("No games stored yet. Run `python -m nba_edge fetch ...` first.")
        return 1
    config = BacktestConfig(min_edge=args.min_edge)
    payload = export_model_json(
        games,
        Path(args.out),
        config=config,
        include_backtest=not args.no_backtest,
        players=load_players(PLAYERS_CSV),
    )
    teams = len(payload["state"]["elo"])
    print(f"Exported model for {teams} teams ({len(games)} games) to {args.out}")
    if payload["backtest"]:
        bt = payload["backtest"]
        print(
            f"Included backtest: model log loss {bt.get('model_log_loss', float('nan')):.4f} "
            f"vs market {bt.get('market_log_loss', float('nan')):.4f}"
        )
    return 0


def cmd_backtest(args: argparse.Namespace) -> int:
    games = load_games(GAMES_CSV)
    if games.empty:
        print("No games stored yet. Run `python -m nba_edge fetch --start ... --end ...` first.")
        return 1
    config = BacktestConfig(
        min_edge=args.min_edge,
        stake_mode=args.stake,
        kelly_fraction=args.fraction,
        flat_stake=args.flat_stake,
        starting_bankroll=args.bankroll,
        devig=args.devig,
        min_train_games=args.min_train,
        calibrate=not args.no_calibrate,
        eval_start=args.start.isoformat() if args.start else None,
        eval_end=args.end.isoformat() if args.end else None,
    )
    result = run_backtest(games, config)
    print(format_report(result))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nba_edge", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    fetch = sub.add_parser("fetch", help="download games, scores and closing moneylines")
    fetch.add_argument("--start", type=_date, required=True)
    fetch.add_argument("--end", type=_date, required=True)
    fetch.add_argument("--workers", type=int, default=8)
    fetch.add_argument("--no-odds", action="store_true", help="skip per-game moneyline requests")
    fetch.set_defaults(func=cmd_fetch)

    back = sub.add_parser("backtest", help="walk-forward backtest against closing lines")
    back.add_argument("--start", type=_date, default=None)
    back.add_argument("--end", type=_date, default=None)
    back.add_argument("--min-edge", type=float, default=0.03)
    back.add_argument("--stake", choices=["flat", "kelly"], default="flat")
    back.add_argument("--fraction", type=float, default=0.25, help="Kelly fraction of bankroll")
    back.add_argument("--flat-stake", type=float, default=10.0)
    back.add_argument("--bankroll", type=float, default=1000.0)
    back.add_argument("--devig", default="multiplicative",
                      choices=["multiplicative", "additive", "power", "shin"])
    back.add_argument("--min-train", type=int, default=300)
    back.add_argument("--no-calibrate", action="store_true", help="disable Platt calibration")
    back.set_defaults(func=cmd_backtest)

    export = sub.add_parser("export", help="write the model snapshot JSON for the mobile app")
    export.add_argument("--out", required=True)
    export.add_argument("--min-edge", type=float, default=0.03)
    export.add_argument("--no-backtest", action="store_true", help="skip embedding backtest metrics")
    export.set_defaults(func=cmd_export)

    tune = sub.add_parser("tune", help="grid-search feature/model hyperparameters by log loss")
    tune.add_argument("--start", type=_date, default=None)
    tune.add_argument("--end", type=_date, default=None)
    tune.add_argument("--min-train", type=int, default=300)
    tune.add_argument("--top", type=int, default=10)
    tune.set_defaults(func=cmd_tune)

    players = sub.add_parser("fetch-players", help="download per-player boxscores")
    players.add_argument("--start", type=_date, default=None)
    players.add_argument("--end", type=_date, default=None)
    players.add_argument("--workers", type=int, default=10)
    players.add_argument("--limit", type=int, default=None)
    players.set_defaults(func=cmd_fetch_players)

    snap = sub.add_parser("snapshot", help="record today's injuries and lines (run daily)")
    snap.add_argument("--date", type=_date, default=None)
    snap.add_argument("--days-ahead", type=int, default=2)
    snap.set_defaults(func=cmd_snapshot)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
