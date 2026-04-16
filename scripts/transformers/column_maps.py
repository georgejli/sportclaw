"""Column name mappings from source-specific names to schema names.

Each mapping is {source_column: schema_column}. Columns not in the map
are dropped during transformation.
"""

import pandas as pd

# ---------------------------------------------------------------------------
# nflverse → schema column mappings
# ---------------------------------------------------------------------------

NFLVERSE_TEAMS = {
    "team_abbr": "team_abbr",
    "franchise_abbr": "franchise_abbr",  # populated in NflverseSource.get_teams
    "team_name": "team_name",
    "team_nick": "team_nick",
    # team_city not in source
    "team_conf": "team_conference",
    "team_division": "team_division",
    "team_color": "team_color_primary",
    "team_color2": "team_color_secondary",
    "team_logo_espn": "team_logo_url",
    "team_wordmark": "team_wordmark_url",
}

NFLVERSE_PLAYERS = {
    "gsis_id": "gsis_id",
    "pfr_id": "pfr_id",
    "espn_id": "espn_id",
    "display_name": "full_name",
    "short_name": "short_name",
    "position": "position",
    "position_group": "position_group",
    "latest_team": "current_team_abbr",
    "jersey_number": "jersey_number",
    "status": "status",
    "height": "height_inches",
    "weight": "weight_pounds",
    "birth_date": "birth_date",
    "college_name": "college",
    "headshot": "headshot_url",
    "draft_year": "draft_year",
    "draft_round": "draft_round",
    "draft_pick": "draft_pick",
    "draft_team": "draft_team_abbr",
    "rookie_season": "entry_year",
}

NFLVERSE_GAMES = {
    "game_id": "game_id",
    "season": "season",
    "game_type": "_game_type",  # transformed to season_type in post-processing
    "week": "week",
    "gameday": "game_date",
    "gametime": "game_time_eastern",
    "weekday": "game_day_of_week",
    "home_team": "home_team_abbr",
    "away_team": "away_team_abbr",
    "home_score": "home_score",
    "away_score": "away_score",
    "result": "result",
    "total": "total_points",
    "overtime": "overtime",
    "location": "location",
    "stadium": "stadium",
    "roof": "roof",
    "surface": "surface",
    "temp": "temperature_f",
    "wind": "wind_mph",
    "spread_line": "spread_line",
    "total_line": "total_line",
    "home_moneyline": "home_moneyline",
    "away_moneyline": "away_moneyline",
    "referee": "referee",
}

NFLVERSE_PLAYER_GAME_STATS = {
    "player_id": "_gsis_id",  # nflverse uses player_id for gsis_id in weekly stats
    "season": "season",
    "week": "week",
    "season_type": "_season_type_raw",
    "recent_team": "team_abbr",       # nfl_data_py name
    "team": "team_abbr",              # nflreadpy name
    "opponent_team": "opponent_team_abbr",
    # Passing
    "completions": "completions",
    "attempts": "pass_attempts",
    "passing_yards": "passing_yards",
    "passing_tds": "passing_touchdowns",
    "interceptions": "interceptions",
    "passing_interceptions": "interceptions",  # nflreadpy name
    "sacks": "sacks",
    "sacks_suffered": "sacks",                 # nflreadpy name
    "sack_yards": "sack_yards",
    "sack_yards_lost": "sack_yards",           # nflreadpy name
    "sack_fumbles": "sack_fumbles",
    "sack_fumbles_lost": "sack_fumbles_lost",
    "passing_air_yards": "passing_air_yards",
    "passing_yards_after_catch": "passing_yards_after_catch",
    "passing_first_downs": "passing_first_downs",
    "passing_2pt_conversions": "passing_2pt_conversions",
    "passing_epa": "passing_epa",
    "passing_cpoe": "dakota",                  # nflreadpy uses passing_cpoe
    "dakota": "dakota",
    # Rushing
    "carries": "carries",
    "rushing_yards": "rushing_yards",
    "rushing_tds": "rushing_touchdowns",
    "rushing_fumbles": "rushing_fumbles",
    "rushing_fumbles_lost": "rushing_fumbles_lost",
    "rushing_first_downs": "rushing_first_downs",
    "rushing_2pt_conversions": "rushing_2pt_conversions",
    "rushing_epa": "rushing_epa",
    # Receiving
    "receptions": "receptions",
    "targets": "targets",
    "receiving_yards": "receiving_yards",
    "receiving_tds": "receiving_touchdowns",
    "receiving_fumbles": "receiving_fumbles",
    "receiving_fumbles_lost": "receiving_fumbles_lost",
    "receiving_air_yards": "receiving_air_yards",
    "receiving_yards_after_catch": "receiving_yards_after_catch",
    "receiving_first_downs": "receiving_first_downs",
    "receiving_2pt_conversions": "receiving_2pt_conversions",
    "receiving_epa": "receiving_epa",
    # Share metrics
    "target_share": "target_share",
    "air_yards_share": "air_yards_share",
    "wopr": "wopr",
    # Fantasy
    "fantasy_points": "fantasy_points_standard",
    "fantasy_points_ppr": "fantasy_points_ppr",
    # Kicking
    "fg_att": "field_goal_attempts",
    "fg_made": "field_goal_makes",
    "fg_long": "field_goal_yards_long",
    "pat_att": "extra_point_attempts",
    "pat_made": "extra_point_makes",
    # Special teams
    "special_teams_tds": "special_teams_touchdowns",
    # Defense (nflverse defensive player stats from PFR gamelogs)
    "def_tackles_combined": "total_tackles",
    "def_tackles_solo": "solo_tackles",
    "def_tackles_loss": "tackles_for_loss",
    "def_sacks": "defensive_sacks",
    "def_qb_hits": "qb_hits",
    "def_pass_defended": "passes_defended",
    "def_interceptions": "defensive_interceptions",
    "def_interception_yards": "interception_yards",
    "def_interception_tds": "interception_touchdowns",
    "def_fumbles_forced": "fumbles_forced",
    "def_fumbles_recovered": "fumbles_recovered_def",
    "def_fumble_tds": "fumbles_touchdowns",
    # Returns
    "kick_returns": "kick_returns",
    "kick_return_yards": "kick_return_yards",
    "punt_returns": "punt_returns",
    "punt_return_yards": "punt_return_yards",
    # Punting
    "punts": "punts",
    "punt_yards": "punt_yards",
    "punt_long": "punt_long",
    "punts_inside_20": "punts_inside_20",
    "punt_touchbacks": "touchbacks_punting",
}

NFLVERSE_INJURIES = {
    "gsis_id": "_gsis_id",
    "season": "season",
    "week": "week",
    "game_type": "_game_type",
    "report_primary_injury": "injury_type",
    "report_secondary_injury": "_injury_secondary",
    "report_status": "report_status",
    "practice_primary_injury": "_practice_injury",
    "practice_status": "_practice_status",
    "date_modified": "date_modified",
}

NFLVERSE_SNAP_COUNTS = {
    "pfr_player_id": "_pfr_id",
    "game_id": "_nflverse_game_id",
    "season": "season",
    "week": "week",
    "team": "_team_abbr",
    "offense_snaps": "offense_snaps",
    "offense_pct": "offense_snap_pct",
    "defense_snaps": "defense_snaps",
    "defense_pct": "defense_snap_pct",
    "st_snaps": "special_teams_snaps",
    "st_pct": "special_teams_snap_pct",
}

NFLVERSE_ADVANCED_PASSING = {
    "pfr_player_id": "_pfr_id",
    "game_id": "_nflverse_game_id",
    "season": "season",
    "week": "week",
    "times_blitzed": "times_blitzed",
    "times_hurried": "times_hurried",
    "times_hit": "times_hit",
    "times_pressured": "times_pressured",
    "times_pressured_pct": "pressure_rate",
    "passing_bad_throws": "bad_throws",
    "passing_bad_throw_pct": "bad_throw_rate",
    "passing_drops": "drop_count",
    "passing_drop_pct": "drop_rate",
}

NFLVERSE_ADVANCED_RUSHING = {
    "pfr_player_id": "_pfr_id",
    "game_id": "_nflverse_game_id",
    "season": "season",
    "week": "week",
    "rushing_yards_before_contact": "yards_before_contact",
    "rushing_yards_before_contact_avg": "yards_before_contact_avg",
    "rushing_yards_after_contact": "yards_after_contact",
    "rushing_yards_after_contact_avg": "yards_after_contact_avg",
    "rushing_broken_tackles": "broken_tackles",
}

NFLVERSE_ADVANCED_RECEIVING = {
    "pfr_player_id": "_pfr_id",
    "game_id": "_nflverse_game_id",
    "season": "season",
    "week": "week",
    "receiving_broken_tackles": "broken_tackles",
    "receiving_drop": "drops",
    "receiving_drop_pct": "drop_rate",
}

NFLVERSE_NEXTGEN_STATS = {
    "player_gsis_id": "_gsis_id",
    "season": "season",
    "season_type": "season_type",
    "week": "week",
    # stat_type is added programmatically in source adapter
    "stat_type": "stat_type",
    # Passing
    "avg_time_to_throw": "avg_time_to_throw",
    "avg_completed_air_yards": "avg_completed_air_yards",
    "avg_intended_air_yards": "avg_intended_air_yards",
    "avg_air_yards_differential": "avg_air_yards_differential",
    "aggressiveness": "aggressiveness_pct",
    "max_completed_air_distance": "max_completed_air_distance",
    "avg_air_yards_to_sticks": "avg_air_yards_to_sticks",
    "completion_percentage_above_expectation": "completion_pct_above_expectation",
    "passer_rating": "passer_rating",
    # Rushing
    "efficiency": "efficiency",
    "percent_attempts_gte_eight_defenders": "rush_attempts_over_8_yd_pct",
    "avg_rush_yards": "avg_rush_yards",
    "expected_rush_yards": "expected_rush_yards",
    "rush_yards_over_expected": "rush_yards_over_expected",
    "rush_yards_over_expected_per_att": "rush_yards_over_expected_per_attempt",
    "rush_pct_over_expected": "rush_pct_over_expected",
    # Receiving
    "avg_cushion": "avg_cushion",
    "avg_separation": "avg_separation",
    "avg_intended_air_yards": "avg_intended_air_yards_rec",
    "catch_percentage": "catch_pct_above_expectation",  # NGS catch % metric
    "avg_yac_above_expectation": "avg_yac_above_expectation",
}

NFLVERSE_DEPTH_CHARTS = {
    "gsis_id": "_gsis_id",
    "season": "season",
    "week": "week",
    "club_code": "team_abbr",
    "depth_position": "depth_position",
    "depth_team": "depth_order",
    "formation": "formation",
}

NFLVERSE_DRAFT_PICKS = {
    "season": "season",
    "round": "round",
    "pick": "pick_overall",
    "team": "team_abbr",
    "gsis_id": "_gsis_id",
    "pfr_player_name": "pfr_player_name",
    "college": "college",
    "position": "position",
    "age": "age_at_draft",
    "car_av": "career_av",
    "dr_av": "draft_round_av",
    "games": "games_played",
    "seasons_started": "years_as_starter",
}

NFLVERSE_COMBINE = {
    "season": "season",
    "pfr_id": "_pfr_id",
    "player_name": "pfr_player_name",
    "school": "college",
    "pos": "position",
    "ht": "height_inches",
    "wt": "weight_pounds",
    "forty": "forty_yard_dash",
    "bench": "bench_press_reps",
    "vertical": "vertical_jump_inches",
    "broad_jump": "broad_jump_inches",
    "cone": "three_cone_drill",
    "shuttle": "twenty_yard_shuttle",
}

# ---------------------------------------------------------------------------
# Master map: (source, table) -> column_mapping
# ---------------------------------------------------------------------------

COLUMN_MAPS = {
    ("nflverse", "teams"): NFLVERSE_TEAMS,
    ("nflverse", "players"): NFLVERSE_PLAYERS,
    ("nflverse", "games"): NFLVERSE_GAMES,
    ("nflverse", "player_game_stats"): NFLVERSE_PLAYER_GAME_STATS,
    ("nflverse", "injuries"): NFLVERSE_INJURIES,
    ("nflverse", "snap_counts"): NFLVERSE_SNAP_COUNTS,
    ("nflverse", "advanced_passing_stats"): NFLVERSE_ADVANCED_PASSING,
    ("nflverse", "advanced_rushing_stats"): NFLVERSE_ADVANCED_RUSHING,
    ("nflverse", "advanced_receiving_stats"): NFLVERSE_ADVANCED_RECEIVING,
    ("nflverse", "nextgen_stats"): NFLVERSE_NEXTGEN_STATS,
    ("nflverse", "depth_charts"): NFLVERSE_DEPTH_CHARTS,
    ("nflverse", "draft_picks"): NFLVERSE_DRAFT_PICKS,
    ("nflverse", "combine_results"): NFLVERSE_COMBINE,
}


def map_columns(df: pd.DataFrame, source: str, table: str) -> pd.DataFrame:
    """Rename columns from source-specific names to schema names.

    Only keeps columns present in the mapping. Columns in the mapping
    but absent from the DataFrame are silently skipped.
    """
    key = (source, table)
    if key not in COLUMN_MAPS:
        # No mapping defined — return as-is (e.g., ESPN data is pre-mapped)
        return df

    col_map = COLUMN_MAPS[key]

    # Only rename columns that exist in the source DataFrame
    rename = {src: dst for src, dst in col_map.items() if src in df.columns}
    df = df.rename(columns=rename)

    # Keep only mapped columns (that exist)
    keep_cols = [c for c in rename.values() if c in df.columns]
    return df[keep_cols].copy()
