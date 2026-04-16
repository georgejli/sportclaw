"""nflverse/nflreadpy source adapter.

Two sets of methods:

  Legacy methods (get_teams, get_players, get_games, get_player_game_stats,
  get_injuries, get_snap_counts, get_advanced_*, get_nextgen_stats,
  get_depth_charts, get_draft_picks, get_combine_results): return
  DataFrames with columns renamed via transformers/column_maps.py to match
  the existing schema. These feed PostgresLoader.load_* table-specific
  methods.

  New methods (get_rosters, get_rosters_weekly, get_officials,
  get_ftn_charting, get_participation, get_ff_opportunity,
  get_team_game_stats, get_team_season_stats, get_plays, get_contracts,
  get_trades): return raw nflverse DataFrames with no column renaming.
  These feed PostgresLoader.upsert() directly against tables whose DDL
  matches nflverse column names 1:1.
"""

import pandas as pd

from .base import NFLDataSource
from transformers.column_maps import map_columns


# Team-abbreviation fidelity:
#
# nflverse is internally inconsistent about team abbrs across loaders.
# load_schedules / load_rosters / load_snap_counts / load_injuries /
# load_depth_charts all use the HISTORICAL name (OAK, STL, SD) for
# pre-relocation seasons. load_player_stats / load_team_stats normalize
# everything to the CURRENT name (LV, LA, LAC) regardless of era.
#
# We pick historical as the canonical form because 6 loaders vs 2 means
# less translation, and `games.home_team_abbr` / `away_team_abbr` are
# already historical in our DB. _historicalize() rewrites a stats DF
# back to the era name so (season, week, team_abbr) game-lookup works
# across every Raiders / Rams / Chargers / Jaguars row back to 1999.
_RELOCATIONS = [
    ("LV",  2020, "OAK"),  # Raiders: Oakland → Las Vegas in 2020
    ("LA",  2016, "STL"),  # Rams: St. Louis → Los Angeles in 2016
    ("LAC", 2017, "SD"),   # Chargers: San Diego → Los Angeles in 2017
]


def _historicalize(df: pd.DataFrame) -> pd.DataFrame:
    """Translate nflverse modern team abbrs back to the era-correct form.

    Applies to `team` and `opponent_team` columns (the raw nflverse names).
    Also maps JAC → JAX (seen for 2001-2002 in player_stats, never in games).
    Operates in-place-ish; returns the same DataFrame reference.
    """
    if df.empty:
        return df
    for col in ("team", "opponent_team"):
        if col not in df.columns:
            continue
        for cur, year, old in _RELOCATIONS:
            df.loc[(df[col] == cur) & (df["season"] < year), col] = old
        df[col] = df[col].replace({"JAC": "JAX"})
    return df


# Franchise canonicalization for the `teams` table. Each historical abbr
# maps to its current name; unrelocated teams map to themselves.
_FRANCHISE_MAP = {
    "OAK": "LV",  "LV":  "LV",
    "STL": "LA",  "LAR": "LA",  "LA":  "LA",
    "SD":  "LAC", "LAC": "LAC",
    "JAC": "JAX", "JAX": "JAX",
}


class NflverseSource(NFLDataSource):
    name = "nflverse"

    def __init__(self):
        import nflreadpy
        from nflreadpy.config import CacheMode
        nflreadpy.config.update_config(
            cache_mode=CacheMode.FILESYSTEM,
            cache_duration=86400 * 365,  # 1 year — historical data doesn't change
        )

    def _load_safe(self, load_fn, *args, **kwargs) -> pd.DataFrame:
        """Call an nflreadpy function, returning empty DataFrame on failure."""
        try:
            result = load_fn(*args, **kwargs)
            # nflreadpy returns Polars by default; convert to pandas
            if hasattr(result, "to_pandas"):
                result = result.to_pandas()
            return result
        except Exception as e:
            print(f"  WARNING: {load_fn.__name__} failed: {e}")
            return pd.DataFrame()

    def _load_by_season(self, fn, seasons, **kwargs) -> pd.DataFrame:
        """Call an nflreadpy fn once per season and concat, handling empties."""
        frames = []
        for s in seasons:
            df = self._load_safe(fn, seasons=s, **kwargs)
            if not df.empty:
                frames.append(df)
        if not frames:
            return pd.DataFrame()
        return pd.concat(frames, ignore_index=True)

    def get_teams(self) -> pd.DataFrame:
        import nflreadpy as nfl

        df = self._load_safe(nfl.load_teams)
        if df.empty:
            return df
        # Populate franchise_abbr before column mapping (source column name
        # is team_abbr; fallback to the team_abbr itself for unrelocated teams).
        if "team_abbr" in df.columns:
            df["franchise_abbr"] = df["team_abbr"].map(_FRANCHISE_MAP).fillna(df["team_abbr"])
        return map_columns(df, "nflverse", "teams")

    def get_players(self, seasons: list[int]) -> pd.DataFrame:
        import nflreadpy as nfl

        df = self._load_safe(nfl.load_players)
        if df.empty:
            return df
        # Drop rows without gsis_id
        df = df.dropna(subset=["gsis_id"])
        df = df.drop_duplicates(subset=["gsis_id"])
        return map_columns(df, "nflverse", "players")

    def get_games(self, seasons: list[int]) -> pd.DataFrame:
        import nflreadpy as nfl

        frames = []
        for s in seasons:
            result = self._load_safe(nfl.load_schedules, s)
            if not result.empty:
                frames.append(result)
        if not frames:
            return pd.DataFrame()
        df = pd.concat(frames, ignore_index=True)
        return map_columns(df, "nflverse", "games")

    def get_player_game_stats(self, seasons: list[int]) -> pd.DataFrame:
        import nflreadpy as nfl

        frames = []
        for s in seasons:
            result = self._load_safe(nfl.load_player_stats, seasons=s, summary_level="week")
            if not result.empty:
                frames.append(result)
        if not frames:
            return pd.DataFrame()
        df = pd.concat(frames, ignore_index=True)
        # Rewrite modern team abbrs (LV/LA/LAC/JAC) to historical form before
        # column mapping so the downstream (season, week, team_abbr) lookup
        # against `games` resolves for pre-relocation rows.
        df = _historicalize(df)
        return map_columns(df, "nflverse", "player_game_stats")

    def get_injuries(self, seasons: list[int]) -> pd.DataFrame:
        import nflreadpy as nfl

        frames = []
        for s in seasons:
            result = self._load_safe(nfl.load_injuries, s)
            if not result.empty:
                frames.append(result)
        if not frames:
            return pd.DataFrame()
        df = pd.concat(frames, ignore_index=True)
        return map_columns(df, "nflverse", "injuries")

    def get_snap_counts(self, seasons: list[int]) -> pd.DataFrame:
        import nflreadpy as nfl

        frames = []
        for s in seasons:
            result = self._load_safe(nfl.load_snap_counts, s)
            if not result.empty:
                frames.append(result)
        if not frames:
            return pd.DataFrame()
        df = pd.concat(frames, ignore_index=True)
        return map_columns(df, "nflverse", "snap_counts")

    def get_advanced_passing(self, seasons: list[int]) -> pd.DataFrame:
        import nflreadpy as nfl

        frames = []
        for s in seasons:
            result = self._load_safe(nfl.load_pfr_advstats, s, stat_type="pass")
            if not result.empty:
                frames.append(result)
        if not frames:
            return pd.DataFrame()
        df = pd.concat(frames, ignore_index=True)
        return map_columns(df, "nflverse", "advanced_passing_stats")

    def get_advanced_rushing(self, seasons: list[int]) -> pd.DataFrame:
        import nflreadpy as nfl

        frames = []
        for s in seasons:
            result = self._load_safe(nfl.load_pfr_advstats, s, stat_type="rush")
            if not result.empty:
                frames.append(result)
        if not frames:
            return pd.DataFrame()
        df = pd.concat(frames, ignore_index=True)
        return map_columns(df, "nflverse", "advanced_rushing_stats")

    def get_advanced_receiving(self, seasons: list[int]) -> pd.DataFrame:
        import nflreadpy as nfl

        frames = []
        for s in seasons:
            result = self._load_safe(nfl.load_pfr_advstats, s, stat_type="rec")
            if not result.empty:
                frames.append(result)
        if not frames:
            return pd.DataFrame()
        df = pd.concat(frames, ignore_index=True)
        return map_columns(df, "nflverse", "advanced_receiving_stats")

    def get_nextgen_stats(self, seasons: list[int]) -> pd.DataFrame:
        import nflreadpy as nfl

        frames = []
        for stat_type in ("passing", "rushing", "receiving"):
            for s in seasons:
                result = self._load_safe(nfl.load_nextgen_stats, s, stat_type=stat_type)
                if not result.empty:
                    result["stat_type"] = stat_type
                    frames.append(result)
        if not frames:
            return pd.DataFrame()
        df = pd.concat(frames, ignore_index=True)
        return map_columns(df, "nflverse", "nextgen_stats")

    def get_depth_charts(self, seasons: list[int]) -> pd.DataFrame:
        import nflreadpy as nfl

        frames = []
        for s in seasons:
            result = self._load_safe(nfl.load_depth_charts, s)
            if not result.empty:
                frames.append(result)
        if not frames:
            return pd.DataFrame()
        df = pd.concat(frames, ignore_index=True)
        return map_columns(df, "nflverse", "depth_charts")

    def get_draft_picks(self, seasons: list[int]) -> pd.DataFrame:
        import nflreadpy as nfl

        df = self._load_safe(nfl.load_draft_picks)
        if df.empty:
            return df
        df = df[df["season"].isin(seasons)]
        return map_columns(df, "nflverse", "draft_picks")

    def get_combine_results(self, seasons: list[int]) -> pd.DataFrame:
        import nflreadpy as nfl

        df = self._load_safe(nfl.load_combine)
        if df.empty:
            return df
        df = df[df["season"].isin(seasons)]
        return map_columns(df, "nflverse", "combine_results")

    # ------------------------------------------------------------------
    # New methods — raw nflverse data, no column renaming.
    # Tables store nflverse column names verbatim.
    # ------------------------------------------------------------------

    def get_rosters(self, seasons: list[int]) -> pd.DataFrame:
        import nflreadpy as nfl

        df = self._load_by_season(nfl.load_rosters, seasons)
        if df.empty:
            return df
        df = df.dropna(subset=["gsis_id"]).drop_duplicates(subset=["gsis_id", "season"])
        return df

    def get_rosters_weekly(self, seasons: list[int]) -> pd.DataFrame:
        import nflreadpy as nfl

        df = self._load_by_season(nfl.load_rosters_weekly, seasons)
        if df.empty:
            return df
        df = df.dropna(subset=["gsis_id"]).drop_duplicates(
            subset=["gsis_id", "season", "week", "team"]
        )
        # Upstream nflverse occasionally appends a letter suffix to jersey_number
        # (e.g. "69B") as a roster-move disambiguator when a player's row
        # collides with another holder of the same number in a given week.
        # The numeric prefix is always the real jersey worn — strip the suffix.
        if "jersey_number" in df.columns:
            df["jersey_number"] = (
                df["jersey_number"]
                .astype("string")
                .str.extract(r"^(\d+)", expand=False)
                .pipe(pd.to_numeric, errors="coerce")
                .astype("Int64")
            )
        return df

    def get_officials(self, seasons: list[int]) -> pd.DataFrame:
        import nflreadpy as nfl

        df = self._load_by_season(nfl.load_officials, seasons)
        if df.empty:
            return df
        return df.drop_duplicates(subset=["game_id", "official_id"])

    def get_ftn_charting(self, seasons: list[int]) -> pd.DataFrame:
        import nflreadpy as nfl

        df = self._load_by_season(nfl.load_ftn_charting, seasons)
        if df.empty:
            return df
        return df.drop_duplicates(subset=["nflverse_game_id", "nflverse_play_id"])

    def get_participation(self, seasons: list[int]) -> pd.DataFrame:
        import nflreadpy as nfl

        df = self._load_by_season(nfl.load_participation, seasons)
        if df.empty:
            return df
        return df.drop_duplicates(subset=["nflverse_game_id", "play_id"])

    def get_ff_opportunity(self, seasons: list[int]) -> pd.DataFrame:
        import nflreadpy as nfl

        df = self._load_by_season(nfl.load_ff_opportunity, seasons, stat_type="weekly")
        if df.empty:
            return df
        # Some rows are team-level aggregates with null player_id — drop them.
        df = df.dropna(subset=["player_id"])
        return df.drop_duplicates(subset=["player_id", "season", "week"])

    def get_team_game_stats(self, seasons: list[int]) -> pd.DataFrame:
        import nflreadpy as nfl

        df = self._load_by_season(nfl.load_team_stats, seasons, summary_level="week")
        if df.empty:
            return df
        # Drop synthetic league-total rows (team=NaN) that nflverse ships alongside real ones.
        df = df.dropna(subset=["team"])
        df = _historicalize(df)
        return df.drop_duplicates(subset=["team", "season", "week"])

    def get_team_season_stats(self, seasons: list[int]) -> pd.DataFrame:
        import nflreadpy as nfl

        df = self._load_by_season(nfl.load_team_stats, seasons, summary_level="reg")
        if df.empty:
            return df
        # nflverse ships one synthetic league-total row per season with team=NaN.
        df = df.dropna(subset=["team"])
        df = _historicalize(df)
        return df.drop_duplicates(subset=["team", "season"])

    def get_contracts(self) -> pd.DataFrame:
        import nflreadpy as nfl

        df = self._load_safe(nfl.load_contracts)
        return df

    def get_trades(self) -> pd.DataFrame:
        import nflreadpy as nfl

        df = self._load_safe(nfl.load_trades)
        return df

    def get_plays(self, seasons: list[int]) -> pd.DataFrame:
        """Load play-by-play for the given seasons. Returns raw nflverse schema.

        Drops constraint-violating rows (NULL game_id or play_id) since we
        use those as the primary key.
        """
        import nflreadpy as nfl

        df = self._load_by_season(nfl.load_pbp, seasons)
        if df.empty:
            return df
        df = df.dropna(subset=["game_id", "play_id"]).drop_duplicates(
            subset=["game_id", "play_id"]
        )
        return df
