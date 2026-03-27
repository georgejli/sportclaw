"""
NFL Data Ingestion — Multi-source orchestrator.

Routes seasons to the correct data source:
  - 2020-2024: nflverse (via nflreadpy)
  - 2025+:     ESPN hidden API

Usage:
  python scripts/ingest.py                        # loads 2020-2025
  python scripts/ingest.py --seasons 2024 2025    # specific seasons
  python scripts/ingest.py --source espn           # force ESPN for all seasons
  python scripts/ingest.py --source nflverse       # force nflverse for all seasons
  python scripts/ingest.py --force                 # re-ingest even if already synced
"""

import argparse
import os
import sys
import time

# Ensure scripts/ is on the path so subpackage imports work
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sources import NflverseSource, EspnSource
from transformers.id_resolver import IDResolver
from loaders.postgres_loader import PostgresLoader


# Default: nflverse for historical, ESPN for current
NFLVERSE_CUTOFF = 2024  # nflverse covers up to this season


def get_source(source_name: str, id_resolver: IDResolver | None = None):
    if source_name == "nflverse":
        return NflverseSource()
    elif source_name == "espn":
        return EspnSource(id_resolver=id_resolver)
    else:
        raise ValueError(f"Unknown source: {source_name}")


def should_skip(loader, table_name: str, source_name: str, season: int | None, force: bool) -> bool:
    """Return True if this table/source/season was already successfully ingested."""
    if force:
        return False
    return loader.is_synced(table_name, source_name, season)


def filter_unsynced(loader, table_name: str, source_name: str, seasons: list[int], force: bool) -> list[int]:
    """Return only seasons that haven't been successfully ingested yet."""
    if force:
        return seasons
    return [s for s in seasons if not loader.is_synced(table_name, source_name, s)]


def ingest_seasons(seasons: list[int], force_source: str | None = None, force: bool = False):
    """Run ingestion for the given seasons."""
    loader = PostgresLoader()

    # Bootstrap ID resolver from DB (if players already loaded)
    id_resolver = IDResolver()
    try:
        id_resolver.load_from_db(loader.conn)
    except Exception:
        print("  No existing player data for ID resolution; will bootstrap from nflverse")

    # Split seasons by source
    if force_source:
        source_groups = {force_source: seasons}
    else:
        nflverse_seasons = [s for s in seasons if s <= NFLVERSE_CUTOFF]
        espn_seasons = [s for s in seasons if s > NFLVERSE_CUTOFF]
        source_groups = {}
        if nflverse_seasons:
            source_groups["nflverse"] = nflverse_seasons
        if espn_seasons:
            source_groups["espn"] = espn_seasons

    try:
        t0 = time.time()

        for source_name, source_seasons in source_groups.items():
            source = get_source(source_name, id_resolver)
            print(f"\n{'='*60}")
            print(f"Source: {source_name} | Seasons: {source_seasons}")
            print(f"{'='*60}")

            # 1. Teams (only need to do once, prefer nflverse for completeness)
            if source_name == "nflverse" or "nflverse" not in source_groups:
                print("\n--- Teams ---")
                if should_skip(loader, "teams", source_name, None, force):
                    print("  Skipped (already ingested)")
                else:
                    df = source.get_teams()
                    n = loader.load_teams(df)
                    print(f"  Upserted {n} teams")
                    loader.log_sync("teams", source_name, None, n)

            # 2. Players
            print("\n--- Players ---")
            if should_skip(loader, "players", source_name, None, force):
                print("  Skipped (already ingested)")
                # Still refresh ID resolver from existing DB data
                if source_name == "nflverse":
                    id_resolver.load_from_db(loader.conn)
            else:
                df = source.get_players(source_seasons)
                if not df.empty:
                    n = loader.load_players(df)
                    print(f"  Upserted {n} players")
                    loader.log_sync("players", source_name, None, n)

                    # Refresh ID resolver after loading players
                    if source_name == "nflverse":
                        id_resolver.load_from_db(loader.conn)

            # 3. Games
            print("\n--- Games ---")
            games_to_load = filter_unsynced(loader, "games", source_name, source_seasons, force)
            if not games_to_load:
                print("  Skipped (already ingested)")
            else:
                df = source.get_games(games_to_load)
                if not df.empty:
                    n = loader.load_games(df)
                    print(f"  Upserted {n} games")
                    for s in games_to_load:
                        loader.log_sync("games", source_name, s, None)

            # 4. Player Game Stats
            print("\n--- Player Game Stats ---")
            stats_to_load = filter_unsynced(loader, "player_game_stats", source_name, source_seasons, force)
            if not stats_to_load:
                print("  Skipped (already ingested)")
            else:
                df = source.get_player_game_stats(stats_to_load)
                if not df.empty:
                    n = loader.load_player_game_stats(df)
                    print(f"  Upserted {n} player-game stat rows")
                    for s in stats_to_load:
                        loader.log_sync("player_game_stats", source_name, s, None)

            # ============================================================
            # Phase 2: Context Layer (nflverse only — ESPN lacks these)
            # ============================================================
            if source_name == "nflverse":
                # 5. Injuries
                print("\n--- Injuries ---")
                to_load = filter_unsynced(loader, "injuries", source_name, source_seasons, force)
                if not to_load:
                    print("  Skipped (already ingested)")
                else:
                    df = source.get_injuries(to_load)
                    if not df.empty:
                        n = loader.load_injuries(df)
                        print(f"  Upserted {n} injury rows")
                        for s in to_load:
                            loader.log_sync("injuries", source_name, s, None)

                # 6. Snap Counts
                print("\n--- Snap Counts ---")
                to_load = filter_unsynced(loader, "snap_counts", source_name, source_seasons, force)
                if not to_load:
                    print("  Skipped (already ingested)")
                else:
                    df = source.get_snap_counts(to_load)
                    if not df.empty:
                        n = loader.load_snap_counts(df)
                        print(f"  Upserted {n} snap count rows")
                        for s in to_load:
                            loader.log_sync("snap_counts", source_name, s, None)

                # 7. Advanced Passing Stats
                print("\n--- Advanced Passing Stats ---")
                to_load = filter_unsynced(loader, "advanced_passing_stats", source_name, source_seasons, force)
                if not to_load:
                    print("  Skipped (already ingested)")
                else:
                    df = source.get_advanced_passing(to_load)
                    if not df.empty:
                        n = loader.load_advanced_passing(df)
                        print(f"  Upserted {n} advanced passing rows")
                        for s in to_load:
                            loader.log_sync("advanced_passing_stats", source_name, s, None)

                # 8. Advanced Rushing Stats
                print("\n--- Advanced Rushing Stats ---")
                to_load = filter_unsynced(loader, "advanced_rushing_stats", source_name, source_seasons, force)
                if not to_load:
                    print("  Skipped (already ingested)")
                else:
                    df = source.get_advanced_rushing(to_load)
                    if not df.empty:
                        n = loader.load_advanced_rushing(df)
                        print(f"  Upserted {n} advanced rushing rows")
                        for s in to_load:
                            loader.log_sync("advanced_rushing_stats", source_name, s, None)

                # 9. Advanced Receiving Stats
                print("\n--- Advanced Receiving Stats ---")
                to_load = filter_unsynced(loader, "advanced_receiving_stats", source_name, source_seasons, force)
                if not to_load:
                    print("  Skipped (already ingested)")
                else:
                    df = source.get_advanced_receiving(to_load)
                    if not df.empty:
                        n = loader.load_advanced_receiving(df)
                        print(f"  Upserted {n} advanced receiving rows")
                        for s in to_load:
                            loader.log_sync("advanced_receiving_stats", source_name, s, None)

                # 10. Next Gen Stats
                print("\n--- Next Gen Stats ---")
                to_load = filter_unsynced(loader, "nextgen_stats", source_name, source_seasons, force)
                if not to_load:
                    print("  Skipped (already ingested)")
                else:
                    df = source.get_nextgen_stats(to_load)
                    if not df.empty:
                        n = loader.load_nextgen_stats(df)
                        print(f"  Upserted {n} nextgen stat rows")
                        for s in to_load:
                            loader.log_sync("nextgen_stats", source_name, s, None)

                # 11. Depth Charts
                print("\n--- Depth Charts ---")
                to_load = filter_unsynced(loader, "depth_charts", source_name, source_seasons, force)
                if not to_load:
                    print("  Skipped (already ingested)")
                else:
                    df = source.get_depth_charts(to_load)
                    if not df.empty:
                        n = loader.load_depth_charts(df)
                        print(f"  Upserted {n} depth chart rows")
                        for s in to_load:
                            loader.log_sync("depth_charts", source_name, s, None)

                # 12. Draft Picks
                print("\n--- Draft Picks ---")
                to_load = filter_unsynced(loader, "draft_picks", source_name, source_seasons, force)
                if not to_load:
                    print("  Skipped (already ingested)")
                else:
                    df = source.get_draft_picks(to_load)
                    if not df.empty:
                        n = loader.load_draft_picks(df)
                        print(f"  Upserted {n} draft pick rows")
                        for s in to_load:
                            loader.log_sync("draft_picks", source_name, s, None)

                # 13. Combine Results
                print("\n--- Combine Results ---")
                to_load = filter_unsynced(loader, "combine_results", source_name, source_seasons, force)
                if not to_load:
                    print("  Skipped (already ingested)")
                else:
                    df = source.get_combine_results(to_load)
                    if not df.empty:
                        n = loader.load_combine_results(df)
                        print(f"  Upserted {n} combine result rows")
                        for s in to_load:
                            loader.log_sync("combine_results", source_name, s, None)

        elapsed = time.time() - t0
        print(f"\n{'='*60}")
        print(f"Done in {elapsed:.1f}s")
        print(f"{'='*60}")

        # Print summary
        summary_tables = [
            "teams", "players", "games", "player_game_stats",
            "injuries", "snap_counts",
            "advanced_passing_stats", "advanced_rushing_stats", "advanced_receiving_stats",
            "nextgen_stats", "depth_charts", "draft_picks", "combine_results",
        ]
        with loader.conn.cursor() as cur:
            for table in summary_tables:
                cur.execute(f"SELECT COUNT(*) FROM {table}")
                count = cur.fetchone()[0]
                print(f"  {table}: {count:,} rows")

    except Exception as e:
        loader.conn.rollback()
        print(f"ERROR: {e}", file=sys.stderr)
        raise
    finally:
        loader.close()


def main():
    parser = argparse.ArgumentParser(description="NFL data ingestion (multi-source)")
    parser.add_argument(
        "--seasons", type=int, nargs="+",
        default=list(range(2020, 2026)),
        help="Seasons to ingest (default: 2020-2025)",
    )
    parser.add_argument(
        "--source", choices=["nflverse", "espn"],
        default=None,
        help="Force a specific data source for all seasons",
    )
    parser.add_argument(
        "--force", action="store_true",
        help="Force re-ingestion even if data_sync_log shows prior success",
    )
    args = parser.parse_args()

    print(f"=== NFL Data Ingestion ===")
    print(f"Seasons: {args.seasons}")
    if args.force:
        print(f"Force mode: ON (ignoring sync log)")
    if args.source:
        print(f"Forced source: {args.source}")
    else:
        nfl_s = [s for s in args.seasons if s <= NFLVERSE_CUTOFF]
        espn_s = [s for s in args.seasons if s > NFLVERSE_CUTOFF]
        if nfl_s:
            print(f"  nflverse: {nfl_s}")
        if espn_s:
            print(f"  espn: {espn_s}")
    print()

    ingest_seasons(args.seasons, force_source=args.source, force=args.force)


if __name__ == "__main__":
    main()
