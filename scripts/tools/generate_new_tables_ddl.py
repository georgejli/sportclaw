"""
Introspect nflreadpy schemas for the new supporting tables we're adding in
the rebuild and emit CREATE TABLE DDL for each. Run once, paste into schema.sql.

Tables covered: rosters, rosters_weekly, officials, ftn_charting, participation,
ff_opportunity, team_game_stats, team_season_stats.
"""
from __future__ import annotations

import sys

import nflreadpy as nfl
import polars as pl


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
    return "jsonb"


RESERVED = {"desc", "end", "order", "group", "user"}


def quote(col: str) -> str:
    return f'"{col}"' if col in RESERVED else col


def ddl_for(
    table: str,
    df: pl.DataFrame,
    pk: list[str],
    indexes: list[tuple[str, str]] | None = None,
) -> str:
    lines = [f"CREATE TABLE IF NOT EXISTS {table} ("]
    for name, dtype in zip(df.columns, df.dtypes):
        lines.append(f"    {quote(name)} {pl_to_pg(dtype)},")
    lines[-1] = lines[-1].rstrip(",")
    lines.append(");")
    pk_cols = ", ".join(quote(c) for c in pk)
    lines.append(f"ALTER TABLE {table} ADD CONSTRAINT {table}_pkey PRIMARY KEY ({pk_cols});")
    for name, expr in indexes or []:
        lines.append(f"CREATE INDEX IF NOT EXISTS {name} ON {table} {expr};")
    return "\n".join(lines)


def try_load(label: str, fn, *args, **kwargs) -> pl.DataFrame | None:
    try:
        print(f"-- loading {label}...", file=sys.stderr)
        df = fn(*args, **kwargs)
        print(f"--   rows={len(df):,} cols={len(df.columns)}", file=sys.stderr)
        print(f"--   columns: {df.columns}", file=sys.stderr)
        return df
    except Exception as e:
        print(f"--   FAILED: {e}", file=sys.stderr)
        return None


def main() -> None:
    # Use 2024 — stable, modern, covers all fields.
    out: list[str] = []

    df = try_load("rosters 2024", nfl.load_rosters, seasons=2024)
    if df is not None:
        out.append(ddl_for("rosters", df, pk=["gsis_id", "season"]))

    df = try_load("rosters_weekly 2024", nfl.load_rosters_weekly, seasons=2024)
    if df is not None:
        # PK candidates vary — inspect what we got
        pk_opts = [c for c in ["gsis_id", "season", "week", "team"] if c in df.columns]
        out.append(
            ddl_for(
                "rosters_weekly",
                df,
                pk=pk_opts or ["gsis_id", "season", "week"],
                indexes=[("rosters_weekly_team_season_week_idx", "(team, season, week)")],
            )
        )

    df = try_load("officials 2024", nfl.load_officials, seasons=2024)
    if df is not None:
        pk = [c for c in ["game_id", "official_id"] if c in df.columns]
        out.append(
            ddl_for(
                "officials",
                df,
                pk=pk or ["game_id", "position"],
                indexes=[("officials_name_idx", "(official_name)")],
            )
        )

    df = try_load("ftn_charting 2024", nfl.load_ftn_charting, seasons=2024)
    if df is not None:
        pk = [c for c in ["nflverse_game_id", "nflverse_play_id"] if c in df.columns]
        out.append(ddl_for("ftn_charting", df, pk=pk or ["nflverse_game_id", "nflverse_play_id"]))

    df = try_load("participation 2024", nfl.load_participation, seasons=2024)
    if df is not None:
        pk = [c for c in ["nflverse_game_id", "play_id"] if c in df.columns]
        out.append(ddl_for("participation", df, pk=pk or ["nflverse_game_id", "play_id"]))

    df = try_load("ff_opportunity 2024 weekly", nfl.load_ff_opportunity, seasons=2024, stat_type="weekly")
    if df is not None:
        pk = [c for c in ["player_id", "season", "week"] if c in df.columns]
        out.append(ddl_for("ff_opportunity", df, pk=pk or ["player_id", "season", "week"]))

    df = try_load("team_stats weekly 2024", nfl.load_team_stats, seasons=2024, summary_level="week")
    if df is not None:
        pk = [c for c in ["team", "season", "week"] if c in df.columns]
        out.append(ddl_for("team_game_stats_v2", df, pk=pk or ["team", "season", "week"]))

    df = try_load("team_stats reg 2024", nfl.load_team_stats, seasons=2024, summary_level="reg")
    if df is not None:
        pk = [c for c in ["team", "season"] if c in df.columns]
        out.append(ddl_for("team_season_stats_v2", df, pk=pk or ["team", "season"]))

    print("\n\n".join(out))


if __name__ == "__main__":
    main()
