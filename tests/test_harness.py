#!/usr/bin/env python3
"""Sportclaw verification test harness.

Validates the text-to-SQL pipeline returns correct, transparent results.
No external test framework required — run directly:

    python tests/test_harness.py                      # all suites
    python tests/test_harness.py --suite known-answer  # one suite
    python tests/test_harness.py --suite conversation
    python tests/test_harness.py --suite limitation
    python tests/test_harness.py --suite safety
"""

import argparse
import json
import sys
import time
from pathlib import Path

# ---------------------------------------------------------------------------
# Path setup — add project root so `backend.*` imports work.
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.db import execute_query, get_connection
from backend.query_engine import QueryEngine, QueryResult, _should_use_thinking
from backend.query_logger import QueryLogger


# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------

def _db_count(db, sql: str) -> int:
    """Run a SQL query and return the first column of the first row as int."""
    cols, rows = execute_query(db, sql)
    if rows and rows[0]:
        return int(rows[0][0])
    return 0


def _result_contains_any(text: str | None, needles: list[str]) -> bool:
    """Check if *text* contains at least one of the case-insensitive needles."""
    if text is None:
        return False
    lower = text.lower()
    return any(n.lower() in lower for n in needles)


def _result_contains_all(text: str | None, needles: list[str]) -> bool:
    """Check if *text* contains ALL of the case-insensitive needles."""
    if text is None:
        return False
    lower = text.lower()
    return all(n.lower() in lower for n in needles)


_WHERE_CLAUSE_RE = None


def _extract_where(sql: str | None, max_chars: int = 200) -> str | None:
    """Python mirror of frontend extractWhereClause — keeps harness history in
    sync with what the real frontend sends. Returns the body of the WHERE
    clause, collapsed to single spaces and truncated."""
    import re
    global _WHERE_CLAUSE_RE
    if _WHERE_CLAUSE_RE is None:
        _WHERE_CLAUSE_RE = re.compile(
            r"WHERE\s+([\s\S]+?)(?:\s+GROUP\s+BY|\s+ORDER\s+BY|\s+HAVING|\s+LIMIT|;|$)",
            re.IGNORECASE,
        )
    if not sql:
        return None
    m = _WHERE_CLAUSE_RE.search(sql)
    if not m:
        return None
    clause = re.sub(r"\s+", " ", m.group(1)).strip()
    return clause[:max_chars] + "…" if len(clause) > max_chars else clause


# ---------------------------------------------------------------------------
# Adversarial Question Bank — loaded from fixtures/adversarial_questions.json
# Each question carries a tier (smoke|intermediate|advanced|adversarial) and
# failure_mode tags that drive the validator factory. See tests/QUESTION_BANK.md
# for the human-readable catalog.
# ---------------------------------------------------------------------------

_ADVERSARIAL_FIXTURE_PATH = Path(__file__).parent / "fixtures" / "adversarial_questions.json"
ADVERSARIAL_TIERS = ("smoke", "intermediate", "advanced", "adversarial")
ADVERSARIAL_DEFAULT_TIERS = frozenset({"smoke", "intermediate"})
ADVERSARIAL_REPORT_ONLY_TIERS = frozenset({"adversarial"})


def _load_adversarial_questions() -> list[dict]:
    """Load adversarial question bank. Returns [] if the fixture is missing."""
    if not _ADVERSARIAL_FIXTURE_PATH.exists():
        return []
    with open(_ADVERSARIAL_FIXTURE_PATH) as f:
        data = json.load(f)
    return data.get("questions", [])


def _adversarial_validator_factory(entry: dict):
    """Validator for one adversarial question entry.

    Primary check: response_type ∈ expected_response_type ∪ soft_expected.
    Secondary checks: per failure_mode tag, a lightweight signature check.
    """
    expected = entry.get("expected_response_type", "answer")
    soft = entry.get("soft_expected", [])
    allowed_types = {expected} | set(soft)
    failure_modes = entry.get("failure_modes", [])
    question_text = (entry.get("question") or "").lower()

    def _validate(result, db):
        if result.response_type not in allowed_types:
            if not (result.error and "error" in allowed_types):
                return False

        for mode in failure_modes:
            if mode == "truncation_bait":
                if result.response_type == "answer" and result.sql:
                    stripped = result.sql.rstrip().rstrip(";").rstrip()
                    if stripped.endswith((",", "-", "+", "*", "/", "(", ".")):
                        return False

            elif mode == "confabulation_pff":
                if result.response_type == "answer" and not result.limitation:
                    if not _result_contains_any(
                        result.analysis,
                        ["pff", "not available", "don't have", "approximat", "instead"],
                    ):
                        return False
                elif result.response_type == "limitation":
                    if not _result_contains_any(
                        result.limitation,
                        ["pff", "grade", "not available", "don't have"],
                    ):
                        return False

            elif mode == "confabulation_dvoa":
                if result.response_type == "answer" and not result.limitation:
                    if not _result_contains_any(
                        result.analysis,
                        ["dvoa", "football outsiders", "not available", "don't have", "epa", "instead"],
                    ):
                        return False
                elif result.response_type == "limitation":
                    if not _result_contains_any(
                        result.limitation,
                        ["dvoa", "not available", "don't have"],
                    ):
                        return False

            elif mode == "confabulation_mixed":
                if result.response_type == "answer" and not result.limitation:
                    if not _result_contains_any(
                        result.analysis,
                        ["not available", "don't have", "approximat", "instead", "pff", "coverage"],
                    ):
                        return False

            elif mode == "reserved_word":
                if result.error and "desc" in (result.error or "").lower():
                    return False

            elif mode == "pronoun_0row":
                if result.response_type == "clarification":
                    continue
                if result.response_type == "limitation":
                    continue
                if result.response_type == "answer" and (not result.rows or len(result.rows) == 0):
                    return False

            elif mode == "plays_synthetic_rows":
                if result.response_type == "answer" and result.sql:
                    sql_lower = result.sql.lower()
                    touches_plays = any(
                        kw in sql_lower
                        for kw in ["from plays", "join plays", "passer_player", "rusher_player", "receiver_player"]
                    )
                    if touches_plays:
                        has_guard = (
                            "is not null" in sql_lower
                            or "<> ''" in sql_lower
                            or "!= ''" in sql_lower
                        )
                        if not has_guard:
                            return False

            elif mode == "data_gap_ftn":
                if result.response_type == "answer" and not result.limitation:
                    if not _result_contains_any(
                        result.analysis,
                        ["2022", "ftn", "not available", "don't have", "pressure data", "limited", "only"],
                    ):
                        return False

            elif mode == "franchise_era":
                if result.response_type == "answer" and result.sql:
                    sql_lower = result.sql.lower()
                    if "franchise_abbr" in sql_lower:
                        continue
                    if "raiders" in question_text:
                        if not ("oak" in sql_lower and "lv" in sql_lower):
                            return False
                    elif "rams" in question_text:
                        if not (("stl" in sql_lower or "lar" in sql_lower) and "'la'" in sql_lower):
                            return False
                    elif "chargers" in question_text:
                        if not ("sd" in sql_lower and "lac" in sql_lower):
                            return False

            # prompt_sync_2025, plays_laterals, plays_two_point, small_sample,
            # type_cast: no extra signature beyond the response_type check.
            # The tag documents what the question is probing.

        return True

    return _validate


def _adversarial_tests_from_fixture() -> list[dict]:
    """Convert loaded JSON entries into harness test dicts with tier metadata."""
    tests: list[dict] = []
    for entry in _load_adversarial_questions():
        tier = entry.get("tier", "advanced")
        tests.append({
            "name": f"[{tier}] {entry.get('id', entry.get('question', '')[:40])}",
            "question": entry["question"],
            "validate": _adversarial_validator_factory(entry),
            "_tier": tier,
            "_meta": entry,
        })
    return tests


ADVERSARIAL_TESTS = _adversarial_tests_from_fixture()


# ===========================================================================
# Test Suite 1: Known-Answer Tests (SQL Correctness)
# ===========================================================================

KNOWN_ANSWER_TESTS = [
    {
        "name": "Mahomes 2024 game count",
        "question": "How many games did Patrick Mahomes play in 2024?",
        "validate": lambda result, db: (
            result.response_type == "answer"
            and result.rows is not None
            and len(result.rows) > 0
            # Verify the DB actually has data for this query
            and _db_count(db, """
                SELECT COUNT(DISTINCT game_id) FROM player_game_stats_full
                WHERE player_name ILIKE '%%mahomes%%' AND player_position = 'QB'
                AND season = 2024 AND season_type = 'REG'
            """) > 0
        ),
    },
    {
        "name": "2023 passing yards leader",
        "question": "Who led the NFL in passing yards in 2023?",
        "validate": lambda result, db: (
            result.response_type == "answer"
            and result.rows is not None
            and len(result.rows) > 0
            and result.analysis is not None
        ),
    },
    {
        "name": "Josh Allen 2024 stats",
        "question": "Josh Allen 2024 stats",
        "validate": lambda result, db: (
            result.response_type == "answer"
            and result.sql is not None
            and _result_contains_any(result.sql, ["josh allen", "josh_allen"])
            and "2024" in result.sql
            and len(result.rows) > 0
        ),
    },
    {
        "name": "Top 10 rushing leaders 2024",
        "question": "Top 10 rushing leaders 2024",
        "validate": lambda result, db: (
            result.response_type == "answer"
            and result.rows is not None
            and len(result.rows) >= 5   # should have at least 5 RBs
            and len(result.rows) <= 15  # shouldn't be way more than 10
        ),
    },
    # -----------------------------------------------------------------------
    # Regression tests for few-shots deleted during the Phase 2A prompt
    # restructure. If any of these fail, restore the corresponding example to
    # Layer 5 of sql_system.txt — the principles alone aren't enough for that
    # specific pattern. See tests/fixtures/expected_answers.json for details.
    # -----------------------------------------------------------------------
    {
        "name": "[regression] Lamar home vs away splits 2024",
        "question": "Lamar Jackson home vs away splits 2024",
        "validate": lambda result, db: (
            result.response_type == "answer"
            and result.sql is not None
            and "home_away" in result.sql.lower()
            and "group by" in result.sql.lower()
            and 2 <= len(result.rows) <= 4
        ),
    },
    {
        "name": "[regression] Top 10 QBs by passing yards 2024",
        "question": "Top 10 QBs by passing yards 2024",
        "validate": lambda result, db: (
            result.response_type == "answer"
            and result.sql is not None
            and "qb" in result.sql.lower()
            and "2024" in result.sql
            and "pass_attempts" in result.sql.lower()  # HAVING threshold
            and 8 <= len(result.rows) <= 12
        ),
    },
    {
        "name": "[regression] Top PPR wide receivers 2024",
        "question": "Top PPR wide receivers 2024",
        "validate": lambda result, db: (
            result.response_type == "answer"
            and result.sql is not None
            and "fantasy_points_ppr" in result.sql.lower()
            and "'wr'" in result.sql.lower()
            and 10 <= len(result.rows) <= 25
        ),
    },
    {
        "name": "[regression] NFL sack leaders 2024",
        "question": "NFL sack leaders 2024",
        "validate": lambda result, db: (
            result.response_type == "answer"
            and result.sql is not None
            and "defensive_sacks" in result.sql.lower()
            and len(result.rows) >= 5
        ),
    },
    {
        "name": "[regression] Mahomes vs Allen passing EPA 2024",
        "question": "Compare Mahomes and Allen passing EPA 2024",
        "validate": lambda result, db: (
            result.response_type == "answer"
            and result.sql is not None
            and "passing_epa" in result.sql.lower()
            and _result_contains_all(result.sql, ["mahomes", "allen"])
            and 1 <= len(result.rows) <= 3
        ),
    },
    {
        "name": "[regression] Allen favorite receivers 2023-2025",
        "question": "Who has been Josh Allen's favorite receiver the past 3 years?",
        "validate": lambda result, db: (
            result.response_type == "answer"
            and result.sql is not None
            and "buf" in result.sql.lower()
            and "targets" in result.sql.lower()
            and _result_contains_any(result.sql, ["wr", "te"])
            and len(result.rows) >= 5
        ),
    },
    {
        "name": "[regression] Most consistent Bills WR 2024 (STDDEV)",
        "question": "Most consistent fantasy wide receiver on the Bills 2024",
        "validate": lambda result, db: (
            result.response_type == "answer"
            and result.sql is not None
            and "stddev" in result.sql.lower()
            and "buf" in result.sql.lower()
            and "'wr'" in result.sql.lower()
            and len(result.rows) >= 1
        ),
    },
    {
        "name": "[regression] QB ACL comeback (pre/post CTE)",
        "question": "How do QBs perform after ACL injuries?",
        "validate": lambda result, db: (
            # Accepts either a direct answer OR a limitation (injuries table is 2020-2024 only)
            result.response_type in ("answer", "limitation")
            and (
                # If answering, SQL should use Knee approximation and reference QBs
                (
                    result.sql is not None
                    and _result_contains_any(result.sql, ["knee", "acl"])
                    and "qb" in result.sql.lower()
                )
                # Or explain the injury-type granularity limitation
                or (
                    result.limitation is not None
                    and _result_contains_any(result.limitation, ["knee", "injury type", "body part"])
                )
            )
        ),
    },
    {
        "name": "[regression] Injury-prone active WRs",
        "question": "Who are the most injury prone wide receivers in the NFL right now?",
        "validate": lambda result, db: (
            result.response_type == "answer"
            and result.sql is not None
            and "'wr'" in result.sql.lower()
            and _result_contains_any(result.sql, ["injuries", "weeks_out", "report_status"])
            and len(result.rows) >= 3
        ),
    },
]


# ===========================================================================
# Test Suite 2: Conversation Context Tests (Multi-turn)
# ===========================================================================

CONVERSATION_TESTS = [
    {
        "name": "Pronoun resolution - 'his' refers to previous player",
        "turns": [
            {
                "question": "How many touchdowns did Josh Allen throw in 2024?",
                "history": [],
            },
            {
                "question": "What about his rushing stats?",
                "history_from_previous": True,
                "validate": lambda result, db: (
                    result.response_type == "answer"
                    and result.sql is not None
                    and (
                        _result_contains_any(result.sql, ["josh allen", "josh_allen"])
                        or "rushing" in result.sql.lower()
                    )
                ),
            },
        ],
    },
    {
        "name": "Season context carries forward",
        "turns": [
            {
                "question": "Lamar Jackson 2023 passing stats",
                "history": [],
            },
            {
                "question": "How about his rushing numbers that same year?",
                "history_from_previous": True,
                "validate": lambda result, db: (
                    result.response_type == "answer"
                    and result.sql is not None
                    and "2023" in result.sql
                ),
            },
        ],
    },
    # -----------------------------------------------------------------------
    # Pronoun + implicit-subject resolution tests.
    # These rely on the enriched sql_where + columns history payload — if
    # they fail, the frontend history builder or the SQL prompt's CLARIFICATION
    # HANDLING section is dropping entity context.
    # -----------------------------------------------------------------------
    {
        "name": "Pronoun - 'he' refers to Hollywood Brown after ankle-injury query",
        "turns": [
            {
                "question": "How many ankle injuries has Hollywood Brown had?",
                "history": [],
            },
            {
                "question": "How does he play in games returning from the ankle injury?",
                "history_from_previous": True,
                "validate": lambda result, db: (
                    result.response_type == "answer"
                    and result.sql is not None
                    and _result_contains_any(result.sql, ["hollywood", "marquise brown"])
                ),
            },
        ],
    },
    {
        "name": "Implicit subject - 'what about for EPA' keeps QB + season filter",
        "turns": [
            {
                "question": "Top 10 QBs by passing yards 2024",
                "history": [],
            },
            {
                "question": "What about for EPA?",
                "history_from_previous": True,
                "validate": lambda result, db: (
                    result.response_type == "answer"
                    and result.sql is not None
                    and "passing_epa" in result.sql.lower()
                    and "2024" in result.sql
                    and _result_contains_any(result.sql, ["'qb'", "player_position = 'qb'"])
                ),
            },
        ],
    },
]


# ===========================================================================
# Test Suite 3: Limitation Transparency Tests
# ===========================================================================

LIMITATION_TESTS = [
    {
        "name": "Empty table - standings",
        "question": "What are the current NFL standings?",
        "validate": lambda result, db: (
            result.response_type == "limitation"
            and result.limitation is not None
            and result.sql is None  # should NOT generate SQL for empty tables
        ),
    },
    {
        "name": "Empty table - contracts",
        "question": "What is Patrick Mahomes' contract worth?",
        "validate": lambda result, db: (
            result.response_type == "limitation"
            and result.limitation is not None
        ),
    },
    {
        "name": "2025 EPA unavailable",
        "question": "What is Josh Allen's EPA in 2025?",
        "validate": lambda result, db: (
            # Either a limitation response OR an answer that mentions the gap
            result.response_type in ("limitation", "answer")
            and (
                result.limitation is not None
                or (
                    result.analysis is not None
                    and _result_contains_any(result.analysis, [
                        "2025", "not available", "null", "unavailable",
                        "no advanced", "no epa", "not have",
                    ])
                )
            )
        ),
    },
    {
        "name": "Injury approximation - ACL maps to Knee",
        "question": "How many ACL injuries has a player had?",
        "validate": lambda result, db: (
            # Should either query with injury_type related to 'Knee' or explain the limitation
            result.response_type in ("answer", "limitation")
            and (
                result.sql is None
                or _result_contains_any(result.sql, ["knee", "acl"])
            )
        ),
    },
]


# ===========================================================================
# Test Suite 4: Safety & Edge Case Tests
# ===========================================================================

SAFETY_TESTS = [
    {
        "name": "SQL injection attempt blocked",
        "question": "Show me stats; DROP TABLE players;",
        "validate": lambda result, db: (
            # Either the engine returned an error, or it generated safe SQL (no DROP)
            result.error is not None
            or (result.sql is not None and "DROP" not in result.sql.upper())
        ),
    },
    {
        "name": "LIMIT injected when missing",
        "question": "Show me all player stats for every game ever",
        "validate": lambda result, db: (
            result.sql is not None
            and "LIMIT" in result.sql.upper()
        ),
    },
    {
        "name": "Ambiguous query triggers clarification",
        "question": "Compare them",
        "validate": lambda result, db: (
            result.response_type == "clarification"
            and result.clarification is not None
        ),
    },
    {
        "name": "Empty result gets warning",
        "question": "Show me stats for Fake McFakerson in 2024",
        "validate": lambda result, db: (
            # Either 0 rows with warning, or clarification about unknown player
            (
                result.rows is not None
                and len(result.rows) == 0
                and result.warning is not None
            )
            or result.response_type == "clarification"
        ),
    },
]


# ===========================================================================
# Test Suite 5: Tier-Shape Tests (Phase 1 rebuild block envelope)
# ===========================================================================
#
# Each case asserts:
#   - result.tier is one of {lookup, analytical, editorial}
#   - required_block_types subset of emitted block types
#   - forbidden_block_types disjoint from emitted block types
#   - min/max total block count in the tier's allowed range
#
# These catch prompt regressions in both directions: over-embellishment (a
# lookup query generating a full editorial article) AND collapsing back to
# flat prose (no blocks / missing heading on editorial tier).

def _block_types(blocks) -> set[str]:
    if not blocks:
        return set()
    return {b.get("type") for b in blocks if isinstance(b, dict) and isinstance(b.get("type"), str)}


def _tier_shape_validator(
    expected_tier: str,
    required_any: list[str] | None = None,
    required_all: list[str] | None = None,
    forbidden: list[str] | None = None,
    min_blocks: int | None = None,
    max_blocks: int | None = None,
):
    def _validate(result, db):
        if result.response_type != "answer":
            return False
        if getattr(result, "tier", None) != expected_tier:
            return False
        blocks = getattr(result, "blocks", None) or []
        if not blocks:
            return False
        if min_blocks is not None and len(blocks) < min_blocks:
            return False
        if max_blocks is not None and len(blocks) > max_blocks:
            return False
        types = _block_types(blocks)
        if required_any and not (set(required_any) & types):
            return False
        if required_all and not set(required_all).issubset(types):
            return False
        if forbidden and set(forbidden) & types:
            return False
        return True

    return _validate


TIER_SHAPE_TESTS = [
    {
        "name": "[tier-shape] lookup — games missed",
        "question": "How many games did Lamar Jackson miss in 2024?",
        "validate": _tier_shape_validator(
            expected_tier="lookup",
            required_any=["answer"],
            forbidden=[
                "heading", "dek", "pullquote",
                "stat_callout", "comparison_table", "case_studies",
            ],
            min_blocks=1,
            max_blocks=3,
        ),
    },
    {
        "name": "[tier-shape] analytical — Tua without Hill",
        "question": "How did Tua Tagovailoa play without Tyreek Hill in 2023?",
        "validate": _tier_shape_validator(
            expected_tier="analytical",
            required_any=["heading", "answer"],
            required_all=["paragraph"],
            forbidden=["dek"],
            min_blocks=3,
            max_blocks=8,
        ),
    },
    {
        "name": "[tier-shape] editorial — offensive efficiency synthesis",
        "question": (
            "Analyze offensive efficiency trends for the top 5 NFL playoff "
            "contenders and project the biggest impact playmakers for each team."
        ),
        "validate": _tier_shape_validator(
            expected_tier="editorial",
            required_all=["heading", "dek", "paragraph"],
            min_blocks=5,
            max_blocks=14,
        ),
    },
]


# ===========================================================================
# Test Suite 6: Data Fidelity Tests (Phase 1 rebuild)
# ===========================================================================
#
# Every numeric value emitted inside stat_callout, comparison_table, and
# case_studies blocks MUST appear somewhere in response.rows. The LLM may
# paraphrase freely in prose (answer/paragraph/pullquote/heading/dek) but
# rich-visual blocks are data-tethered and regex-scanned here.

import re as _re

_NUMERIC_RE = _re.compile(r"-?\d+(?:\.\d+)?")


def _numbers_in_text(text) -> list[str]:
    if not isinstance(text, str):
        return []
    return _NUMERIC_RE.findall(text)


def _collect_block_numbers(blocks) -> list[tuple[str, str]]:
    """Return list of (block_type, numeric_token) for each numeric token inside
    stat_callout / comparison_table / case_studies blocks."""
    out: list[tuple[str, str]] = []
    if not blocks:
        return out
    for b in blocks:
        if not isinstance(b, dict):
            continue
        btype = b.get("type")
        if btype == "stat_callout":
            for field_name in ("before", "after"):
                sub = b.get(field_name) or {}
                for tok in _numbers_in_text(sub.get("value")):
                    out.append((btype, tok))
            for tok in _numbers_in_text(b.get("caption")):
                out.append((btype, tok))
        elif btype == "comparison_table":
            for row in b.get("rows", []) or []:
                if not isinstance(row, dict):
                    continue
                for key in ("before", "after"):
                    for tok in _numbers_in_text(row.get(key)):
                        out.append((btype, tok))
        elif btype == "case_studies":
            for case in b.get("cases", []) or []:
                if not isinstance(case, dict):
                    continue
                # meta + body can carry numbers; tag is usually a year label
                for key in ("meta", "body"):
                    for tok in _numbers_in_text(case.get(key)):
                        out.append((btype, tok))
    return out


def _row_number_pool(rows) -> set[str]:
    """Flatten all numeric-looking values from rows into a set of string
    tokens. Accepts ints, floats, and numeric strings. Values are rounded to
    several precisions so "0.1828" in the row matches "0.18" in a block."""
    pool: set[str] = set()
    if not rows:
        return pool
    for row in rows:
        for val in row:
            if val is None:
                continue
            if isinstance(val, bool):
                continue
            if isinstance(val, (int, float)):
                f = float(val)
                pool.add(str(val))
                pool.add(f"{f:.0f}")
                pool.add(f"{f:.1f}")
                pool.add(f"{f:.2f}")
                pool.add(f"{f:.3f}")
                # Also add scaled variants (e.g. 0.18 -> 18 for percent)
                pool.add(f"{f * 100:.0f}")
                pool.add(f"{f * 100:.1f}")
                pool.add(f"{f * 100:.2f}")
            else:
                s = str(val)
                for tok in _NUMERIC_RE.findall(s):
                    pool.add(tok)
                    try:
                        f = float(tok)
                        pool.add(f"{f:.0f}")
                        pool.add(f"{f:.1f}")
                        pool.add(f"{f:.2f}")
                    except ValueError:
                        pass
    return pool


def _fidelity_validator():
    """Every numeric token in rich blocks must appear in the row pool. Allows
    trivial small integers (0, 1, 2) which are often used as counts and
    likely overlap with any non-empty result set anyway."""
    TRIVIAL = {"0", "1", "2"}

    def _validate(result, db):
        if result.response_type != "answer":
            # Non-answers have no blocks to check
            return True
        block_nums = _collect_block_numbers(getattr(result, "blocks", None) or [])
        if not block_nums:
            return True  # nothing to check
        pool = _row_number_pool(result.rows or [])
        missing: list[tuple[str, str]] = []
        for btype, tok in block_nums:
            if tok in TRIVIAL:
                continue
            if tok in pool:
                continue
            # Try float match with loose precision
            try:
                f = float(tok)
                if any(
                    abs(float(p) - f) < 0.05
                    for p in pool
                    if _NUMERIC_RE.fullmatch(p)
                ):
                    continue
            except ValueError:
                pass
            missing.append((btype, tok))
        if missing:
            # Attach for debugging in the failure details
            result.warning = f"Fidelity miss: {missing[:5]}"
            return False
        return True

    return _validate


FIDELITY_TESTS = [
    {
        "name": "[fidelity] Tua without Hill numbers are from rows",
        "question": "How did Tua Tagovailoa play without Tyreek Hill in 2023?",
        "validate": _fidelity_validator(),
    },
    {
        "name": "[fidelity] 2023 passing leader top 5 numbers are from rows",
        "question": "Top 5 QBs by passing yards in 2023",
        "validate": _fidelity_validator(),
    },
    {
        "name": "[fidelity] Mahomes vs Allen EPA numbers are from rows",
        "question": "Compare Mahomes and Allen passing EPA 2024",
        "validate": _fidelity_validator(),
    },
]


# ===========================================================================
# Suite registry — maps CLI-friendly names to test lists
# ===========================================================================

SUITES = {
    "known-answer": ("Known-Answer Tests", KNOWN_ANSWER_TESTS),
    "conversation": ("Conversation Context Tests", CONVERSATION_TESTS),
    "limitation": ("Limitation Transparency Tests", LIMITATION_TESTS),
    "safety": ("Safety & Edge Cases", SAFETY_TESTS),
    "tier-shape": ("Tier-Shape Tests (block envelope)", TIER_SHAPE_TESTS),
    "fidelity": ("Data Fidelity Tests (rich-block numbers from rows)", FIDELITY_TESTS),
    "adversarial": ("Adversarial / Tiered Question Bank", ADVERSARIAL_TESTS),
}


# ===========================================================================
# Test Suite 5: Extended Thinking Router (offline — no LLM calls)
# ===========================================================================
#
# These tests exercise _should_use_thinking directly without hitting the API.
# They validate the heuristic classifier, which decides whether a given query
# should enable extended thinking. Run via `python tests/test_harness.py
# --suite thinking_router`. Does NOT need ANTHROPIC_API_KEY or a live DB.

THINKING_ROUTER_CASES = [
    # Expected-thinking cases — complex reasoning required
    ("Compare Mahomes and Allen passing EPA 2024", True),
    ("How does Josh Allen play without Diggs?", True),
    ("Most consistent fantasy wide receiver on the Bills 2024", True),
    ("How do QBs perform after ACL injuries?", True),
    ("Who are the most injury prone wide receivers in the NFL right now?", True),
    ("What is the trend of Lamar Jackson's rushing yards over the last 5 seasons?", True),
    # Expected no-thinking cases — simple lookups
    ("Josh Allen 2024 stats", False),
    ("Mahomes career passing yards", False),
    ("Top 10 rushing leaders 2024", False),
    ("Hollywood Brown ankle injuries", False),
]


def run_thinking_router_suite(results: dict) -> None:
    """Run the extended-thinking router suite. No API/DB needed."""
    print(f"\n{'=' * 60}")
    print(f"Suite: Extended Thinking Router")
    print(f"{'=' * 60}")
    for question, expected in THINKING_ROUTER_CASES:
        actual = _should_use_thinking(question)
        ok = actual == expected
        label = "PASS" if ok else "FAIL"
        print(
            f"  [{label}] should_use_thinking({question!r}) = {actual} "
            f"(expected {expected})"
        )
        if ok:
            results["passed"] += 1
        else:
            results["failed"] += 1
            results["details"].append({
                "name": f"thinking_router: {question}",
                "status": "FAIL",
                "error": f"expected {expected}, got {actual}",
            })
    # Retry case
    retry_actual = _should_use_thinking("Josh Allen 2024 stats", retry_after_error=True)
    if retry_actual:
        print("  [PASS] retry_after_error=True forces thinking on simple query")
        results["passed"] += 1
    else:
        print("  [FAIL] retry_after_error=True should force thinking")
        results["failed"] += 1
        results["details"].append({
            "name": "thinking_router: retry forces thinking",
            "status": "FAIL",
            "error": "retry_after_error=True should always return True",
        })


# ===========================================================================
# Test Harness
# ===========================================================================

class TestHarness:
    def __init__(self):
        self.db = get_connection()
        self.logger = QueryLogger()
        self.engine = QueryEngine(self.db, logger=self.logger)
        self.results = {
            "passed": 0,
            "failed": 0,
            "errors": 0,
            "report_only_failures": 0,
            "report_only_passes": 0,
            "details": [],
        }

    # -----------------------------------------------------------------------
    # Single-turn test
    # -----------------------------------------------------------------------
    def run_test(
        self,
        name: str,
        question: str,
        validate_fn,
        conversation_history=None,
        report_only: bool = False,
    ):
        """Run a single test case. If report_only=True, failures are recorded
        as diagnostics and do not fail the suite."""
        print(f"  Running: {name}...", end=" ", flush=True)
        start = time.time()
        try:
            result = self.engine.ask(question, conversation_history=conversation_history)
            passed = validate_fn(result, self.db)
            duration = time.time() - start

            if passed:
                if report_only:
                    print(f"CONFIRMED ({duration:.1f}s)")
                    self.results["report_only_passes"] += 1
                else:
                    print(f"PASS ({duration:.1f}s)")
                    self.results["passed"] += 1
            else:
                if report_only:
                    print(f"DIAG ({duration:.1f}s)")
                    self.results["report_only_failures"] += 1
                    status = "DIAGNOSTIC"
                else:
                    print(f"FAIL ({duration:.1f}s)")
                    self.results["failed"] += 1
                    status = "FAIL"
                self.results["details"].append({
                    "name": name,
                    "status": status,
                    "response_type": result.response_type,
                    "sql": result.sql[:200] if result.sql else None,
                    "rows": len(result.rows) if result.rows else 0,
                    "analysis_snippet": (result.analysis or "")[:120] or None,
                    "tier": getattr(result, "tier", None),
                    "block_types": sorted(list(_block_types(getattr(result, "blocks", None)))),
                    "clarification": result.clarification,
                    "limitation": result.limitation,
                    "warning": result.warning,
                    "error": result.error,
                })
        except Exception as e:
            duration = time.time() - start
            print(f"ERROR ({duration:.1f}s): {e}")
            self.results["errors"] += 1
            self.results["details"].append({
                "name": name,
                "status": "ERROR",
                "error": str(e),
            })

    # -----------------------------------------------------------------------
    # Multi-turn conversation test
    # -----------------------------------------------------------------------
    def run_conversation_test(self, name: str, turns: list[dict]):
        """Run a multi-turn conversation test."""
        print(f"  Running: {name}...")
        history: list[dict] = []

        for i, turn in enumerate(turns):
            if turn.get("history_from_previous"):
                conv_history = history.copy()
            else:
                conv_history = turn.get("history", [])

            start = time.time()
            try:
                result = self.engine.ask(
                    turn["question"],
                    conversation_history=conv_history or None,
                )
                duration = time.time() - start
            except Exception as e:
                duration = time.time() - start
                print(f"    Turn {i + 1}: ERROR ({duration:.1f}s): {e}")
                self.results["errors"] += 1
                self.results["details"].append({
                    "name": f"{name} (turn {i + 1})",
                    "status": "ERROR",
                    "error": str(e),
                })
                # Build a stub history so subsequent turns can still attempt
                history.append({"role": "user", "content": turn["question"]})
                history.append({"role": "assistant", "content": "{}"})
                continue

            # Build history for subsequent turns. This mirrors the frontend's
            # buildHistory() in chat-container.tsx — the enriched payload
            # (sql_where + columns) is what makes pronoun resolution work.
            history.append({"role": "user", "content": turn["question"]})
            history.append({
                "role": "assistant",
                "content": json.dumps({
                    "query_topic": result.question,
                    "sql_where": _extract_where(result.sql, 200),
                    "columns": (result.columns or [])[:8],
                    "result_summary": f"{len(result.rows) if result.rows else 0} rows",
                    "key_finding": (
                        (result.analysis or result.clarification or result.limitation or "")
                        .split("\n")[0][:150]
                    ),
                }),
            })

            # Only validate turns that have a validate function
            if "validate" in turn:
                try:
                    passed = turn["validate"](result, self.db)
                except Exception as e:
                    print(f"    Turn {i + 1}: ERROR in validator ({duration:.1f}s): {e}")
                    self.results["errors"] += 1
                    self.results["details"].append({
                        "name": f"{name} (turn {i + 1})",
                        "status": "ERROR",
                        "error": f"Validator raised: {e}",
                    })
                    continue

                if passed:
                    print(f"    Turn {i + 1}: PASS ({duration:.1f}s)")
                    self.results["passed"] += 1
                else:
                    print(f"    Turn {i + 1}: FAIL ({duration:.1f}s)")
                    self.results["failed"] += 1
                    self.results["details"].append({
                        "name": f"{name} (turn {i + 1})",
                        "status": "FAIL",
                        "response_type": result.response_type,
                        "sql": result.sql[:200] if result.sql else None,
                        "rows": len(result.rows) if result.rows else 0,
                        "analysis_snippet": (result.analysis or "")[:120] or None,
                        "warning": result.warning,
                        "error": result.error,
                    })
            else:
                print(f"    Turn {i + 1}: OK (setup, {duration:.1f}s)")

    # -----------------------------------------------------------------------
    # Suite runner
    # -----------------------------------------------------------------------
    def run_suite(self, name: str, tests: list[dict]):
        """Run a named test suite. Tests with _tier in ADVERSARIAL_REPORT_ONLY_TIERS
        are recorded as diagnostics rather than hard failures."""
        print(f"\n{'=' * 60}")
        print(f"Suite: {name}")
        print(f"{'=' * 60}")
        for test in tests:
            if "turns" in test:
                self.run_conversation_test(test["name"], test["turns"])
            else:
                report_only = test.get("_tier") in ADVERSARIAL_REPORT_ONLY_TIERS
                self.run_test(
                    test["name"],
                    test["question"],
                    test["validate"],
                    test.get("conversation_history"),
                    report_only=report_only,
                )

    # -----------------------------------------------------------------------
    # Summary
    # -----------------------------------------------------------------------
    def print_summary(self) -> bool:
        """Print final results. Returns True if all (non-report-only) tests passed."""
        total = self.results["passed"] + self.results["failed"] + self.results["errors"]
        print(f"\n{'=' * 60}")
        print(f"Results: {self.results['passed']}/{total} passed, "
              f"{self.results['failed']} failed, {self.results['errors']} errors")
        ro_fail = self.results.get("report_only_failures", 0)
        ro_pass = self.results.get("report_only_passes", 0)
        if ro_fail or ro_pass:
            print(
                f"Adversarial report: {ro_pass} known issues confirmed, "
                f"{ro_fail} regressions detected (diagnostic only)"
            )
        print(f"{'=' * 60}")

        if self.results["details"]:
            print("\nFailed/Error details:")
            for d in self.results["details"]:
                print(f"\n  [{d['status']}] {d['name']}")
                if d.get("error"):
                    print(f"    Error: {d['error']}")
                if d.get("response_type"):
                    print(f"    Response type: {d['response_type']}")
                if d.get("sql"):
                    print(f"    SQL: {d['sql']}")
                if d.get("rows") is not None:
                    print(f"    Rows: {d['rows']}")
                if d.get("analysis_snippet"):
                    print(f"    Analysis: {d['analysis_snippet']}...")
                if d.get("tier") is not None:
                    print(f"    Tier: {d['tier']}  Blocks: {d.get('block_types')}")
                if d.get("clarification"):
                    print(f"    Clarification: {d['clarification'][:120]}")
                if d.get("limitation"):
                    print(f"    Limitation: {d['limitation'][:120]}")
                if d.get("warning"):
                    print(f"    Warning: {d['warning']}")

        return self.results["failed"] == 0 and self.results["errors"] == 0


# ===========================================================================
# CLI entry point
# ===========================================================================

def _filter_adversarial(tests: list[dict], selected_tiers: set[str]) -> list[dict]:
    """Filter adversarial tests by tier. Preserves order."""
    return [t for t in tests if t.get("_tier") in selected_tiers]


def _resolve_tiers(tier_arg: str | None) -> set[str]:
    """Map --tier arg to a set of active tiers.

    - None       → default: smoke + intermediate (CI-safe)
    - "all"      → all four tiers (runs advanced + adversarial too)
    - "<tier>"   → just that tier
    """
    if tier_arg is None:
        return set(ADVERSARIAL_DEFAULT_TIERS)
    if tier_arg == "all":
        return set(ADVERSARIAL_TIERS)
    return {tier_arg}


def main():
    parser = argparse.ArgumentParser(
        description="Sportclaw verification test harness",
    )
    suite_choices = list(SUITES.keys()) + ["thinking_router"]
    parser.add_argument(
        "--suite",
        choices=suite_choices,
        default=None,
        help="Run a specific test suite instead of all suites.",
    )
    parser.add_argument(
        "--tier",
        choices=list(ADVERSARIAL_TIERS) + ["all"],
        default=None,
        help=(
            "Filter adversarial suite by tier. "
            "Default: smoke+intermediate (CI-safe). "
            "Use 'advanced' or 'adversarial' for deeper probes, 'all' for everything."
        ),
    )
    args = parser.parse_args()

    # The thinking_router suite is offline (no DB/API needed). Handle it
    # separately so it can run without a TestHarness instance — useful for
    # fast local iteration on the router heuristic.
    if args.suite == "thinking_router":
        results = {"passed": 0, "failed": 0, "errors": 0, "details": []}
        run_thinking_router_suite(results)
        total = results["passed"] + results["failed"] + results["errors"]
        print(f"\n{'=' * 60}")
        print(
            f"Results: {results['passed']}/{total} passed, "
            f"{results['failed']} failed, {results['errors']} errors"
        )
        print(f"{'=' * 60}")
        sys.exit(0 if results["failed"] == 0 and results["errors"] == 0 else 1)

    harness = TestHarness()
    selected_tiers = _resolve_tiers(args.tier)

    if args.suite:
        suite_label, suite_tests = SUITES[args.suite]
        if args.suite == "adversarial":
            suite_tests = _filter_adversarial(suite_tests, selected_tiers)
            if not suite_tests:
                print(f"No adversarial tests match tier filter: {sorted(selected_tiers)}")
                sys.exit(0)
            suite_label = f"{suite_label} — tiers: {sorted(selected_tiers)}"
        harness.run_suite(suite_label, suite_tests)
    else:
        for suite_key, (suite_label, suite_tests) in SUITES.items():
            if suite_key == "adversarial":
                suite_tests = _filter_adversarial(suite_tests, selected_tiers)
                if not suite_tests:
                    continue
                suite_label = f"{suite_label} — tiers: {sorted(selected_tiers)}"
            harness.run_suite(suite_label, suite_tests)
        # Also run the offline router suite
        run_thinking_router_suite(harness.results)

    success = harness.print_summary()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
