# NFL Analytics Dashboard — Data Source Map & Ingestion Plan

## The Big Picture

We use a **two-tier data sourcing strategy** (with a third tier planned for Phase 4):

- **Historical data (2020-2024):** `nflreadpy` — open-source Python library that downloads clean parquet files from nflverse GitHub releases. Complete coverage of all stats including EPA, CPOE, advanced PFR metrics, Next Gen Stats, snap counts, etc.
- **Current season (2025+):** ESPN hidden API — free, no auth required, near real-time game data with per-player box scores. Covers counting stats (including defensive, return, and punting) but NOT advanced analytics (EPA, CPOE, pressure rate, etc. will be NULL for 2025 data).
- **Phase 4 (planned):** [Ball Don't Lie NFL API](https://nfl.balldontlie.io/) — $39.99/mo GOAT tier. Would fill the 2025+ advanced stats gap with CPOE, RYOE, separation, air yards, time to throw, and play-by-play data. ESPN stays as free fallback.

### Why not nfl_data_py?

`nfl_data_py` was **archived on September 25, 2025** and nflverse has not published 2025 season data (parquet files return 404). `nflreadpy` (the successor library using Polars) works for historical data but also cannot fetch 2025 data from nflverse.

---

## Data Source Architecture

```
scripts/
  sources/
    base.py              # Abstract interface all sources implement
    nflverse_source.py   # nflreadpy adapter (2020-2024)
    espn_source.py       # ESPN hidden API adapter (2025+)
  transformers/
    column_maps.py       # Source column names → schema column names
    id_resolver.py       # ESPN ID ↔ gsis_id ↔ PFR ID mapping
  loaders/
    postgres_loader.py   # Generic upsert logic for all tables
  ingest.py              # Orchestrator: routes seasons to correct source
  sync.py                # Weekly in-season updater (ESPN)
```

---

## Table → Data Source Mapping

### Phase 1: Core Tables

| Table | nflverse (2020-2024) | ESPN (2025+) |
|---|---|---|
| `teams` | `nfl.load_teams()` | `/nfl/teams` |
| `players` | `nfl.load_players()` | `/nfl/teams/{id}/roster` |
| `games` | `nfl.load_schedules(season)` | Core API events → `/nfl/summary?event={id}` |
| `player_game_stats` | `nfl.load_player_stats(season, "week")` | Parsed from game summary box scores |
| `standings` | Computed from `games` table | ESPN scoreboard / computed from games |
| `team_game_stats` | Aggregated from player stats | Parsed from game summary team stats |

**`player_game_stats` now includes:** passing, rushing, receiving, defensive (tackles/sacks/INTs), kick/punt returns, punting, kicking, and fantasy columns. Defensive and special teams stats are sourced from PFR gamelogs (nflverse) and ESPN box scores.

### Phase 2: Context Layer

| Table | nflverse (2020-2024) | ESPN (2025+) |
|---|---|---|
| `injuries` | `nfl.load_injuries(season)` | `/nfl/injuries` (partial: status only, no practice participation) |
| `advanced_passing_stats` | `nfl.load_pfr_advstats(season, "pass")` | NOT AVAILABLE |
| `advanced_rushing_stats` | `nfl.load_pfr_advstats(season, "rush")` | NOT AVAILABLE |
| `advanced_receiving_stats` | `nfl.load_pfr_advstats(season, "rec")` | NOT AVAILABLE |
| `snap_counts` | `nfl.load_snap_counts(season)` | NOT AVAILABLE |
| `nextgen_stats` | `nfl.load_nextgen_stats(season, stat_type)` | NOT AVAILABLE |
| `depth_charts` | `nfl.load_depth_charts(season)` | Planned (ESPN has depth chart endpoints) |
| `team_season_stats` | `nfl.load_team_stats()` | Computed from game data |
| `espn_qbr` | `nfl.load_espn_qbr(season)` | Planned (ESPN's own metric) |
| `news_items` | N/A | `/nfl/news` (future) |

### Phase 3: Reference Data

| Table | nflverse Source | ESPN |
|---|---|---|
| `draft_picks` | `nfl.load_draft_picks()` | N/A |
| `combine_results` | `nfl.load_combine()` | N/A |
| `contracts` | `nfl.load_contracts()` | N/A |
| `trades` | `nfl.load_trades()` | N/A |

---

## ESPN Hidden API Endpoints

All endpoints are free, require no authentication, and return JSON.

| Endpoint | URL | Use |
|---|---|---|
| Teams | `site.api.espn.com/apis/site/v2/sports/football/nfl/teams` | Team list with IDs, colors, logos |
| Team Roster | `site.api.espn.com/apis/site/v2/sports/football/nfl/teams/{id}/roster` | Player details per team |
| Week Events | `sports.core.api.espn.com/v2/sports/football/leagues/nfl/seasons/{year}/types/{type}/weeks/{week}/events` | Discover game event IDs |
| Game Summary | `site.api.espn.com/apis/site/v2/sports/football/nfl/summary?event={id}` | Full box score with per-player stats |
| Injuries | `site.api.espn.com/apis/site/v2/sports/football/nfl/injuries` | Current injury report |
| Scoreboard | `site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard` | Live/recent scores |

**Rate limiting:** 1 request/second with local JSON caching. Full season backfill = ~288 requests (~5 min).

---

## What's NULL for 2025 ESPN Data

These `player_game_stats` columns will be NULL when sourced from ESPN:

- `passing_epa`, `rushing_epa`, `receiving_epa` — derived from play-by-play EPA models
- `dakota` — EPA+CPOE composite
- `target_share`, `air_yards_share`, `wopr` — team-context metrics
- `passing_air_yards`, `passing_yards_after_catch` — not in ESPN box scores
- `passing_first_downs`, `rushing_first_downs`, `receiving_first_downs` — not in ESPN format
- `*_2pt_conversions` — not broken out by ESPN
- `*_fumbles`, `*_fumbles_lost` — ESPN reports total fumbles, not per-stat-category

The following `player_game_stats` columns ARE populated from ESPN for 2025:
- All defensive stats (tackles, sacks, INTs, passes defended, etc.)
- Kick return and punt return stats
- Punting stats (punts, yards, inside 20, touchbacks)

The text-to-SQL system prompt should note these gaps so Claude can explain when a user asks about advanced metrics for the 2025 season.

---

## Phase 4 Planned: Ball Don't Lie API

The [Ball Don't Lie NFL API](https://nfl.balldontlie.io/) ($39.99/mo GOAT tier) would fill the 2025+ advanced stats gap:

| Endpoint | What it adds for 2025+ |
|---|---|
| `/nfl/v1/advanced_stats/passing` | CPOE, time to throw, air yards, expected completion % |
| `/nfl/v1/advanced_stats/rushing` | RYOE, expected rush yards, efficiency |
| `/nfl/v1/advanced_stats/receiving` | Separation, cushion, YAC above expectation |
| `/nfl/v1/plays` | Play-by-play with win probability, down/distance |
| `/nfl/v1/standings` | Alternative standings source |
| `/nfl/v1/odds` | Multi-vendor betting odds (2025 wk8+) |

Rate limit: 600 req/min (GOAT tier). Auth: API key header. Historical coverage: 2002-present.

---

## Ingestion Strategy

### Initial Load

```bash
# Load all historical data (2020-2024) from nflverse + 2025 from ESPN
python scripts/ingest.py

# Or specific seasons
python scripts/ingest.py --seasons 2024 2025

# Force a specific source
python scripts/ingest.py --seasons 2024 --source nflverse
python scripts/ingest.py --seasons 2025 --source espn
```

### Weekly In-Season Sync

```bash
# Auto-detect latest week and sync from ESPN
python scripts/sync.py

# Sync specific week
python scripts/sync.py --season 2025 --week 10

# Dry run (print what would be fetched)
python scripts/sync.py --dry-run
```

### Data Volumes (why Postgres handles this easily)

| Table | Rows per season | 5 seasons |
|---|---|---|
| `games` | ~285 | ~1,425 |
| `player_game_stats` | ~3,800 | ~19,000 |
| `snap_counts` | ~4,500 | ~22,500 |
| `injuries` | ~5,000 | ~25,000 |
| `advanced_passing_stats` | ~250 | ~1,250 |

Total across all tables: well under 200K rows.

---

## Key ID Mapping

Cross-source player ID resolution is handled by `scripts/transformers/id_resolver.py`.

- **gsis_id** — canonical NFL player ID, used as our primary key. Format: `"00-0036355"`
- **espn_id** — ESPN's internal ID (integer). Mapped to gsis_id via nflverse's player database.
- **pfr_id** — Pro Football Reference ID. Format: `"MahoPa00"`. Used for advanced stats.

**Resolution strategy:**
1. Bootstrap mappings from nflreadpy's `load_players()` (has all three IDs for thousands of players)
2. ESPN data: look up by `espn_id` first, fall back to `name + team + position`
3. 2025 rookies without gsis_id: synthetic placeholder `ESPN-{espn_id}`, updated when nflverse publishes

**Team abbreviation normalization:** ESPN uses `JAC` (we use `JAX`), `WSH` (we use `WAS`), `LAR` (we use `LA`). The `id_resolver.py` module handles this.

---

## Schema Design Decisions

### Why the views matter

The `player_game_stats_full` view pre-joins player names, game dates, and computed fields (home/away, win/loss) so Claude doesn't need to write multi-table joins for basic questions.

### Why share metrics are stored (even though they're ratios)

`target_share`, `air_yards_share`, and `wopr` are team-relative metrics that can't be recomputed from individual player data alone. Exception to the "no ratios" rule.

### Why EPA is stored at the game level

EPA per play is computed from play-by-play data (~50K rows × 372 columns per season). We store aggregated game-level EPA. Play-level granularity is Phase 4+.

---

## Future: Live Play-by-Play

For real-time in-game data at hobby scale, poll ESPN game summary every 2-3 minutes during game windows. The upsert pattern means stats overwrite as they accumulate. No schema changes needed.

For true real-time (sub-10sec), you'd need Sportradar ($500+/month) or Genius Sports (enterprise). Not realistic for a portfolio project.
