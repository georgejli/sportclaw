# NFL Analytics Dashboard

## Maintaining This File

**This file must be kept up to date.** After completing any of the following, update the relevant sections of this document before considering the work done:
- New features or query patterns
- Architecture changes (new tables, new services, changed pipelines)
- Model updates (e.g., switching from Sonnet to Opus, changing prompt strategy)
- New data sources or ingestion changes
- Frontend component additions or restructuring
- New learnings, gotchas, or debugging insights
- Build phase checklist progress
- File structure changes

Treat `claude.md` as the single source of truth for project context. If it's not documented here, future conversations won't know about it.

## What We're Building

A natural language interface over a unified NFL data layer — stats, advanced metrics, news, injuries — that returns structured data with AI-generated analysis. The user types a question like "How did Tua play without Tyreek Hill?" or "Compare Lamar vs Josh Allen EPA this season" and gets back a data table/chart plus an AI-written analysis paragraph.

**Target users:** Avid sports fans, fantasy players (draft strategy, in-season management, settle arguments), and retail sports bettors who want the "feel like a GM" experience. We're honest that this won't provide actual betting edge — NFL lines are sharp — but the analysis and context layer is genuinely useful and fun.

**Core differentiator vs StatMuse:** StatMuse fails on ambiguous queries (e.g. "Tua without Tyreek" returns a player comparison instead of filtering games), doesn't track advanced stats like EPA/CPOE, doesn't layer in news/injury context, and doesn't provide AI analysis of the data. We solve all four.

## Architecture

Four layers:
1. **Ingestion** — Two-tier sourcing: nflreadpy for historical (2020-2024), ESPN hidden API for current season (2025+)
2. **Storage** — Normalized Postgres schema with self-documenting column names optimized for LLM SQL generation
3. **Intelligence** — User query → Claude generates SQL → execute → Claude interprets results with context
4. **Interface** — Next.js frontend: ChatGPT-style chat interface with AI analysis, data tables, and auto-detected charts (Nivo)

## Data Sourcing Strategy

### Historical Data (2020-2024): nflverse via nflreadpy

The nflverse open-source community maintains clean, normalized NFL datasets as parquet files on GitHub releases. `nflreadpy` (Python, uses Polars) provides one-liner access to all historical data including EPA, CPOE, advanced PFR metrics, Next Gen Stats, snap counts, etc.

**Note:** `nfl_data_py` was archived on Sept 25, 2025. Use `nflreadpy` instead. Install with `pip install nflreadpy`.

### Current Season (2025+): ESPN Hidden API

nflverse does not have 2025 season data. We use ESPN's undocumented public API (free, no auth) for current season data. It provides game summaries with per-player box scores but does NOT include advanced analytics (EPA, CPOE, pressure rate, etc.). These columns will be NULL for 2025 data.

See `DATA_SOURCES.md` for the complete ESPN endpoint catalog and column-level coverage details.

### Source Adapter Architecture

The ingestion pipeline uses a source adapter pattern (`scripts/sources/`) where each source implements a common interface. Column name mapping happens in `scripts/transformers/column_maps.py`. Cross-source player ID resolution is handled by `scripts/transformers/id_resolver.py`.

## What We've Built

### Database Schema (`schema.sql`)

23 tables across 3 phases, plus helper views, a sync log table, and a query cache table.

**Phase 1 — Core (6 tables):**
- `teams` — 32 NFL teams with branding info. Source: nflreadpy `load_teams()` / ESPN `/nfl/teams`
- `players` — One row per player all-time. Bio, draft info, cross-platform IDs (gsis_id, pfr_id, espn_id). Source: nflreadpy `load_players()` / ESPN `/nfl/teams/{id}/roster`
- `games` — One row per game. Matchup, result, venue, weather, spread/total, referee. Source: nflreadpy `load_schedules()` / ESPN game summaries. Includes `espn_game_id` for API lookups.
- `player_game_stats` — The workhorse. One row per player per game with atomic counting stats: passing, rushing, receiving, **defense** (tackles/sacks/INTs/PD), **kick/punt returns**, **punting**, kicking, and fantasy. Source: nflreadpy `load_player_stats()` / ESPN box scores. Note: EPA, CPOE, target_share, and other advanced columns are NULL for ESPN-sourced (2025+) data.
- `standings` — Weekly snapshots of team records with playoff seeding, conference/division/home/road records. Source: computed from games table / ESPN.
- `team_game_stats` — Per-game team totals (yards, first downs, 3rd down %, penalties, TOP). Two rows per game. Source: ESPN game summaries / aggregated from player stats.

**Phase 2 — Context Layer (10 tables):**
- `injuries` — Weekly injury reports with practice status and game designation
- `advanced_passing_stats` — PFR advanced: pressure rate, bad throws, drops, pocket time, EPA, EPA/dropback, CPOE
- `advanced_rushing_stats` — Yards before/after contact, broken tackles, EPA, EPA/carry
- `advanced_receiving_stats` — Drops, aDOT, contested catches, EPA, EPA/target
- `snap_counts` — Offense/defense/ST snap counts and percentages
- `nextgen_stats` — NFL tracking data: time to throw, separation, aggressiveness, rush yards over expected
- `depth_charts` — Weekly starter/backup designations
- `team_season_stats` — Aggregated team offense/defense EPA, yards, points, record
- `espn_qbr` — ESPN's proprietary QB rating
- `news_items` + `news_entity_tags` — Headlines with player/team entity links

**Phase 3 — Reference (4 tables):**
- `draft_picks`, `combine_results`, `contracts`, `trades`

**Helper views:**
- `player_game_stats_full` — Denormalized join of stats + player info + game info + computed home/away and win/loss. This is what the LLM queries 90% of the time.
- `player_game_participation` — Join snap counts with depth charts for "who played" queries
- `team_season_defense` — Computed defense rankings per season from game scores (avg points allowed). Enables "vs top N defenses" queries without needing `team_season_stats` ingestion.

**Data sync tracking:**
- `data_sync_log` — Tracks when each source was last ingested, row counts, errors

**Query cache:**
- `query_cache` — Cached query responses for SSR/SEO. Keyed by URL slug + normalized question text. JSONB response payload, hit counter, timestamps. Stale threshold: 7 days.

### Data Sources Doc (`DATA_SOURCES.md`)

Maps every table to its exact nfl_data_py function call, explains ID mapping strategy, ingestion approach (initial bulk load + weekly incremental upserts), and data volume estimates (~200K total rows across all tables for 5 seasons — Postgres handles trivially).

## Schema Design Principles

1. **Column names are self-documenting for Claude SQL generation.** `passing_touchdowns` not `ptd`. `opponent_team_abbr` not `opp`.
2. **Atomic counting stats only, no pre-computed ratios.** Store `completions` and `pass_attempts`, not `completion_percentage`. Claude computes ratios in SQL so they work correctly on filtered subsets.
3. **Natural key uniqueness via UNIQUE constraints.** Every table has `(player_id, game_id)` or equivalent unique constraint enabling `INSERT ON CONFLICT DO UPDATE` upsert pattern.
4. **Foreign keys to core entities.** Everything joins back to players, teams, games.
5. **Exceptions:** `target_share`, `air_yards_share`, `wopr` are stored as ratios because they're team-relative and can't be recomputed from individual player data alone.

## Build Phases

### Phase 1 — "The Query Engine" (Weeks 1-2)
- [x] Design Postgres schema
- [x] Map data sources to tables
- [x] Set up Postgres (local Docker)
- [x] Write multi-source ingestion pipeline: nflreadpy (historical) + ESPN API (current season) → Postgres
- [x] Run initial data load (2020-2025, 6 seasons, ~111K player-game stat rows)
- [x] Build text-to-SQL pipeline: user query → Claude generates SQL against schema DDL → execute → Claude analyzes results
- [x] Build FastAPI backend with query endpoint (`POST /api/query`)
- [x] Build React frontend: chat interface + results table + charts + AI analysis panel
- [ ] Deploy (backend: Railway/Fly.io, frontend: Vercel, DB: Supabase/Neon)
- [ ] Write README as product brief

### Phase 2 — "Context Layer" (Weeks 3-4)
- [x] Ingest Phase 2 tables (injuries, advanced stats, snap counts, NGS, depth charts) — done for 2020-2024 via nflverse
- [ ] Upgrade intelligence layer to multi-source agent: Claude decides which tables to query, synthesizes across stats + injuries + news
- [ ] Build news ingestion (ESPN RSS, beat reporter feeds)
- [ ] "How did X play after injury Y" queries work end-to-end

### Phase 3 — "The Dashboard" (Weeks 5-8)
- [ ] Player profile pages with auto-generated scouting reports
- [ ] Side-by-side player comparison mode
- [ ] Fantasy schedule analysis ("easiest remaining schedule by opposing pass defense EPA")
- [ ] Anomaly detection alerts ("Mahomes EPA dropped 30% over 3 weeks")

### Phase 4 — "Multi-sport + Community + Advanced 2025 Data" (Months 2-3)
- [ ] Integrate Ball Don't Lie API ($39.99/mo GOAT tier) for 2025+ advanced stats (CPOE, RYOE, separation, play-by-play)
- [ ] Add NBA (Basketball Reference uses same structure)
- [ ] Shareable query links for settling arguments
- [ ] Trending queries feed

## What We've Learned

### Text-to-SQL Pipeline Architecture

The query engine uses a **two-call pipeline**: (1) Claude Sonnet generates SQL from the system prompt + user question, (2) executes against Postgres, (3) Claude Sonnet analyzes the results. This separation works well — SQL generation needs a focused schema-heavy prompt, analysis needs the actual data. On SQL error, the engine retries once by sending the error back to Claude to fix.

The system prompt (`backend/prompts/sql_system.txt`, ~9,800 tokens) contains trimmed schema DDL + 15 few-shot examples covering: basic stats, splits, divisional rivals, defense rankings, fantasy, consistency, receiver rankings, with/without teammate, and injury history. The few-shot examples are the highest-leverage part — without them, Claude generates plausible but wrong SQL for complex queries. A backup of the pre-compaction prompt is at `backend/prompts/sql_system.txt.bak` (17 examples, ~11,100 tokens) for rollback if needed.

### Key Query Patterns Solved

- **Divisional rivals:** JOIN `teams` twice (player's team + opponent) and match `team_division`.
- **vs top N defenses:** Use the `team_season_defense` view which ranks teams by avg points allowed per season. Simple JOIN on `opponent_team_abbr` + `season`.
- **Without teammate X:** CTE using `snap_counts` to find games where the teammate had 0 offense snaps, then compare the QB's stats. Only works for 2020-2024 (no snap data for 2025).
- **Without WR1 (generic):** Multi-CTE: find WR1 per season by total targets, cross-reference snap_counts for games they missed.
- **Injury prone (two-tier):** Tier 1 = all players ranked by raw games missed (no game minimum per season — captures early-season injuries). Tier 2 = high-performing players (weighted career per-game PPR in top 25% of position, benchmarked from 8+ game players) ranked by games missed. Combined via UNION ALL with a `tier` column. Uses COALESCE on fantasy_points_ppr for 2025 data. 2+ seasons required.
- **Fantasy consistency:** `STDDEV(fantasy_points_ppr)` with min/max for floor/ceiling analysis.

### Data Availability Gaps

- **2025 advanced stats are NULL:** `passing_epa`, `rushing_epa`, `receiving_epa`, `dakota`, `target_share`, `air_yards_share`, `wopr` — ESPN doesn't provide these.
- **snap_counts:** 2020-2024 only (nflverse). Not available for 2025.
- **injuries:** 2020-2024 only (nflverse). Not available for 2025.
- **team_season_stats / team_game_stats / standings:** Schema exists but tables are empty — no ingestion code. We work around `team_season_stats` with the `team_season_defense` computed view.
- **Games missed proxy:** `player_game_stats` has a row whenever a player records any stat. For skill positions (QB/RB/WR/TE), this reliably tracks games played. `17 - COUNT(games)` = games missed. Count every season a player appeared in (even 1-2 games — a player hurt in week 2 still missed 15 games). Group by `player_id + season` (no team filter) so traded players' games across both teams combine into one season total.

### Injury-Prone Query Design — Trials & Learnings

We iterated through several approaches building the two-tier "most injury prone players" query. Key learnings:

1. **COALESCE each stat individually in the fantasy points fallback.** `COALESCE(fantasy_points_ppr, passing_yards * 0.04 + ...)` returns NULL for non-QBs because `passing_yards` is NULL for TEs/RBs/WRs in 2025 ESPN data. Fix: `COALESCE(passing_yards, 0) * 0.04 + COALESCE(rushing_yards, 0) * 0.1 + ...` — wrap each stat, not just the outer expression.

2. **Mean position average is too low for "high-performing" filter.** The mean includes all rostered players (133 RBs, 200 WRs per season), so even mediocre backups clear "above average." We tested mean → median → p75. The **75th percentile** correctly captures starter-level output: ~16 PPG for QBs, ~11 for RBs, ~10 for WRs, ~7 for TEs.

3. **"5+ games above threshold" OR condition was too permissive.** Even per-season, backup TEs/WRs with occasional big games accumulated 5+ qualifying games across multiple seasons. Dropped the OR — career avg > p75 alone captures name-brand players cleanly (CMC, Kyler, Dak, Burrow, Kupp, Kittle).

4. **4+ game minimum per season was counterproductive.** It filtered out exactly the players we wanted — those with early-season injuries (ACL in week 2 = only 2 games → entire season dropped). Fix: count every season. The 2+ seasons requirement and Tier 2 performance filter handle noise.

5. **Weighted career per-game avg, not unweighted season avg.** `AVG(season_avg)` treats a 3-game season equally to a 17-game season. `SUM(avg_fpts * games_played) / SUM(games_played)` properly weights by games played — a player with 3 games at 25 PPG before an ACL tear gets fair credit.

6. **p75 benchmark must use 8+ game players.** Without a minimum, one-game wonders with 30 PPG inflate the percentile. `WHERE games_played >= 8` ensures the benchmark reflects actual starter performance.

7. **Draft round as an OR condition for "name-brand" was too loose.** Rounds 1-4 let in busts (Kyle Trask 0.2 PPG, Andy Isabella 1.7 PPG). Draft pedigree ≠ name-brand; on-field performance does.

8. **Flat top-N PPG ranking is position-skewed.** We tested top-350 career PPG as a simpler alternative to p75. It includes 87 QBs because backup QBs at 8 PPG still outrank solid RB2s/WR2s. The injury-prone results were dominated by backup QBs (Tyrod Taylor, Jarrett Stidham, Josh Johnson) who missed games because they're backups, not because they're injured. Position-relative p75 avoids this entirely.

### Empty Results & Frontend State Handling

Queries that return 0 rows need explicit UI handling. The pipeline skips analysis generation when `result.rows` is empty (no data to analyze), which means the API response has `analysis: null`, `rows: []`, and `error: null`. Without a dedicated empty state component, the frontend renders a blank div — no analysis, no chart, no table, nothing visible. This was the root cause of "app is broken, no output" reports.

**Fix:** Three-layer approach:
1. **Frontend routing** (`message-list.tsx`): Routes 0-row/no-analysis responses to `EmptyMessage` component before reaching `AssistantMessage`. Priority order: user → loading → error → empty → assistant.
2. **Empty state UI** (`empty-message.tsx`): Soft-styled component (muted border, not destructive red) with "Hmm... no results found" heading, retry button, and Show SQL toggle.
3. **Backend tracking** (`query_engine.py` + `query_logger.py`): 0-row results now log a `warning` field ("Query returned 0 rows") so they're visible in `--warnings` log viewer output. Previously these were silent successes indistinguishable from real results in logs.

### Query Cache & SSR for SEO

The query cache stores full API responses in Postgres (`query_cache` table) so they can be served instantly and rendered server-side for search engine indexing.

**How it works:**
1. On `POST /api/query`, the backend checks `query_cache` by normalized question text (lowercase, stripped punctuation).
2. **Cache hit + fresh (<7 days):** Return cached response immediately. No Claude calls.
3. **Cache hit + stale (>7 days):** Return cached response immediately, then regenerate in a background thread and update the cache.
4. **Cache miss:** Run the full pipeline (2 Claude calls), cache the result, return with a `slug` field.
5. Every cached entry gets a URL-friendly slug. The frontend serves `/q/{slug}` as a server-rendered page with full SEO metadata (title, description, OpenGraph, Twitter cards).

**Key files:**
- `backend/cache.py` — `QueryCache` class: get/put/list operations, slug generation, background regeneration
- `backend/main.py` — Cache-aware `/api/query`, plus `GET /api/cache/{slug}` and `GET /api/cache?sort=popular|recent`
- `frontend/src/app/q/[slug]/page.tsx` — SSR page with `generateMetadata()` for SEO
- `frontend/src/components/cached-response.tsx` — Client component rendering cached data (analysis + chart + table + SQL toggle)
- `frontend/src/lib/cache-api.ts` — Server-side fetch helpers for cache endpoints

**Schema:** `query_cache` table with `slug` (unique), `question_normalized` (unique, for dedup), `response_json` (JSONB), `hit_count`, `created_at`, `updated_at`. Slug collisions (different questions, same slug) are handled by appending `-2`, `-3`, etc.

**API endpoints:**
- `GET /api/cache/{slug}` — Fetch cached response by slug (used by Next.js SSR)
- `GET /api/cache?sort=popular&limit=50` — List cached queries sorted by hit count or recency (for sitemap/discovery)

### What We Still Don't Know

- **News ingestion specifics:** Which RSS feeds, how to entity-tag headlines (NER or keyword matching?), how frequently to poll.
- **Frontend charting decisions:** Initial heuristic-based auto-detection lives in `chart-heuristics.ts` (temporal → line, categorical → bar, always show table). Works for clear cases but needs refinement — may want Claude to suggest chart type for ambiguous queries, or let users toggle chart type.
- **Cost management:** Two Sonnet calls per query ≈ $0.01-0.02. The query cache mitigates this for repeated questions — cache hits skip Claude entirely.
- **Play-by-play:** Currently excluded (50K rows × 372 columns per season). Ball Don't Lie API has play-by-play with win probability — planned for Phase 4.
- **Ball Don't Lie API integration:** $39.99/mo GOAT tier fills the 2025+ advanced stats gap (CPOE, RYOE, separation, time to throw, play-by-play). Deferred to Phase 4. See DATA_SOURCES.md for full endpoint catalog.

## Current Data State

As of initial load (2020-2025):
| Table | Rows |
|---|---|
| teams | 36 |
| players | 24,378 |
| games | 1,693 (~285/season) |
| player_game_stats | 111,303 (~18.5K/season) |
| injuries | 28,741 (2020-2024) |
| snap_counts | 130,883 (2020-2024) |
| advanced_passing_stats | 3,454 (2020-2024) |
| advanced_rushing_stats | 11,768 (2020-2024) |
| advanced_receiving_stats | 22,623 (2020-2024) |
| nextgen_stats | 13,550 (2020-2024) |
| depth_charts | 180,478 (2020-2024) |
| draft_picks | 1,292 |
| combine_results | 1,764 |

- **2020-2024:** Full nflverse data including EPA, CPOE, dakota, target_share, air_yards_share, wopr, fantasy points, plus Phase 2 context tables (injuries, snap counts, advanced stats, NGS, depth charts)
- **2025:** ESPN box score data only. EPA, CPOE, dakota, target_share, air_yards_share, wopr are all NULL. No injuries, snap counts, or advanced stats for 2025. Includes full regular season (18 weeks) + postseason through Super Bowl.
- **Empty tables:** `standings`, `team_game_stats`, `team_season_stats`, `espn_qbr`, `news_items`, `news_entity_tags`, `contracts`, `trades` — schema exists, no ingestion code yet.

**Helper views:**
- `player_game_stats_full` — Denormalized join (the LLM queries this 90% of the time)
- `player_game_participation` — Snap counts + depth charts for "who played" queries
- `team_season_defense` — Computed defense rankings from game scores (avg points allowed, def_rank 1-32)

## Running the Ingestion Pipeline

```bash
# From project root (sys.path is set automatically):
python scripts/ingest.py                          # all seasons 2020-2025 (skips already-ingested)
python scripts/ingest.py --seasons 2024 2025      # specific seasons
python scripts/ingest.py --source espn             # force ESPN for all
python scripts/ingest.py --force                   # re-ingest even if already synced
python scripts/ingest.py --seasons 2024 --force    # re-ingest just one season
python scripts/sync.py                             # weekly ESPN update for current season
```

**Local Postgres:** `docker compose up -d` starts Postgres 16 on `localhost:5432` (user/pass/db all `sportclaw`). Schema auto-loads from `schema.sql` on first run via Docker init scripts. If schema.sql changes, you must `docker compose down -v && docker compose up -d` to recreate from scratch.

**Caching:** Two layers prevent redundant work on re-runs:
- **nflreadpy filesystem cache:** Historical data downloaded from nflverse is cached as parquet files in `~/Library/Caches/nflreadpy/` with a 1-year TTL. If data looks wrong or you need a fresh pull, delete this directory and run with `--force`: `rm -rf ~/Library/Caches/nflreadpy/ && python scripts/ingest.py --force`.
- **ESPN cache:** ESPN API responses are cached in `.espn_cache/`. Delete this directory to force re-fetching (e.g., after fixing parsing bugs or to get updated scores).
- **Sync log skip:** `ingest.py` checks the `data_sync_log` table and skips tables/seasons already successfully ingested. Use `--force` to bypass this check.

## Ingestion Pipeline Gotchas

Things we learned the hard way — keep these in mind when modifying the pipeline:

1. **nflreadpy vs nfl_data_py column names:** nflreadpy uses different column names than the old nfl_data_py. Key differences: `team` (not `recent_team`), `passing_interceptions` (not `interceptions`), `sacks_suffered` (not `sacks`), `sack_yards_lost` (not `sack_yards`), `passing_cpoe` (not `dakota`). The column maps in `column_maps.py` accept both variants.

2. **ESPN API `$ref` URLs include query params:** Event listing responses return `$ref` URLs like `.../events/401772510?lang=en&region=us`. Must strip query params before extracting the event ID, or `.isdigit()` fails silently and returns 0 games.

3. **ESPN box score stat keys are camelCase:** The ESPN API uses keys like `completions/passingAttempts`, `passingYards`, `rushingAttempts`, `receivingTargets`, `sacks-sackYardsLost`, `fieldGoalsMade/fieldGoalAttempts` — NOT short abbreviations like `C/ATT`, `YDS`, `CAR`. The parser in `_merge_category_stats` accepts both formats for resilience.

4. **nflverse `overtime` is int, Postgres expects bool:** The loader casts 0/1 → True/False in `load_games()`.

5. **Import structure:** Scripts use absolute imports with `sys.path.insert(0, scripts_dir)` in entry points (`ingest.py`, `sync.py`). Sub-packages use relative imports for intra-package refs (`.base`) but absolute imports for cross-package refs (`from transformers.column_maps import ...`).

6. **~109 unresolved rows is normal:** A small number of nflverse player-game stat rows (~0.1%) can't resolve player/game IDs — typically fringe players or games with data quirks. These are silently skipped.

## Running the Query Engine

```bash
# CLI REPL for testing (iterating on prompts):
export ANTHROPIC_API_KEY=sk-ant-...
python backend/query_repl.py

# FastAPI server:
uvicorn backend.main:app --reload
# Then: POST http://localhost:8000/api/query {"question": "Josh Allen 2024 stats"}
# Health check: GET http://localhost:8000/health
```

The system prompt is in `backend/prompts/sql_system.txt`. When adding new query patterns, add a few-shot example there and test via the REPL. The few-shot examples are the most important part — they teach Claude the exact SQL patterns for complex queries (divisional rivals, defense rankings, with/without teammate, injury analysis).

## Running the Frontend

```bash
cd frontend && npm run dev
# Opens http://localhost:3000
# Requires backend running on http://localhost:8000
```

**How it works:** ChatGPT-style single-page chat interface. On the landing page, users see "Ask me about anything NFL" with 4 suggested questions. Clicking a suggestion or typing a question sends a `POST /api/query` to the backend. The response renders as:
1. **Analysis** — Plain text paragraphs from Claude's interpretation
2. **Chart** — Auto-detected Nivo bar or line chart (when applicable)
3. **Data table** — Formatted shadcn table with collapsible rows
4. **Empty state** — If the query returns 0 rows and no analysis, a dedicated `EmptyMessage` component renders with "Hmm... no results found" heading, explanatory text, "Try again" button, and "Show SQL" toggle. This is routed in `message-list.tsx` before `AssistantMessage`.

**Chart heuristic logic** (`frontend/src/lib/chart-heuristics.ts`): Inspects column names and row values to decide chart type:
- **Line chart:** Temporal column (`season`, `week`, `game_date`) + numeric columns, 2-30 rows. Supports multi-series (e.g., player A vs B by season).
- **Bar chart:** Categorical column (`player_name`, `team_abbr`, `split`) + numeric columns, 2-20 rows.
- **None:** Single row, >30 rows, or no clear pattern. Table-only.
- Prefers meaningful value columns (`yards`, `epa`, `ppr`, `td`) over generic ones.

**Key frontend decisions:**
- Each question is independent (stateless API) — no multi-turn conversation on backend.
- Nivo charts require `dynamic(() => import(...), { ssr: false })` because they need browser APIs.
- Analysis is plain text (no markdown) — rendered by splitting on `\n\n` for paragraphs.
- Error messages include a "Show SQL" toggle so users can debug what query was generated.
- Empty results (0 rows) show a distinct soft-styled empty state — not the red error style. Routed separately in `message-list.tsx` before `AssistantMessage` to prevent rendering a blank div.
- API responses take 10-20s (two Claude calls). Skeleton loading state with "Analyzing..." text.

## Debugging & Observability

Every query is logged to daily JSONL files in `logs/queries-YYYY-MM-DD.jsonl`. Each entry captures the full pipeline lifecycle:

- **LLM calls** (sql_generation, sql_retry, analysis): model requested + model returned, system prompt, messages, response text, stop_reason, response_id, input/output token counts, max_tokens, latency
- **SQL**: generated SQL, validation errors, execution errors, retry SQL
- **Results**: column names, row count, first 5 sample rows
- **Warnings**: 0-row results are logged with a `warning` field ("Query returned 0 rows") — not treated as errors, but tracked separately for debugging
- **Analysis**: full AI-generated analysis text
- **Metadata**: query_id (uuid), timestamp, total end-to-end latency, warning, final error

**Browsing logs:**
```bash
# CLI viewer (no server needed):
python -m backend.log_viewer                    # last 10 queries (summary)
python -m backend.log_viewer --id <query_id>    # full detail for one query
python -m backend.log_viewer --errors           # only failed queries
python -m backend.log_viewer --warnings         # only 0-row result queries
python -m backend.log_viewer --sql              # include SQL in summaries
python -m backend.log_viewer --prompts          # show full prompts sent to Claude

# API endpoints (when server is running):
GET /api/debug/queries?limit=20&date=2026-03-27   # recent query log entries
GET /api/debug/queries/{query_id}                  # full detail for one query
```

**Debugging workflow:** When asked to debug query issues, check `logs/queries-*.jsonl` for the full pipeline trace — prompts sent, SQL generated, execution errors, result data, and timing. Use `python -m backend.log_viewer --errors` for hard failures and `--warnings` for 0-row results, then `--id <prefix>` for full detail. You can also read the JSONL files directly or grep them for specific questions, errors, or query IDs.

**Key debugging signals:**
- `stop_reason: "max_tokens"` → SQL was truncated, increase `MAX_SQL_TOKENS`
- `response_model` differs from `model` → API routed to a different model version
- `sql_execution_error` + `retry_attempted: true` → check both the original and retry SQL
- `result_sample_rows` → see actual data without re-running the query
- `warning: "Query returned 0 rows"` → SQL executed successfully but found no matching data. Check if the SQL filters are too restrictive or if the data doesn't exist for the query's conditions.

The `QueryLogger` is wired into both the FastAPI server and the REPL. Console logging (`sportclaw` logger) prints per-call summaries to stderr during development.

## Tech Stack

- **Database:** Postgres 16 (Docker for local dev, Supabase or Neon for hosted)
- **Backend:** Python, FastAPI, psycopg2
- **Ingestion:** nflreadpy (historical), ESPN hidden API (current season), pandas
- **LLM:** Claude API (Sonnet 4.6 `claude-sonnet-4-6` for SQL generation + analysis, 2 calls per query)
- **Frontend:** Next.js (App Router), shadcn/ui + Tailwind CSS, Nivo (@nivo/bar, @nivo/line) for charts
- **Deployment:** Vercel (frontend), Railway or Fly.io (backend)

## File Structure

```
sportclaw/
├── claude.md                  # This file
├── schema.sql                 # Postgres DDL — 22 tables + 3 views
├── DATA_SOURCES.md            # Table-to-source mapping and ingestion strategy
├── requirements.txt           # Python dependencies
├── docker-compose.yml         # Local Postgres 16
├── scripts/
│   ├── ingest.py              # Multi-source orchestrator (routes seasons to correct source)
│   ├── sync.py                # Weekly in-season ESPN updater
│   ├── sources/
│   │   ├── base.py            # Abstract base class for source adapters
│   │   ├── nflverse_source.py # nflreadpy adapter (2020-2024)
│   │   └── espn_source.py     # ESPN hidden API adapter (2025+)
│   ├── transformers/
│   │   ├── column_maps.py     # Source column names → schema column names
│   │   └── id_resolver.py     # Cross-source ID resolution (ESPN↔gsis↔PFR)
│   └── loaders/
│       └── postgres_loader.py # Generic upsert logic for all tables
├── backend/
│   ├── main.py                # FastAPI app (POST /api/query, GET /health, GET /api/debug/*, GET /api/cache/*)
│   ├── query_engine.py        # Two-call pipeline: SQL generation → execution → analysis
│   ├── cache.py               # Query response cache: slug generation, get/put, background regeneration
│   ├── query_logger.py        # Structured JSONL query lifecycle logging
│   ├── log_viewer.py          # CLI tool for browsing query logs
│   ├── query_repl.py          # Interactive CLI for testing queries
│   ├── db.py                  # Read-only + writable DB connections
│   └── prompts/
│       ├── sql_system.txt     # System prompt: schema DDL + 15 few-shot SQL examples (~9,800 tokens)
│       └── analysis_system.txt # Analysis prompt for interpreting query results
├── logs/                      # Query logs (JSONL, gitignored, auto-created)
├── frontend/                  # Next.js chat interface
│   ├── src/
│   │   ├── app/
│   │   │   ├── layout.tsx         # Root layout, metadata
│   │   │   ├── page.tsx           # Entry point → ChatContainer
│   │   │   ├── globals.css        # Tailwind + shadcn theme vars
│   │   │   └── q/[slug]/page.tsx  # SSR cached query page with SEO metadata
│   │   ├── components/
│   │   │   ├── chat/
│   │   │   │   ├── chat-container.tsx  # Top-level state: messages[], landing vs chat view
│   │   │   │   ├── chat-input.tsx      # Text input, Enter to submit
│   │   │   │   ├── message-list.tsx    # Scrollable messages with auto-scroll
│   │   │   │   ├── user-message.tsx    # Right-aligned user bubble
│   │   │   │   ├── assistant-message.tsx # Analysis + chart + table
│   │   │   │   ├── loading-message.tsx # Skeleton while waiting (~10-20s)
│   │   │   │   ├── empty-message.tsx  # 0-row results: "Hmm... no results" + retry + show SQL
│   │   │   │   └── error-message.tsx   # Error + show SQL + retry
│   │   │   ├── cached-response.tsx   # Client component for rendering cached query pages
│   │   │   ├── landing/
│   │   │   │   ├── landing-hero.tsx    # "Ask me about anything NFL"
│   │   │   │   └── suggestion-chips.tsx # 4 example questions
│   │   │   ├── data/
│   │   │   │   ├── data-table.tsx      # shadcn Table, formatted, collapsible
│   │   │   │   └── data-chart.tsx      # Nivo bar/line chart (dynamic import, ssr: false)
│   │   │   └── ui/                # shadcn/ui primitives
│   │   ├── lib/
│   │   │   ├── api.ts             # fetchQuery() with 30s timeout
│   │   │   ├── cache-api.ts       # Server-side cache fetch helpers (SSR)
│   │   │   ├── chart-heuristics.ts # Auto-detect bar vs line vs none from columns/rows
│   │   │   ├── format.ts          # Column name + cell value formatting
│   │   │   └── utils.ts           # shadcn cn() helper
│   │   └── types/
│   │       └── query.ts           # QueryResponse, ChatMessage, ChartConfig
│   ├── .env.local             # NEXT_PUBLIC_API_URL=http://localhost:8000
│   └── package.json
└── README.md                  # Product brief for portfolio
```

## Portfolio Context

This project is part of a strategy to build a GitHub of real AI-first software. George is targeting both software engineering roles and operations/growth/product roles. The README should read like a product brief — the StatMuse gap, the approach, architecture diagram, what's next. Two shipped, deployed, well-documented projects (this + a Kalshi bet flow tracker) will do more for applications than one half-finished ambitious platform.
