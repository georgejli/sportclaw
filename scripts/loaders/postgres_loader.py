"""Generic Postgres loader with upsert (INSERT ON CONFLICT UPDATE) logic."""

import io
import os

import numpy as np
import pandas as pd
import psycopg2
from psycopg2.extras import execute_values

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://sportclaw:sportclaw@localhost:5432/sportclaw",
)


class PostgresLoader:
    def __init__(self, conn=None):
        self.conn = conn or self._connect()

    @staticmethod
    def _connect():
        conn = psycopg2.connect(DATABASE_URL)
        conn.autocommit = False
        return conn

    def close(self):
        if self.conn:
            self.conn.close()

    # ------------------------------------------------------------------
    # Lookup helpers
    # ------------------------------------------------------------------

    def get_valid_teams(self) -> set[str]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT team_abbr FROM teams")
            return {r[0] for r in cur.fetchall()}

    def get_player_lookup(self) -> dict[str, int]:
        """Return {gsis_id: players.id}."""
        with self.conn.cursor() as cur:
            cur.execute("SELECT id, gsis_id FROM players")
            return {gsis: pid for pid, gsis in cur.fetchall()}

    def get_game_lookup(self) -> dict[tuple, int]:
        """Return {(season, week, team_abbr): games.id} for both home and away teams."""
        with self.conn.cursor() as cur:
            cur.execute("SELECT id, season, week, home_team_abbr, away_team_abbr FROM games")
            lookup = {}
            for gid, season, week, home, away in cur.fetchall():
                lookup[(season, week, home)] = gid
                lookup[(season, week, away)] = gid
            return lookup

    def get_game_id_lookup(self) -> dict[str, int]:
        """Return {game_id: games.id}."""
        with self.conn.cursor() as cur:
            cur.execute("SELECT id, game_id FROM games")
            return {game_id: gid for gid, game_id in cur.fetchall()}

    # ------------------------------------------------------------------
    # Generic upsert
    # ------------------------------------------------------------------

    def upsert(self, table: str, df: pd.DataFrame, conflict_cols: list[str],
               update_cols: list[str] | None = None, page_size: int = 1000) -> int:
        """Generic upsert: INSERT ... ON CONFLICT (conflict_cols) DO UPDATE SET ...

        If update_cols is None, updates ALL columns except conflict_cols.
        If conflict_cols is empty, plain INSERT (no ON CONFLICT clause).
        Returns number of rows upserted.
        """
        if df.empty:
            return 0

        # Deduplicate on conflict columns to avoid "cannot affect row a second time"
        if conflict_cols:
            df = df.drop_duplicates(subset=conflict_cols, keep="last")

        columns = list(df.columns)

        if update_cols is None:
            update_cols = [c for c in columns if c not in conflict_cols]

        # Replace NaN/NaT with None for Postgres
        df = df.replace({np.nan: None, pd.NaT: None})

        # Build SQL. Double-quote every column name so Postgres reserved
        # words like `desc` (used in the plays play-description column) don't
        # break the statement. nflverse ships several reserved words across
        # its schemas — quoting universally is the only safe general fix.
        def q(c): return f'"{c}"'
        col_list = ", ".join(q(c) for c in columns)
        conflict_list = ", ".join(q(c) for c in conflict_cols)
        update_set = ", ".join(f"{q(c)} = EXCLUDED.{q(c)}" for c in update_cols)

        # Only add updated_at if the table actually has it. The new nflverse
        # tables use nflverse-native column names only — no created_at/updated_at.
        tables_without_updated_at = {
            "draft_picks", "combine_results", "news_items", "trades", "data_sync_log",
            # Rebuild-era tables (nflverse-native columns only):
            "rosters", "rosters_weekly", "officials", "ftn_charting", "participation",
            "ff_opportunity", "team_game_stats", "team_season_stats", "plays",
            "contracts",
        }
        if update_set and table not in tables_without_updated_at:
            update_set += ', "updated_at" = NOW()'

        if not conflict_cols:
            sql = f"INSERT INTO {table} ({col_list}) VALUES %s"
        elif update_set:
            sql = f"""
                INSERT INTO {table} ({col_list})
                VALUES %s
                ON CONFLICT ({conflict_list}) DO UPDATE SET
                    {update_set}
            """
        else:
            sql = f"""
                INSERT INTO {table} ({col_list})
                VALUES %s
                ON CONFLICT ({conflict_list}) DO NOTHING
            """

        rows = [tuple(row) for row in df.itertuples(index=False, name=None)]

        with self.conn.cursor() as cur:
            execute_values(cur, sql, rows, page_size=page_size)
        self.conn.commit()
        return len(rows)

    # ------------------------------------------------------------------
    # Bulk COPY path — dramatically faster than upsert for first-time loads.
    # Used by the plays ingest (1.3M rows for 1999–present).
    # ------------------------------------------------------------------

    def bulk_copy(self, table: str, df: pd.DataFrame) -> int:
        """Load DataFrame into `table` using Postgres COPY FROM STDIN.

        Much faster than execute_values for large empty-table ingests.
        The target table must have no conflicting rows — this performs a raw
        INSERT with no conflict handling. Use upsert() for re-runs.

        Handles a common pandas/Polars trap: columns with missing values get
        promoted to float64, so a whole-number integer like 61 arrives as 61.0.
        We query the target table's column types and cast float → int string
        for any column whose target type is integer/bigint/smallint.
        """
        if df.empty:
            return 0

        # Look up target column types so we can coerce floats to ints cleanly.
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT column_name, data_type
                FROM information_schema.columns
                WHERE table_name = %s
                """,
                (table,),
            )
            pg_types = {name: dtype for name, dtype in cur.fetchall()}

        int_cols = {
            c
            for c, t in pg_types.items()
            if t in ("integer", "bigint", "smallint")
        }

        # Nulls must be \N in the COPY stream
        df = df.replace({np.nan: None, pd.NaT: None})
        columns = list(df.columns)
        col_list = ", ".join(f'"{c}"' for c in columns)

        buf = io.StringIO()
        for row in df.itertuples(index=False, name=None):
            fields = []
            for col, v in zip(columns, row):
                if v is None:
                    fields.append("\\N")
                    continue
                # Coerce whole-number floats to ints for integer target columns
                if col in int_cols and isinstance(v, float):
                    if v != v:  # NaN safety
                        fields.append("\\N")
                        continue
                    v = int(v)
                s = str(v)
                # Escape backslash, tab, newline, carriage return
                s = (
                    s.replace("\\", "\\\\")
                     .replace("\t", "\\t")
                     .replace("\n", "\\n")
                     .replace("\r", "\\r")
                )
                fields.append(s)
            buf.write("\t".join(fields))
            buf.write("\n")
        buf.seek(0)

        with self.conn.cursor() as cur:
            cur.copy_expert(
                f"COPY {table} ({col_list}) FROM STDIN WITH (FORMAT text, NULL '\\N')",
                buf,
            )
        self.conn.commit()
        return len(df)

    def table_empty(self, table: str) -> bool:
        with self.conn.cursor() as cur:
            cur.execute(f"SELECT EXISTS (SELECT 1 FROM {table} LIMIT 1)")
            return not cur.fetchone()[0]

    def backfill_team_game_stats_game_id(self) -> int:
        """Populate team_game_stats.game_id from games via (season, week, team).

        nflverse ships game_id inconsistently across seasons in load_team_stats.
        Since games.game_id is the same nflverse string ID and team_game_stats
        rows map 1:1 to games by (season, week, team), we can backfill every
        missing value in a single UPDATE. Returns the number of rows updated.
        """
        sql = """
            UPDATE team_game_stats tgs
               SET game_id = g.game_id
              FROM games g
             WHERE tgs.game_id IS NULL
               AND tgs.season = g.season
               AND tgs.week   = g.week
               AND (tgs.team = g.home_team_abbr OR tgs.team = g.away_team_abbr)
        """
        with self.conn.cursor() as cur:
            cur.execute(sql)
            updated = cur.rowcount
        self.conn.commit()
        return updated

    # ------------------------------------------------------------------
    # Table-specific loaders
    # ------------------------------------------------------------------

    def load_teams(self, df: pd.DataFrame) -> int:
        expected = [
            "team_abbr", "franchise_abbr",
            "team_name", "team_nick", "team_city",
            "team_conference", "team_division",
            "team_color_primary", "team_color_secondary",
            "team_logo_url", "team_wordmark_url",
        ]
        df = self._ensure_columns(df, expected)
        return self.upsert("teams", df, conflict_cols=["team_abbr"])

    def load_players(self, df: pd.DataFrame, valid_teams: set[str] | None = None) -> int:
        if valid_teams is None:
            valid_teams = self.get_valid_teams()

        # Validate team FKs
        if "current_team_abbr" in df.columns:
            df["current_team_abbr"] = df["current_team_abbr"].where(
                df["current_team_abbr"].isin(valid_teams), other=None
            )
        if "draft_team_abbr" in df.columns:
            df["draft_team_abbr"] = df["draft_team_abbr"].where(
                df["draft_team_abbr"].isin(valid_teams), other=None
            )

        # Duplicate rookie_season into entry_year if needed
        if "entry_year" not in df.columns and "rookie_year" not in df.columns:
            pass  # source may not have this
        elif "entry_year" not in df.columns:
            df["entry_year"] = df.get("rookie_year")

        expected = [
            "gsis_id", "pfr_id", "espn_id", "full_name", "short_name",
            "position", "position_group", "current_team_abbr",
            "jersey_number", "status", "height_inches", "weight_pounds",
            "birth_date", "college", "headshot_url",
            "draft_year", "draft_round", "draft_pick", "draft_team_abbr",
            "entry_year", "rookie_year",
        ]
        df = self._ensure_columns(df, expected)
        return self.upsert("players", df, conflict_cols=["gsis_id"])

    def load_games(self, df: pd.DataFrame, valid_teams: set[str] | None = None) -> int:
        if valid_teams is None:
            valid_teams = self.get_valid_teams()

        # Handle season_type from nflverse game_type
        if "_game_type" in df.columns:
            df["season_type"] = df["_game_type"].map(
                lambda gt: "REG" if gt == "REG" else "POST"
            )
            df = df.drop(columns=["_game_type"])
        elif "season_type" not in df.columns:
            df["season_type"] = "REG"

        # Filter out games with unknown teams
        if "home_team_abbr" in df.columns and "away_team_abbr" in df.columns:
            mask = df["home_team_abbr"].isin(valid_teams) & df["away_team_abbr"].isin(valid_teams)
            skipped = (~mask).sum()
            if skipped:
                print(f"    Skipped {skipped} games with unknown teams")
            df = df[mask]

        # Cast overtime from int (0/1) to bool for Postgres
        if "overtime" in df.columns:
            df["overtime"] = df["overtime"].map(
                lambda v: bool(v) if pd.notna(v) else None
            )

        expected = [
            "game_id", "espn_game_id", "season", "season_type", "week",
            "game_date", "game_time_eastern", "game_day_of_week",
            "home_team_abbr", "away_team_abbr",
            "home_score", "away_score", "result", "total_points", "overtime",
            "location", "stadium", "roof", "surface", "temperature_f", "wind_mph",
            "spread_line", "total_line", "home_moneyline", "away_moneyline",
            "referee",
        ]
        df = self._ensure_columns(df, expected)
        return self.upsert("games", df, conflict_cols=["game_id"])

    def load_player_game_stats(self, df: pd.DataFrame) -> int:
        player_lookup = self.get_player_lookup()
        game_lookup = self.get_game_lookup()

        # Handle season_type normalization
        if "_season_type_raw" in df.columns:
            df["season_type"] = df["_season_type_raw"].map(
                lambda st: "REG" if st == "REG" else "POST"
            )
            df = df.drop(columns=["_season_type_raw"])

        # Resolve player_id from gsis_id
        gsis_col = "_gsis_id" if "_gsis_id" in df.columns else "gsis_id"
        if gsis_col in df.columns:
            df["player_id"] = df[gsis_col].map(player_lookup)
            df = df.drop(columns=[gsis_col])

        # Resolve game_id from (season, week, team_abbr)
        if "game_id_nflverse" in df.columns:
            game_id_map = self.get_game_id_lookup()
            df["game_id"] = df["game_id_nflverse"].map(game_id_map)
            df = df.drop(columns=["game_id_nflverse"])
        elif "game_id" not in df.columns:
            df["game_id"] = df.apply(
                lambda row: game_lookup.get((
                    int(row["season"]), int(row["week"]), row["team_abbr"]
                )) if pd.notna(row.get("team_abbr")) else None,
                axis=1,
            )
        elif df["game_id"].dtype == object:
            game_id_map = self.get_game_id_lookup()
            df["game_id"] = df["game_id"].map(game_id_map)

        # Drop rows we couldn't resolve
        before = len(df)
        df = df.dropna(subset=["player_id", "game_id"])
        skipped = before - len(df)
        if skipped:
            print(f"    Skipped {skipped} rows (unresolved player or game)")

        df["player_id"] = df["player_id"].astype(int)
        df["game_id"] = df["game_id"].astype(int)

        # Compute half-PPR if not present
        if "fantasy_points_half_ppr" not in df.columns:
            std = pd.to_numeric(df.get("fantasy_points_standard"), errors="coerce")
            ppr = pd.to_numeric(df.get("fantasy_points_ppr"), errors="coerce")
            df["fantasy_points_half_ppr"] = ((std + ppr) / 2).round(2)

        # Share metrics occasionally contain inf when an upstream team total
        # is zero (affects ~3 rows in 1999-2001). NUMERIC(5,4) cannot hold
        # infinity — null them so the row still loads.
        for col in ("target_share", "air_yards_share", "wopr"):
            if col in df.columns:
                df[col] = df[col].replace([np.inf, -np.inf], None)

        # Drop ESPN-specific columns not in schema
        drop_cols = [c for c in df.columns if c in (
            "espn_id", "display_name", "passer_rating",
            "rushing_longest", "receiving_longest",
            "fumbles", "fumbles_lost", "espn_game_id", "position",
        )]
        df = df.drop(columns=drop_cols, errors="ignore")

        expected = [
            "player_id", "game_id", "season", "week", "season_type",
            "team_abbr", "opponent_team_abbr",
            "completions", "pass_attempts", "passing_yards", "passing_touchdowns",
            "interceptions", "sacks", "sack_yards", "sack_fumbles", "sack_fumbles_lost",
            "passing_air_yards", "passing_yards_after_catch", "passing_first_downs",
            "passing_2pt_conversions", "passing_epa", "dakota",
            "carries", "rushing_yards", "rushing_touchdowns", "rushing_fumbles",
            "rushing_fumbles_lost", "rushing_first_downs", "rushing_2pt_conversions",
            "rushing_epa",
            "receptions", "targets", "receiving_yards", "receiving_touchdowns",
            "receiving_fumbles", "receiving_fumbles_lost", "receiving_air_yards",
            "receiving_yards_after_catch", "receiving_first_downs",
            "receiving_2pt_conversions", "receiving_epa",
            "target_share", "air_yards_share", "wopr",
            "fantasy_points_standard", "fantasy_points_half_ppr", "fantasy_points_ppr",
            "field_goal_attempts", "field_goal_makes", "field_goal_yards_long",
            "extra_point_attempts", "extra_point_makes",
            "special_teams_touchdowns",
        ]
        df = self._ensure_columns(df, expected)
        return self.upsert("player_game_stats", df,
                           conflict_cols=["player_id", "game_id"])

    # ------------------------------------------------------------------
    # Phase 2 loaders
    # ------------------------------------------------------------------

    def get_pfr_player_lookup(self) -> dict[str, int]:
        """Return {pfr_id: players.id}."""
        with self.conn.cursor() as cur:
            cur.execute("SELECT id, pfr_id FROM players WHERE pfr_id IS NOT NULL")
            return {pfr: pid for pid, pfr in cur.fetchall()}

    def get_gsis_player_lookup(self) -> dict[str, int]:
        """Return {gsis_id: players.id}."""
        return self.get_player_lookup()

    def _resolve_pfr_player_and_game(self, df: pd.DataFrame) -> pd.DataFrame:
        """Resolve player_id from _pfr_id and game_id from _nflverse_game_id."""
        pfr_lookup = self.get_pfr_player_lookup()
        game_id_lookup = self.get_game_id_lookup()

        if "_pfr_id" in df.columns:
            df["player_id"] = df["_pfr_id"].map(pfr_lookup)
            df = df.drop(columns=["_pfr_id"])

        if "_nflverse_game_id" in df.columns:
            df["game_id"] = df["_nflverse_game_id"].map(game_id_lookup)
            df = df.drop(columns=["_nflverse_game_id"])

        before = len(df)
        df = df.dropna(subset=["player_id", "game_id"])
        skipped = before - len(df)
        if skipped:
            print(f"    Skipped {skipped} rows (unresolved player or game)")

        df["player_id"] = df["player_id"].astype(int)
        df["game_id"] = df["game_id"].astype(int)
        return df

    def _resolve_gsis_player(self, df: pd.DataFrame) -> pd.DataFrame:
        """Resolve player_id from _gsis_id."""
        player_lookup = self.get_player_lookup()

        if "_gsis_id" in df.columns:
            df["player_id"] = df["_gsis_id"].map(player_lookup)
            df = df.drop(columns=["_gsis_id"])

        before = len(df)
        df = df.dropna(subset=["player_id"])
        skipped = before - len(df)
        if skipped:
            print(f"    Skipped {skipped} rows (unresolved player)")

        df["player_id"] = df["player_id"].astype(int)
        return df

    def _resolve_game_from_season_week_team(self, df: pd.DataFrame) -> pd.DataFrame:
        """Resolve game_id from (season, week, team_abbr) using game_lookup."""
        if "game_id" not in df.columns:
            game_lookup = self.get_game_lookup()
            team_col = "_team_abbr" if "_team_abbr" in df.columns else "team_abbr"
            df["game_id"] = df.apply(
                lambda row: game_lookup.get((
                    int(row["season"]), int(row["week"]), row[team_col]
                )) if pd.notna(row.get(team_col)) else None,
                axis=1,
            )
            if "_team_abbr" in df.columns:
                df = df.drop(columns=["_team_abbr"])
        return df

    def load_injuries(self, df: pd.DataFrame) -> int:
        df = self._resolve_gsis_player(df)

        # Resolve game_id from (season, week, team) — injuries don't have game_id
        # We don't have team in the injury data, so game_id stays NULL
        if "game_id" not in df.columns:
            df["game_id"] = None

        # Handle game_type → season_type
        if "_game_type" in df.columns:
            df = df.drop(columns=["_game_type"])

        # The nflverse injury data has secondary injury and practice status
        # as separate columns — merge them or keep what schema expects
        if "_injury_secondary" in df.columns:
            df = df.drop(columns=["_injury_secondary"])
        if "_practice_injury" in df.columns:
            df = df.drop(columns=["_practice_injury"])
        if "_practice_status" in df.columns:
            df = df.drop(columns=["_practice_status"])

        expected = [
            "player_id", "season", "week", "game_id",
            "report_status", "injury_type", "date_modified",
        ]
        df = self._ensure_columns(df, expected)
        df["injury_type"] = df["injury_type"].fillna("Unknown")
        return self.upsert("injuries", df, conflict_cols=["player_id", "season", "week", "injury_type"])

    def load_advanced_passing(self, df: pd.DataFrame) -> int:
        df = self._resolve_pfr_player_and_game(df)
        expected = [
            "player_id", "game_id", "season", "week",
            "times_blitzed", "times_hurried", "times_hit",
            "times_pressured", "pressure_rate",
            "bad_throws", "bad_throw_rate",
            "drop_count", "drop_rate",
        ]
        df = self._ensure_columns(df, expected)
        return self.upsert("advanced_passing_stats", df,
                           conflict_cols=["player_id", "game_id"])

    def load_advanced_rushing(self, df: pd.DataFrame) -> int:
        df = self._resolve_pfr_player_and_game(df)
        expected = [
            "player_id", "game_id", "season", "week",
            "yards_before_contact", "yards_before_contact_avg",
            "yards_after_contact", "yards_after_contact_avg",
            "broken_tackles",
        ]
        df = self._ensure_columns(df, expected)
        return self.upsert("advanced_rushing_stats", df,
                           conflict_cols=["player_id", "game_id"])

    def load_advanced_receiving(self, df: pd.DataFrame) -> int:
        df = self._resolve_pfr_player_and_game(df)
        expected = [
            "player_id", "game_id", "season", "week",
            "broken_tackles", "drops", "drop_rate",
        ]
        df = self._ensure_columns(df, expected)
        return self.upsert("advanced_receiving_stats", df,
                           conflict_cols=["player_id", "game_id"])

    def load_snap_counts(self, df: pd.DataFrame) -> int:
        pfr_lookup = self.get_pfr_player_lookup()
        game_id_lookup = self.get_game_id_lookup()

        if "_pfr_id" in df.columns:
            df["player_id"] = df["_pfr_id"].map(pfr_lookup)
            df = df.drop(columns=["_pfr_id"])

        if "_nflverse_game_id" in df.columns:
            df["game_id"] = df["_nflverse_game_id"].map(game_id_lookup)
            df = df.drop(columns=["_nflverse_game_id"])
        elif "game_id" not in df.columns:
            # Resolve from season/week/team
            df = self._resolve_game_from_season_week_team(df)

        before = len(df)
        df = df.dropna(subset=["player_id", "game_id"])
        skipped = before - len(df)
        if skipped:
            print(f"    Skipped {skipped} rows (unresolved player or game)")

        df["player_id"] = df["player_id"].astype(int)
        df["game_id"] = df["game_id"].astype(int)

        expected = [
            "player_id", "game_id", "season", "week",
            "offense_snaps", "offense_snap_pct",
            "defense_snaps", "defense_snap_pct",
            "special_teams_snaps", "special_teams_snap_pct",
        ]
        df = self._ensure_columns(df, expected)
        return self.upsert("snap_counts", df,
                           conflict_cols=["player_id", "game_id"])

    def load_nextgen_stats(self, df: pd.DataFrame) -> int:
        df = self._resolve_gsis_player(df)

        expected = [
            "player_id", "season", "week", "season_type", "stat_type",
            "avg_time_to_throw", "avg_completed_air_yards",
            "avg_intended_air_yards", "avg_air_yards_differential",
            "aggressiveness_pct", "max_completed_air_distance",
            "avg_air_yards_to_sticks", "completion_pct_above_expectation",
            "passer_rating",
            "efficiency", "rush_attempts_over_8_yd_pct",
            "avg_rush_yards", "expected_rush_yards",
            "rush_yards_over_expected", "rush_yards_over_expected_per_attempt",
            "rush_pct_over_expected",
            "avg_cushion", "avg_separation",
            "avg_intended_air_yards_rec",
            "catch_pct_above_expectation", "avg_yac_above_expectation",
        ]
        df = self._ensure_columns(df, expected)
        return self.upsert("nextgen_stats", df,
                           conflict_cols=["player_id", "season", "week", "stat_type"])

    def load_depth_charts(self, df: pd.DataFrame) -> int:
        df = self._resolve_gsis_player(df)

        # Drop rows with NULL week or depth_position (required for unique constraint)
        df = df.dropna(subset=["week", "depth_position"])

        expected = [
            "player_id", "season", "week", "team_abbr",
            "depth_position", "depth_order", "formation",
        ]
        df = self._ensure_columns(df, expected)
        return self.upsert("depth_charts", df,
                           conflict_cols=["player_id", "season", "week", "depth_position"])

    def load_draft_picks(self, df: pd.DataFrame) -> int:
        # Resolve player_id from gsis_id (many draft picks won't have one)
        player_lookup = self.get_player_lookup()
        if "_gsis_id" in df.columns:
            df["player_id"] = df["_gsis_id"].map(player_lookup)
            df = df.drop(columns=["_gsis_id"])
        elif "player_id" not in df.columns:
            df["player_id"] = None

        # player_id can be NULL for draft picks (players who never got a gsis_id)
        if "player_id" in df.columns:
            df["player_id"] = df["player_id"].apply(
                lambda x: int(x) if pd.notna(x) else None
            )

        expected = [
            "player_id", "season", "round", "pick_overall", "team_abbr",
            "pfr_player_name", "college", "position", "age_at_draft",
            "career_av", "draft_round_av", "games_played", "years_as_starter",
        ]
        df = self._ensure_columns(df, expected)
        return self.upsert("draft_picks", df,
                           conflict_cols=["season", "pick_overall"])

    @staticmethod
    def _convert_height_to_inches(val):
        """Convert height like '6-2' or '6' 2\"' to total inches."""
        if pd.isna(val):
            return None
        s = str(val).strip()
        # "6-2" format
        if "-" in s:
            parts = s.split("-")
            try:
                return int(parts[0]) * 12 + int(parts[1])
            except (ValueError, IndexError):
                return None
        # Already numeric
        try:
            v = float(s)
            return int(v) if v < 100 else None  # likely already inches
        except ValueError:
            return None

    def load_combine_results(self, df: pd.DataFrame) -> int:
        # Convert height from "6-2" format to inches
        if "height_inches" in df.columns:
            df["height_inches"] = df["height_inches"].apply(self._convert_height_to_inches)

        # Resolve player_id from pfr_id
        pfr_lookup = self.get_pfr_player_lookup()
        if "_pfr_id" in df.columns:
            df["player_id"] = df["_pfr_id"].map(pfr_lookup)
            df = df.drop(columns=["_pfr_id"])
        elif "player_id" not in df.columns:
            df["player_id"] = None

        if "player_id" in df.columns:
            df["player_id"] = df["player_id"].apply(
                lambda x: int(x) if pd.notna(x) else None
            )

        expected = [
            "player_id", "season", "pfr_player_name", "college", "position",
            "height_inches", "weight_pounds",
            "forty_yard_dash", "bench_press_reps",
            "vertical_jump_inches", "broad_jump_inches",
            "three_cone_drill", "twenty_yard_shuttle",
        ]
        df = self._ensure_columns(df, expected)
        return self.upsert("combine_results", df,
                           conflict_cols=["pfr_player_name", "season"])

    # ------------------------------------------------------------------
    # Sync logging
    # ------------------------------------------------------------------

    def is_synced(self, source_name: str, data_source: str, season: int | None) -> bool:
        """Check if a successful sync already exists for this table/source/season."""
        with self.conn.cursor() as cur:
            if season is not None:
                cur.execute("""
                    SELECT 1 FROM data_sync_log
                    WHERE source_name = %s AND data_source = %s AND season = %s
                      AND status = 'success'
                    LIMIT 1
                """, (source_name, data_source, season))
            else:
                cur.execute("""
                    SELECT 1 FROM data_sync_log
                    WHERE source_name = %s AND data_source = %s AND season IS NULL
                      AND status = 'success'
                    LIMIT 1
                """, (source_name, data_source))
            return cur.fetchone() is not None

    def log_sync(self, source_name: str, data_source: str, season: int | None,
                 rows_upserted: int, status: str = "success", error_message: str | None = None):
        with self.conn.cursor() as cur:
            cur.execute("""
                INSERT INTO data_sync_log
                    (source_name, data_source, season, last_synced_at, rows_upserted, status, error_message)
                VALUES (%s, %s, %s, NOW(), %s, %s, %s)
            """, (source_name, data_source, season, rows_upserted, status, error_message))
        self.conn.commit()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _ensure_columns(df: pd.DataFrame, expected: list[str]) -> pd.DataFrame:
        """Ensure DataFrame has exactly the expected columns (in order).
        Missing columns are added as None. Extra columns are dropped."""
        for col in expected:
            if col not in df.columns:
                df[col] = None
        return df[expected].copy()
