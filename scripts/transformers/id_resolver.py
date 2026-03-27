"""Cross-source ID resolution: ESPN ID <-> gsis_id <-> PFR ID.

Bootstrap the mapping from nflreadpy's player database, then use it
to resolve IDs when ingesting from ESPN or PFR.
"""

import pandas as pd


# Team abbreviation normalization: various sources use different abbreviations
TEAM_ABBR_NORMALIZE = {
    "JAC": "JAX",
    "WSH": "WAS",
    "LAR": "LA",
    # Historical
    "OAK": "LV",
    "SD": "LAC",
    "STL": "LA",
}


def normalize_team_abbr(abbr: str) -> str:
    """Normalize a team abbreviation to nflverse convention."""
    if not abbr:
        return abbr
    return TEAM_ABBR_NORMALIZE.get(abbr, abbr)


class IDResolver:
    """Maps between ESPN IDs, gsis_ids, and PFR IDs."""

    def __init__(self):
        self._espn_to_gsis: dict[int, str] = {}
        self._gsis_to_espn: dict[str, int] = {}
        self._pfr_to_gsis: dict[str, str] = {}
        self._gsis_to_pfr: dict[str, str] = {}
        # Fallback: name+team -> gsis_id
        self._name_team_to_gsis: dict[tuple[str, str], str] = {}

    def load_from_nflverse(self):
        """Bootstrap ID mappings from nflreadpy's player database."""
        try:
            import nflreadpy as nfl

            df = nfl.load_players()
            if hasattr(df, "to_pandas"):
                df = df.to_pandas()
        except Exception as e:
            print(f"  WARNING: Could not load nflverse player IDs: {e}")
            return

        for _, row in df.iterrows():
            gsis_id = row.get("gsis_id")
            if pd.isna(gsis_id) or not gsis_id:
                continue
            gsis_id = str(gsis_id)

            espn_id = row.get("espn_id")
            if not pd.isna(espn_id) and espn_id:
                espn_id = int(espn_id)
                self._espn_to_gsis[espn_id] = gsis_id
                self._gsis_to_espn[gsis_id] = espn_id

            pfr_id = row.get("pfr_id")
            if not pd.isna(pfr_id) and pfr_id:
                pfr_id = str(pfr_id)
                self._pfr_to_gsis[pfr_id] = gsis_id
                self._gsis_to_pfr[gsis_id] = pfr_id

            name = row.get("display_name")
            team = row.get("latest_team")
            if not pd.isna(name) and not pd.isna(team):
                self._name_team_to_gsis[(str(name).lower(), str(team))] = gsis_id

        print(f"  Loaded {len(self._espn_to_gsis)} ESPN→gsis mappings, "
              f"{len(self._pfr_to_gsis)} PFR→gsis mappings")

    def load_from_db(self, conn):
        """Bootstrap ID mappings from the players table in Postgres."""
        with conn.cursor() as cur:
            cur.execute("SELECT gsis_id, espn_id, pfr_id, full_name, current_team_abbr FROM players")
            for gsis_id, espn_id, pfr_id, name, team in cur.fetchall():
                if espn_id:
                    self._espn_to_gsis[int(espn_id)] = gsis_id
                    self._gsis_to_espn[gsis_id] = int(espn_id)
                if pfr_id:
                    self._pfr_to_gsis[pfr_id] = gsis_id
                    self._gsis_to_pfr[gsis_id] = pfr_id
                if name and team:
                    self._name_team_to_gsis[(name.lower(), team)] = gsis_id

        print(f"  Loaded {len(self._espn_to_gsis)} ESPN→gsis mappings from DB")

    def espn_to_gsis(self, espn_id: int) -> str | None:
        return self._espn_to_gsis.get(espn_id)

    def gsis_to_espn(self, gsis_id: str) -> int | None:
        return self._gsis_to_espn.get(gsis_id)

    def pfr_to_gsis(self, pfr_id: str) -> str | None:
        return self._pfr_to_gsis.get(pfr_id)

    def name_team_to_gsis(self, name: str, team_abbr: str) -> str | None:
        team_abbr = normalize_team_abbr(team_abbr)
        return self._name_team_to_gsis.get((name.lower(), team_abbr))

    def resolve_espn_player(self, espn_id: int, name: str, team_abbr: str) -> str | None:
        """Try ESPN ID first, then fall back to name+team matching."""
        gsis = self.espn_to_gsis(espn_id)
        if gsis:
            return gsis
        return self.name_team_to_gsis(name, team_abbr)
