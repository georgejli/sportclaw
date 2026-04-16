-- =============================================================================
-- NFL ANALYTICS DASHBOARD - DATABASE SCHEMA
-- =============================================================================
--
-- DATA SOURCES (all free, CC-BY 4.0 via nflverse):
--   - nfl_data_py / nflreadpy: Python access to nflverse datasets
--   - nflfastR play-by-play: EPA, WP, CPOE models back to 1999
--   - Pro Football Reference: advanced gamelogs, snap counts, draft, combine
--   - NFL Next Gen Stats: tracking-based metrics since 2016
--   - ESPN: QBR ratings
--   - OverTheCap: contract data
--   - FTN: charting data (2022+)
--
-- DESIGN PRINCIPLES:
--   1. Column names are self-documenting for LLM SQL generation
--   2. Atomic counting stats only — no pre-computed ratios
--   3. Natural keys enforced via UNIQUE constraints for upsert patterns
--   4. Foreign keys to core entities (players, teams, games)
--   5. Phase 2+ tables created empty, ready for data
--
-- QUERY PATTERNS THIS SUPPORTS:
--   "How did Tua play in his last 5 games?"
--   "Tua's stats without Tyreek Hill on the field"
--   "How did Mahomes play after his ankle injury?"
--   "Compare Lamar vs Josh Allen EPA this season"
--   "Best QBs by EPA per play weeks 10-17"
--   "Which WRs have the highest target share?"
--   "Jahmyr Gibbs snap share trend"
--   "Which teams are best against the pass?"
--   "Who leads the NFL in sacks this season?"
--   "Draft profile for [rookie]"
-- =============================================================================


-- =============================================================================
-- PHASE 1: CORE TABLES
-- These are the foundation. Everything else joins back to these.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- TEAMS
-- Source: nfl_data_py import_team_desc() / nflreadpy load_teams()
-- One row per franchise. Includes current branding info.
-- -----------------------------------------------------------------------------
CREATE TABLE teams (
    id                  SERIAL PRIMARY KEY,
    team_abbr           VARCHAR(5) NOT NULL UNIQUE,  -- era-specific: OAK 2010, LV 2025
    franchise_abbr      VARCHAR(5),                  -- canonical current name: OAK→LV, STL→LA, SD→LAC
    team_name           VARCHAR(100) NOT NULL,        -- "Kansas City Chiefs"
    team_nick           VARCHAR(50),                  -- "Chiefs"
    team_city           VARCHAR(50),                  -- "Kansas City"
    team_conference     VARCHAR(5),                   -- AFC / NFC
    team_division       VARCHAR(15),                  -- AFC West, NFC North, etc.
    team_color_primary  VARCHAR(7),                   -- hex color "#E31837"
    team_color_secondary VARCHAR(7),
    team_logo_url       TEXT,
    team_wordmark_url   TEXT,

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_teams_franchise_abbr ON teams(franchise_abbr);

CREATE INDEX idx_teams_conference_division ON teams(team_conference, team_division);


-- -----------------------------------------------------------------------------
-- PLAYERS
-- Source: nflreadpy load_players() + load_rosters()
-- One row per player across all time. Bio + draft info.
-- The gsis_id is the canonical nflverse player identifier.
-- -----------------------------------------------------------------------------
CREATE TABLE players (
    id                  SERIAL PRIMARY KEY,
    gsis_id             VARCHAR(20) NOT NULL UNIQUE,  -- "00-0036355" (NFL GSIS ID)
    pfr_id              VARCHAR(20),                  -- Pro Football Reference ID "MahoPa00"
    espn_id             INTEGER,
    full_name           VARCHAR(100) NOT NULL,         -- "Patrick Mahomes"
    short_name          VARCHAR(50),                   -- "P.Mahomes"
    position            VARCHAR(5),                    -- QB, RB, WR, TE, K, etc.
    position_group      VARCHAR(10),                   -- QB, RB, WR, TE, OL, DL, LB, DB, SPEC
    current_team_abbr   VARCHAR(5) REFERENCES teams(team_abbr),
    jersey_number       SMALLINT,
    status              VARCHAR(30),                   -- Active, Inactive, Retired, etc.

    -- Bio
    height_inches       SMALLINT,                      -- 75 = 6'3"
    weight_pounds       SMALLINT,                      -- 230
    birth_date          DATE,
    college             VARCHAR(200),
    headshot_url        TEXT,

    -- Draft info (from PFR via nflverse)
    draft_year          SMALLINT,
    draft_round         SMALLINT,
    draft_pick          SMALLINT,
    draft_team_abbr     VARCHAR(5),
    entry_year          SMALLINT,                      -- first year in league
    rookie_year         SMALLINT,

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_players_name ON players(full_name);
CREATE INDEX idx_players_position ON players(position);
CREATE INDEX idx_players_current_team ON players(current_team_abbr);
CREATE INDEX idx_players_pfr_id ON players(pfr_id) WHERE pfr_id IS NOT NULL;


-- -----------------------------------------------------------------------------
-- GAMES
-- Source: nflreadpy load_schedules()
-- One row per game. Contains matchup info, results, venue, spread/total.
-- The game_id is the nflverse canonical ID: "2024_01_KC_BAL"
-- -----------------------------------------------------------------------------
CREATE TABLE games (
    id                  SERIAL PRIMARY KEY,
    game_id             VARCHAR(30) NOT NULL UNIQUE,   -- "2024_01_KC_BAL"
    espn_game_id        INTEGER,                       -- ESPN event ID for API lookups
    season              SMALLINT NOT NULL,
    season_type         VARCHAR(5) NOT NULL,            -- REG, POST
    week                SMALLINT NOT NULL,
    game_date           DATE NOT NULL,
    game_time_eastern   TIME,
    game_day_of_week    VARCHAR(10),                    -- Sunday, Monday, Thursday, etc.

    -- Teams
    home_team_abbr      VARCHAR(5) NOT NULL REFERENCES teams(team_abbr),
    away_team_abbr      VARCHAR(5) NOT NULL REFERENCES teams(team_abbr),

    -- Result (NULL if not yet played)
    home_score          SMALLINT,
    away_score          SMALLINT,
    result              SMALLINT,                       -- home_score - away_score
    total_points        SMALLINT,                       -- home_score + away_score
    overtime            BOOLEAN DEFAULT FALSE,

    -- Venue / conditions
    location            VARCHAR(10),                    -- Home, Neutral
    stadium             VARCHAR(100),
    roof                VARCHAR(20),                    -- outdoors, dome, retractable, etc.
    surface             VARCHAR(30),                    -- grass, fieldturf, etc.
    temperature_f       SMALLINT,                       -- fahrenheit, NULL for domes
    wind_mph            SMALLINT,

    -- Betting lines (for context, not for edge)
    spread_line         NUMERIC(4,1),                   -- positive = home favored
    total_line          NUMERIC(4,1),
    home_moneyline      INTEGER,
    away_moneyline      INTEGER,

    -- Referee
    referee             VARCHAR(50),

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_games_season_week ON games(season, week);
CREATE INDEX idx_games_date ON games(game_date);
CREATE INDEX idx_games_home_team ON games(home_team_abbr);
CREATE INDEX idx_games_away_team ON games(away_team_abbr);
CREATE INDEX idx_games_season_type ON games(season, season_type);


-- -----------------------------------------------------------------------------
-- PLAYER GAME STATS
-- Source: nflreadpy load_player_stats(summary_level="week")
-- One row per player per game. This is the workhorse table.
-- Contains passing, rushing, receiving, defense, returns, punting, and fantasy stats.
-- ALL stats are raw counting stats. No ratios. Claude computes those in SQL.
-- -----------------------------------------------------------------------------
CREATE TABLE player_game_stats (
    id                  SERIAL PRIMARY KEY,
    player_id           INTEGER NOT NULL REFERENCES players(id),
    game_id             INTEGER NOT NULL REFERENCES games(id),

    -- Context columns (critical for WHERE clauses)
    season              SMALLINT NOT NULL,
    week                SMALLINT NOT NULL,
    season_type         VARCHAR(5) NOT NULL,
    team_abbr           VARCHAR(5) NOT NULL,
    opponent_team_abbr  VARCHAR(5) NOT NULL,

    -- === PASSING ===
    completions         SMALLINT DEFAULT 0,
    pass_attempts       SMALLINT DEFAULT 0,
    passing_yards       SMALLINT DEFAULT 0,
    passing_touchdowns  SMALLINT DEFAULT 0,
    interceptions       SMALLINT DEFAULT 0,
    sacks               SMALLINT DEFAULT 0,
    sack_yards          SMALLINT DEFAULT 0,
    sack_fumbles        SMALLINT DEFAULT 0,
    sack_fumbles_lost   SMALLINT DEFAULT 0,
    passing_air_yards   SMALLINT DEFAULT 0,          -- total air yards on all attempts
    passing_yards_after_catch SMALLINT DEFAULT 0,
    passing_first_downs SMALLINT DEFAULT 0,
    passing_2pt_conversions SMALLINT DEFAULT 0,
    passing_epa         NUMERIC(8,3),                 -- total EPA on pass plays (from nflfastR)
    dakota              NUMERIC(8,4),                  -- adjusted EPA+CPOE composite

    -- === RUSHING ===
    carries             SMALLINT DEFAULT 0,
    rushing_yards       SMALLINT DEFAULT 0,
    rushing_touchdowns  SMALLINT DEFAULT 0,
    rushing_fumbles     SMALLINT DEFAULT 0,
    rushing_fumbles_lost SMALLINT DEFAULT 0,
    rushing_first_downs SMALLINT DEFAULT 0,
    rushing_2pt_conversions SMALLINT DEFAULT 0,
    rushing_epa         NUMERIC(8,3),

    -- === RECEIVING ===
    receptions          SMALLINT DEFAULT 0,
    targets             SMALLINT DEFAULT 0,
    receiving_yards     SMALLINT DEFAULT 0,
    receiving_touchdowns SMALLINT DEFAULT 0,
    receiving_fumbles   SMALLINT DEFAULT 0,
    receiving_fumbles_lost SMALLINT DEFAULT 0,
    receiving_air_yards SMALLINT DEFAULT 0,           -- air yards on targets
    receiving_yards_after_catch SMALLINT DEFAULT 0,
    receiving_first_downs SMALLINT DEFAULT 0,
    receiving_2pt_conversions SMALLINT DEFAULT 0,
    receiving_epa       NUMERIC(8,3),

    -- === SHARE METRICS (useful for fantasy context) ===
    target_share        NUMERIC(5,4),                  -- share of team targets
    air_yards_share     NUMERIC(5,4),
    wopr                NUMERIC(5,4),                  -- weighted opportunity rating

    -- === FANTASY POINTS ===
    fantasy_points_standard  NUMERIC(6,2),
    fantasy_points_half_ppr  NUMERIC(6,2),
    fantasy_points_ppr       NUMERIC(6,2),

    -- === KICKING (for kickers) ===
    field_goal_attempts     SMALLINT DEFAULT 0,
    field_goal_makes        SMALLINT DEFAULT 0,
    field_goal_yards_long   SMALLINT DEFAULT 0,
    extra_point_attempts    SMALLINT DEFAULT 0,
    extra_point_makes       SMALLINT DEFAULT 0,

    -- === DEFENSE ===
    total_tackles            SMALLINT DEFAULT 0,
    solo_tackles             SMALLINT DEFAULT 0,
    tackles_for_loss         SMALLINT DEFAULT 0,
    defensive_sacks          NUMERIC(4,1) DEFAULT 0,   -- can be 0.5
    qb_hits                  SMALLINT DEFAULT 0,
    passes_defended          SMALLINT DEFAULT 0,
    defensive_interceptions  SMALLINT DEFAULT 0,
    interception_yards       SMALLINT DEFAULT 0,
    interception_touchdowns  SMALLINT DEFAULT 0,
    fumbles_forced           SMALLINT DEFAULT 0,
    fumbles_recovered_def    SMALLINT DEFAULT 0,
    fumbles_touchdowns       SMALLINT DEFAULT 0,

    -- === RETURNS ===
    kick_returns             SMALLINT DEFAULT 0,
    kick_return_yards        SMALLINT DEFAULT 0,
    punt_returns             SMALLINT DEFAULT 0,
    punt_return_yards        SMALLINT DEFAULT 0,

    -- === PUNTING ===
    punts                    SMALLINT DEFAULT 0,
    punt_yards               SMALLINT DEFAULT 0,
    punt_long                SMALLINT DEFAULT 0,
    punts_inside_20          SMALLINT DEFAULT 0,
    touchbacks_punting       SMALLINT DEFAULT 0,

    -- === SPECIAL TEAMS ===
    special_teams_touchdowns SMALLINT DEFAULT 0,

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE(player_id, game_id)
);

CREATE INDEX idx_player_game_stats_player ON player_game_stats(player_id);
CREATE INDEX idx_player_game_stats_game ON player_game_stats(game_id);
CREATE INDEX idx_player_game_stats_season_week ON player_game_stats(season, week);
CREATE INDEX idx_player_game_stats_team ON player_game_stats(team_abbr);
CREATE INDEX idx_player_game_stats_opponent ON player_game_stats(opponent_team_abbr);
CREATE INDEX idx_player_game_stats_player_season ON player_game_stats(player_id, season);


-- =============================================================================
-- PHASE 2: CONTEXT LAYER
-- These tables enable "Mahomes with ankle injury" and "Tua without Tyreek" queries.
-- Created now, populated in Phase 2.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- INJURIES
-- Source: nflreadpy load_injuries()
-- Weekly injury reports. One row per player per week.
-- Tracks practice participation and game designation.
-- -----------------------------------------------------------------------------
CREATE TABLE injuries (
    id                  SERIAL PRIMARY KEY,
    player_id           INTEGER NOT NULL REFERENCES players(id),
    season              SMALLINT NOT NULL,
    week                SMALLINT NOT NULL,
    game_id             INTEGER REFERENCES games(id),

    report_status       VARCHAR(30),          -- Questionable, Doubtful, Out, IR, etc.
    practice_status_wed VARCHAR(30),          -- Full, Limited, DNP, NULL
    practice_status_thu VARCHAR(30),
    practice_status_fri VARCHAR(30),
    injury_type         VARCHAR(255) NOT NULL DEFAULT 'Unknown',  -- "Ankle", "Knee", "Concussion", etc.
    injury_body_part    VARCHAR(50),          -- normalized: ankle, knee, hamstring, etc.
    date_modified       TIMESTAMPTZ,

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE(player_id, season, week, injury_type)
);

CREATE INDEX idx_injuries_player ON injuries(player_id);
CREATE INDEX idx_injuries_season_week ON injuries(season, week);
CREATE INDEX idx_injuries_status ON injuries(report_status);
CREATE INDEX idx_injuries_type ON injuries(injury_body_part);


-- -----------------------------------------------------------------------------
-- ADVANCED METRICS (per game, per player)
-- Source: nflreadpy load_pfr_advstats() + aggregated from play-by-play
-- PFR advanced gamelogs for passing, rushing, receiving.
-- Stat types kept separate for different position groups.
-- -----------------------------------------------------------------------------
CREATE TABLE advanced_passing_stats (
    id                  SERIAL PRIMARY KEY,
    player_id           INTEGER NOT NULL REFERENCES players(id),
    game_id             INTEGER NOT NULL REFERENCES games(id),
    season              SMALLINT NOT NULL,
    week                SMALLINT NOT NULL,

    -- PFR advanced passing
    times_blitzed       SMALLINT,
    times_hurried       SMALLINT,
    times_hit           SMALLINT,
    times_pressured     SMALLINT,
    pressure_rate       NUMERIC(5,3),
    batted_balls        SMALLINT,
    on_target_throws    SMALLINT,
    on_target_rate      NUMERIC(5,3),
    bad_throws          SMALLINT,
    bad_throw_rate      NUMERIC(5,3),
    drop_count          SMALLINT,
    drop_rate           NUMERIC(5,3),
    pocket_time_avg     NUMERIC(4,2),         -- average time in pocket (seconds)

    -- EPA-derived (aggregated from play-by-play)
    epa_per_dropback    NUMERIC(6,4),
    cpoe                NUMERIC(6,3),          -- completion % over expected
    success_rate        NUMERIC(5,4),          -- % of plays with positive EPA
    dropbacks           SMALLINT,

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE(player_id, game_id)
);

CREATE INDEX idx_adv_passing_player ON advanced_passing_stats(player_id);
CREATE INDEX idx_adv_passing_season ON advanced_passing_stats(season, week);


CREATE TABLE advanced_rushing_stats (
    id                  SERIAL PRIMARY KEY,
    player_id           INTEGER NOT NULL REFERENCES players(id),
    game_id             INTEGER NOT NULL REFERENCES games(id),
    season              SMALLINT NOT NULL,
    week                SMALLINT NOT NULL,

    -- PFR advanced rushing
    yards_before_contact      SMALLINT,
    yards_before_contact_avg  NUMERIC(5,2),
    yards_after_contact       SMALLINT,
    yards_after_contact_avg   NUMERIC(5,2),
    broken_tackles             SMALLINT,

    -- EPA-derived
    epa_per_carry       NUMERIC(6,4),
    success_rate        NUMERIC(5,4),

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE(player_id, game_id)
);

CREATE INDEX idx_adv_rushing_player ON advanced_rushing_stats(player_id);
CREATE INDEX idx_adv_rushing_season ON advanced_rushing_stats(season, week);


CREATE TABLE advanced_receiving_stats (
    id                  SERIAL PRIMARY KEY,
    player_id           INTEGER NOT NULL REFERENCES players(id),
    game_id             INTEGER NOT NULL REFERENCES games(id),
    season              SMALLINT NOT NULL,
    week                SMALLINT NOT NULL,

    -- PFR advanced receiving
    broken_tackles          SMALLINT,
    drops                   SMALLINT,
    drop_rate               NUMERIC(5,3),
    receiving_target_rate   NUMERIC(5,4),
    yards_before_catch_avg  NUMERIC(5,2),       -- avg depth of target (aDOT)
    yards_after_catch_avg   NUMERIC(5,2),
    contested_targets       SMALLINT,
    contested_receptions    SMALLINT,

    -- EPA-derived
    epa_per_target      NUMERIC(6,4),
    success_rate        NUMERIC(5,4),

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE(player_id, game_id)
);

CREATE INDEX idx_adv_receiving_player ON advanced_receiving_stats(player_id);
CREATE INDEX idx_adv_receiving_season ON advanced_receiving_stats(season, week);


-- -----------------------------------------------------------------------------
-- SNAP COUNTS
-- Source: nflreadpy load_snap_counts()
-- How much each player played. Critical for "usage trends".
-- Available from PFR since 2012.
-- -----------------------------------------------------------------------------
CREATE TABLE snap_counts (
    id                  SERIAL PRIMARY KEY,
    player_id           INTEGER NOT NULL REFERENCES players(id),
    game_id             INTEGER NOT NULL REFERENCES games(id),
    season              SMALLINT NOT NULL,
    week                SMALLINT NOT NULL,

    offense_snaps       SMALLINT DEFAULT 0,
    offense_snap_pct    NUMERIC(5,2),          -- stored as 0-100
    defense_snaps       SMALLINT DEFAULT 0,
    defense_snap_pct    NUMERIC(5,2),
    special_teams_snaps SMALLINT DEFAULT 0,
    special_teams_snap_pct NUMERIC(5,2),

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE(player_id, game_id)
);

CREATE INDEX idx_snap_counts_player ON snap_counts(player_id);
CREATE INDEX idx_snap_counts_season ON snap_counts(season, week);


-- -----------------------------------------------------------------------------
-- NEXT GEN STATS
-- Source: nflreadpy load_nextgen_stats()
-- NFL tracking data metrics. Available since 2016. Three stat types.
-- Stored in one table with stat_type discriminator.
-- -----------------------------------------------------------------------------
CREATE TABLE nextgen_stats (
    id                  SERIAL PRIMARY KEY,
    player_id           INTEGER NOT NULL REFERENCES players(id),
    season              SMALLINT NOT NULL,
    week                SMALLINT NOT NULL,       -- 0 = season summary
    season_type         VARCHAR(5),
    stat_type           VARCHAR(10) NOT NULL,     -- passing, rushing, receiving

    -- Passing NGS
    avg_time_to_throw          NUMERIC(5,2),
    avg_completed_air_yards    NUMERIC(5,2),
    avg_intended_air_yards     NUMERIC(5,2),
    avg_air_yards_differential NUMERIC(5,2),
    aggressiveness_pct         NUMERIC(5,2),      -- % of tight-window throws
    max_completed_air_distance NUMERIC(7,2),
    avg_air_yards_to_sticks    NUMERIC(5,2),
    completion_pct_above_expectation NUMERIC(5,2), -- NGS version of CPOE
    passer_rating              NUMERIC(5,1),

    -- Rushing NGS
    efficiency                 NUMERIC(5,2),
    rush_attempts_over_8_yd_pct NUMERIC(5,2),
    avg_rush_yards             NUMERIC(5,2),
    expected_rush_yards        NUMERIC(7,2),
    rush_yards_over_expected   NUMERIC(7,2),
    rush_yards_over_expected_per_attempt NUMERIC(5,2),
    rush_pct_over_expected     NUMERIC(5,2),

    -- Receiving NGS
    avg_cushion                NUMERIC(5,2),       -- yards of separation at snap
    avg_separation             NUMERIC(5,2),       -- yards of separation at catch
    avg_intended_air_yards_rec NUMERIC(5,2),
    catch_pct_above_expectation NUMERIC(5,2),
    avg_yac_above_expectation  NUMERIC(5,2),

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE(player_id, season, week, stat_type)
);

CREATE INDEX idx_nextgen_player ON nextgen_stats(player_id);
CREATE INDEX idx_nextgen_season ON nextgen_stats(season, week);
CREATE INDEX idx_nextgen_type ON nextgen_stats(stat_type);


-- -----------------------------------------------------------------------------
-- DEPTH CHARTS
-- Source: nflreadpy load_depth_charts()
-- Weekly depth chart position. Enables "who was the starter?" queries.
-- Available since 2001.
-- -----------------------------------------------------------------------------
CREATE TABLE depth_charts (
    id                  SERIAL PRIMARY KEY,
    player_id           INTEGER NOT NULL REFERENCES players(id),
    season              SMALLINT NOT NULL,
    week                SMALLINT NOT NULL,
    team_abbr           VARCHAR(5) NOT NULL,

    depth_position      VARCHAR(10),           -- QB, RB1, WR1, etc.
    depth_order         SMALLINT,              -- 1 = starter, 2 = backup, etc.
    formation           VARCHAR(20),           -- offense, defense, special_teams

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE(player_id, season, week, depth_position)
);

CREATE INDEX idx_depth_charts_team_season ON depth_charts(team_abbr, season, week);
CREATE INDEX idx_depth_charts_player ON depth_charts(player_id);



-- -----------------------------------------------------------------------------
-- STANDINGS
-- Source: Computed from games table (historical) / ESPN API (current season)
-- Weekly snapshots of team records. Enables playoff seeding and division race queries.
-- -----------------------------------------------------------------------------
CREATE TABLE standings (
    id                  SERIAL PRIMARY KEY,
    team_abbr           VARCHAR(5) NOT NULL REFERENCES teams(team_abbr),
    season              SMALLINT NOT NULL,
    week                SMALLINT NOT NULL,       -- snapshot as of this week

    wins                SMALLINT DEFAULT 0,
    losses              SMALLINT DEFAULT 0,
    ties                SMALLINT DEFAULT 0,
    playoff_seed        SMALLINT,
    points_for          INTEGER,
    points_against      INTEGER,
    conference_wins     SMALLINT,
    conference_losses   SMALLINT,
    division_wins       SMALLINT,
    division_losses     SMALLINT,
    home_wins           SMALLINT,
    home_losses         SMALLINT,
    road_wins           SMALLINT,
    road_losses         SMALLINT,

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE(team_abbr, season, week)
);

CREATE INDEX idx_standings_team ON standings(team_abbr);
CREATE INDEX idx_standings_season_week ON standings(season, week);



-- =============================================================================
-- PHASE 2: NEWS & CONTEXT
-- Enables "what happened with Mahomes' injury" + situational awareness.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- NEWS ITEMS
-- Source: ESPN RSS, beat reporter feeds, scraped headlines.
-- Entity-tagged and timestamped. Claude uses these for context overlay.
-- We don't need full articles — headline + summary + entity links suffice.
-- -----------------------------------------------------------------------------
CREATE TABLE news_items (
    id                  SERIAL PRIMARY KEY,
    external_id         VARCHAR(100),          -- source-specific ID for dedup
    source_name         VARCHAR(50) NOT NULL,  -- "espn", "the_athletic", "twitter", etc.
    source_url          TEXT,

    headline            TEXT NOT NULL,
    summary             TEXT,                  -- 1-3 sentence summary
    published_at        TIMESTAMPTZ NOT NULL,
    category            VARCHAR(30),           -- injury, trade, suspension, performance, etc.

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE(source_name, external_id)
);

CREATE INDEX idx_news_published ON news_items(published_at);
CREATE INDEX idx_news_category ON news_items(category);
CREATE INDEX idx_news_source ON news_items(source_name);

-- Links news items to the players and teams they mention.
CREATE TABLE news_entity_tags (
    id                  SERIAL PRIMARY KEY,
    news_item_id        INTEGER NOT NULL REFERENCES news_items(id) ON DELETE CASCADE,
    player_id           INTEGER REFERENCES players(id),
    team_abbr           VARCHAR(5) REFERENCES teams(team_abbr),

    entity_type         VARCHAR(10) NOT NULL,  -- 'player' or 'team'

    UNIQUE(news_item_id, player_id, team_abbr)
);

CREATE INDEX idx_news_tags_player ON news_entity_tags(player_id) WHERE player_id IS NOT NULL;
CREATE INDEX idx_news_tags_team ON news_entity_tags(team_abbr) WHERE team_abbr IS NOT NULL;
CREATE INDEX idx_news_tags_item ON news_entity_tags(news_item_id);


-- =============================================================================
-- PHASE 3: REFERENCE DATA
-- Historical context. Draft, combine, contracts, trades.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- DRAFT PICKS
-- Source: nflreadpy load_draft_picks()
-- Available from PFR. One row per draft pick.
-- -----------------------------------------------------------------------------
CREATE TABLE draft_picks (
    id                  SERIAL PRIMARY KEY,
    player_id           INTEGER REFERENCES players(id), -- NULL if never got gsis_id
    season              SMALLINT NOT NULL,
    round               SMALLINT NOT NULL,
    pick_overall        SMALLINT NOT NULL,
    team_abbr           VARCHAR(5) NOT NULL,

    pfr_player_name     VARCHAR(100),
    college             VARCHAR(200),
    position            VARCHAR(5),
    age_at_draft        SMALLINT,

    -- Career value metrics (from PFR)
    career_av           SMALLINT,              -- PFR approximate value
    draft_round_av      SMALLINT,
    games_played        SMALLINT,
    games_started       SMALLINT,
    years_as_starter    SMALLINT,

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE(season, pick_overall)
);

CREATE INDEX idx_draft_picks_player ON draft_picks(player_id) WHERE player_id IS NOT NULL;
CREATE INDEX idx_draft_picks_season ON draft_picks(season);
CREATE INDEX idx_draft_picks_team ON draft_picks(team_abbr);


-- -----------------------------------------------------------------------------
-- COMBINE RESULTS
-- Source: nflreadpy load_combine()
-- Available since 2000. Physical testing data.
-- -----------------------------------------------------------------------------
CREATE TABLE combine_results (
    id                  SERIAL PRIMARY KEY,
    player_id           INTEGER REFERENCES players(id),
    season              SMALLINT NOT NULL,       -- draft year
    pfr_player_name     VARCHAR(100),
    college             VARCHAR(200),
    position            VARCHAR(5),

    height_inches       SMALLINT,
    weight_pounds       SMALLINT,
    forty_yard_dash     NUMERIC(4,2),            -- 4.32
    bench_press_reps    SMALLINT,
    vertical_jump_inches NUMERIC(4,1),
    broad_jump_inches   SMALLINT,
    three_cone_drill    NUMERIC(4,2),
    twenty_yard_shuttle NUMERIC(4,2),

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE(pfr_player_name, season)
);

CREATE INDEX idx_combine_player ON combine_results(player_id) WHERE player_id IS NOT NULL;
CREATE INDEX idx_combine_season ON combine_results(season);


-- -----------------------------------------------------------------------------
-- CONTRACTS
-- Source: nflreadpy load_contracts() (via OverTheCap)
-- Player contract details.
-- -----------------------------------------------------------------------------
CREATE TABLE contracts (
    id                  SERIAL PRIMARY KEY,
    player_id           INTEGER REFERENCES players(id),
    team_abbr           VARCHAR(5),
    position            VARCHAR(5),

    years_total         SMALLINT,
    contract_value      BIGINT,                -- total contract value in dollars
    apy                 BIGINT,                -- average per year
    guaranteed_total    BIGINT,
    guaranteed_at_signing BIGINT,
    year_signed         SMALLINT,

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_contracts_player ON contracts(player_id);
CREATE INDEX idx_contracts_team ON contracts(team_abbr);


-- -----------------------------------------------------------------------------
-- TRADES
-- Source: nflreadpy load_trades()
-- Available since 2010 from PFR.
-- One row per asset in each trade (picks and players).
-- -----------------------------------------------------------------------------
CREATE TABLE trades (
    id                  SERIAL PRIMARY KEY,
    trade_id            INTEGER NOT NULL,       -- groups rows of same trade
    season              SMALLINT NOT NULL,
    trade_date          DATE,

    gave_team_abbr      VARCHAR(5) NOT NULL,
    received_team_abbr  VARCHAR(5) NOT NULL,

    -- If a player was traded
    player_id           INTEGER REFERENCES players(id),
    player_name         VARCHAR(100),

    -- If a pick was traded
    pick_season         SMALLINT,
    pick_round          SMALLINT,
    pick_number         SMALLINT,

    asset_type          VARCHAR(10),            -- 'player' or 'pick'

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_trades_trade_id ON trades(trade_id);
CREATE INDEX idx_trades_season ON trades(season);
CREATE INDEX idx_trades_player ON trades(player_id) WHERE player_id IS NOT NULL;


-- =============================================================================
-- ESPN QBR (standalone — proprietary metric, different from nflverse EPA)
-- Source: nflreadpy load_espn_qbr()
-- =============================================================================
CREATE TABLE espn_qbr (
    id                  SERIAL PRIMARY KEY,
    player_id           INTEGER NOT NULL REFERENCES players(id),
    season              SMALLINT NOT NULL,
    week                SMALLINT NOT NULL,      -- 0 = season summary
    season_type         VARCHAR(5),

    qbr_total           NUMERIC(5,1),
    qbr_pass            NUMERIC(5,1),
    qbr_run             NUMERIC(5,1),
    qbr_penalty         NUMERIC(5,1),
    epa_total           NUMERIC(6,2),           -- ESPN's EPA calc
    points_added        NUMERIC(6,2),
    qb_plays            SMALLINT,

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE(player_id, season, week)
);

CREATE INDEX idx_espn_qbr_player ON espn_qbr(player_id);
CREATE INDEX idx_espn_qbr_season ON espn_qbr(season, week);


-- =============================================================================
-- HELPER VIEWS
-- Pre-built views for common query patterns. Makes LLM SQL generation easier.
-- =============================================================================

-- Denormalized view joining player game stats with player/game info.
-- This is the primary view Claude should query against.
CREATE VIEW player_game_stats_full AS
SELECT
    pgs.*,
    p.full_name AS player_name,
    p.position AS player_position,
    p.position_group AS player_position_group,
    g.game_id AS nflverse_game_id,
    g.game_date,
    g.game_day_of_week,
    g.home_team_abbr,
    g.away_team_abbr,
    g.home_score,
    g.away_score,
    g.spread_line,
    g.total_line,
    g.overtime,
    g.roof,
    g.surface,
    g.temperature_f,
    -- Computed: was this player home or away?
    CASE WHEN pgs.team_abbr = g.home_team_abbr THEN 'home' ELSE 'away' END AS home_away,
    -- Computed: did this player's team win?
    CASE
        WHEN pgs.team_abbr = g.home_team_abbr AND g.home_score > g.away_score THEN TRUE
        WHEN pgs.team_abbr = g.away_team_abbr AND g.away_score > g.home_score THEN TRUE
        WHEN g.home_score = g.away_score THEN NULL  -- tie
        ELSE FALSE
    END AS team_won
FROM player_game_stats pgs
JOIN players p ON pgs.player_id = p.id
JOIN games g ON pgs.game_id = g.id;


-- View for "player X with/without teammate Y on the field"
-- Join snap counts to determine who actually played in each game.
CREATE VIEW player_game_participation AS
SELECT
    sc.player_id,
    sc.game_id,
    sc.season,
    sc.week,
    p.full_name,
    p.position,
    dc.team_abbr,
    sc.offense_snaps,
    sc.defense_snaps,
    sc.special_teams_snaps,
    (sc.offense_snaps + sc.defense_snaps + sc.special_teams_snaps) AS total_snaps,
    CASE WHEN sc.offense_snaps > 0 OR sc.defense_snaps > 0 THEN TRUE ELSE FALSE END AS played
FROM snap_counts sc
JOIN players p ON sc.player_id = p.id
LEFT JOIN depth_charts dc ON sc.player_id = dc.player_id
    AND sc.season = dc.season AND sc.week = dc.week;


-- Computed team defense rankings per season from game scores.
-- Enables "vs top N defenses" queries without needing team_season_stats ingestion.
CREATE VIEW team_season_defense AS
SELECT
    team_abbr,
    season,
    COUNT(*) AS games_played,
    AVG(points_allowed)::numeric(5,1) AS avg_points_allowed,
    SUM(points_allowed)::integer AS total_points_allowed,
    RANK() OVER (PARTITION BY season ORDER BY AVG(points_allowed) ASC) AS def_rank
FROM (
    SELECT home_team_abbr AS team_abbr, season, away_score AS points_allowed
    FROM games WHERE season_type = 'REG' AND home_score IS NOT NULL
    UNION ALL
    SELECT away_team_abbr AS team_abbr, season, home_score AS points_allowed
    FROM games WHERE season_type = 'REG' AND home_score IS NOT NULL
) g
GROUP BY team_abbr, season;


-- =============================================================================
-- DATA FRESHNESS TRACKING
-- Track when each data source was last successfully ingested.
-- =============================================================================
CREATE TABLE data_sync_log (
    id                  SERIAL PRIMARY KEY,
    source_name         VARCHAR(50) NOT NULL,   -- "player_game_stats", "schedules", etc.
    data_source         VARCHAR(50),            -- "nflverse", "espn" — which adapter produced the data (added post-init)
    season              SMALLINT,
    last_synced_at      TIMESTAMPTZ NOT NULL,
    rows_upserted       INTEGER,
    status              VARCHAR(20) DEFAULT 'success',  -- success, error, partial
    error_message       TEXT,

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_sync_log_source ON data_sync_log(source_name, last_synced_at);


-- =============================================================================
-- QUERY CACHE
-- Cache query responses for server-side rendering and SEO.
-- Each unique question gets a URL slug and cached response JSON.
-- Stale entries (>7 days) are served then regenerated in the background.
-- =============================================================================
CREATE TABLE query_cache (
    id                  SERIAL PRIMARY KEY,
    slug                VARCHAR(200) NOT NULL UNIQUE,
    question            TEXT NOT NULL,
    question_normalized TEXT NOT NULL UNIQUE,    -- lowercase, trimmed, for dedup
    response_json       JSONB NOT NULL,          -- full QueryResponse payload
    hit_count           INTEGER NOT NULL DEFAULT 1,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_query_cache_slug ON query_cache(slug);
CREATE INDEX idx_query_cache_updated ON query_cache(updated_at);
CREATE INDEX idx_query_cache_hits ON query_cache(hit_count DESC);


-- =============================================================================
-- REBUILD ADDITIONS (2026): maximum-fidelity nflverse tables.
-- Generated by scripts/tools/generate_plays_ddl.py + generate_new_tables_ddl.py
-- against nflreadpy schemas. Column names are nflverse-native (no renames).
-- =============================================================================

CREATE TABLE IF NOT EXISTS rosters (
    season integer,
    team text,
    position text,
    depth_chart_position text,
    jersey_number integer,
    status text,
    full_name text,
    first_name text,
    last_name text,
    birth_date date,
    height double precision,
    weight integer,
    college text,
    gsis_id text,
    espn_id text,
    sportradar_id text,
    yahoo_id text,
    rotowire_id text,
    pff_id text,
    pfr_id text,
    fantasy_data_id text,
    sleeper_id text,
    years_exp integer,
    headshot_url text,
    ngs_position text,
    week integer,
    game_type text,
    status_description_abbr text,
    football_name text,
    esb_id text,
    gsis_it_id text,
    smart_id text,
    entry_year integer,
    rookie_year integer,
    draft_club text,
    draft_number integer
);
ALTER TABLE rosters ADD CONSTRAINT rosters_pkey PRIMARY KEY (gsis_id, season);

CREATE TABLE IF NOT EXISTS rosters_weekly (
    season integer,
    team text,
    position text,
    depth_chart_position text,
    jersey_number integer,
    status text,
    full_name text,
    first_name text,
    last_name text,
    birth_date date,
    height double precision,
    weight integer,
    college text,
    gsis_id text,
    espn_id text,
    sportradar_id text,
    yahoo_id text,
    rotowire_id text,
    pff_id text,
    pfr_id text,
    fantasy_data_id text,
    sleeper_id text,
    years_exp integer,
    headshot_url text,
    ngs_position text,
    week integer,
    game_type text,
    status_description_abbr text,
    football_name text,
    esb_id text,
    gsis_it_id text,
    smart_id text,
    entry_year integer,
    rookie_year integer,
    draft_club text,
    draft_number integer
);
ALTER TABLE rosters_weekly ADD CONSTRAINT rosters_weekly_pkey PRIMARY KEY (gsis_id, season, week, team);
CREATE INDEX IF NOT EXISTS rosters_weekly_team_season_week_idx ON rosters_weekly (team, season, week);

CREATE TABLE IF NOT EXISTS officials (
    game_id text,
    game_key text,
    official_name text,
    position text,
    jersey_number integer,
    official_id text,
    season integer,
    season_type text,
    week integer
);
ALTER TABLE officials ADD CONSTRAINT officials_pkey PRIMARY KEY (game_id, official_id);
CREATE INDEX IF NOT EXISTS officials_name_idx ON officials (official_name);

CREATE TABLE IF NOT EXISTS ftn_charting (
    ftn_game_id integer,
    nflverse_game_id text,
    season integer,
    week integer,
    ftn_play_id integer,
    nflverse_play_id integer,
    starting_hash text,
    qb_location text,
    n_offense_backfield integer,
    n_defense_box integer,
    is_no_huddle boolean,
    is_motion boolean,
    is_play_action boolean,
    is_screen_pass boolean,
    is_rpo boolean,
    is_trick_play boolean,
    is_qb_out_of_pocket boolean,
    is_interception_worthy boolean,
    is_throw_away boolean,
    read_thrown text,
    is_catchable_ball boolean,
    is_contested_ball boolean,
    is_created_reception boolean,
    is_drop boolean,
    is_qb_sneak boolean,
    n_blitzers integer,
    n_pass_rushers integer,
    is_qb_fault_sack boolean,
    date_pulled timestamptz
);
ALTER TABLE ftn_charting ADD CONSTRAINT ftn_charting_pkey PRIMARY KEY (nflverse_game_id, nflverse_play_id);

CREATE TABLE IF NOT EXISTS participation (
    nflverse_game_id text,
    old_game_id text,
    play_id double precision,
    possession_team text,
    offense_formation text,
    offense_personnel text,
    defenders_in_box integer,
    defense_personnel text,
    number_of_pass_rushers integer,
    players_on_play text,
    offense_players text,
    defense_players text,
    n_offense integer,
    n_defense integer,
    ngs_air_yards double precision,
    time_to_throw double precision,
    was_pressure boolean,
    route text,
    defense_man_zone_type text,
    defense_coverage_type text,
    offense_names text,
    defense_names text,
    offense_positions text,
    defense_positions text,
    offense_numbers text,
    defense_numbers text
);
ALTER TABLE participation ADD CONSTRAINT participation_pkey PRIMARY KEY (nflverse_game_id, play_id);

CREATE TABLE IF NOT EXISTS ff_opportunity (
    season text,
    posteam text,
    week double precision,
    game_id text,
    player_id text,
    full_name text,
    position text,
    pass_attempt double precision,
    rec_attempt double precision,
    rush_attempt double precision,
    pass_air_yards double precision,
    rec_air_yards double precision,
    pass_completions double precision,
    receptions double precision,
    pass_completions_exp double precision,
    receptions_exp double precision,
    pass_yards_gained double precision,
    rec_yards_gained double precision,
    rush_yards_gained double precision,
    pass_yards_gained_exp double precision,
    rec_yards_gained_exp double precision,
    rush_yards_gained_exp double precision,
    pass_touchdown double precision,
    rec_touchdown double precision,
    rush_touchdown double precision,
    pass_touchdown_exp double precision,
    rec_touchdown_exp double precision,
    rush_touchdown_exp double precision,
    pass_two_point_conv double precision,
    rec_two_point_conv double precision,
    rush_two_point_conv double precision,
    pass_two_point_conv_exp double precision,
    rec_two_point_conv_exp double precision,
    rush_two_point_conv_exp double precision,
    pass_first_down double precision,
    rec_first_down double precision,
    rush_first_down double precision,
    pass_first_down_exp double precision,
    rec_first_down_exp double precision,
    rush_first_down_exp double precision,
    pass_interception double precision,
    rec_interception double precision,
    pass_interception_exp double precision,
    rec_interception_exp double precision,
    rec_fumble_lost double precision,
    rush_fumble_lost double precision,
    pass_fantasy_points_exp double precision,
    rec_fantasy_points_exp double precision,
    rush_fantasy_points_exp double precision,
    pass_fantasy_points double precision,
    rec_fantasy_points double precision,
    rush_fantasy_points double precision,
    total_yards_gained double precision,
    total_yards_gained_exp double precision,
    total_touchdown double precision,
    total_touchdown_exp double precision,
    total_first_down double precision,
    total_first_down_exp double precision,
    total_fantasy_points double precision,
    total_fantasy_points_exp double precision,
    pass_completions_diff double precision,
    receptions_diff double precision,
    pass_yards_gained_diff double precision,
    rec_yards_gained_diff double precision,
    rush_yards_gained_diff double precision,
    pass_touchdown_diff double precision,
    rec_touchdown_diff double precision,
    rush_touchdown_diff double precision,
    pass_two_point_conv_diff double precision,
    rec_two_point_conv_diff double precision,
    rush_two_point_conv_diff double precision,
    pass_first_down_diff double precision,
    rec_first_down_diff double precision,
    rush_first_down_diff double precision,
    pass_interception_diff double precision,
    rec_interception_diff double precision,
    pass_fantasy_points_diff double precision,
    rec_fantasy_points_diff double precision,
    rush_fantasy_points_diff double precision,
    total_yards_gained_diff double precision,
    total_touchdown_diff double precision,
    total_first_down_diff double precision,
    total_fantasy_points_diff double precision,
    pass_attempt_team double precision,
    rec_attempt_team double precision,
    rush_attempt_team double precision,
    pass_air_yards_team double precision,
    rec_air_yards_team double precision,
    pass_completions_team double precision,
    receptions_team double precision,
    pass_completions_exp_team double precision,
    receptions_exp_team double precision,
    pass_yards_gained_team double precision,
    rec_yards_gained_team double precision,
    rush_yards_gained_team double precision,
    pass_yards_gained_exp_team double precision,
    rec_yards_gained_exp_team double precision,
    rush_yards_gained_exp_team double precision,
    pass_touchdown_team double precision,
    rec_touchdown_team double precision,
    rush_touchdown_team double precision,
    pass_touchdown_exp_team double precision,
    rec_touchdown_exp_team double precision,
    rush_touchdown_exp_team double precision,
    pass_two_point_conv_team double precision,
    rec_two_point_conv_team double precision,
    rush_two_point_conv_team double precision,
    pass_two_point_conv_exp_team double precision,
    rec_two_point_conv_exp_team double precision,
    rush_two_point_conv_exp_team double precision,
    pass_first_down_team double precision,
    rec_first_down_team double precision,
    rush_first_down_team double precision,
    pass_first_down_exp_team double precision,
    rec_first_down_exp_team double precision,
    rush_first_down_exp_team double precision,
    pass_interception_team double precision,
    rec_interception_team double precision,
    pass_interception_exp_team double precision,
    rec_interception_exp_team double precision,
    rec_fumble_lost_team double precision,
    rush_fumble_lost_team double precision,
    pass_fantasy_points_exp_team double precision,
    rec_fantasy_points_exp_team double precision,
    rush_fantasy_points_exp_team double precision,
    pass_fantasy_points_team double precision,
    rec_fantasy_points_team double precision,
    rush_fantasy_points_team double precision,
    pass_completions_diff_team double precision,
    receptions_diff_team double precision,
    pass_yards_gained_diff_team double precision,
    rec_yards_gained_diff_team double precision,
    rush_yards_gained_diff_team double precision,
    pass_touchdown_diff_team double precision,
    rec_touchdown_diff_team double precision,
    rush_touchdown_diff_team double precision,
    pass_two_point_conv_diff_team double precision,
    rec_two_point_conv_diff_team double precision,
    rush_two_point_conv_diff_team double precision,
    pass_first_down_diff_team double precision,
    rec_first_down_diff_team double precision,
    rush_first_down_diff_team double precision,
    pass_interception_diff_team double precision,
    rec_interception_diff_team double precision,
    pass_fantasy_points_diff_team double precision,
    rec_fantasy_points_diff_team double precision,
    rush_fantasy_points_diff_team double precision,
    total_yards_gained_team double precision,
    total_yards_gained_exp_team double precision,
    total_yards_gained_diff_team double precision,
    total_touchdown_team double precision,
    total_touchdown_exp_team double precision,
    total_touchdown_diff_team double precision,
    total_first_down_team double precision,
    total_first_down_exp_team double precision,
    total_first_down_diff_team double precision,
    total_fantasy_points_team double precision,
    total_fantasy_points_exp_team double precision,
    total_fantasy_points_diff_team double precision
);
ALTER TABLE ff_opportunity ADD CONSTRAINT ff_opportunity_pkey PRIMARY KEY (player_id, season, week);

CREATE TABLE IF NOT EXISTS team_game_stats (
    season integer,
    week integer,
    team text,
    season_type text,
    opponent_team text,
    game_id text,
    completions integer,
    attempts integer,
    passing_yards integer,
    passing_tds integer,
    passing_interceptions integer,
    sacks_suffered integer,
    sack_yards_lost integer,
    sack_fumbles integer,
    sack_fumbles_lost integer,
    passing_air_yards integer,
    passing_yards_after_catch integer,
    passing_first_downs integer,
    passing_epa double precision,
    passing_cpoe double precision,
    passing_2pt_conversions integer,
    carries integer,
    rushing_yards integer,
    rushing_tds integer,
    rushing_fumbles integer,
    rushing_fumbles_lost integer,
    rushing_first_downs integer,
    rushing_epa double precision,
    rushing_2pt_conversions integer,
    receptions integer,
    targets integer,
    receiving_yards integer,
    receiving_tds integer,
    receiving_fumbles integer,
    receiving_fumbles_lost integer,
    receiving_air_yards integer,
    receiving_yards_after_catch integer,
    receiving_first_downs integer,
    receiving_epa double precision,
    receiving_2pt_conversions integer,
    special_teams_tds integer,
    def_tackles_solo integer,
    def_tackles_with_assist integer,
    def_tackle_assists integer,
    def_tackles_for_loss integer,
    def_tackles_for_loss_yards integer,
    def_fumbles_forced integer,
    def_sacks double precision,
    def_sack_yards double precision,
    def_qb_hits integer,
    def_interceptions integer,
    def_interception_yards integer,
    def_pass_defended integer,
    def_tds integer,
    def_fumbles integer,
    def_safeties integer,
    misc_yards integer,
    fumble_recovery_own integer,
    fumble_recovery_yards_own integer,
    fumble_recovery_opp integer,
    fumble_recovery_yards_opp integer,
    fumble_recovery_tds integer,
    penalties integer,
    penalty_yards integer,
    timeouts integer,
    punt_returns integer,
    punt_return_yards integer,
    kickoff_returns integer,
    kickoff_return_yards integer,
    fg_made integer,
    fg_att integer,
    fg_missed integer,
    fg_blocked integer,
    fg_long integer,
    fg_pct double precision,
    fg_made_0_19 integer,
    fg_made_20_29 integer,
    fg_made_30_39 integer,
    fg_made_40_49 integer,
    fg_made_50_59 integer,
    fg_made_60_ integer,
    fg_missed_0_19 integer,
    fg_missed_20_29 integer,
    fg_missed_30_39 integer,
    fg_missed_40_49 integer,
    fg_missed_50_59 integer,
    fg_missed_60_ integer,
    fg_made_list text,
    fg_missed_list text,
    fg_blocked_list text,
    fg_made_distance integer,
    fg_missed_distance integer,
    fg_blocked_distance integer,
    pat_made integer,
    pat_att integer,
    pat_missed integer,
    pat_blocked integer,
    pat_pct double precision,
    gwfg_made integer,
    gwfg_att integer,
    gwfg_missed integer,
    gwfg_blocked integer,
    gwfg_distance integer
);
ALTER TABLE team_game_stats ADD CONSTRAINT team_game_stats_pkey PRIMARY KEY (team, season, week);

CREATE TABLE IF NOT EXISTS team_season_stats (
    season integer,
    team text,
    season_type text,
    games integer,
    completions integer,
    attempts integer,
    passing_yards integer,
    passing_tds integer,
    passing_interceptions integer,
    sacks_suffered integer,
    sack_yards_lost integer,
    sack_fumbles integer,
    sack_fumbles_lost integer,
    passing_air_yards integer,
    passing_yards_after_catch integer,
    passing_first_downs integer,
    passing_epa double precision,
    passing_cpoe double precision,
    passing_2pt_conversions integer,
    carries integer,
    rushing_yards integer,
    rushing_tds integer,
    rushing_fumbles integer,
    rushing_fumbles_lost integer,
    rushing_first_downs integer,
    rushing_epa double precision,
    rushing_2pt_conversions integer,
    receptions integer,
    targets integer,
    receiving_yards integer,
    receiving_tds integer,
    receiving_fumbles integer,
    receiving_fumbles_lost integer,
    receiving_air_yards integer,
    receiving_yards_after_catch integer,
    receiving_first_downs integer,
    receiving_epa double precision,
    receiving_2pt_conversions integer,
    special_teams_tds integer,
    def_tackles_solo integer,
    def_tackles_with_assist integer,
    def_tackle_assists integer,
    def_tackles_for_loss integer,
    def_tackles_for_loss_yards integer,
    def_fumbles_forced integer,
    def_sacks double precision,
    def_sack_yards double precision,
    def_qb_hits integer,
    def_interceptions integer,
    def_interception_yards integer,
    def_pass_defended integer,
    def_tds integer,
    def_fumbles integer,
    def_safeties integer,
    misc_yards integer,
    fumble_recovery_own integer,
    fumble_recovery_yards_own integer,
    fumble_recovery_opp integer,
    fumble_recovery_yards_opp integer,
    fumble_recovery_tds integer,
    penalties integer,
    penalty_yards integer,
    timeouts integer,
    punt_returns integer,
    punt_return_yards integer,
    kickoff_returns integer,
    kickoff_return_yards integer,
    fg_made integer,
    fg_att integer,
    fg_missed integer,
    fg_blocked integer,
    fg_long integer,
    fg_pct double precision,
    fg_made_0_19 integer,
    fg_made_20_29 integer,
    fg_made_30_39 integer,
    fg_made_40_49 integer,
    fg_made_50_59 integer,
    fg_made_60_ integer,
    fg_missed_0_19 integer,
    fg_missed_20_29 integer,
    fg_missed_30_39 integer,
    fg_missed_40_49 integer,
    fg_missed_50_59 integer,
    fg_missed_60_ integer,
    fg_made_list text,
    fg_missed_list text,
    fg_blocked_list text,
    fg_made_distance integer,
    fg_missed_distance integer,
    fg_blocked_distance integer,
    pat_made integer,
    pat_att integer,
    pat_missed integer,
    pat_blocked integer,
    pat_pct double precision,
    gwfg_made integer,
    gwfg_att integer,
    gwfg_missed integer,
    gwfg_blocked integer,
    gwfg_distance_list text
);
ALTER TABLE team_season_stats ADD CONSTRAINT team_season_stats_pkey PRIMARY KEY (team, season);
CREATE TABLE IF NOT EXISTS plays (
    play_id double precision,
    game_id text,
    old_game_id text,
    home_team text,
    away_team text,
    season_type text,
    week integer,
    posteam text,
    posteam_type text,
    defteam text,
    side_of_field text,
    yardline_100 double precision,
    game_date text,
    quarter_seconds_remaining double precision,
    half_seconds_remaining double precision,
    game_seconds_remaining double precision,
    game_half text,
    quarter_end double precision,
    drive double precision,
    sp double precision,
    qtr double precision,
    down double precision,
    goal_to_go integer,
    time text,
    yrdln text,
    ydstogo double precision,
    ydsnet double precision,
    "desc" text,
    play_type text,
    yards_gained double precision,
    shotgun double precision,
    no_huddle double precision,
    qb_dropback double precision,
    qb_kneel double precision,
    qb_spike double precision,
    qb_scramble double precision,
    pass_length text,
    pass_location text,
    air_yards double precision,
    yards_after_catch double precision,
    run_location text,
    run_gap text,
    field_goal_result text,
    kick_distance double precision,
    extra_point_result text,
    two_point_conv_result text,
    home_timeouts_remaining double precision,
    away_timeouts_remaining double precision,
    timeout double precision,
    timeout_team text,
    td_team text,
    td_player_name text,
    td_player_id text,
    posteam_timeouts_remaining double precision,
    defteam_timeouts_remaining double precision,
    total_home_score double precision,
    total_away_score double precision,
    posteam_score double precision,
    defteam_score double precision,
    score_differential double precision,
    posteam_score_post double precision,
    defteam_score_post double precision,
    score_differential_post double precision,
    no_score_prob double precision,
    opp_fg_prob double precision,
    opp_safety_prob double precision,
    opp_td_prob double precision,
    fg_prob double precision,
    safety_prob double precision,
    td_prob double precision,
    extra_point_prob double precision,
    two_point_conversion_prob double precision,
    ep double precision,
    epa double precision,
    total_home_epa double precision,
    total_away_epa double precision,
    total_home_rush_epa double precision,
    total_away_rush_epa double precision,
    total_home_pass_epa double precision,
    total_away_pass_epa double precision,
    air_epa double precision,
    yac_epa double precision,
    comp_air_epa double precision,
    comp_yac_epa double precision,
    total_home_comp_air_epa double precision,
    total_away_comp_air_epa double precision,
    total_home_comp_yac_epa double precision,
    total_away_comp_yac_epa double precision,
    total_home_raw_air_epa double precision,
    total_away_raw_air_epa double precision,
    total_home_raw_yac_epa double precision,
    total_away_raw_yac_epa double precision,
    wp double precision,
    def_wp double precision,
    home_wp double precision,
    away_wp double precision,
    wpa double precision,
    vegas_wpa double precision,
    vegas_home_wpa double precision,
    home_wp_post double precision,
    away_wp_post double precision,
    vegas_wp double precision,
    vegas_home_wp double precision,
    total_home_rush_wpa double precision,
    total_away_rush_wpa double precision,
    total_home_pass_wpa double precision,
    total_away_pass_wpa double precision,
    air_wpa double precision,
    yac_wpa double precision,
    comp_air_wpa double precision,
    comp_yac_wpa double precision,
    total_home_comp_air_wpa double precision,
    total_away_comp_air_wpa double precision,
    total_home_comp_yac_wpa double precision,
    total_away_comp_yac_wpa double precision,
    total_home_raw_air_wpa double precision,
    total_away_raw_air_wpa double precision,
    total_home_raw_yac_wpa double precision,
    total_away_raw_yac_wpa double precision,
    punt_blocked double precision,
    first_down_rush double precision,
    first_down_pass double precision,
    first_down_penalty double precision,
    third_down_converted double precision,
    third_down_failed double precision,
    fourth_down_converted double precision,
    fourth_down_failed double precision,
    incomplete_pass double precision,
    touchback double precision,
    interception double precision,
    punt_inside_twenty double precision,
    punt_in_endzone double precision,
    punt_out_of_bounds double precision,
    punt_downed double precision,
    punt_fair_catch double precision,
    kickoff_inside_twenty double precision,
    kickoff_in_endzone double precision,
    kickoff_out_of_bounds double precision,
    kickoff_downed double precision,
    kickoff_fair_catch double precision,
    fumble_forced double precision,
    fumble_not_forced double precision,
    fumble_out_of_bounds double precision,
    solo_tackle double precision,
    safety double precision,
    penalty double precision,
    tackled_for_loss double precision,
    fumble_lost double precision,
    own_kickoff_recovery double precision,
    own_kickoff_recovery_td double precision,
    qb_hit double precision,
    rush_attempt double precision,
    pass_attempt double precision,
    sack double precision,
    touchdown double precision,
    pass_touchdown double precision,
    rush_touchdown double precision,
    return_touchdown double precision,
    extra_point_attempt double precision,
    two_point_attempt double precision,
    field_goal_attempt double precision,
    kickoff_attempt double precision,
    punt_attempt double precision,
    fumble double precision,
    complete_pass double precision,
    assist_tackle double precision,
    lateral_reception double precision,
    lateral_rush double precision,
    lateral_return double precision,
    lateral_recovery double precision,
    passer_player_id text,
    passer_player_name text,
    passing_yards double precision,
    receiver_player_id text,
    receiver_player_name text,
    receiving_yards double precision,
    rusher_player_id text,
    rusher_player_name text,
    rushing_yards double precision,
    lateral_receiver_player_id text,
    lateral_receiver_player_name text,
    lateral_receiving_yards double precision,
    lateral_rusher_player_id text,
    lateral_rusher_player_name text,
    lateral_rushing_yards double precision,
    lateral_sack_player_id text,
    lateral_sack_player_name text,
    interception_player_id text,
    interception_player_name text,
    lateral_interception_player_id text,
    lateral_interception_player_name text,
    punt_returner_player_id text,
    punt_returner_player_name text,
    lateral_punt_returner_player_id text,
    lateral_punt_returner_player_name text,
    kickoff_returner_player_name text,
    kickoff_returner_player_id text,
    lateral_kickoff_returner_player_id text,
    lateral_kickoff_returner_player_name text,
    punter_player_id text,
    punter_player_name text,
    kicker_player_name text,
    kicker_player_id text,
    own_kickoff_recovery_player_id text,
    own_kickoff_recovery_player_name text,
    blocked_player_id text,
    blocked_player_name text,
    tackle_for_loss_1_player_id text,
    tackle_for_loss_1_player_name text,
    tackle_for_loss_2_player_id text,
    tackle_for_loss_2_player_name text,
    qb_hit_1_player_id text,
    qb_hit_1_player_name text,
    qb_hit_2_player_id text,
    qb_hit_2_player_name text,
    forced_fumble_player_1_team text,
    forced_fumble_player_1_player_id text,
    forced_fumble_player_1_player_name text,
    forced_fumble_player_2_team text,
    forced_fumble_player_2_player_id text,
    forced_fumble_player_2_player_name text,
    solo_tackle_1_team text,
    solo_tackle_2_team text,
    solo_tackle_1_player_id text,
    solo_tackle_2_player_id text,
    solo_tackle_1_player_name text,
    solo_tackle_2_player_name text,
    assist_tackle_1_player_id text,
    assist_tackle_1_player_name text,
    assist_tackle_1_team text,
    assist_tackle_2_player_id text,
    assist_tackle_2_player_name text,
    assist_tackle_2_team text,
    assist_tackle_3_player_id text,
    assist_tackle_3_player_name text,
    assist_tackle_3_team text,
    assist_tackle_4_player_id text,
    assist_tackle_4_player_name text,
    assist_tackle_4_team text,
    tackle_with_assist double precision,
    tackle_with_assist_1_player_id text,
    tackle_with_assist_1_player_name text,
    tackle_with_assist_1_team text,
    tackle_with_assist_2_player_id text,
    tackle_with_assist_2_player_name text,
    tackle_with_assist_2_team text,
    pass_defense_1_player_id text,
    pass_defense_1_player_name text,
    pass_defense_2_player_id text,
    pass_defense_2_player_name text,
    fumbled_1_team text,
    fumbled_1_player_id text,
    fumbled_1_player_name text,
    fumbled_2_player_id text,
    fumbled_2_player_name text,
    fumbled_2_team text,
    fumble_recovery_1_team text,
    fumble_recovery_1_yards double precision,
    fumble_recovery_1_player_id text,
    fumble_recovery_1_player_name text,
    fumble_recovery_2_team text,
    fumble_recovery_2_yards double precision,
    fumble_recovery_2_player_id text,
    fumble_recovery_2_player_name text,
    sack_player_id text,
    sack_player_name text,
    half_sack_1_player_id text,
    half_sack_1_player_name text,
    half_sack_2_player_id text,
    half_sack_2_player_name text,
    return_team text,
    return_yards double precision,
    penalty_team text,
    penalty_player_id text,
    penalty_player_name text,
    penalty_yards double precision,
    replay_or_challenge double precision,
    replay_or_challenge_result text,
    penalty_type text,
    defensive_two_point_attempt double precision,
    defensive_two_point_conv double precision,
    defensive_extra_point_attempt double precision,
    defensive_extra_point_conv double precision,
    safety_player_name text,
    safety_player_id text,
    season integer,
    cp double precision,
    cpoe double precision,
    series double precision,
    series_success double precision,
    series_result text,
    order_sequence double precision,
    start_time text,
    time_of_day text,
    stadium text,
    weather text,
    nfl_api_id text,
    play_clock text,
    play_deleted double precision,
    play_type_nfl text,
    special_teams_play double precision,
    st_play_type text,
    end_clock_time text,
    end_yard_line text,
    fixed_drive double precision,
    fixed_drive_result text,
    drive_real_start_time text,
    drive_play_count double precision,
    drive_time_of_possession text,
    drive_first_downs double precision,
    drive_inside20 double precision,
    drive_ended_with_score double precision,
    drive_quarter_start double precision,
    drive_quarter_end double precision,
    drive_yards_penalized double precision,
    drive_start_transition text,
    drive_end_transition text,
    drive_game_clock_start text,
    drive_game_clock_end text,
    drive_start_yard_line text,
    drive_end_yard_line text,
    drive_play_id_started double precision,
    drive_play_id_ended double precision,
    away_score integer,
    home_score integer,
    location text,
    result integer,
    total integer,
    spread_line double precision,
    total_line double precision,
    div_game integer,
    roof text,
    surface text,
    temp integer,
    wind integer,
    home_coach text,
    away_coach text,
    stadium_id text,
    game_stadium text,
    aborted_play double precision,
    success double precision,
    passer text,
    passer_jersey_number integer,
    rusher text,
    rusher_jersey_number integer,
    receiver text,
    receiver_jersey_number integer,
    pass double precision,
    rush double precision,
    first_down double precision,
    special double precision,
    play double precision,
    passer_id text,
    rusher_id text,
    receiver_id text,
    name text,
    jersey_number integer,
    id text,
    fantasy_player_name text,
    fantasy_player_id text,
    fantasy text,
    fantasy_id text,
    out_of_bounds double precision,
    home_opening_kickoff double precision,
    qb_epa double precision,
    xyac_epa double precision,
    xyac_mean_yardage double precision,
    xyac_median_yardage integer,
    xyac_success double precision,
    xyac_fd double precision,
    xpass double precision,
    pass_oe double precision
);

ALTER TABLE plays ADD CONSTRAINT plays_pkey PRIMARY KEY (game_id, play_id);

-- Indexes
CREATE INDEX IF NOT EXISTS plays_season_week_idx ON plays (season, week);
CREATE INDEX IF NOT EXISTS plays_posteam_season_idx ON plays (posteam, season);
CREATE INDEX IF NOT EXISTS plays_defteam_season_idx ON plays (defteam, season);
CREATE INDEX IF NOT EXISTS plays_passer_idx ON plays (passer_player_id) WHERE passer_player_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS plays_rusher_idx ON plays (rusher_player_id) WHERE rusher_player_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS plays_receiver_idx ON plays (receiver_player_id) WHERE receiver_player_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS plays_play_type_down_idx ON plays (play_type, down);
CREATE INDEX IF NOT EXISTS plays_passer_epa_idx ON plays (passer_player_id, season) WHERE epa IS NOT NULL AND passer_player_id IS NOT NULL;
