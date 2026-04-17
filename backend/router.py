"""Haiku-based query router: classifies questions into complexity tiers and
resolves the downstream model + statement_timeout + thinking budget."""

import time
from dataclasses import dataclass, field
from typing import Any

import anthropic

from backend.query_logger import QueryLogContext
from backend.tools.handlers import _block_input, _block_name, _iter_tool_use_blocks
from backend.tools.schemas import ROUTER_TOOLS

HAIKU_MODEL = "claude-haiku-4-5-20251001"
SONNET_MODEL = "claude-sonnet-4-6"
OPUS_MODEL = "claude-opus-4-7"

MAX_ROUTER_TOKENS = 512

ROUTER_SYSTEM_PROMPT = """You classify NFL analytics questions so a downstream pipeline can pick the right model tier and timeout. Always call the `classify_query` tool — never respond with free text.

Complexity rubric (read carefully — this drives cost and correctness):

SIMPLE — a single entity, a single stat, one season or career totals. No joins to plays/snaps/injuries.
- "Josh Allen 2024 passing yards"
- "Top 10 rushing leaders 2023"
- "Travis Kelce career touchdowns"
- "Bills 2024 record"

MODERATE — multi-entity comparison OR trend across seasons OR position-relative benchmarks OR simple with/without using player_game_stats. Queries against player_game_stats_full, team_game_stats, injuries, snap_counts at the AGGREGATE level.
- "Compare Mahomes and Allen 2024 passing yards" (multi-player, season-level stats)
- "Lamar Jackson rushing yards trend 2019-2024" (trend)
- "WRs with most targets in 2023" (position-relative, single table)
- "Tua stats without Tyreek Hill" (with/without using snap_counts, no plays table)

COMPLEX — any query that needs the `plays` table, score_differential, EPA by dropback, WPA, CPOE at the play level, or multi-player comparisons that require play-level filtering. Also: with/without scenarios requiring CTE composition with snap_counts joined to plays, injury-comeback analysis, most-consistent/most-injury-prone style queries.
- "Compare Mahomes and Lamar EPA in close games" (plays table + score_differential + multi-player)
- "Josh Allen CPOE on third down" (plays table filtered by down)
- "Who are the most injury-prone WRs" (multi-tier with weighted per-game fantasy + career aggregation)
- "How does Lamar perform after ACL injuries" (injury timeline + game splits)
- "Most consistent fantasy WR 2024" (STDDEV across weeks, position-relative p75)

Heuristics:
- Keywords "close games", "fourth quarter", "red zone", "third down", "play-action", "pressure", "blitz" almost always require the plays table → complex.
- Two or more player names in a comparison context → at least moderate. If the compared stat is EPA/CPOE/WPA → complex.
- "With/without teammate X" → moderate if snap_counts alone answer it; complex if the stat compared is play-level.
- "Most consistent", "most injury prone", "comeback from injury" → complex (multi-CTE patterns).
- Single lookup of season stats → simple.

model_recommendation mapping:
- simple → haiku
- moderate → sonnet
- complex → sonnet (opus reserved for future escalation; do NOT pick opus today)

needs_web_search: true only for questions about current news, post-2024 injuries, contract signings, trades, or anything outside our nflverse dataset (1999-2025 plays, 2009-2024 injuries, 2012-2024 snap counts). For pure stats questions it is always false."""


@dataclass
class RouteDecision:
    query_type: str = "lookup"
    sport: str = "nfl"
    entities: list[dict] = field(default_factory=list)
    timeframe: dict = field(default_factory=dict)
    complexity: str = "moderate"
    model_recommendation: str = "sonnet"
    needs_web_search: bool = False
    sql_model: str = SONNET_MODEL
    analysis_model: str = SONNET_MODEL
    use_thinking: bool = False
    statement_timeout_ms: int = 10000


_TIMEOUT_BY_COMPLEXITY = {
    "simple": 5000,
    "moderate": 10000,
    "complex": 20000,
}

_MODEL_BY_RECOMMENDATION = {
    "haiku": HAIKU_MODEL,
    "sonnet": SONNET_MODEL,
    "opus": OPUS_MODEL,
}


def _resolve_models(complexity: str, recommendation: str) -> tuple[str, str, bool]:
    """Map (complexity, model_recommendation) → (sql_model, analysis_model, use_thinking).

    Complexity drives thinking and timeout; the model recommendation is a hint
    that we override when inconsistent (e.g., if Haiku classifies its own
    question as complex, we trust complexity and escalate to Sonnet).
    """
    if complexity == "simple":
        model = _MODEL_BY_RECOMMENDATION.get(recommendation, HAIKU_MODEL)
        return model, model, False
    if complexity == "complex":
        return SONNET_MODEL, SONNET_MODEL, True
    return SONNET_MODEL, SONNET_MODEL, False


class QueryRouter:
    def __init__(self, client: anthropic.Anthropic, logger=None):
        self.client = client
        self.logger = logger

    def classify(
        self,
        question: str,
        ctx: QueryLogContext | None = None,
        conversation_history: list[dict] | None = None,
    ) -> RouteDecision:
        messages: list[dict] = []
        if conversation_history:
            for msg in conversation_history[-4:]:
                messages.append({"role": msg["role"], "content": msg["content"]})
        messages.append({"role": "user", "content": question})

        system_blocks = [
            {
                "type": "text",
                "text": ROUTER_SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }
        ]

        start = time.perf_counter()
        error: str | None = None
        response = None
        try:
            response = self.client.messages.create(
                model=HAIKU_MODEL,
                max_tokens=MAX_ROUTER_TOKENS,
                system=system_blocks,
                messages=messages,
                tools=ROUTER_TOOLS,
                tool_choice={"type": "tool", "name": "classify_query"},
            )
        except Exception as e:
            error = str(e)
        finally:
            latency = (time.perf_counter() - start) * 1000
            if ctx:
                ctx.record_llm_call(
                    call_type="routing",
                    model=HAIKU_MODEL,
                    system_prompt=ROUTER_SYSTEM_PROMPT,
                    messages=messages,
                    max_tokens=MAX_ROUTER_TOKENS,
                    response=response,
                    latency_ms=latency,
                    error=error,
                )

        if error is not None or response is None:
            if ctx:
                try:
                    ctx.record_warning(f"router failed, using fallback: {error}")
                except Exception:
                    pass
            return RouteDecision()

        payload = _extract_classify_payload(response)
        if payload is None:
            if ctx:
                try:
                    ctx.record_warning("router tool_use parse failed, using fallback")
                except Exception:
                    pass
            return RouteDecision()

        return _decision_from_payload(payload)


def _extract_classify_payload(response) -> dict | None:
    for block in _iter_tool_use_blocks(response):
        if _block_name(block) == "classify_query":
            payload = _block_input(block)
            if isinstance(payload, dict) and payload:
                return payload
    return None


def _decision_from_payload(payload: dict[str, Any]) -> RouteDecision:
    query_type = payload.get("query_type")
    if query_type not in ("lookup", "comparison", "trend", "scenario", "editorial"):
        query_type = "lookup"

    sport = payload.get("sport") or "nfl"

    raw_entities = payload.get("entities")
    entities: list[dict] = []
    if isinstance(raw_entities, list):
        for e in raw_entities:
            if not isinstance(e, dict):
                continue
            name = e.get("name")
            etype = e.get("type")
            if isinstance(name, str) and name.strip() and etype in (
                "player",
                "team",
                "position",
                "metric",
            ):
                entities.append({"name": name.strip(), "type": etype})

    raw_timeframe = payload.get("timeframe")
    timeframe: dict = {}
    if isinstance(raw_timeframe, dict):
        seasons = raw_timeframe.get("seasons")
        if isinstance(seasons, list):
            clean = [s for s in seasons if isinstance(s, int)]
            if clean:
                timeframe["seasons"] = clean
        weeks = raw_timeframe.get("weeks")
        if isinstance(weeks, list):
            clean_w = [w for w in weeks if isinstance(w, int)]
            if clean_w:
                timeframe["weeks"] = clean_w
        relative = raw_timeframe.get("relative")
        if isinstance(relative, str) and relative.strip():
            timeframe["relative"] = relative.strip()

    complexity = payload.get("complexity")
    if complexity not in ("simple", "moderate", "complex"):
        complexity = "moderate"

    recommendation = payload.get("model_recommendation")
    if recommendation not in ("haiku", "sonnet", "opus"):
        recommendation = "sonnet"

    needs_web_search = bool(payload.get("needs_web_search", False))

    sql_model, analysis_model, use_thinking = _resolve_models(complexity, recommendation)
    statement_timeout_ms = _TIMEOUT_BY_COMPLEXITY.get(complexity, 10000)

    return RouteDecision(
        query_type=query_type,
        sport=sport,
        entities=entities,
        timeframe=timeframe,
        complexity=complexity,
        model_recommendation=recommendation,
        needs_web_search=needs_web_search,
        sql_model=sql_model,
        analysis_model=analysis_model,
        use_thinking=use_thinking,
        statement_timeout_ms=statement_timeout_ms,
    )
