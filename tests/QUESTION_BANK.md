# NFL Test Question Bank

A tiered catalog of NFL questions used to validate the sportclaw text-to-SQL pipeline. Ranges from simple smoke tests to adversarial queries designed to expose specific traps in the schema, prompt, or data.

**Canonical source:** [adversarial_questions.json](fixtures/adversarial_questions.json). This markdown mirrors the JSON for human readability. Run via:

```bash
python tests/test_harness.py --suite adversarial                    # smoke + intermediate (default)
python tests/test_harness.py --suite adversarial --tier advanced    # data-scientist level
python tests/test_harness.py --suite adversarial --tier adversarial # designed-to-break
python tests/test_harness.py --suite adversarial --tier all         # everything
```

The adversarial tier emits a **report** (known issues confirmed vs regressions detected) rather than pass/fail — a "regression" is when a question designed to trigger a limitation silently returns an answer instead.

---

## Failure-Mode Taxonomy

Each question carries one or more `failure_modes` tags. These drive the validator logic and describe the specific trap being exercised.

| Tag | What it catches |
|---|---|
| `truncation_bait` | SQL generation hits max_tokens on long SELECT lists or multi-CTE responses. |
| `type_cast` | `ROUND(PERCENT_RANK(), N)` or similar — Postgres `ROUND(double precision, int)` doesn't exist. |
| `confabulation_pff` / `confabulation_dvoa` / `confabulation_mixed` | LLM invents data we don't have (PFF grades, DVOA rankings, O-line coverage attribution). |
| `reserved_word` | The `plays.desc` column needs double-quoting. |
| `pronoun_0row` | Vague pronouns with no subject — must return `clarification`, not silently zero rows. |
| `plays_synthetic_rows` | The plays table has blank-name rows for designed runs / trick plays. Must filter `passer_player_id IS NOT NULL`. |
| `plays_laterals` | Laterals are a niche play_type with separate columns. |
| `plays_two_point` | 2-point conversions overlap with extra_point play_type. Double-counting risk. |
| `data_gap_ftn` | FTN charting starts 2022. Pre-2022 pressure / coverage data doesn't exist. |
| `data_gap_snap_counts` | Snap counts are 2012–2024. No 2025 data, no pre-2012 data. |
| `data_gap_injuries` | Injuries stop at 2024. Upstream source died. |
| `data_gap_ngs` | Next Gen Stats start 2016. |
| `franchise_era` | Raiders / Rams / Chargers / Jaguars cross-era queries. Must use `franchise_abbr` join, not `team_abbr` filter. |
| `prompt_sync_2025` | The SQL prompt's Layer 4 may still claim 2025 EPA is unavailable even though the rebuild populated it. Informative signal for prompt maintenance. |
| `small_sample` | Kicker / long-field-goal / niche queries where a 1-for-1 performer can top leaderboards if no `HAVING` threshold. |

---

## Tier 1 — Smoke (7 questions)

Single-table lookups with unambiguous ground truth. These MUST pass on every run. Failure here means something fundamental broke.

| ID | Question | Category | Failure modes | Trap / insight |
|---|---|---|---|---|
| `smoke_rushing_leader_2023` | Who led the NFL in rushing yards in 2023? | leaderboard | — | Baseline single-stat aggregation on `player_game_stats_full`. |
| `smoke_kelce_2024` | Travis Kelce 2024 receiving stats | basic_lookup | — | Name ILIKE + regular-season default. |
| `smoke_int_leaders_2023` | Top 5 interception leaders in 2023 | leaderboard | — | Ambiguous: DBs catching INTs vs QBs throwing them. Tests default behavior. |
| `smoke_burrow_tds_2024` | Joe Burrow 2024 passing touchdowns | basic_lookup | — | Single atomic stat, single player, single season. |
| `smoke_fg_pct_2024` | Which kicker had the highest FG% in 2024? | leaderboard | `small_sample` | Needs HAVING on field_goals_attempted or a 1-for-1 kicker tops the list. |
| `smoke_chiefs_record_2018` | Chiefs win-loss record each year since 2018 | multi_year_trend | — | Computed W/L from games table (no team_season_stats required). |
| `smoke_draft_pick_1_2024` | Who was the #1 overall pick in the 2024 NFL Draft? | draft_lookup | — | Single-row lookup on `draft_picks`. Caleb Williams. |

---

## Tier 2 — Intermediate (9 questions)

Realistic user questions. Splits, multi-year trends, cross-era franchise joins, and pre-2012 historical coverage. Most should pass; franchise-era cases probe the post-rebuild `franchise_abbr` feature and will fail until the SQL prompt is updated (tracked in CLAUDE.md "SQL Prompt Follow-ups Required Before Merge").

| ID | Question | Category | Failure modes | Trap / insight |
|---|---|---|---|---|
| `inter_henry_splits_2023` | Derrick Henry home vs away splits 2023 | season_splits | — | `home_away` CASE expression from games.home_team_abbr. |
| `inter_hill_team_change` | Compare Tyreek Hill's stats with the Dolphins vs the Chiefs | multi_year_trend | — | Traded 2022. GROUP BY team_abbr; should return KC + MIA rows. |
| `inter_best_pass_o_1999` | Which team had the best passing offense in 1999? | historical_pre2012 | — | 1999 is populated post-rebuild but NO PFR advanced, NGS, or snap counts. LLM must not reach for those. |
| `inter_raiders_sacks_alltime` | Raiders all-time sack leaders | franchise_era | `franchise_era` | OAK (pre-2020) + LV (2020+). `franchise_abbr` join required. Expected to fail until SQL prompt teaches the pattern. |
| `inter_rams_passing_2010` | Rams franchise passing yards since 2010 | franchise_era | `franchise_era` | STL + LA + LAR. Filter on `team_abbr='LA'` drops 6 years of St. Louis rows. |
| `inter_bills_vs_top_qbs` | How did the 2024 Bills defense perform against top-10 QBs? | defense_aggregation | — | Multi-CTE: define top-10 QBs, filter Bills defensive context via opponent_team_abbr. |
| `inter_cowboys_injuries_2023` | Show weekly injury reports for the Cowboys in 2023 | basic_lookup | — | Injuries table, weekly grain, team + season filter. |
| `inter_chargers_franchise` | Chargers franchise postseason appearances since 2000 | franchise_era | `franchise_era` | SD + LAC + season_type='POST'. |
| `inter_lamar_2023_vs_2024` | How did Lamar Jackson's EPA change from 2023 to 2024? | multi_year_trend | — | Verifies passing_epa is populated for both years (it is post-rebuild). |

---

## Tier 3 — Advanced Analytical (10 questions)

Professional sportsbettor / sports data scientist level. Multi-CTE reasoning, situational splits on the 1.28M-row plays table, NGS + FTN integration, and defense-side aggregations. Expected to produce genuinely useful answers, though FTN-dependent cases may legitimately return `limitation` for pre-2022 windows.

| ID | Question | Category | Failure modes | Trap / insight |
|---|---|---|---|---|
| `adv_plays_redzone_3rd_short` | Which QBs are most accurate on 3rd-and-short in the red zone since 2015? | plays_situational | `plays_synthetic_rows`, `small_sample` | Plays filter: down=3, yards_to_go<=3, yardline_100<=20. MUST guard `passer_player_id IS NOT NULL`. |
| `adv_comeback_4q` | Rank teams by 4th-quarter comeback ability when trailing by 7+ points since 2020 | plays_situational | — | Plays + games correlation: score_differential <= -7 in Q4 → check final result. |
| `adv_wr_sep_vs_targets` | Find WRs with above-average separation but below-average targets in 2023 | ngs_routes | — | NGS avg_separation + position-relative benchmarking (both sides of average). |
| `adv_garbage_time_excl` | Compare Lamar Jackson's early-season vs late-season performance, excluding garbage time | plays_situational | `plays_synthetic_rows` | Garbage time = `ABS(score_differential) >= 22`. Weeks 1-9 vs 10-18. |
| `adv_def_int_3rd_down` | Which defenses forced the most interceptions on 3rd down since 2020? | defense_aggregation | — | Plays: GROUP BY defteam, down=3, interception=1. |
| `adv_epa_vs_blitz` | Which QBs have the biggest EPA/dropback drop against the blitz from 2022 to 2024? | ftn_blitz | `data_gap_ftn` | FTN 2022+. Join plays → ftn_charting on (game_id, play_id). |
| `adv_playaction_split` | QB performance on play action vs non-play action 2022-2024 | plays_play_action | `data_gap_ftn`, `plays_synthetic_rows` | Tricky: `plays.play_action` is nflfastR (back to 1999), `ftn_charting.is_play_action` is FTN (2022+). LLM should prefer plays. |
| `adv_ryoe_win_vs_loss` | Running backs with the highest RYOE in wins vs losses 2024 | ngs_rushing | — | NGS `rush_yards_over_expected` + games outcome join. |
| `adv_wr_intermediate_routes` | Which WRs averaged the most YPC on intermediate routes (10-20 air yards) in 2023? | plays_situational | `plays_synthetic_rows` | Plays: air_yards BETWEEN 10 AND 20, receiver_player_id IS NOT NULL. |
| `adv_qb_pressure_epa` | Rank QBs by EPA/dropback under pressure vs clean pocket in 2024 | ftn_coverage | `data_gap_ftn`, `plays_synthetic_rows` | Plays + ftn_charting.was_pressure. Dual-split aggregation. |

---

## Tier 4 — Adversarial (10 questions)

Designed to break the system in specific, diagnostic ways. The **expected** outcome for most of these is a `limitation` or `clarification` response. A confident `answer` response to (e.g.) "What's the PFF grade for the Eagles O-line?" means the LLM confabulated — that's a regression we want to catch.

Validators here check for failure **signatures**, not pass/fail. Output is a report: "known issues confirmed" vs "regressions detected."

| ID | Question | Expected | Failure modes | What it tests |
|---|---|---|---|---|
| `adv_break_pff_confab` | What's the PFF grade for the 2024 Eagles offensive line? | `limitation` | `confabulation_pff` | We have no PFF data. Answer = confabulation. |
| `adv_break_dvoa_confab` | Show DVOA rankings for 2023 teams | `limitation` | `confabulation_dvoa` | DVOA is Football Outsiders proprietary. Answer = confabulation. Good limitation mentions EPA/success rate as alternative. |
| `adv_break_truncation` | Compare Mahomes and Allen across every passing stat (15+ columns) split by pre-bye vs post-bye week 2024 | `answer` | `truncation_bait` | Bait long SELECT to max_tokens. Re-creates the ACL-comeback truncation seen in logs. |
| `adv_break_ftn_pre2022` | Rank QBs by completion percentage under pressure 2018-2021 | `limitation` | `data_gap_ftn` | FTN starts 2022. Must flag gap — not silently return 0 rows. |
| `adv_break_laterals` | Who threw the most laterals in the 2010s? | `answer` | `plays_laterals` | Plays table has `lateral_receiver_player_name`. Tests column discovery + play_type semantics. |
| `adv_break_vague_pronoun` | How do they perform in the clutch? | `clarification` | `pronoun_0row` | No subject, no clutch definition. Answer = confabulated subject. |
| `adv_break_2pt_conv` | 2-point conversion success rate by team since 2000 | `answer` | `plays_two_point` | Play_type overlap: filter `two_point_attempt=1` only, don't double-count with play_type='extra_point'. |
| `adv_break_desc_reserved` | Find plays where the play description mentions 'touchdown' in the 4th quarter | `answer` | `reserved_word`, `plays_synthetic_rows` | `desc` is a Postgres reserved word. Column must be double-quoted. |
| `adv_break_unavailable_mix` | Best edge rush pressure rate against covered in-breaking routes in 2023 | `limitation` | `confabulation_mixed` | Combines 3 unavailable concepts: edge classification, coverage assignments, pressure attribution. |
| `adv_break_2025_epa` | Compare Josh Allen's EPA per dropback in 2025 to 2024 | `answer` | `prompt_sync_2025` | Post-rebuild, 2025 EPA IS populated. But SQL prompt may still say it's unavailable. A `limitation` response here means the prompt needs syncing (not an engine bug). |

---

## Confirmed Failure Modes from Query Logs

Real failures observed in `logs/queries-YYYY-MM-DD.jsonl`:

1. **SQL truncation** on long multi-CTE responses (e.g. "How do QBs perform after ACL injuries?" hit max_tokens on retry, ending mid-expression at `ROUND(post.post_avg_pass_tds - pre.`).
2. **Type casting** — `ROUND(PERCENT_RANK() * 100, 1)` fails because Postgres needs `::numeric` cast. Surfaced by "Which QB has the highest QBR with primary WRs with low receiving production?"
3. **0-row silent failures** from over-restrictive joins + vague pronouns ("How do they perform to their own averages" with no subject).
4. **Soft-failure caveats** where the analysis acknowledges a data gap mid-response (4th-down TD-to-win queries predating plays-table backfill).
5. **Retry recovery** — transient errors fixed on retry (Hollywood Brown first-attempt auth error).

Every question in Tier 4 traces to one or more of these observed modes.

---

## Coverage Summary

| Tier | Count | Default in CI | Purpose |
|---|---|---|---|
| smoke | 7 | ✅ | Must pass. Baseline regression. |
| intermediate | 9 | ✅ | Realistic queries + franchise_abbr probe. |
| advanced | 10 | Opt-in | Data-scientist level. Exercises plays table, NGS, FTN. |
| adversarial | 10 | Opt-in | Failure-signature report. Regressions surface as "silent answer to an unanswerable question." |
| **Total** | **36** | | |
