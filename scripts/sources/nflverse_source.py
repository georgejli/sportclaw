"""nflverse/nflreadpy source adapter for historical NFL data (2020-2024)."""

import pandas as pd

from .base import NFLDataSource
from transformers.column_maps import map_columns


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

    def get_teams(self) -> pd.DataFrame:
        import nflreadpy as nfl

        df = self._load_safe(nfl.load_teams)
        if df.empty:
            return df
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
