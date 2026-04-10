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
    team_abbr           VARCHAR(5) NOT NULL UNIQUE,  -- nflverse standard: KC, SF, LAR, etc.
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
-- TEAM SEASON STATS
-- Source: nflreadpy load_team_stats()
-- Aggregated team-level stats per season. For "best defense against the pass" queries.
-- -----------------------------------------------------------------------------
CREATE TABLE team_season_stats (
    id                  SERIAL PRIMARY KEY,
    team_abbr           VARCHAR(5) NOT NULL REFERENCES teams(team_abbr),
    season              SMALLINT NOT NULL,
    season_type         VARCHAR(5) NOT NULL DEFAULT 'REG',

    -- Offense
    off_plays                   INTEGER,
    off_yards                   INTEGER,
    off_passing_yards           INTEGER,
    off_rushing_yards           INTEGER,
    off_points_scored           INTEGER,
    off_touchdowns              INTEGER,
    off_turnovers               INTEGER,
    off_epa_per_play            NUMERIC(6,4),
    off_passing_epa_per_play    NUMERIC(6,4),
    off_rushing_epa_per_play    NUMERIC(6,4),
    off_success_rate            NUMERIC(5,4),

    -- Defense
    def_plays_faced             INTEGER,
    def_yards_allowed           INTEGER,
    def_passing_yards_allowed   INTEGER,
    def_rushing_yards_allowed   INTEGER,
    def_points_allowed          INTEGER,
    def_touchdowns_allowed      INTEGER,
    def_turnovers_forced        INTEGER,
    def_epa_per_play_allowed    NUMERIC(6,4),
    def_passing_epa_per_play_allowed  NUMERIC(6,4),
    def_rushing_epa_per_play_allowed  NUMERIC(6,4),
    def_success_rate_allowed    NUMERIC(5,4),

    -- Record
    wins                SMALLINT,
    losses              SMALLINT,
    ties                SMALLINT,

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE(team_abbr, season, season_type)
);

CREATE INDEX idx_team_season_stats_team ON team_season_stats(team_abbr);
CREATE INDEX idx_team_season_stats_season ON team_season_stats(season);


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


-- -----------------------------------------------------------------------------
-- TEAM GAME STATS
-- Source: Aggregated from player_game_stats or ESPN game summaries
-- Per-game team totals. Enables "how did the Chiefs defense play last week?"
-- Two rows per game: one for each team.
-- -----------------------------------------------------------------------------
CREATE TABLE team_game_stats (
    id                  SERIAL PRIMARY KEY,
    team_abbr           VARCHAR(5) NOT NULL REFERENCES teams(team_abbr),
    game_id             INTEGER NOT NULL REFERENCES games(id),
    season              SMALLINT NOT NULL,
    week                SMALLINT NOT NULL,

    -- Offense
    total_yards         SMALLINT,
    passing_yards       SMALLINT,
    rushing_yards       SMALLINT,
    points_scored       SMALLINT,
    turnovers           SMALLINT,
    first_downs         SMALLINT,
    third_down_conv     SMALLINT,
    third_down_att      SMALLINT,
    fourth_down_conv    SMALLINT,
    fourth_down_att     SMALLINT,
    penalties           SMALLINT,
    penalty_yards       SMALLINT,
    time_of_possession  INTERVAL,

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE(team_abbr, game_id)
);

CREATE INDEX idx_team_game_stats_team ON team_game_stats(team_abbr);
CREATE INDEX idx_team_game_stats_game ON team_game_stats(game_id);
CREATE INDEX idx_team_game_stats_season_week ON team_game_stats(season, week);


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
