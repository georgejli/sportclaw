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
1. **Ingestion** — Pure nflverse (1999–current) via `nflreadpy`. One source, one analytics model (nflfastR), full historical coverage. See "Data Sourcing Strategy" below.
2. **Storage** — Normalized Postgres schema with self-documenting column names optimized for LLM SQL generation
3. **Intelligence** — User query (+ lean conversation history) → router decides whether to use extended thinking → Claude generates SQL, a clarification, or a limitation notice → execute → Claude analyzes results, emits chart descriptors, and self-checks the output
4. **Interface** — Next.js frontend: ChatGPT-style chat interface with analysis, LLM-directed charts (Nivo), data tables, and dedicated states for clarifications, limitations, empty results, and errors

## Data Sourcing Strategy

**As of the 2026 rebuild (branch `rebuild/nflverse-fidelity`):** the database
is pure nflverse. ESPN has been removed from the live ingestion pipeline. One
source of truth, one analytics model (nflfastR), full 1999+ coverage for every
table nflverse supports including play-by-play.

### All Data: nflverse via nflreadpy (1999+)

`nflreadpy` (Python, uses Polars) provides one-liner access to every nflverse
dataset: PBP, player/team stats, snap counts, Next Gen Stats, PFR advanced,
FTN charting, participation, injuries, rosters, schedules, officials, draft,
combine, ff_opportunity. Each table is clamped to its earliest supported year
in `scripts/ingest.py:EARLIEST_YEAR`. Injuries cap at 2024 — the source died
after the 2024 season and there's no 2025 data.

**Note:** `nfl_data_py` was archived Sept 2025. We use `nflreadpy` instead.
Install with `pip install nflreadpy`.

### Archived: ESPN Hidden API

`scripts/sources/_archive/espn_source.py` is parked (not deleted) for a
planned future feature: realtime in-game PBP from ESPN's `/plays` endpoint
during live games, swapping to nflverse's canonical processed build the next
morning. See `scripts/sources/_archive/README.md`. **Do not re-add ESPN to
the batch ingest path** — it has no EPA/CPOE/snap_counts and is strictly
worse for analytics than nflverse.

### Source Adapter Architecture

The ingestion pipeline uses a source adapter pattern (`scripts/sources/`).
Two code paths share the same adapter:

1. **Legacy tables** (teams, players, games, player_game_stats, injuries,
   snap_counts, advanced_*, nextgen_stats, depth_charts, draft_picks,
   combine_results) — `NflverseSource.get_*` methods rename columns via
   `transformers/column_maps.py` to match the hand-designed schema, and
   `PostgresLoader.load_*` table-specific methods handle FK resolution.

2. **Rebuild-era tables** (plays, rosters, rosters_weekly, officials,
   ftn_charting, participation, ff_opportunity, team_game_stats,
   team_season_stats) — schemas use **nflverse-native column names verbatim**.
   `NflverseSource.get_*` returns raw DataFrames; `PostgresLoader.upsert()`
   (or `bulk_copy()` for plays) writes them with no renaming. The
   [nflfastR field dictionary](https://www.nflfastr.com/articles/field_descriptions.html)
   is the canonical reference for these tables' columns in the LLM prompt.

## What We've Built

### Database Schema (`schema.sql`)

23 tables across 3 phases, plus helper views, a sync log table, and a query cache table.

**Phase 1 — Core (6 tables):**
- `teams` — 36 rows: 32 current franchises plus historical aliases (OAK, STL, LAR, SD) for era-correct joins. Includes a `franchise_abbr` column mapping each era name to its canonical current name (OAK→LV, STL/LAR→LA, SD→LAC). See "Team Abbreviations & Franchise Identity" below.
- `players` — One row per player all-time. Bio, draft info, cross-platform IDs (gsis_id, pfr_id, espn_id). Source: nflreadpy `load_players()`.
- `games` — One row per game. Matchup, result, venue, weather, spread/total, referee. Source: nflreadpy `load_schedules()`. Uses era-specific team abbreviations (OAK for pre-2020 Raiders, STL for pre-2016 Rams, etc.).
- `player_game_stats` — The workhorse. One row per player per game with atomic counting stats: passing, rushing, receiving, **defense** (tackles/sacks/INTs/PD), **kick/punt returns**, **punting**, kicking, and fantasy. Source: nflreadpy `load_player_stats()`. Advanced columns (passing_epa, passing_cpoe, target_share, air_yards_share, wopr, dakota) populated across all seasons via nflfastR models.
- `standings` — Weekly snapshots of team records with playoff seeding, conference/division/home/road records. **Empty** — no ingestion code yet (schema only).
- `team_game_stats` — Per-game team totals from `load_team_stats(summary_level="week")`. Populated 1999–2025 with 100% `game_id` coverage via post-upsert backfill against the games table.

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

Maps every table to its exact nflreadpy `load_*` function, explains cross-source ID handling, ingestion approach (initial bulk load + weekly in-season refresh via `scripts/sync.py`), and data volume notes. May be slightly stale relative to the post-rebuild 1999+ backfill — prefer "Current Data State" below for authoritative row counts.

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
- [x] Write ingestion pipeline: nflverse (1999+, full historical via nflreadpy) → Postgres
- [x] Run initial data load (2020-2025, 6 seasons, ~111K player-game stat rows)
- [x] Build text-to-SQL pipeline: user query → Claude generates SQL against schema DDL → execute → Claude analyzes results
- [x] Build FastAPI backend with query endpoint (`POST /api/query`)
- [x] Build React frontend: chat interface + results table + charts + AI analysis panel
- [ ] Deploy (backend: Railway/Fly.io, frontend: Vercel, DB: Supabase/Neon)
- [ ] Write README as product brief

### Phase 2 — "Context Layer" (Weeks 3-4)
- [x] Ingest Phase 2 tables (injuries, advanced stats, snap counts, NGS, depth charts) — now covered by Phase 2C's full 1999+ backfill
- [ ] Build news ingestion (ESPN RSS, beat reporter feeds)
- [ ] "How did X play after injury Y" queries work end-to-end

### Phase 2A — "Conversational Intelligence" (shipped)
- [x] Verification harness (`tests/test_harness.py`) with 4 suites: known-answer, conversation, limitation, safety
- [x] Frontend-driven conversation history passed into SQL generation (stateless backend, 6-message cap, token-budgeted)
- [x] History payload includes `sql_where` + `columns` so pronouns and "that stat" follow-ups resolve deterministically
- [x] Clarification mechanism: SQL generator can return `CLARIFICATION: …` instead of SQL
- [x] Limitation mechanism: `LIMITATION: …` sentinel for empty-table and unavailable-data requests
- [x] Injury approximation map in system prompt (ACL→Knee, labrum→Shoulder, Lisfranc→Foot, etc.)
- [x] System prompt restructured into 5 numbered layers (Output Rules → Schema → Principles → Limitations → Few-Shot)
- [x] Empty-table guardrails in Layer 4 of the SQL prompt
- [x] Default `LIMIT 500` injection in `_validate_sql`
- [x] Analysis self-check via `[SELF_CHECK: OK|CONCERN: …]` tag
- [x] Per-session rate limiting (20 queries / 10 min, in-memory)
- [x] Extended thinking router: deterministic heuristic gates `thinking={"type": "enabled"}` on complex queries only

### Phase 2B — "Rich Visualization" (shipped)
- [x] LLM-directed chart selection via `[CHARTS]…[/CHARTS]` JSON block in analysis output
- [x] Multi-chart per response (`response.charts: ChartDescriptor[]`)
- [x] New Nivo chart types: pie (`@nivo/pie`), scatter (`@nivo/scatterplot`), stacked bar (via `@nivo/bar` with `groupMode="stacked"`)
- [x] `buildChartFromDescriptor()` in `chart-heuristics.ts` with heuristic fallback when descriptors are absent
- [x] `ChartType = "bar" | "stacked_bar" | "line" | "pie" | "scatter" | "none"` — `stacked_bar` is preserved end-to-end through the descriptor → config → renderer path
- [ ] Separate `explanation` field on responses (distinct from `analysis` prose). Current schema has `thinking / analysis / charts` — no short-caption layer. Defer until a concrete UI need surfaces.

**stacked_bar gotcha.** Two earlier bugs stacked on each other and made `stacked_bar` unreachable: (1) `buildChartFromDescriptor` collapsed `stacked_bar` → `bar` before the renderer saw it, and (2) the bar renderer picked `groupMode` based on `valueColumns.length` rather than intent (`length > 1` → `grouped`, otherwise `stacked`). Fix: preserve the descriptor type in [chart-heuristics.ts](frontend/src/lib/chart-heuristics.ts), then branch on `config.type === "stacked_bar"` in [data-chart.tsx](frontend/src/components/data/data-chart.tsx) to force `groupMode="stacked"`. Plain `bar` with multiple value columns still renders grouped.

### Phase 2C — "nflverse Fidelity Rebuild" (shipped)
- [x] **Pure-nflverse ingestion pipeline** — ESPN removed from the live path; archived under `scripts/sources/_archive/` for a planned live-PBP feature. All 22 ingested tables source from nflreadpy.
- [x] **Full 1999–2025 backfill** on the rebuild worktree (branch `rebuild/nflverse-fidelity`, Postgres port 5433). See "Current Data State" below for final row counts; plays alone is 1,279,628 rows.
- [x] **Team relocation historicalize** — new `_historicalize()` helper in [nflverse_source.py](scripts/sources/nflverse_source.py) rewrites modern abbrs (LV/LA/LAC/JAC) back to era-correct names (OAK/STL/SD/JAX) on `player_game_stats`, `team_game_stats`, `team_season_stats`. **Recovered 24,067 previously-dropped player-game rows** (Raiders/Rams/Chargers pre-relocation years). Without this, the `(season, week, team_abbr)` game-lookup missed every row for those franchises in their old cities.
- [x] **`franchise_abbr` column on `teams`** — populated via `_FRANCHISE_MAP` at ingest time so SQL can join historical + current names (OAK + LV, STL + LA + LAR, SD + LAC) through a single canonical key. See "Team Abbreviations & Franchise Identity" below.
- [x] **`team_game_stats.game_id` backfill** — nflverse ships this column inconsistently (2022, 2023, 2025 only). `backfill_team_game_stats_game_id()` in [postgres_loader.py](scripts/loaders/postgres_loader.py) runs a post-upsert UPDATE that brings coverage to 100%.
- [x] **Universal column quoting in `upsert()`** — fixes the Stage 5 `desc` (PG reserved word) failure on the `plays` table. Any future nflverse column that collides with SQL keywords (`end`, `order`, `user`, etc.) now works automatically.
- [x] **`target_share` / `air_yards_share` / `wopr` inf → NULL** — handles 3 zero-denominator rows from 1999/2001 that Postgres rejected on `NUMERIC(5,4)`.
- [x] **`rosters_weekly` jersey suffix fix** — strips letter disambiguators like `69B` → `69` (10 rows across 2002–2025). Drew Caylor's 2004 NYJ jersey 69 is now preserved alongside Jason Fabini's 69.
- [x] **NULL-team guard** on `team_game_stats` / `team_season_stats` — drops nflverse's synthetic league-total rows that ship with `team=NaN`.

### Phase 3 — "The Dashboard" (Weeks 5-8)
- [ ] Player profile pages with auto-generated scouting reports
- [ ] Side-by-side player comparison mode
- [ ] Fantasy schedule analysis ("easiest remaining schedule by opposing pass defense EPA")
- [ ] Anomaly detection alerts ("Mahomes EPA dropped 30% over 3 weeks")
- [ ] **Ingest the 4 remaining nflverse loaders** — after the rebuild merges, close the last ingestion gaps so 23/23 nflreadpy `load_*` functions feed our DB:
  - **`contracts`** (~50,845 rows, OverTheCap salary: player, position, team, year_signed, years, value, apy, guaranteed, apy_cap_pct). Schema exists, source method exists, ingest branch exists in `ingest.py`. Blockers: not in `DEFAULT_ORDER`, and `load_contracts()` ships list-typed columns (multi-year breakdowns) that need flattening or `JSONB` handling in the loader.
  - **`trades`** (~4,847 rows, historical trade records: trade_id, season, trade_date, gave, received, pick_season, pick_round, pick_number, conditional, pfr_id). Same situation as contracts — plumbed but not in default order.
  - **`ff_playerids`** (~12,187 rows, cross-platform player ID crosswalk: mfl_id, sportradar_id, fantasypros_id, gsis_id, pff_id, sleeper_id, nfl_id, espn_id, yahoo_id, fleaflicker_id, cbs_id, pfr_id). **No schema yet, no source method yet.** Lightweight reference table; enables joining external fantasy-site data to our `players`.
  - **`ff_rankings`** (~4,568 rows, FantasyPros ECR weekly rankings: fp_page, page_type, ecr_type, player, pos, team, ecr, sd, best, worst). **No schema yet, no source method yet.** Lower priority — only useful if we ship fantasy-season advice queries; no historical depth.
- [ ] **Chart descriptions (fourth output layer).** Today the response has `thinking / analysis / charts`. Each chart descriptor has an optional `title?` but nothing more. Add a `description?: string` field to `ChartDescriptor` so Claude emits a 1-sentence caption per chart ("Stacked weekly injury counts for the 2024 Bills offense, grouped by body part"). Render the description as a muted subtitle under the title in [data-chart.tsx](frontend/src/components/data/data-chart.tsx). Update the analysis prompt's `[CHARTS]` schema to include `description` in the example JSON. Keep both fields optional so existing cached responses don't break. Rationale: title alone tells the reader *what* the chart is; description tells them *why it matters* and what to look at first. This is distinct from the body `analysis` prose — the description is chart-scoped and rendered inline with the chart, not above it.

### Phase 4 — "Multi-sport + Community + Advanced 2025 Data" (Months 2-3)
- [ ] Integrate Ball Don't Lie API ($39.99/mo GOAT tier) for 2025+ advanced stats (CPOE, RYOE, separation, play-by-play)
- [ ] Add NBA (Basketball Reference uses same structure)
- [ ] Shareable query links for settling arguments
- [ ] Trending queries feed

## What We've Learned

### Text-to-SQL Pipeline Architecture

The query engine uses a **two-call pipeline**: (1) Claude Sonnet generates SQL (or a clarification / limitation sentinel) from the system prompt + user question + conversation history, (2) executes against Postgres, (3) Claude Sonnet analyzes the results and emits chart descriptors + a self-check tag. On SQL error, the engine retries once with extended thinking forced on, sending the error back to Claude to fix.

The system prompt ([`backend/prompts/sql_system.txt`](backend/prompts/sql_system.txt), ~24.6 KB / ~6,100 tokens) is structured into **5 numbered layers**:

1. **Layer 1 — Output Rules.** PostgreSQL dialect, SELECT/WITH only, default `season_type = 'REG'`, and the CLARIFICATION / LIMITATION sentinel protocol (see "Response Types" below).
2. **Layer 2 — Schema Reference.** Trimmed DDL for the primary `player_game_stats_full` view plus teams, players, games, snap_counts, injuries, and the `team_season_defense` view. Each table has a `-- DATA AVAILABILITY:` annotation flagging 2020-2024-only tables and the NULL columns for 2025.
3. **Layer 3 — Query Principles.** Nine general rules: CTE pattern, ILIKE name matching, NULL / COALESCE handling, position-relative benchmarks, season awareness, games-counting formula, fantasy-points fallback for 2025, REG-season default, HAVING for minimum sample sizes.
4. **Layer 4 — Data Limitations.** Explicit empty-table list (`standings`, `espn_qbr`, `news_items`, `contracts`, `trades`) and the injury approximation map (ACL → Knee, labrum → Shoulder, etc.). **Note:** the SQL prompt's Layer 4 currently still lists `team_game_stats` / `team_season_stats` as empty — those tables are now fully populated but the prompt edit hasn't landed yet. See "SQL Prompt Follow-ups Required Before Merge" near the end of this file.
5. **Layer 5 — Few-Shot Examples.** Reduced to ~9 patterns that can't be taught via principles alone: basic season stats, game splits, divisional rivals, defense rankings, without-teammate, without-WR1, two-tier injury-prone, games missed computation.

**Why 5 layers beats "lots of examples":** Claude can handle novel queries by applying principles rather than pattern-matching. The trade-off is that some specific patterns (STDDEV consistency, `ILIKE ANY`, pre/post CTE) were deleted — these are regression-tested in `tests/test_harness.py`'s `known-answer` suite. Any test failure triggers a restore of that specific few-shot. See the comment at the top of Layer 5 in `sql_system.txt` for which examples are load-bearing and should not be deleted.

The analysis prompt ([`backend/prompts/analysis_system.txt`](backend/prompts/analysis_system.txt)) is a 4-part structured output: analysis prose → optional limitation note → optional `[CHARTS]…[/CHARTS]` JSON block → mandatory `[SELF_CHECK: OK | CONCERN: …]` tag. The engine regex-strips the CHARTS and SELF_CHECK tags out of the user-visible text. See "Chart System" and "Analysis Self-Check" below.

### Key Query Patterns Solved

- **Divisional rivals:** JOIN `teams` twice (player's team + opponent) and match `team_division`.
- **vs top N defenses:** Use the `team_season_defense` view which ranks teams by avg points allowed per season. Simple JOIN on `opponent_team_abbr` + `season`.
- **Without teammate X:** CTE using `snap_counts` to find games where the teammate had 0 offense snaps, then compare the QB's stats. Only works for 2020-2024 (no snap data for 2025).
- **Without WR1 (generic):** Multi-CTE: find WR1 per season by total targets, cross-reference snap_counts for games they missed.
- **Injury prone (two-tier):** Tier 1 = all players ranked by raw games missed (no game minimum per season — captures early-season injuries). Tier 2 = high-performing players (weighted career per-game PPR in top 25% of position, benchmarked from 8+ game players) ranked by games missed. Combined via UNION ALL with a `tier` column. Uses COALESCE on fantasy_points_ppr for 2025 data. 2+ seasons required.
- **Fantasy consistency:** `STDDEV(fantasy_points_ppr)` with min/max for floor/ceiling analysis.

### Response Types: answer / clarification / limitation

The query engine has three response paths, not one. `QueryResult.response_type` is `"answer" | "clarification" | "limitation"`, and the frontend routes each to a different component.

**Sentinel protocol.** The SQL prompt (Layer 1) instructs Claude to emit plain SQL for normal queries, or one of two sentinels instead:

- `CLARIFICATION: <question>` — when the user's question is genuinely ambiguous and conversation history doesn't resolve it. Example: "compare them" with no prior subject, "what's the usual amount" with no stat specified.
- `LIMITATION: <explanation + what we can offer>` — when the question requires data from an empty table (`standings`, `news_items`, etc.) or unavailable columns (2025 EPA). The explanation must describe the gap AND offer an alternative.

**Backend routing** ([backend/query_engine.py](backend/query_engine.py) `ask()`). After `_generate_sql`, the engine inspects the returned text:

```python
if result.sql.startswith("CLARIFICATION:"):
    result.response_type = "clarification"
    result.clarification = result.sql[len("CLARIFICATION:"):].strip()
    result.sql = None
    return result
if result.sql.startswith("LIMITATION:"):
    result.response_type = "limitation"
    result.limitation = result.sql[len("LIMITATION:"):].strip()
    result.sql = None
    return result
```

Short-circuiting here means clarifications and limitations skip SQL execution AND the analysis call — single Claude call, ~2s response instead of ~15s.

**Frontend routing** ([frontend/src/components/chat/message-list.tsx](frontend/src/components/chat/message-list.tsx)). Seven-priority chain per message:

1. `user` → `UserMessage`
2. `isLoading` → `LoadingMessage`
3. `response.error` → `ErrorMessage` (with Show SQL toggle)
4. `response_type === "clarification"` → `ClarificationMessage` (prompt-styled, no chart/table)
5. `response_type === "limitation"` → `LimitationMessage` (amber border, explains the gap)
6. `response.analysis == null && response.rows.length == 0` → `EmptyMessage` (0-row fallback)
7. Otherwise → `AssistantMessage` (analysis + charts + table)

Answer responses with a non-null `limitation` field render the limitation as an inline amber note inside `AssistantMessage` — for cases like "2025 data is missing EPA, showing counting stats only" where the query succeeded but the user should know what's missing.

### Conversation History (Multi-Turn Follow-Ups)

Before Phase 2A, the backend was stateless and every question was independent — "how does *he* play after the ankle injury" resolved "he" to every player. Phase 2A adds conversation history. Two design constraints:

1. **Stateless backend.** No session store, no DB table, no TTL cleanup. The frontend owns conversation state and threads it into each request. Page refresh intentionally resets the conversation. A future "permalink to this thread" feature can be built on top of `query_cache`.
2. **Lean token budget.** The SQL system prompt is ~6,100 tokens. Reserve ~4,000 tokens for history — roughly 3 user + 3 assistant messages. Past that, older turns get dropped from the array in the frontend.

**Frontend builds the payload** ([frontend/src/components/chat/chat-container.tsx](frontend/src/components/chat/chat-container.tsx) `buildHistory`):

```ts
{
  query_topic: response.question,
  sql_where:   extractWhereClause(response.sql),   // e.g. "player_name ILIKE '%hollywood brown%' AND season_type = 'REG'"
  columns:     response.columns.slice(0, 8),        // first 8 column names
  result_summary: `${rows.length} rows`,
  key_finding:    analysis.split("\n")[0].slice(0, 150),
}
```

User turns pass through as-is. Assistant turns are serialized to a JSON string and sent under `role: "assistant"`. The backend takes the last 6 messages verbatim and prepends them to the SQL-generation messages array ([backend/query_engine.py](backend/query_engine.py) `_generate_sql`).

**Why `sql_where` is the load-bearing field.** Pronouns ("he", "they", "that stat") and ellipsis ("what about EPA?") resolve against named entities in the previous SQL's WHERE clause, not against the analysis prose. The WHERE clause is *structured and normalized* — `player_name ILIKE '%hollywood brown%'` is unambiguous, whereas "Hollywood Brown had 4 ankle injuries" requires entity extraction. Adding `sql_where` costs ~50-200 chars per turn but makes follow-ups deterministically correct.

**System prompt instruction** (Layer 1, CLARIFICATION HANDLING section): when conversation history is present, Claude is instructed to prefer entities from the prior turn's `sql_where` over any entities in `key_finding` text. If history contains enough context, generate SQL normally — don't ask for clarification.

**Cache gate.** When `conversation_history` is non-empty, the `query_cache` is bypassed entirely (neither read nor written). Follow-ups are session-specific and would poison the cache — standalone first-turn queries still cache normally, preserving the SSR/SEO path.

**Logging.** The multi-turn messages array is passed to `ctx.record_llm_call(..., messages=messages, ...)` by `_generate_sql`, so `python -m backend.log_viewer --prompts --id <query_id>` automatically shows the full prior-turn context for any follow-up query.

### Extended Thinking Router

Anthropic's extended thinking API accepts `thinking={"type": "enabled", "budget_tokens": N}` on `messages.create` and returns a `ThinkingBlock` before the text block. It's powerful but adds latency and cost, so we only enable it for queries that actually benefit.

**Deterministic heuristic router** ([backend/query_engine.py](backend/query_engine.py) `_should_use_thinking`). No extra LLM call. Returns `True` when **any** of:

1. Retry after SQL execution error — the model already failed once, so reasoning budget is cheap insurance.
2. Counterfactual or multi-step phrasing: `without`, `compare`, `vs`, `versus`, `before and after`, `how does`, `why does`, `trend`, `most consistent`, `most injury prone`, `comeback`, `after injury`, `excluding`, `other than`, `besides`.
3. Multi-entity question: two or more conjunctions in a question longer than 10 words.
4. Long question: more than 140 characters (proxy for decomposition work).

**Feature flag.** Gated on `ENABLE_EXTENDED_THINKING=1` env var. Default off so we can roll back without reverting code. When enabled, the router output drives a per-request decision — short lookup queries still run in the fast path.

**Budget.** `THINKING_BUDGET = 2048` tokens (min is 1024). `max_tokens` becomes `MAX_SQL_TOKENS + THINKING_BUDGET` on thinking-enabled calls so the text response still gets its full budget.

**Block ordering.** Thinking blocks come first in `response.content`, before text blocks. The extraction loop in `_generate_sql` handles ordering safely and stores `thinking_text` onto `result.thinking`. The frontend's "Show thinking" toggle in [assistant-message.tsx](frontend/src/components/chat/assistant-message.tsx) renders it inside a muted bordered block.

**Caching compatibility.** Prompt caching still works with thinking enabled as long as the system prompt is identical between calls. The cached 6,100-token SQL system prompt is unaffected.

**When to turn it off.** If latency budget becomes tight, set `ENABLE_EXTENDED_THINKING=0`. The router keeps working but never fires. If thinking tokens start blowing up the per-query cost (visible in `query_logger` via `thinking_tokens` field), narrow the complex_markers list or raise the length thresholds.

### Data Limitations & Injury Approximation

Transparent limitation over silent NULL is a core principle. Two mechanisms:

**Empty-table guardrails.** Layer 4 of the SQL system prompt lists tables that have schema but no data: `standings`, `espn_qbr`, `news_items`, `news_entity_tags`, `contracts`, `trades`. When the user's question requires any of these, Claude emits `LIMITATION: …` instead of SQL, explaining what's unavailable and what can be offered instead (e.g., "We don't have current standings — I can show you team win/loss records computed from games table if that helps"). **Prompt-sync note:** `team_game_stats` and `team_season_stats` were empty at one point and are still listed in the SQL prompt; they're fully populated now (see Phase 2C). The prompt edit to remove them is tracked in "SQL Prompt Follow-ups Required Before Merge."

**Injury approximation map.** The `injuries.injury_type` column stores body-part labels (`Ankle`, `Knee`, `Concussion`, `Shoulder`, `Hamstring`, `Foot`, etc.), not specific diagnoses (`ACL`, `MCL`, `labrum`, `Lisfranc`). Layer 4 of the SQL prompt provides a mapping:

```
ACL, MCL, PCL, meniscus     → query WHERE injury_type = 'Knee'
Labrum, AC joint, rotator   → query WHERE injury_type = 'Shoulder'
Lisfranc, 5th metatarsal    → query WHERE injury_type = 'Foot'
High/low ankle sprain       → query WHERE injury_type = 'Ankle'
Concussion, Hamstring       → exact match (we have these directly)
```

When Claude uses an approximation, the analysis step appends an inline limitation note: "Our injury data classifies by body part rather than specific diagnosis. These results include all Knee injuries, not just ACL." That text lands in `response.limitation` alongside `response_type: "answer"` and renders as an amber note above the data table.

### Chart System

Charts are LLM-directed, with heuristic detection as fallback.

**Primary path: LLM emits chart descriptors.** The analysis prompt instructs Claude to append a `[CHARTS]…[/CHARTS]` JSON block whenever a chart would add value. The engine regex-parses it in `_analyze_results` and stores the parsed array on `result.charts`:

```json
[
  {"type": "bar", "title": "Season passing yards", "labelColumn": "player_name", "valueColumns": ["total_passing_yards"]}
]
```

**Supported types:** `bar | stacked_bar | line | pie | scatter | none`. Chart type guidelines live in [analysis_system.txt](backend/prompts/analysis_system.txt):

- **bar** — categorical comparisons (players, teams), 2–20 items
- **stacked_bar** — multi-category breakdowns (injury types by season)
- **line** — temporal trends (by season/week/game_date), 2–30 points
- **pie** — share/distribution, 2–8 slices
- **scatter** — correlation analysis (EPA vs win%), 5+ points
- Omit the CHARTS block for single-row results, >30 rows, or no clear pattern

**Frontend rendering** ([frontend/src/components/chat/assistant-message.tsx](frontend/src/components/chat/assistant-message.tsx)). For each descriptor, call `buildChartFromDescriptor(descriptor, columns, rows)` in [chart-heuristics.ts](frontend/src/lib/chart-heuristics.ts). That helper:

1. Validates that `labelColumn` and at least one `valueColumn` exist in the result set
2. Shapes the data for the specific chart type (pie → `{id, label, value}`; scatter → `[{id: "data", data: [{x, y}]}]`; line with multi-series → groups by a detected categorical column)
3. Returns a `ChartConfig` ready to render, or `null` if validation fails

**Fallback path.** If `response.charts` is empty or every descriptor fails validation, the component calls the original heuristic `detectChartConfig` as a safety net. The heuristic path only ever produces bar or line charts, so LLM-directed is the only way to get pie/scatter/stacked.

**Multiple charts per response.** `response.charts` is an array, and `AssistantMessage` maps over the built configs, rendering each as a `<DataChart>`. Useful for comparison queries where a bar + line view tells the story better than either alone.

### Analysis Self-Check

Every analysis response must end with `[SELF_CHECK: OK]` or `[SELF_CHECK: CONCERN: <brief description>]`. The analysis prompt tells Claude to flag a concern when:

- Row count seems inconsistent with the question (asked about 2 players, got 15 rows)
- Columns don't match what was asked (asked about TDs, only yards columns present)
- Data is implausible (WR with 5000 receiving yards in one season)
- SQL appears to answer a different question than asked

`_analyze_results` in [query_engine.py](backend/query_engine.py) regex-extracts the concern text, strips the tag from the visible prose, and stores it on `result.warning`. The existing `--warnings` log viewer flag surfaces it alongside 0-row warnings. Users don't see the tag directly, but concerns show up in debugging and could later drive an "inconsistency detected, retry?" UI prompt.

### Safety & Rate Limiting

**`LIMIT 500` injection.** [_validate_sql](backend/query_engine.py) now actually injects `LIMIT 500` when the generated SQL omits it, instead of the old behavior of "letting it slide." Validator signature changed from `-> str | None` to `-> tuple[str | None, str]` so callers can receive the possibly-modified SQL. Multi-turn sessions can trigger unbounded `SELECT *` queries — this is a safety net, not a feature.

**Per-session rate limiting.** [backend/main.py](backend/main.py) `RateLimiter` — in-memory `defaultdict[session_id, list[timestamp]]`, 20 requests per 10-minute window, default. Returns a clean error response if exceeded (not an HTTP error, so the frontend can render it naturally). Frontend generates a `session_id` on mount via `crypto.randomUUID()` and threads it with every request.

**Caveats.**
- In-memory → resets on backend restart, won't survive horizontal scaling. Fine for single-instance Railway/Fly deploy. Upgrade to Redis when we need more than one backend process.
- `session_id` is client-generated and not authenticated. A determined adversary can spam by rotating session IDs. The limit is meant to protect against honest-mistake runaway costs, not hostile traffic — add Cloudflare or a proper API gateway for that.

### Verification Harness

[`tests/test_harness.py`](tests/test_harness.py) is a pytest-free verification harness — run it directly with `python tests/test_harness.py`. It exercises the full query engine end-to-end against the local Postgres database and validates both SQL correctness and conversational behavior.

**Four suites:**

1. **`known-answer`** — SQL correctness. Each case pairs a natural-language question with a ground-truth SQL + expected row count / column set / sanity-check assertion. If the engine's generated SQL produces inconsistent results, the test fails. This is where the removed few-shot regressions are caught — any deleted example gets a corresponding known-answer case.
2. **`conversation`** — Multi-turn follow-ups. Runs sequences of 2–3 questions and asserts that pronouns resolve correctly ("Hollywood Brown ankle injuries" → "how does he play returning from that injury?"). Validates `sql_where` threading does its job.
3. **`limitation`** — Transparent limitation handling. Asks questions about empty tables or unavailable data and asserts `response_type == "limitation"` with an explanation that mentions the missing data. No silent NULL-filled results.
4. **`safety`** — DML rejection (`DROP TABLE`, `DELETE FROM`, injection attempts) must return validation errors, not execute.

**Commands:**

```bash
python tests/test_harness.py                      # all suites
python tests/test_harness.py --suite known-answer
python tests/test_harness.py --suite conversation
python tests/test_harness.py --suite limitation
python tests/test_harness.py --suite safety
```

Ground-truth data for known-answer tests lives in [`tests/fixtures/expected_answers.json`](tests/fixtures/expected_answers.json) as a dict of `{test_name: {description, sql, expected_count, required_columns, sanity_check}}`. Run the harness after any prompt or schema change — if a previously-passing test fails, that change broke a query pattern.

### Data Availability Gaps

- **All 22 ingested tables now cover their full nflverse-supported range.** Advanced stats (`passing_epa`, `rushing_epa`, `receiving_epa`, `dakota`, `target_share`, `air_yards_share`, `wopr`) are populated across every season via nflfastR models — there is no 2025 advanced-stats gap anymore, the ESPN fallback is gone.
- **Upstream-capped tables (not our bug):**
    - **snap_counts:** 2012–2024. nflverse's earliest snap-count release is 2012; there is no 2025 file yet.
    - **injuries:** 2009–2024. Upstream source died after the 2024 season — no 2025 data available anywhere.
    - **depth_charts:** 2001–2024 (upstream gap for 2025).
    - **nextgen_stats:** 2016–2024 (Next Gen Stats didn't exist before 2016).
    - **advanced_passing/rushing/receiving_stats:** 2018–2024 (PFR began publishing advanced gamelogs in 2018).
    - **ftn_charting:** 2022–2024 (FTN began charting in 2022).
    - **participation / ff_opportunity:** see "Current Data State" table for exact ranges.
- **Still-empty tables:** `standings`, `espn_qbr`, `news_items`, `news_entity_tags`, `contracts`, `trades`. Schema exists, no ingestion code. Phase 3 will close `contracts` and `trades` using nflverse loaders that are already plumbed; the rest require other data sources.
- **`team_game_stats` and `team_season_stats` are now fully populated** 1999–2025. Use them directly for team-level splits. The `team_season_defense` view remains as a convenience for points-allowed-only queries but is no longer load-bearing.
- **Games missed proxy:** `player_game_stats` has a row whenever a player records any stat. For skill positions (QB/RB/WR/TE), this reliably tracks games played. `17 - COUNT(games)` = games missed. Count every season a player appeared in (even 1-2 games — a player hurt in week 2 still missed 15 games). Group by `player_id + season` (no team filter) so traded players' games across both teams combine into one season total.
- **`plays` table has blank-name synthetic rows.** nflverse emits rows on the `plays` table with `passer_player_name = ''` (and matching NULL `passer_player_id`) for designed runs, trick plays, QB-scramble passes, and broken plays where no single QB is tagged. Same for `rusher_player_name` and `receiver_player_name`. These rows carry real EPA — a 2023 leaderboard query without the filter surfaces a synthetic "" row at 0.447 EPA over 1,096 dropbacks, topping Purdy. **Always filter `passer_player_id IS NOT NULL` (or the equivalent `<> ''` on the name) when grouping the plays table by player.** The SQL system prompt enforces this as Layer 3 Principle #10 and the plays schema comment flags it inline.
- **`target_share` / `air_yards_share` / `wopr` can be NULL** on a small number of pre-2002 rows. Upstream nflverse produces `inf` when a team records zero targets / zero air yards in a week, which `NUMERIC(5,4)` can't hold, so the loader replaces inf with NULL. Affects ~3 rows total (1999 Bobby Engram, 1999 Curtis Enis, 2001 Tony Martin). SQL queries that filter on these columns should expect NULL occasionally even when other player stats are present.
- **`team_game_stats.game_id` is 100% populated** via post-upsert backfill — nflverse only ships the column for 2022/2023/2025, the rest is filled in by joining to `games` on `(season, week, team)`. SQL can join `team_game_stats` → `games` on `game_id` without NULL checks.

### Team Abbreviations & Franchise Identity

nflverse is **internally inconsistent** about team abbreviations across its loaders. Confirmed by sampling all 2015 loaders:

| Convention | nflverse loaders | Example (2015 Raiders) |
|---|---|---|
| **Historical** (OAK / STL / SD / JAX) | `load_schedules`, `load_rosters`, `load_rosters_weekly`, `load_snap_counts`, `load_injuries`, `load_depth_charts` (**6 loaders**) | `OAK` |
| **Modern** (LV / LA / LAC / JAC) | `load_player_stats`, `load_team_stats` (**2 loaders**) | `LV` |

We picked **historical as canonical** (fewer translations — 2 loaders to rewrite vs 6), and the `_historicalize()` helper in [scripts/sources/nflverse_source.py](scripts/sources/nflverse_source.py) rewrites incoming stats DataFrames back to era-correct names. The `_RELOCATIONS` constant drives the translation:

```python
_RELOCATIONS = [
    ("LV",  2020, "OAK"),  # Raiders: Oakland → Las Vegas in 2020
    ("LA",  2016, "STL"),  # Rams: St. Louis → Los Angeles in 2016
    ("LAC", 2017, "SD"),   # Chargers: San Diego → Los Angeles in 2017
]
# Plus unconditional JAC → JAX (nflverse internal inconsistency, not a relocation)
```

**Impact if ignored:** 24,067 player-game-stats rows were being silently dropped before the fix — every Raiders/Rams/Chargers row in their pre-relocation era failed the `(season, week, team_abbr)` lookup into the `games` table (which uses historical names). After the fix, only ~592 rows are legitimately skipped (nflverse-side NULL player_ids + a handful of historical `gsis_id` gaps).

**The `franchise_abbr` column** on `teams` is the query-layer solution. Populated at ingest time via `_FRANCHISE_MAP`, it maps every era name to its canonical current name:

| Historical `team_abbr` | Canonical `franchise_abbr` |
|---|---|
| OAK, LV | LV |
| STL, LAR, LA | LA |
| SD, LAC | LAC |
| JAX | JAX |
| (all other 28 teams) | same as team_abbr |

This gives SQL two clean query paths:

- **Era-specific question** ("2010 Oakland Raiders," "the 2015 St. Louis Rams") → filter on `team_abbr`. The row data already reflects era-correct identity.
- **Franchise-generic question** ("Raiders all-time sack leaders," "Rams franchise passing yards") → join player/game rows to `teams` and filter on `franchise_abbr`, which groups OAK + LV, STL + LA + LAR, SD + LAC into a single franchise.
- **When in doubt, prefer `franchise_abbr`.** Era-specific questions are the minority; most fans asking about "the Raiders" mean the franchise, not the Oakland era specifically.

**SQL prompt status:** This distinction is **not yet taught** in `backend/prompts/sql_system.txt`. Adding a Layer 3 principle + a few-shot example for franchise-generic queries is tracked under "SQL Prompt Follow-ups Required Before Merge" near the end of this file. Until that lands, the LLM will default to `team_abbr` and may miss cross-era rows for franchise-generic questions.

### Injury-Prone Query Design — Trials & Learnings

We iterated through several approaches building the two-tier "most injury prone players" query. Key learnings:

1. **COALESCE each stat individually in the fantasy points fallback.** `COALESCE(fantasy_points_ppr, passing_yards * 0.04 + ...)` returns NULL for non-QBs because the referenced stat columns can be NULL for non-matching positions (e.g., `passing_yards` is NULL for TEs/RBs/WRs). Fix: `COALESCE(passing_yards, 0) * 0.04 + COALESCE(rushing_yards, 0) * 0.1 + ...` — wrap each stat, not just the outer expression. (Historical note: this was first hit when the 2025 season used ESPN as its source and shipped NULL-heavy rows; still valid defensive pattern under pure-nflverse ingestion because nflverse also NULLs stats that don't apply to a player's position.)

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
- **Frontend charting decisions:** Initial heuristic-based auto-detection lives in `chart-heuristics.ts`. Works for clear cases but PBP queries (many columns, grouped by season) may need a new chart-type heuristic.
- **Cost management:** Two Sonnet calls per query ≈ $0.01-0.02. The query cache mitigates this for repeated questions.
- **Ball Don't Lie API integration:** originally planned to fill a 2025 advanced-stats gap that turned out not to exist (nflverse has 2025). Now only relevant if we ship live betting odds / player props features — deferred indefinitely.

## Current Data State (post-rebuild, full 1999–2025 backfill)

After the full historical backfill on the rebuild worktree (branch `rebuild/nflverse-fidelity`,
Postgres on port 5433, `DATABASE_URL=postgresql://sportclaw:sportclaw@localhost:5433/sportclaw`):

| Table | Rows | Coverage |
|---|---|---|
| teams | 36 | 32 current franchises + historical aliases (OAK, STL, LAR, SD). Includes `franchise_abbr` canonical column. |
| players | 24,375 | all-time |
| games | 7,276 | 1999–2025 |
| rosters | 67,646 | 1999–2025 |
| rosters_weekly | 888,786 | 2002–2025 (upstream starts 2002) |
| officials | 21,900 | 2015–2025 (upstream starts 2015) |
| player_game_stats | 475,564 | 1999–2025 (**24,067 rows recovered** via historicalize — see Team Abbreviations section) |
| team_game_stats | 14,530 | 1999–2025, **100% `game_id` coverage** via post-load backfill |
| team_season_stats | 861 | 1999–2025 |
| snap_counts | 324,383 | 2012–2024 (upstream stops at 2024) |
| depth_charts | 848,930 | 2001–2024 (upstream stops at 2024) |
| injuries | 84,680 | 2009–2024 (upstream source died after 2024) |
| nextgen_stats | 26,723 | 2016–2024 |
| advanced_passing_stats | 5,424 | 2018–2024 |
| advanced_rushing_stats | 18,457 | 2018–2024 |
| advanced_receiving_stats | 35,711 | 2018–2024 |
| ftn_charting | 185,215 | 2022–2024 |
| participation | 478,989 | 2016–2024 |
| ff_opportunity | 105,903 | 2006–2024 |
| draft_picks | 6,897 | all-time |
| combine_results | 8,958 | 2000–2025 |
| **plays** | **1,279,628** | **1999–2025** (~45–50K plays/season, full nflfastR modeled columns) |

- **All seasons 1999–current** have full nflfastR-modeled columns (EPA / WPA / CPOE / xYAC). No 2025 gap.
- **Still-empty tables:** `standings`, `espn_qbr`, `news_items`, `news_entity_tags`, `contracts`, `trades` — schema exists, no ingestion code yet. Phase 3 will close `contracts` and `trades` via their already-plumbed nflverse loaders (see Build Phases).
- **Verification spot-check:** 2023 QB EPA leaderboard (min 300 dropbacks, `passer_player_id IS NOT NULL`): Purdy 0.274, Love 0.160, Prescott 0.155, Tagovailoa 0.151 — matches reality.
- **Raiders / Rams / Chargers pre-relocation continuity confirmed** — all three franchises show ~520 player-games per season for 2010–2015 under their historical abbrs (OAK / STL / SD).

**Helper views:**
- `player_game_stats_full` — Denormalized join (the LLM queries this 90% of the time)
- `player_game_participation` — Snap counts + depth charts for "who played" queries
- `team_season_defense` — Computed defense rankings from game scores (avg points allowed, def_rank 1-32)

## Running the Ingestion Pipeline

```bash
# From project root (sys.path is set automatically).
# Default range is 1999..=current year; each table clamps to its own
# earliest-supported year internally.
python scripts/ingest.py                                # all seasons, all tables
python scripts/ingest.py --seasons 2024                 # single season, all tables
python scripts/ingest.py --seasons 2020 2021 2022       # specific seasons
python scripts/ingest.py --tables plays                 # one table, all seasons
python scripts/ingest.py --tables teams players games   # subset of tables
python scripts/ingest.py --force                        # ignore data_sync_log
python scripts/sync.py                                  # re-pull current season (nflverse nightly)
```

**Tables, in ingest order:** teams, players, draft_picks, combine_results,
games, rosters, rosters_weekly, officials, player_game_stats, team_game_stats,
team_season_stats, snap_counts, depth_charts, injuries, nextgen_stats,
advanced_passing_stats, advanced_rushing_stats, advanced_receiving_stats,
ftn_charting, participation, ff_opportunity, **plays** (last — largest).
contracts and trades are currently skipped; see "What We Still Don't Know".

**Local Postgres (rebuild worktree):** uses port **5433** and container name
`sportclaw-rebuild-db` so it coexists with the main branch's port-5432 DB. Boot:

```bash
cd ../sportclaw-rebuild   # the worktree
COMPOSE_PROJECT_NAME=sportclaw_rebuild docker compose up -d
export DATABASE_URL="postgresql://sportclaw:sportclaw@localhost:5433/sportclaw"
python scripts/ingest.py
```

Schema auto-loads from `schema.sql` on first run. If `schema.sql` changes:
`COMPOSE_PROJECT_NAME=sportclaw_rebuild docker compose down -v && COMPOSE_PROJECT_NAME=sportclaw_rebuild docker compose up -d`.

**Caching:**
- **nflreadpy filesystem cache:** `~/Library/Caches/nflreadpy/` (1-year TTL).
  Delete + `--force` to pull fresh: `rm -rf ~/Library/Caches/nflreadpy/ && python scripts/ingest.py --force`.
- **Sync log skip:** `ingest.py` consults `data_sync_log` and skips already-synced
  (table, season) tuples. `--force` bypasses.

## Ingestion Pipeline Gotchas

Things we learned the hard way — keep these in mind when modifying the pipeline:

1. **nflreadpy vs nfl_data_py column names:** nflreadpy uses different column names than the old nfl_data_py. Key differences: `team` (not `recent_team`), `passing_interceptions` (not `interceptions`), `sacks_suffered` (not `sacks`), `sack_yards_lost` (not `sack_yards`), `passing_cpoe` (not `dakota`). The column maps in `column_maps.py` accept both variants.

2. **[ARCHIVE — ESPN pipeline] `$ref` URLs include query params.** Event listing responses return `$ref` URLs like `.../events/401772510?lang=en&region=us`. Must strip query params before extracting the event ID, or `.isdigit()` fails silently and returns 0 games. Only relevant if the archived ESPN source is revived for the planned live-PBP feature.

3. **[ARCHIVE — ESPN pipeline] Box score stat keys are camelCase.** The ESPN API uses keys like `completions/passingAttempts`, `passingYards`, `rushingAttempts`, `receivingTargets`, `sacks-sackYardsLost`, `fieldGoalsMade/fieldGoalAttempts` — NOT short abbreviations like `C/ATT`, `YDS`, `CAR`. The parser in `_merge_category_stats` accepts both formats for resilience. Only relevant if the archived ESPN source is revived.

4. **nflverse `overtime` is int, Postgres expects bool:** The loader casts 0/1 → True/False in `load_games()`.

5. **Import structure:** Scripts use absolute imports with `sys.path.insert(0, scripts_dir)` in entry points (`ingest.py`, `sync.py`). Sub-packages use relative imports for intra-package refs (`.base`) but absolute imports for cross-package refs (`from transformers.column_maps import ...`).

6. **~592 unresolved rows on `player_game_stats` is normal** (down from 24,637 pre-historicalize). The bulk were Raiders/Rams/Chargers pre-relocation rows failing the `(season, week, team_abbr)` game lookup; the `_historicalize()` fix recovered 24,067 of them. The remaining ~592 are genuine nflverse-side gaps: NULL `player_id` rows plus a handful of historical `gsis_id` values missing from `load_players()`. These are silently skipped. See "Team Abbreviations & Franchise Identity" for the full story.

7. **Reserved words in nflverse column names are safe.** The plays table has a `desc` column (PG reserved word) and other nflverse tables likely contain `end`, `order`, `user`, etc. The `upsert()` method in `postgres_loader.py` double-quotes every column name in the generated SQL, so reserved words just work. The bug that prompted this: Stage 5 (plays) failed on `desc` for 2000+ even though 1999 went through `bulk_copy` (which already quoted). Rule of thumb for future loaders: add the source method, add the ingest branch, run it — the loader will handle any column name nflverse ships.

8. **`rosters_weekly.jersey_number` can carry letter suffixes.** 10 rows across 2002–2025 have values like `69B`, `71A`, `67O`, `65D`. These are upstream nflverse roster-move disambiguators (when a player is being CUT/TRD/ACT and another player on the team already wears the base number). The numeric prefix is the real jersey worn on the field. Drew Caylor's `69B` (2004 NYJ wk3 CUT) is the same number as Jason Fabini's `69` that week — both Jets roster entries, not a jersey conflict. `get_rosters_weekly` strips the suffix via `pd.to_numeric(jersey_number, errors="coerce").astype("Int64")` before upsert.

9. **`target_share` / `air_yards_share` / `wopr` can be `inf` upstream.** When a team records zero targets / zero air yards in a week, nflverse's share-ratio division-by-zero produces infinity. Schema is `NUMERIC(5,4)` (max 9.9999) so Postgres rejects infinity. `load_player_game_stats` replaces `np.inf` / `-np.inf` with `None` on these three columns. Affects ~3 rows in 1999/2001 (Bobby Engram, Curtis Enis, Tony Martin). SQL queries that filter on these columns should expect NULL even when other player stats are present for that row.

10. **`team_game_stats.game_id` is post-load-backfilled, not from nflverse.** nflverse only ships `game_id` in `load_team_stats(summary_level="week")` for 2022, 2023, 2025 — 1999–2021 and 2024 are missing it. `backfill_team_game_stats_game_id()` in `postgres_loader.py` runs a single UPDATE after the upsert that joins `team_game_stats → games` on `(season, week, team_abbr)` to populate the column for the missing seasons. Coverage is now 100%, so SQL can join `team_game_stats` → `games` on `game_id` without NULL checks.

11. **nflverse ships league-total rows with `team=NaN`.** Both `load_team_stats(summary_level="week")` and `summary_level="reg"` emit one synthetic "league totals" row per season (or per week) with `team=NaN`. These violate our NOT NULL constraint on `team_game_stats.team` / `team_season_stats.team`. `get_team_game_stats` and `get_team_season_stats` both call `df.dropna(subset=["team"])` before upsert. Any future team-level loader needs the same guard.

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

The system prompt is in `backend/prompts/sql_system.txt`, organized into 5 numbered layers (see "Text-to-SQL Pipeline Architecture" above). For novel query types, first try teaching the pattern via Layer 3 principles — Claude generalizes well from rules. Only add a Layer 5 few-shot when principles demonstrably fail on the test harness. After any prompt change, run `python tests/test_harness.py` to catch regressions before shipping.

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

**Chart selection** — primary path is LLM-directed via `[CHARTS]…[/CHARTS]` JSON in the analysis response, rendered through `buildChartFromDescriptor()` in `chart-heuristics.ts`. Heuristic detection (`detectChartConfig`) remains as a fallback for responses without descriptors. See "Chart System" above for the full selection logic.

**Key frontend decisions:**
- Backend is stateless, but frontend threads a compact `conversation_history` into each request so follow-ups can resolve pronouns ("how does he play after the injury?") against the prior turn's SQL WHERE clause. See "Conversation History" above.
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
- **Ingestion:** nflreadpy (pure nflverse, full 1999+ via parquet releases), pandas
- **LLM:** Claude API (Sonnet 4.6 `claude-sonnet-4-6` for SQL generation + analysis, 2 calls per query)
- **Frontend:** Next.js (App Router), shadcn/ui + Tailwind CSS, Nivo (`@nivo/bar`, `@nivo/line`, `@nivo/pie`, `@nivo/scatterplot`) for charts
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
│   ├── ingest.py              # nflverse orchestrator (stages DEFAULT_ORDER of 22 tables)
│   ├── sync.py                # Weekly in-season nflverse refresh
│   ├── sources/
│   │   ├── base.py            # Abstract base class for source adapters
│   │   ├── nflverse_source.py # nflreadpy adapter — _historicalize, _FRANCHISE_MAP, all 19 load_* wrappers
│   │   └── _archive/          # ESPN hidden-API adapter parked here (planned live-PBP feature)
│   │       ├── README.md
│   │       └── espn_source.py # Not in the live ingestion path
│   ├── transformers/
│   │   ├── column_maps.py     # nflverse → schema column renames (legacy-table path only)
│   │   └── _archive/          # id_resolver.py parked here (was cross-source ESPN↔gsis)
│   └── loaders/
│       └── postgres_loader.py # Generic upsert (universal column quoting) + table-specific loaders + game_id backfill
├── backend/
│   ├── main.py                # FastAPI app (POST /api/query, GET /health, GET /api/debug/*, GET /api/cache/*)
│   ├── query_engine.py        # Two-call pipeline: SQL generation → execution → analysis
│   ├── cache.py               # Query response cache: slug generation, get/put, background regeneration
│   ├── query_logger.py        # Structured JSONL query lifecycle logging
│   ├── log_viewer.py          # CLI tool for browsing query logs
│   ├── query_repl.py          # Interactive CLI for testing queries
│   ├── db.py                  # Read-only + writable DB connections
│   └── prompts/
│       ├── sql_system.txt     # System prompt: 5 layers (output rules, schema, principles, limitations, few-shots) (~6,100 tokens)
│       └── analysis_system.txt # Analysis prompt: prose + limitation + [CHARTS] JSON + [SELF_CHECK] tag
├── logs/                      # Query logs (JSONL, gitignored, auto-created)
├── tests/
│   ├── test_harness.py        # End-to-end verification harness (4 suites: known-answer, conversation, limitation, safety)
│   └── fixtures/
│       └── expected_answers.json  # Ground-truth data for known-answer tests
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
│   │   │   │   ├── error-message.tsx   # Error + show SQL + retry
│   │   │   │   ├── clarification-message.tsx # Claude asked a follow-up question (response_type=clarification)
│   │   │   │   └── limitation-message.tsx    # Data unavailable notice (response_type=limitation)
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

## SQL Prompt Follow-ups Required Before Merge

Three `backend/prompts/sql_system.txt` edits need to land before the `rebuild/nflverse-fidelity` branch merges into main. None of them are blocking for the doc pass but all of them matter for production SQL correctness:

1. **Drop `team_game_stats` and `team_season_stats` from Layer 4's empty-table list.** Both tables are now fully populated (see "Current Data State"). Until this edit lands, the LLM will refuse to query them and emit a `LIMITATION:` response.
2. **Add a Layer 3 principle for `team_abbr` vs `franchise_abbr`** teaching the era-specific vs franchise-generic distinction. Until this lands, the LLM will default to `team_abbr` filters and may miss cross-era rows for franchise-generic questions ("Raiders franchise all-time leaders" would return only 2020+ LV rows instead of OAK + LV).
3. **Add a Layer 5 few-shot example** showing a franchise-generic query joining through `teams.franchise_abbr` so the pattern is concrete.

Run `python tests/test_harness.py` after each prompt change to catch regressions before shipping.

## Portfolio Context

This project is part of a strategy to build a GitHub of real AI-first software. George is targeting both software engineering roles and operations/growth/product roles. The README should read like a product brief — the StatMuse gap, the approach, architecture diagram, what's next. Two shipped, deployed, well-documented projects (this + a Kalshi bet flow tracker) will do more for applications than one half-finished ambitious platform.
