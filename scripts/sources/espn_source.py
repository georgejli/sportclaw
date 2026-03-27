"""ESPN hidden API source adapter for current season NFL data (2025+)."""

import hashlib
import json
import os
import time
from pathlib import Path

import pandas as pd
import requests

from .base import NFLDataSource
from transformers.column_maps import map_columns
from transformers.id_resolver import IDResolver

# ESPN API base URLs
SITE_API = "https://site.api.espn.com/apis/site/v2/sports/football/nfl"
CORE_API = "https://sports.core.api.espn.com/v2/sports/football/leagues/nfl"

# Cache directory for ESPN responses
CACHE_DIR = Path(__file__).parent.parent.parent / ".espn_cache"

# Rate limit: 1 request per second
_last_request_time = 0.0


def _rate_limited_get(url: str, params: dict | None = None, use_cache: bool = True) -> dict:
    """GET with rate limiting and optional local caching."""
    global _last_request_time

    cache_key = hashlib.md5((url + json.dumps(params or {}, sort_keys=True)).encode()).hexdigest()
    cache_path = CACHE_DIR / f"{cache_key}.json"

    if use_cache and cache_path.exists():
        with open(cache_path) as f:
            return json.load(f)

    # Rate limit
    elapsed = time.time() - _last_request_time
    if elapsed < 1.0:
        time.sleep(1.0 - elapsed)

    resp = requests.get(url, params=params, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    _last_request_time = time.time()

    if use_cache:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        with open(cache_path, "w") as f:
            json.dump(data, f)

    return data


class EspnSource(NFLDataSource):
    name = "espn"

    def __init__(self, id_resolver: IDResolver | None = None):
        self.id_resolver = id_resolver

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_event_ids(self, season: int, week: int, season_type: int = 2) -> list[str]:
        """Get ESPN event IDs for a given season/week. season_type: 2=REG, 3=POST."""
        url = f"{CORE_API}/seasons/{season}/types/{season_type}/weeks/{week}/events"
        try:
            data = _rate_limited_get(url)
        except requests.HTTPError:
            return []

        event_ids = []
        for item in data.get("items", []):
            ref = item.get("$ref", "")
            # Extract event ID from URL like .../events/401772510?lang=en&region=us
            eid = ref.split("?")[0].rstrip("/").split("/")[-1]
            if eid.isdigit():
                event_ids.append(eid)
        return event_ids

    def _get_game_summary(self, event_id: str) -> dict:
        """Fetch full game summary for an event."""
        url = f"{SITE_API}/summary"
        return _rate_limited_get(url, params={"event": event_id})

    def _get_all_event_ids(self, season: int) -> list[tuple[str, int, str]]:
        """Get all (event_id, week, season_type) tuples for a season."""
        events = []
        # Regular season: up to 18 weeks
        for week in range(1, 19):
            eids = self._get_event_ids(season, week, season_type=2)
            for eid in eids:
                events.append((eid, week, "REG"))
        # Postseason: weeks 1-5 (WC, DIV, CON, PRO, SB)
        for week in range(1, 6):
            eids = self._get_event_ids(season, week, season_type=3)
            for eid in eids:
                events.append((eid, week, "POST"))
        return events

    def _parse_game_info(self, summary: dict, event_id: str) -> dict | None:
        """Parse game-level info from a game summary response."""
        header = summary.get("header", {})
        competitions = header.get("competitions", [])
        if not competitions:
            return None
        comp = competitions[0]

        game_info = summary.get("gameInfo", {})
        venue = game_info.get("venue", {})
        weather = game_info.get("weather", {})

        competitors = comp.get("competitors", [])
        if len(competitors) < 2:
            return None

        home = away = None
        for c in competitors:
            team_data = {
                "abbr": c.get("team", {}).get("abbreviation", ""),
                "score": int(c.get("score", 0)) if c.get("score") else None,
            }
            if c.get("homeAway") == "home":
                home = team_data
            else:
                away = team_data

        if not home or not away:
            return None

        # Parse date
        game_date = comp.get("date", "")[:10]  # "2025-09-07T..."

        return {
            "espn_game_id": int(event_id),
            "game_date": game_date,
            "home_team_abbr": self._normalize_team(home["abbr"]),
            "away_team_abbr": self._normalize_team(away["abbr"]),
            "home_score": home["score"],
            "away_score": away["score"],
            "stadium": venue.get("fullName"),
            "roof": venue.get("indoor", False) and "dome" or "outdoors",
            "surface": venue.get("grass", True) and "grass" or "fieldturf",
            "temperature_f": weather.get("temperature") if weather else None,
            "wind_mph": weather.get("wind", {}).get("speed") if weather else None,
            "overtime": comp.get("status", {}).get("period", 4) > 4,
        }

    def _parse_player_stats(self, summary: dict, event_id: str) -> list[dict]:
        """Parse per-player box score stats from a game summary."""
        boxscore = summary.get("boxscore", {})
        players_data = boxscore.get("players", [])
        result = []

        for team_data in players_data:
            team_info = team_data.get("team", {})
            team_abbr = self._normalize_team(team_info.get("abbreviation", ""))

            # Each team has categories: passing, rushing, receiving, fumbles, kicking, etc.
            stats_by_player = {}  # espn_id -> accumulated stats

            for category in team_data.get("statistics", []):
                cat_name = category.get("name", "").lower()
                keys = category.get("keys", [])
                athletes = category.get("athletes", [])

                for athlete in athletes:
                    athlete_info = athlete.get("athlete", {})
                    espn_id = str(athlete_info.get("id", ""))
                    display_name = athlete_info.get("displayName", "")
                    position = athlete_info.get("position", {}).get("abbreviation", "")
                    stat_values = athlete.get("stats", [])

                    if espn_id not in stats_by_player:
                        stats_by_player[espn_id] = {
                            "espn_id": espn_id,
                            "display_name": display_name,
                            "position": position,
                            "team_abbr": team_abbr,
                            "espn_game_id": int(event_id),
                        }

                    player_stats = stats_by_player[espn_id]

                    # Parse stat values by category
                    stat_map = dict(zip(keys, stat_values))
                    self._merge_category_stats(player_stats, cat_name, stat_map)

            result.extend(stats_by_player.values())

        return result

    def _merge_category_stats(self, player_stats: dict, category: str, stat_map: dict):
        """Merge a single stat category into the player's accumulated stats.

        ESPN API keys use camelCase names like 'completions/passingAttempts',
        'passingYards', etc.
        """
        if category == "passing":
            c_att = stat_map.get("completions/passingAttempts", stat_map.get("C/ATT", "0/0"))
            parts = c_att.split("/")
            player_stats["completions"] = int(parts[0]) if len(parts) >= 2 else 0
            player_stats["pass_attempts"] = int(parts[1]) if len(parts) >= 2 else 0
            player_stats["passing_yards"] = self._safe_int(
                stat_map.get("passingYards", stat_map.get("YDS")))
            player_stats["passing_touchdowns"] = self._safe_int(
                stat_map.get("passingTouchdowns", stat_map.get("TD")))
            player_stats["interceptions"] = self._safe_int(
                stat_map.get("interceptions", stat_map.get("INT")))
            sacks = stat_map.get("sacks-sackYardsLost", stat_map.get("SACKS", "0-0"))
            sack_parts = sacks.split("-")
            player_stats["sacks"] = int(sack_parts[0]) if sack_parts[0] else 0
            player_stats["sack_yards"] = int(sack_parts[1]) if len(sack_parts) > 1 and sack_parts[1] else 0
            player_stats["passer_rating"] = self._safe_float(
                stat_map.get("QBRating", stat_map.get("RTG")))

        elif category == "rushing":
            player_stats["carries"] = self._safe_int(
                stat_map.get("rushingAttempts", stat_map.get("CAR")))
            player_stats["rushing_yards"] = self._safe_int(
                stat_map.get("rushingYards", stat_map.get("YDS")))
            player_stats["rushing_touchdowns"] = self._safe_int(
                stat_map.get("rushingTouchdowns", stat_map.get("TD")))
            player_stats["rushing_longest"] = self._safe_int(
                stat_map.get("longRushing", stat_map.get("LONG")))

        elif category == "receiving":
            player_stats["receptions"] = self._safe_int(
                stat_map.get("receptions", stat_map.get("REC")))
            player_stats["targets"] = self._safe_int(
                stat_map.get("receivingTargets", stat_map.get("TAR")))
            player_stats["receiving_yards"] = self._safe_int(
                stat_map.get("receivingYards", stat_map.get("YDS")))
            player_stats["receiving_touchdowns"] = self._safe_int(
                stat_map.get("receivingTouchdowns", stat_map.get("TD")))
            player_stats["receiving_longest"] = self._safe_int(
                stat_map.get("longReception", stat_map.get("LONG")))

        elif category == "fumbles":
            player_stats["fumbles"] = self._safe_int(
                stat_map.get("fumbles", stat_map.get("FUM")))
            player_stats["fumbles_lost"] = self._safe_int(
                stat_map.get("fumblesLost", stat_map.get("LOST")))

        elif category == "defensive":
            player_stats["total_tackles"] = self._safe_int(
                stat_map.get("totalTackles", stat_map.get("TOT")))
            player_stats["solo_tackles"] = self._safe_int(
                stat_map.get("soloTackles", stat_map.get("SOLO")))
            player_stats["tackles_for_loss"] = self._safe_int(
                stat_map.get("tacklesForLoss", stat_map.get("TFL")))
            player_stats["defensive_sacks"] = self._safe_float(
                stat_map.get("sacks", stat_map.get("SACKS"))) or 0
            player_stats["qb_hits"] = self._safe_int(
                stat_map.get("QBHits", stat_map.get("QBH")))
            player_stats["passes_defended"] = self._safe_int(
                stat_map.get("passesDefended", stat_map.get("PD")))
            player_stats["defensive_interceptions"] = self._safe_int(
                stat_map.get("interceptions", stat_map.get("INT")))
            player_stats["interception_yards"] = self._safe_int(
                stat_map.get("interceptionYards", stat_map.get("YDS")))
            player_stats["interception_touchdowns"] = self._safe_int(
                stat_map.get("interceptionTouchdowns", stat_map.get("TD")))
            player_stats["fumbles_forced"] = self._safe_int(
                stat_map.get("fumblesForced", stat_map.get("FF")))
            player_stats["fumbles_recovered_def"] = self._safe_int(
                stat_map.get("fumblesRecovered", stat_map.get("FR")))

        elif category == "kickreturns" or category == "kickReturns":
            player_stats["kick_returns"] = self._safe_int(
                stat_map.get("kickReturns", stat_map.get("NO")))
            player_stats["kick_return_yards"] = self._safe_int(
                stat_map.get("kickReturnYards", stat_map.get("YDS")))

        elif category == "puntreturns" or category == "puntReturns":
            player_stats["punt_returns"] = self._safe_int(
                stat_map.get("puntReturns", stat_map.get("NO")))
            player_stats["punt_return_yards"] = self._safe_int(
                stat_map.get("puntReturnYards", stat_map.get("YDS")))

        elif category == "punting":
            player_stats["punts"] = self._safe_int(
                stat_map.get("punts", stat_map.get("NO")))
            player_stats["punt_yards"] = self._safe_int(
                stat_map.get("puntYards", stat_map.get("YDS")))
            player_stats["punt_long"] = self._safe_int(
                stat_map.get("longPunt", stat_map.get("LONG")))
            player_stats["punts_inside_20"] = self._safe_int(
                stat_map.get("puntsInside20", stat_map.get("IN 20")))
            player_stats["touchbacks_punting"] = self._safe_int(
                stat_map.get("touchbacks", stat_map.get("TB")))

        elif category == "kicking":
            fg = stat_map.get("fieldGoalsMade/fieldGoalAttempts", stat_map.get("FG", "0/0"))
            fg_parts = fg.split("/")
            player_stats["field_goal_makes"] = int(fg_parts[0]) if len(fg_parts) >= 2 else 0
            player_stats["field_goal_attempts"] = int(fg_parts[1]) if len(fg_parts) >= 2 else 0
            xp = stat_map.get("extraPointsMade/extraPointAttempts", stat_map.get("XP", "0/0"))
            xp_parts = xp.split("/")
            player_stats["extra_point_makes"] = int(xp_parts[0]) if len(xp_parts) >= 2 else 0
            player_stats["extra_point_attempts"] = int(xp_parts[1]) if len(xp_parts) >= 2 else 0
            player_stats["field_goal_yards_long"] = self._safe_int(
                stat_map.get("longFieldGoalMade", stat_map.get("LONG")))

    @staticmethod
    def _safe_int(val) -> int:
        if val is None or val == "" or val == "--":
            return 0
        try:
            return int(val)
        except (ValueError, TypeError):
            return 0

    @staticmethod
    def _safe_float(val) -> float | None:
        if val is None or val == "" or val == "--":
            return None
        try:
            return float(val)
        except (ValueError, TypeError):
            return None

    @staticmethod
    def _normalize_team(abbr: str) -> str:
        """Normalize ESPN team abbreviations to nflverse convention."""
        normalize_map = {
            "JAC": "JAX",
            "WSH": "WAS",
            "LAR": "LA",
        }
        return normalize_map.get(abbr, abbr)

    # ------------------------------------------------------------------
    # Public interface (NFLDataSource)
    # ------------------------------------------------------------------

    def get_teams(self) -> pd.DataFrame:
        """Fetch all 32 NFL teams from ESPN."""
        url = f"{SITE_API}/teams"
        data = _rate_limited_get(url, use_cache=True)

        rows = []
        for group in data.get("sports", [{}])[0].get("leagues", [{}])[0].get("teams", []):
            t = group.get("team", {})
            rows.append({
                "team_abbr": self._normalize_team(t.get("abbreviation", "")),
                "team_name": t.get("displayName", ""),
                "team_nick": t.get("shortDisplayName", ""),
                "team_city": t.get("location", ""),
                "team_color_primary": f'#{t["color"]}' if t.get("color") else None,
                "team_color_secondary": f'#{t["alternateColor"]}' if t.get("alternateColor") else None,
                "team_logo_url": t.get("logos", [{}])[0].get("href") if t.get("logos") else None,
            })

        return pd.DataFrame(rows)

    def get_players(self, seasons: list[int]) -> pd.DataFrame:
        """Fetch rosters for all 32 teams from ESPN."""
        # First get team IDs
        url = f"{SITE_API}/teams"
        teams_data = _rate_limited_get(url, use_cache=True)

        team_ids = []
        for group in teams_data.get("sports", [{}])[0].get("leagues", [{}])[0].get("teams", []):
            t = group.get("team", {})
            team_ids.append((t.get("id"), self._normalize_team(t.get("abbreviation", ""))))

        rows = []
        for team_id, team_abbr in team_ids:
            print(f"    Fetching roster for {team_abbr}...")
            url = f"{SITE_API}/teams/{team_id}/roster"
            try:
                data = _rate_limited_get(url, use_cache=True)
            except requests.HTTPError:
                continue

            for group in data.get("athletes", []):
                for athlete in group.get("items", []):
                    espn_id = athlete.get("id")
                    rows.append({
                        "espn_id": int(espn_id) if espn_id else None,
                        "full_name": athlete.get("displayName", ""),
                        "short_name": athlete.get("shortName", ""),
                        "position": athlete.get("position", {}).get("abbreviation", ""),
                        "jersey_number": self._safe_int(athlete.get("jersey")),
                        "status": athlete.get("status", {}).get("type", ""),
                        "current_team_abbr": team_abbr,
                        "height_inches": athlete.get("height"),
                        "weight_pounds": athlete.get("weight"),
                        "birth_date": athlete.get("dateOfBirth", "")[:10] if athlete.get("dateOfBirth") else None,
                        "college": athlete.get("college", {}).get("name") if isinstance(athlete.get("college"), dict) else None,
                        "headshot_url": athlete.get("headshot", {}).get("href") if isinstance(athlete.get("headshot"), dict) else None,
                        "draft_year": athlete.get("draft", {}).get("year") if isinstance(athlete.get("draft"), dict) else None,
                        "draft_round": athlete.get("draft", {}).get("round") if isinstance(athlete.get("draft"), dict) else None,
                        "draft_pick": athlete.get("draft", {}).get("selection") if isinstance(athlete.get("draft"), dict) else None,
                    })

        df = pd.DataFrame(rows)
        # Resolve to gsis_id if we have an ID resolver
        if self.id_resolver and not df.empty:
            df["gsis_id"] = df["espn_id"].map(
                lambda eid: self.id_resolver.espn_to_gsis(eid) or f"ESPN-{eid}"
            )
        elif not df.empty:
            df["gsis_id"] = df["espn_id"].map(lambda eid: f"ESPN-{eid}")
        return df

    def get_games(self, seasons: list[int]) -> pd.DataFrame:
        """Fetch all games for given seasons from ESPN."""
        rows = []
        for season in seasons:
            print(f"  Discovering games for {season}...")
            events = self._get_all_event_ids(season)
            print(f"    Found {len(events)} games")

            for event_id, week, season_type in events:
                print(f"    Fetching game {event_id} (week {week})...")
                try:
                    summary = self._get_game_summary(event_id)
                except requests.HTTPError as e:
                    print(f"      WARNING: Failed to fetch game {event_id}: {e}")
                    continue

                info = self._parse_game_info(summary, event_id)
                if info is None:
                    continue

                # Construct nflverse-style game_id
                home = info["home_team_abbr"]
                away = info["away_team_abbr"]
                game_id = f"{season}_{week:02d}_{away}_{home}"

                info["game_id"] = game_id
                info["season"] = season
                info["season_type"] = season_type
                info["week"] = week
                rows.append(info)

        return pd.DataFrame(rows)

    def get_player_game_stats(self, seasons: list[int]) -> pd.DataFrame:
        """Fetch player box scores for all games in given seasons."""
        rows = []
        for season in seasons:
            print(f"  Fetching player stats for {season}...")
            events = self._get_all_event_ids(season)

            for event_id, week, season_type in events:
                try:
                    summary = self._get_game_summary(event_id)
                except requests.HTTPError:
                    continue

                game_info = self._parse_game_info(summary, event_id)
                if game_info is None:
                    continue

                player_stats = self._parse_player_stats(summary, event_id)
                for ps in player_stats:
                    # Determine opponent
                    if ps["team_abbr"] == game_info["home_team_abbr"]:
                        opponent = game_info["away_team_abbr"]
                    else:
                        opponent = game_info["home_team_abbr"]

                    ps["season"] = season
                    ps["week"] = week
                    ps["season_type"] = season_type
                    ps["opponent_team_abbr"] = opponent
                    ps["game_id_nflverse"] = f"{season}_{week:02d}_{game_info['away_team_abbr']}_{game_info['home_team_abbr']}"
                    rows.append(ps)

        df = pd.DataFrame(rows)
        if df.empty:
            return df

        # Resolve ESPN IDs to gsis_ids
        if self.id_resolver:
            df["gsis_id"] = df["espn_id"].map(
                lambda eid: self.id_resolver.espn_to_gsis(int(eid)) if eid else None
            )
        return df

    def get_injuries(self, seasons: list[int]) -> pd.DataFrame:
        """Fetch current injury report from ESPN."""
        url = f"{SITE_API}/injuries"
        try:
            data = _rate_limited_get(url, use_cache=False)
        except requests.HTTPError:
            return pd.DataFrame()

        rows = []
        for team_data in data.get("injuries", []):
            team_abbr = self._normalize_team(
                team_data.get("team", {}).get("abbreviation", "")
            )
            for entry in team_data.get("injuries", []):
                athlete = entry.get("athlete", {})
                espn_id = athlete.get("id")
                rows.append({
                    "espn_id": int(espn_id) if espn_id else None,
                    "display_name": athlete.get("displayName", ""),
                    "team_abbr": team_abbr,
                    "report_status": entry.get("status", ""),
                    "injury_type": entry.get("details", {}).get("type", "") if isinstance(entry.get("details"), dict) else "",
                    "injury_body_part": entry.get("details", {}).get("location", "") if isinstance(entry.get("details"), dict) else "",
                })

        return pd.DataFrame(rows)
