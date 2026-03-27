"""Abstract base class for NFL data source adapters."""

from abc import ABC, abstractmethod

import pandas as pd


class NFLDataSource(ABC):
    """Each source adapter returns DataFrames with columns already mapped
    to the schema's naming convention."""

    name: str  # "nflverse", "espn", etc.

    # --- Phase 1: Core ---

    @abstractmethod
    def get_teams(self) -> pd.DataFrame:
        """Return teams with columns matching the teams table schema."""
        ...

    @abstractmethod
    def get_players(self, seasons: list[int]) -> pd.DataFrame:
        """Return players with columns matching the players table schema."""
        ...

    @abstractmethod
    def get_games(self, seasons: list[int]) -> pd.DataFrame:
        """Return games with columns matching the games table schema."""
        ...

    @abstractmethod
    def get_player_game_stats(self, seasons: list[int]) -> pd.DataFrame:
        """Return player-game stats with columns matching the player_game_stats table."""
        ...

    # --- Phase 2: Context Layer (optional — return empty DataFrame if unsupported) ---

    def get_injuries(self, seasons: list[int]) -> pd.DataFrame:
        return pd.DataFrame()

    def get_snap_counts(self, seasons: list[int]) -> pd.DataFrame:
        return pd.DataFrame()

    def get_advanced_passing(self, seasons: list[int]) -> pd.DataFrame:
        return pd.DataFrame()

    def get_advanced_rushing(self, seasons: list[int]) -> pd.DataFrame:
        return pd.DataFrame()

    def get_advanced_receiving(self, seasons: list[int]) -> pd.DataFrame:
        return pd.DataFrame()

    def get_nextgen_stats(self, seasons: list[int]) -> pd.DataFrame:
        return pd.DataFrame()

    def get_depth_charts(self, seasons: list[int]) -> pd.DataFrame:
        return pd.DataFrame()

    def get_espn_qbr(self, seasons: list[int]) -> pd.DataFrame:
        return pd.DataFrame()

    # --- Phase 3: Reference (optional) ---

    def get_draft_picks(self, seasons: list[int]) -> pd.DataFrame:
        return pd.DataFrame()

    def get_combine_results(self, seasons: list[int]) -> pd.DataFrame:
        return pd.DataFrame()

    def get_contracts(self) -> pd.DataFrame:
        return pd.DataFrame()

    def get_trades(self, seasons: list[int]) -> pd.DataFrame:
        return pd.DataFrame()
