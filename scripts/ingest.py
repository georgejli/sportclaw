"""
NFL Data Ingestion — pure nflverse pipeline.

Pulls maximum-fidelity data from nflverse (via nflreadpy) for 1999+.
Every table is clamped to the earliest season nflverse supports for that
dataset; request a wider range and it'll silently cap per-table.

Usage:
  python scripts/ingest.py                              # 1999..=current, all tables
  python scripts/ingest.py --seasons 2024               # single season
  python scripts/ingest.py --seasons 2020 2021 2022     # specific seasons
  python scripts/ingest.py --tables plays player_game_stats
  python scripts/ingest.py --force                      # re-ingest even if synced
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sources import NflverseSource
from loaders.postgres_loader import PostgresLoader


# ----------------------------------------------------------------------------
# Per-table earliest year nflverse supports.
# Requesting an earlier year for a given table is a silent no-op (empty DF).
# ----------------------------------------------------------------------------
EARLIEST_YEAR: dict[str, int] = {
    # "all" = no lower bound, use requested range
    "teams": 0,
    "players": 0,
    "contracts": 0,
    "trades": 0,
    "games": 1999,                     # schedules go back further, but pbp model starts 1999
    "rosters": 1920,
    "rosters_weekly": 2002,
    "officials": 2015,
    "player_game_stats": 1999,
    "team_game_stats": 1999,
    "team_season_stats": 1999,
    "snap_counts": 2012,
    "depth_charts": 2001,
    "injuries": 2009,                  # source dead after 2024 — see INJURY_MAX
    "nextgen_stats": 2016,
    "advanced_passing_stats": 2018,
    "advanced_rushing_stats": 2018,
    "advanced_receiving_stats": 2018,
    "ftn_charting": 2022,
    "participation": 2016,
    "ff_opportunity": 2006,
    "draft_picks": 1980,
    "combine_results": 2000,
    "plays": 1999,
}

# injuries source died after 2024
INJURY_MAX_YEAR = 2024

# Default order: reference → game-scoped → context → heavy (plays last).
# contracts and trades are TODO: nflverse returns schemas with list-typed cols
# (contracts) and column names that don't match the existing manual schema
# (trades). Both need schema generation follow-up before they can be included.
DEFAULT_ORDER: list[str] = [
    "teams",
    "players",
    "draft_picks",
    "combine_results",
    "games",
    "rosters",
    "rosters_weekly",
    "officials",
    "player_game_stats",
    "team_game_stats",
    "team_season_stats",
    "snap_counts",
    "depth_charts",
    "injuries",
    "nextgen_stats",
    "advanced_passing_stats",
    "advanced_rushing_stats",
    "advanced_receiving_stats",
    "ftn_charting",
    "participation",
    "ff_opportunity",
    "plays",
]


def clamp(table: str, seasons: list[int]) -> list[int]:
    """Clamp requested seasons to what nflverse supports for this table."""
    lo = EARLIEST_YEAR.get(table, 0)
    out = [s for s in seasons if s >= lo]
    if table == "injuries":
        out = [s for s in out if s <= INJURY_MAX_YEAR]
    return out


def filter_unsynced(
    loader: PostgresLoader, table: str, seasons: list[int], force: bool
) -> list[int]:
    if force:
        return seasons
    return [s for s in seasons if not loader.is_synced(table, "nflverse", s)]


def _log(table: str, seasons: list[int], loader: PostgresLoader, n: int) -> None:
    for s in seasons:
        loader.log_sync(table, "nflverse", s, n if len(seasons) == 1 else None)


# ----------------------------------------------------------------------------
# Per-table handlers.
#
# Two paths:
#   1. LEGACY tables (teams, players, games, player_game_stats, injuries,
#      snap_counts, advanced_*, nextgen_stats, depth_charts, draft_picks,
#      combine_results): keep using the existing NflverseSource.get_* methods
#      + PostgresLoader.load_* table-specific methods + column_maps.py renames.
#
#   2. NEW tables (rosters, rosters_weekly, officials, ftn_charting,
#      participation, ff_opportunity, team_game_stats, team_season_stats,
#      plays, contracts, trades): raw nflverse DataFrame passed to
#      loader.upsert() with no column renames. Schema uses nflverse-native
#      names verbatim.
# ----------------------------------------------------------------------------


def ingest_table(
    table: str,
    seasons: list[int],
    source: NflverseSource,
    loader: PostgresLoader,
    force: bool,
) -> None:
    eligible = clamp(table, seasons)
    if not eligible:
        print(f"  [skip] {table}: no eligible seasons (earliest={EARLIEST_YEAR.get(table, 0)})")
        return

    # Reference tables — no per-season sync; check with season=None
    if table in ("teams", "players", "contracts", "trades"):
        if not force and loader.is_synced(table, "nflverse", None):
            print(f"  [skip] {table}: already synced")
            return

    to_load = filter_unsynced(loader, table, eligible, force) if table not in (
        "teams", "players", "contracts", "trades",
    ) else eligible

    if not to_load and table not in ("teams", "players", "contracts", "trades"):
        print(f"  [skip] {table}: all requested seasons already synced")
        return

    print(f"\n--- {table} ({len(to_load)} season(s): {to_load[0]}..{to_load[-1]}) ---")
    t0 = time.time()

    # -----------------------------
    # Dispatch
    # -----------------------------
    if table == "teams":
        df = source.get_teams()
        n = loader.load_teams(df) if not df.empty else 0
    elif table == "players":
        df = source.get_players(to_load)
        n = loader.load_players(df) if not df.empty else 0
    elif table == "games":
        df = source.get_games(to_load)
        n = loader.load_games(df) if not df.empty else 0
    elif table == "player_game_stats":
        df = source.get_player_game_stats(to_load)
        n = loader.load_player_game_stats(df) if not df.empty else 0
    elif table == "injuries":
        df = source.get_injuries(to_load)
        n = loader.load_injuries(df) if not df.empty else 0
    elif table == "snap_counts":
        df = source.get_snap_counts(to_load)
        n = loader.load_snap_counts(df) if not df.empty else 0
    elif table == "advanced_passing_stats":
        df = source.get_advanced_passing(to_load)
        n = loader.load_advanced_passing(df) if not df.empty else 0
    elif table == "advanced_rushing_stats":
        df = source.get_advanced_rushing(to_load)
        n = loader.load_advanced_rushing(df) if not df.empty else 0
    elif table == "advanced_receiving_stats":
        df = source.get_advanced_receiving(to_load)
        n = loader.load_advanced_receiving(df) if not df.empty else 0
    elif table == "nextgen_stats":
        df = source.get_nextgen_stats(to_load)
        n = loader.load_nextgen_stats(df) if not df.empty else 0
    elif table == "depth_charts":
        df = source.get_depth_charts(to_load)
        n = loader.load_depth_charts(df) if not df.empty else 0
    elif table == "draft_picks":
        df = source.get_draft_picks(to_load)
        n = loader.load_draft_picks(df) if not df.empty else 0
    elif table == "combine_results":
        df = source.get_combine_results(to_load)
        n = loader.load_combine_results(df) if not df.empty else 0

    # ---- new tables: raw upsert path ----
    elif table == "rosters":
        df = source.get_rosters(to_load)
        n = loader.upsert("rosters", df, conflict_cols=["gsis_id", "season"]) if not df.empty else 0
    elif table == "rosters_weekly":
        df = source.get_rosters_weekly(to_load)
        n = loader.upsert(
            "rosters_weekly", df, conflict_cols=["gsis_id", "season", "week", "team"]
        ) if not df.empty else 0
    elif table == "officials":
        df = source.get_officials(to_load)
        n = loader.upsert("officials", df, conflict_cols=["game_id", "official_id"]) if not df.empty else 0
    elif table == "ftn_charting":
        df = source.get_ftn_charting(to_load)
        n = loader.upsert(
            "ftn_charting", df, conflict_cols=["nflverse_game_id", "nflverse_play_id"]
        ) if not df.empty else 0
    elif table == "participation":
        df = source.get_participation(to_load)
        n = loader.upsert(
            "participation", df, conflict_cols=["nflverse_game_id", "play_id"]
        ) if not df.empty else 0
    elif table == "ff_opportunity":
        df = source.get_ff_opportunity(to_load)
        n = loader.upsert(
            "ff_opportunity", df, conflict_cols=["player_id", "season", "week"]
        ) if not df.empty else 0
    elif table == "team_game_stats":
        df = source.get_team_game_stats(to_load)
        n = loader.upsert(
            "team_game_stats", df, conflict_cols=["team", "season", "week"]
        ) if not df.empty else 0
        if n:
            # nflverse only ships `game_id` in team_stats for some seasons
            # (2022, 2023, 2025 at time of writing — 2024 missing, 1999-2021 missing).
            # Backfill the rest from the games table so every row has a
            # stable FK-string into games(game_id).
            loader.backfill_team_game_stats_game_id()
    elif table == "team_season_stats":
        df = source.get_team_season_stats(to_load)
        n = loader.upsert("team_season_stats", df, conflict_cols=["team", "season"]) if not df.empty else 0
    elif table == "contracts":
        df = source.get_contracts()
        n = loader.upsert("contracts", df, conflict_cols=[]) if not df.empty else 0
    elif table == "trades":
        df = source.get_trades()
        n = loader.upsert("trades", df, conflict_cols=[]) if not df.empty else 0
    elif table == "plays":
        # One season at a time to bound memory. Use COPY for initial empty-table
        # ingests; upsert for re-runs.
        n = 0
        for s in to_load:
            df = source.get_plays([s])
            if df.empty:
                continue
            use_copy = not force and loader.table_empty("plays") if s == to_load[0] else False
            if use_copy:
                added = loader.bulk_copy("plays", df)
            else:
                added = loader.upsert("plays", df, conflict_cols=["game_id", "play_id"])
            n += added
            loader.log_sync("plays", "nflverse", s, added)
            print(f"    season {s}: {added:,} plays")
        print(f"  total plays: {n:,}  ({time.time() - t0:.1f}s)")
        return
    else:
        print(f"  [skip] {table}: no handler defined")
        return

    elapsed = time.time() - t0
    print(f"  upserted {n:,} rows  ({elapsed:.1f}s)")
    _log(table, to_load if to_load else [None], loader, n)


def ingest(seasons: list[int], tables: list[str], force: bool = False) -> None:
    loader = PostgresLoader()
    source = NflverseSource()
    try:
        t0 = time.time()
        for table in tables:
            try:
                ingest_table(table, seasons, source, loader, force)
            except Exception as e:
                print(f"  ERROR on {table}: {e}")
                loader.conn.rollback()
        print(f"\n=== done in {time.time() - t0:.1f}s ===")
    finally:
        loader.close()


def main() -> None:
    current_year = datetime.now().year
    parser = argparse.ArgumentParser(description="NFL data ingestion — pure nflverse")
    parser.add_argument(
        "--seasons",
        type=int,
        nargs="+",
        default=list(range(1999, current_year + 1)),
        help="Seasons to ingest (default: 1999..=current year, clamped per-table)",
    )
    parser.add_argument(
        "--tables",
        nargs="+",
        default=None,
        help=f"Subset of tables to ingest (default: all in order). Available: {DEFAULT_ORDER}",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-ingest even if data_sync_log shows prior success",
    )
    args = parser.parse_args()

    tables = args.tables or DEFAULT_ORDER
    unknown = [t for t in tables if t not in DEFAULT_ORDER]
    if unknown:
        print(f"Unknown tables: {unknown}", file=sys.stderr)
        sys.exit(2)

    print("=== NFL Data Ingestion (nflverse) ===")
    print(f"Seasons requested: {args.seasons[0]}..{args.seasons[-1]} ({len(args.seasons)} total)")
    print(f"Tables: {tables}")
    if args.force:
        print("Force mode: ON")
    print()

    ingest(args.seasons, tables, force=args.force)


if __name__ == "__main__":
    main()
