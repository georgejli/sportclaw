"""
One-off generator: introspect nflreadpy's load_pbp() Polars schema and emit
`CREATE TABLE plays` DDL matching every column verbatim.

Usage:
    python scripts/tools/generate_plays_ddl.py > /tmp/plays_ddl.sql

Then paste the output into schema.sql. Regenerate after nflverse schema bumps.
"""
from __future__ import annotations

import sys

import nflreadpy as nfl
import polars as pl


# Polars → Postgres type mapping. We're conservative: small ints become
# integer, floats become double precision, strings become text, bools become
# boolean. We treat unknown types as text.
def pl_to_pg(dtype: pl.DataType) -> str:
    if dtype == pl.Boolean:
        return "boolean"
    if dtype in (pl.Int8, pl.Int16, pl.Int32, pl.UInt8, pl.UInt16, pl.UInt32):
        return "integer"
    if dtype in (pl.Int64, pl.UInt64):
        return "bigint"
    if dtype in (pl.Float32, pl.Float64):
        return "double precision"
    if dtype == pl.Utf8 or dtype == pl.String:
        return "text"
    if dtype == pl.Date:
        return "date"
    if dtype == pl.Datetime:
        return "timestamptz"
    # Lists/structs collapse to jsonb so we don't lose them
    return "jsonb"


RESERVED = {"desc", "end", "order", "group", "user"}


def quote(col: str) -> str:
    return f'"{col}"' if col in RESERVED else col


def main() -> None:
    # 2024 is a full, modern season — stable schema, all modeled columns present.
    print("-- Loading 2024 PBP to introspect schema...", file=sys.stderr)
    df = nfl.load_pbp(seasons=2024)
    print(f"-- {len(df):,} plays, {len(df.columns)} columns", file=sys.stderr)

    lines = ["CREATE TABLE IF NOT EXISTS plays ("]
    for name, dtype in zip(df.columns, df.dtypes):
        pg = pl_to_pg(dtype)
        lines.append(f"    {quote(name)} {pg},")
    # Drop trailing comma on last col, add PK
    lines[-1] = lines[-1].rstrip(",")
    lines.append(");")
    print("\n".join(lines))

    # Natural key: (game_id, play_id)
    print()
    print("ALTER TABLE plays ADD CONSTRAINT plays_pkey PRIMARY KEY (game_id, play_id);")

    # Indexes the LLM's query patterns need
    print()
    print("-- Indexes")
    indexes = [
        ("plays_season_week_idx", "(season, week)"),
        ("plays_posteam_season_idx", "(posteam, season)"),
        ("plays_defteam_season_idx", "(defteam, season)"),
        ("plays_passer_idx", "(passer_player_id) WHERE passer_player_id IS NOT NULL"),
        ("plays_rusher_idx", "(rusher_player_id) WHERE rusher_player_id IS NOT NULL"),
        ("plays_receiver_idx", "(receiver_player_id) WHERE receiver_player_id IS NOT NULL"),
        ("plays_play_type_down_idx", "(play_type, down)"),
        (
            "plays_passer_epa_idx",
            "(passer_player_id, season) WHERE epa IS NOT NULL AND passer_player_id IS NOT NULL",
        ),
    ]
    for name, expr in indexes:
        print(f"CREATE INDEX IF NOT EXISTS {name} ON plays {expr};")


if __name__ == "__main__":
    main()
