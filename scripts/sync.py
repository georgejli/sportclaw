"""
Weekly sync — thin wrapper around ingest.py for the current season.

During the rebuild, ESPN was removed from the batch ingest path. nflverse now
owns everything (including 2025). This wrapper just re-runs the standard
ingestion for the current season with --force so the latest nightly build is
pulled in.

Usage:
  python scripts/sync.py                    # current season, all tables
  python scripts/sync.py --season 2025      # explicit season
  python scripts/sync.py --tables plays     # subset
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ingest import DEFAULT_ORDER, ingest


def get_current_nfl_season() -> int:
    now = datetime.now()
    if now.month >= 9:
        return now.year
    if now.month <= 2:
        return now.year - 1
    return now.year


def main() -> None:
    parser = argparse.ArgumentParser(description="Weekly sync (nflverse, current season)")
    parser.add_argument("--season", type=int, default=get_current_nfl_season())
    parser.add_argument("--tables", nargs="+", default=None)
    args = parser.parse_args()

    tables = args.tables or DEFAULT_ORDER
    print(f"=== Weekly sync: {args.season}, tables={tables} ===")
    ingest([args.season], tables, force=True)


if __name__ == "__main__":
    main()
