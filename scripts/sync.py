"""
Weekly sync: fetch latest week's games and stats from ESPN.

Usage:
  python scripts/sync.py                    # sync current season, latest week
  python scripts/sync.py --season 2025 --week 10   # sync specific week
  python scripts/sync.py --dry-run          # print what would be fetched, don't write
"""

import argparse
import os
import sys
import time
from datetime import datetime

# Ensure scripts/ is on the path so subpackage imports work
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sources.espn_source import EspnSource
from transformers.id_resolver import IDResolver
from loaders.postgres_loader import PostgresLoader


def get_current_nfl_season() -> int:
    """Estimate the current NFL season based on date.
    NFL season year = calendar year for Sep-Dec, calendar year - 1 for Jan-Feb."""
    now = datetime.now()
    if now.month >= 9:
        return now.year
    elif now.month <= 2:
        return now.year - 1
    else:
        # Offseason (Mar-Aug): return the upcoming season
        return now.year


def sync_week(season: int, week: int | None = None, dry_run: bool = False):
    """Sync a single week of data from ESPN."""
    loader = PostgresLoader()

    # Bootstrap ID resolver from existing player data
    id_resolver = IDResolver()
    try:
        id_resolver.load_from_db(loader.conn)
    except Exception:
        print("WARNING: Could not load ID mappings from DB")

    source = EspnSource(id_resolver=id_resolver)

    try:
        # Discover games for the week
        if week is not None:
            weeks = [week]
        else:
            # Find the latest week with games by scanning backwards
            weeks = []
            for w in range(18, 0, -1):
                events = source._get_event_ids(season, w)
                if events:
                    weeks = [w]
                    print(f"  Latest week with games: {w}")
                    break

        if not weeks:
            print("  No games found for any week.")
            return

        for w in weeks:
            print(f"\n--- Season {season}, Week {w} ---")

            # Get event IDs for this week
            event_ids = source._get_event_ids(season, w)
            print(f"  Found {len(event_ids)} games")

            if dry_run:
                for eid in event_ids:
                    print(f"    Would fetch event {eid}")
                continue

            # Fetch games
            games_data = []
            stats_data = []
            for eid in event_ids:
                print(f"  Fetching game {eid}...")
                try:
                    summary = source._get_game_summary(eid)
                except Exception as e:
                    print(f"    WARNING: Failed: {e}")
                    continue

                game_info = source._parse_game_info(summary, eid)
                if game_info is None:
                    continue

                home = game_info["home_team_abbr"]
                away = game_info["away_team_abbr"]
                game_info["game_id"] = f"{season}_{w:02d}_{away}_{home}"
                game_info["season"] = season
                game_info["season_type"] = "REG"
                game_info["week"] = w
                games_data.append(game_info)

                player_stats = source._parse_player_stats(summary, eid)
                for ps in player_stats:
                    if ps["team_abbr"] == home:
                        ps["opponent_team_abbr"] = away
                    else:
                        ps["opponent_team_abbr"] = home
                    ps["season"] = season
                    ps["week"] = w
                    ps["season_type"] = "REG"
                    ps["game_id_nflverse"] = game_info["game_id"]

                    # Resolve player ID
                    espn_id = ps.get("espn_id")
                    if espn_id and id_resolver:
                        gsis = id_resolver.espn_to_gsis(int(espn_id))
                        ps["gsis_id"] = gsis or f"ESPN-{espn_id}"
                    elif espn_id:
                        ps["gsis_id"] = f"ESPN-{espn_id}"

                    stats_data.append(ps)

            # Load games
            import pandas as pd
            if games_data:
                df_games = pd.DataFrame(games_data)
                n = loader.load_games(df_games)
                print(f"  Upserted {n} games")
                loader.log_sync("games", "espn", season, n)

            # Load player stats
            if stats_data:
                df_stats = pd.DataFrame(stats_data)
                n = loader.load_player_game_stats(df_stats)
                print(f"  Upserted {n} player-game stat rows")
                loader.log_sync("player_game_stats", "espn", season, n)

        print("\nSync complete.")

    except Exception as e:
        loader.conn.rollback()
        print(f"ERROR: {e}", file=sys.stderr)
        raise
    finally:
        loader.close()


def main():
    parser = argparse.ArgumentParser(description="Weekly NFL data sync from ESPN")
    parser.add_argument("--season", type=int, default=get_current_nfl_season())
    parser.add_argument("--week", type=int, default=None, help="Week to sync (default: latest)")
    parser.add_argument("--dry-run", action="store_true", help="Print what would be fetched")
    args = parser.parse_args()

    print(f"=== NFL Weekly Sync ===")
    print(f"Season: {args.season}, Week: {args.week or 'latest'}")
    print()

    sync_week(args.season, args.week, args.dry_run)


if __name__ == "__main__":
    main()
