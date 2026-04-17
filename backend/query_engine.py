"""Text-to-SQL query engine: user question → SQL → results → AI analysis."""

import json
import os
import re
import time
from dataclasses import dataclass, field

import anthropic

from backend.db import execute_query
from backend.prompt_assembler import PromptAssembler
from backend.query_logger import QueryLogContext, QueryLogger
from backend.router import QueryRouter, RouteDecision
from backend.tools.handlers import parse_analysis_tool_use, parse_sql_tool_use
from backend.tools.schemas import ANALYSIS_TOOLS, SQL_TOOLS

MAX_SQL_TOKENS = 4096
MAX_ANALYSIS_TOKENS = 1024

# Extended thinking: adds an internal reasoning block before the text response.
# Gated on ENABLE_EXTENDED_THINKING=1 env var + router decision (route.use_thinking)
# so simple lookups still run in the fast path.
THINKING_BUDGET = 2048  # min 1024; additive on top of MAX_SQL_TOKENS


def _extended_thinking_enabled() -> bool:
    return os.getenv("ENABLE_EXTENDED_THINKING") == "1"


def _split_thinking_and_text(response) -> tuple[str | None, str | None]:
    """Extract (text, thinking) from an Anthropic response. Thinking blocks
    come first in `response.content` when extended thinking is enabled; text
    blocks always follow. Handles ordering safely and accepts either
    attribute-style blocks (SDK objects) or dict-style blocks."""
    text_out: str | None = None
    thinking_out: str | None = None
    for block in response.content:
        btype = getattr(block, "type", None) or (block.get("type") if isinstance(block, dict) else None)
        if btype == "thinking":
            raw = getattr(block, "thinking", None) or (block.get("thinking") if isinstance(block, dict) else None)
            if raw:
                thinking_out = raw if thinking_out is None else f"{thinking_out}\n{raw}"
        elif btype == "text":
            raw = getattr(block, "text", None) or (block.get("text") if isinstance(block, dict) else None)
            if raw:
                text_out = raw if text_out is None else f"{text_out}{raw}"
    return text_out, thinking_out

def _cached_system(text: str) -> list[dict]:
    """Wrap a system prompt string in the block format with prompt caching."""
    return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]

DANGEROUS_KEYWORDS = re.compile(
    r"\b(DELETE|UPDATE|INSERT|DROP|ALTER|CREATE|TRUNCATE|GRANT|REVOKE)\b",
    re.IGNORECASE,
)


@dataclass
class QueryResult:
    question: str
    query_id: str | None = None
    response_type: str = "answer"  # "answer" | "clarification" | "limitation"
    sql: str | None = None
    columns: list[str] = field(default_factory=list)
    rows: list[tuple] = field(default_factory=list)
    thinking: str | None = None
    analysis: str | None = None
    clarification: str | None = None
    clarification_options: list[str] = field(default_factory=list)
    limitation: str | None = None
    limitation_alternative: str | None = None
    charts: list[dict] = field(default_factory=list)
    # Phase 1 rebuild: block-based editorial content model
    tier: str | None = None  # "lookup" | "analytical" | "editorial"
    blocks: list[dict] = field(default_factory=list)
    explorations: list[dict] = field(default_factory=list)
    route: RouteDecision | None = None
    warning: str | None = None
    error: str | None = None


class QueryEngine:
    def __init__(self, db_conn, logger: QueryLogger | None = None):
        self.db = db_conn
        self.client = anthropic.Anthropic()
        self.logger = logger
        self.router = QueryRouter(self.client, self.logger)
        self.prompts = PromptAssembler()

    def ask(self, question: str, conversation_history: list[dict] | None = None) -> QueryResult:
        result = QueryResult(question=question)
        ctx = self.logger.start(question) if self.logger else None

        if ctx:
            result.query_id = ctx.query_id

        try:
            # Step 0: Route (Haiku classifier → tier-specific model + timeout)
            route = self.router.classify(question, ctx, conversation_history)
            result.route = route

            # Step 1: Generate SQL (or clarification / limitation via tool_use)
            try:
                sql_outcome = self._generate_sql(
                    question, ctx, conversation_history, route
                )
            except Exception as e:
                result.error = f"SQL generation failed: {e}"
                if ctx:
                    ctx.record_error(result.error)
                return result

            kind = sql_outcome[0]
            sql_thinking = sql_outcome[-1]
            if sql_thinking:
                result.thinking = sql_thinking

            if kind == "clarification":
                result.response_type = "clarification"
                result.clarification = sql_outcome[1]
                result.clarification_options = sql_outcome[2] or []
                return result
            if kind == "limitation":
                result.response_type = "limitation"
                result.limitation = sql_outcome[1]
                result.limitation_alternative = sql_outcome[2]
                return result

            result.sql = sql_outcome[1]
            if ctx:
                ctx.record_sql(result.sql)

            # Step 2: Validate SQL
            validation_error, result.sql = self._validate_sql(result.sql)
            if validation_error:
                result.error = validation_error
                if ctx:
                    ctx.record_validation_error(validation_error)
                    ctx.record_error(validation_error)
                return result

            # Step 3: Execute SQL
            try:
                result.columns, result.rows = execute_query(
                    self.db,
                    result.sql,
                    statement_timeout_ms=route.statement_timeout_ms,
                )
                if ctx:
                    ctx.record_results(result.columns, len(result.rows), result.rows)
            except Exception as e:
                if ctx:
                    ctx.record_execution_error(str(e))

                # Retry once: send the error back to Claude to fix.
                # Force extended thinking on retry — model already failed once,
                # so the reasoning budget is cheap insurance.
                retry_sql, retry_thinking = self._retry_sql(
                    question, result.sql, str(e), ctx, route
                )
                if retry_thinking:
                    # Concatenate retry thinking onto any prior thinking so
                    # the UI toggle shows the full reasoning trail.
                    result.thinking = (
                        f"{result.thinking}\n\n--- retry ---\n{retry_thinking}"
                        if result.thinking
                        else retry_thinking
                    )
                if retry_sql:
                    if ctx:
                        ctx.record_retry(retry_sql)
                    result.sql = retry_sql
                    validation_error, result.sql = self._validate_sql(result.sql)
                    if validation_error:
                        result.error = validation_error
                        if ctx:
                            ctx.record_validation_error(validation_error)
                            ctx.record_error(validation_error)
                        return result
                    try:
                        result.columns, result.rows = execute_query(
                            self.db,
                            result.sql,
                            statement_timeout_ms=route.statement_timeout_ms,
                        )
                        if ctx:
                            ctx.record_results(result.columns, len(result.rows), result.rows)
                    except Exception as e2:
                        result.error = f"SQL execution failed after retry: {e2}"
                        if ctx:
                            ctx.record_error(result.error)
                        return result
                else:
                    result.error = f"SQL execution failed: {e}"
                    if ctx:
                        ctx.record_error(result.error)
                    return result

            # Check for empty results
            if not result.rows:
                result.warning = "Query returned 0 rows"
                if ctx:
                    ctx.record_warning("Query returned 0 rows")

            # Step 4: Generate analysis
            if result.rows:
                try:
                    (
                        analysis_text,
                        charts_list,
                        tier,
                        blocks,
                        self_check_warning,
                        explorations,
                    ) = self._analyze_results(
                        question, result.sql, result.columns, result.rows, ctx, route
                    )
                    result.analysis = analysis_text
                    result.charts = charts_list
                    result.tier = tier
                    result.blocks = blocks
                    result.explorations = explorations
                    if self_check_warning:
                        result.warning = self_check_warning
                    if ctx:
                        ctx.record_analysis(result.analysis)
                except Exception as e:
                    result.analysis = f"(Analysis generation failed: {e})"

            return result

        finally:
            if ctx:
                ctx.finish()

    def _generate_sql(
        self,
        question: str,
        ctx: QueryLogContext | None = None,
        conversation_history: list[dict] | None = None,
        route: RouteDecision | None = None,
    ) -> tuple:
        """Generate SQL via tool_use, with text fallback.

        Returns a tuple discriminated by kind:
          ("sql", sql_text, thinking_text)
          ("clarification", question, options, thinking_text)
          ("limitation", explanation, alternative, thinking_text)

        `thinking_text` is non-None only when the router says the query is
        complex AND the extended-thinking feature flag is on.
        """
        route = route or RouteDecision()
        messages = []
        if conversation_history:
            for msg in conversation_history[-6:]:
                messages.append({"role": msg["role"], "content": msg["content"]})
        messages.append({"role": "user", "content": question})

        use_thinking = _extended_thinking_enabled() and route.use_thinking
        max_tokens = MAX_SQL_TOKENS + (THINKING_BUDGET if use_thinking else 0)
        system_prompt = self.prompts.build_sql_prompt(route)
        create_kwargs = {
            "model": route.sql_model,
            "max_tokens": max_tokens,
            "system": _cached_system(system_prompt),
            "messages": messages,
            "tools": SQL_TOOLS,
            "tool_choice": {"type": "any"},
        }
        if use_thinking:
            create_kwargs["thinking"] = {
                "type": "enabled",
                "budget_tokens": THINKING_BUDGET,
            }

        start = time.perf_counter()
        error = None
        response = None
        try:
            response = self.client.messages.create(**create_kwargs)
        except Exception as e:
            error = str(e)
            raise
        finally:
            latency = (time.perf_counter() - start) * 1000
            if ctx:
                ctx.record_llm_call(
                    call_type="sql_generation",
                    model=route.sql_model,
                    system_prompt=system_prompt,
                    messages=messages,
                    max_tokens=max_tokens,
                    response=response,
                    latency_ms=latency,
                    error=error,
                )

        if response.stop_reason == "max_tokens":
            raise ValueError(
                "SQL generation exceeded token limit — query too complex. Try a simpler question."
            )

        _, thinking = _split_thinking_and_text(response)

        parsed = parse_sql_tool_use(response)
        if parsed is not None:
            kind = parsed[0]
            if kind == "sql":
                return ("sql", parsed[1], thinking)
            if kind == "clarification":
                return ("clarification", parsed[1], parsed[2], thinking)
            if kind == "limitation":
                return ("limitation", parsed[1], parsed[2], thinking)

        if ctx:
            try:
                ctx.record_warning("tool_use parse failed, using text fallback")
            except Exception:
                pass

        return self._parse_sql_text_fallback(response, thinking)

    @staticmethod
    def _parse_sql_text_fallback(response, thinking: str | None) -> tuple:
        """Legacy text-sentinel parser kept for one release cycle."""
        text, _ = _split_thinking_and_text(response)
        if text is None:
            raise ValueError("SQL generation returned no text block.")
        text = text.strip()
        if text.startswith("```"):
            text = re.sub(r"^```\w*\n?", "", text)
            text = re.sub(r"\n?```$", "", text)
            text = text.strip()
        if text.startswith("CLARIFICATION:"):
            return ("clarification", text[len("CLARIFICATION:"):].strip(), [], thinking)
        if text.startswith("LIMITATION:"):
            return ("limitation", text[len("LIMITATION:"):].strip(), None, thinking)
        return ("sql", text, thinking)

    def _validate_sql(self, sql: str) -> tuple[str | None, str]:
        """Returns (error_message, possibly_modified_sql). Error is None if OK."""
        normalized = sql.strip().upper()
        if not (normalized.startswith("SELECT") or normalized.startswith("WITH")):
            return "Generated SQL must start with SELECT or WITH.", sql
        if DANGEROUS_KEYWORDS.search(sql):
            return "Generated SQL contains disallowed keywords.", sql
        # Inject LIMIT if missing as a safety net
        if "LIMIT" not in normalized:
            sql = sql.rstrip().rstrip(";") + "\nLIMIT 500;"
        return None, sql

    def _retry_sql(
        self,
        question: str,
        bad_sql: str,
        error: str,
        ctx: QueryLogContext | None = None,
        route: RouteDecision | None = None,
    ) -> tuple[str | None, str | None]:
        """Ask Claude to fix a broken SQL query via the generate_sql tool.
        Returns (fixed_sql, thinking) or (None, None) on failure. Extended
        thinking is forced on here when the feature flag is on — the model
        already failed once, so a reasoning budget is cheap insurance."""
        route = route or RouteDecision()
        messages = [
            {"role": "user", "content": question},
            {"role": "assistant", "content": bad_sql},
            {
                "role": "user",
                "content": f"That SQL produced this error:\n{error}\n\nPlease fix the SQL by calling the generate_sql tool with the corrected query.",
            },
        ]

        # Retry always gets thinking when the feature flag is on — the model
        # already failed once, so the reasoning budget is cheap insurance.
        use_thinking = _extended_thinking_enabled()
        max_tokens = MAX_SQL_TOKENS + (THINKING_BUDGET if use_thinking else 0)
        system_prompt = self.prompts.build_sql_prompt(route)
        create_kwargs = {
            "model": route.sql_model,
            "max_tokens": max_tokens,
            "system": _cached_system(system_prompt),
            "messages": messages,
            "tools": SQL_TOOLS,
            "tool_choice": (
                {"type": "any"} if use_thinking else {"type": "tool", "name": "generate_sql"}
            ),
        }
        if use_thinking:
            create_kwargs["thinking"] = {
                "type": "enabled",
                "budget_tokens": THINKING_BUDGET,
            }

        start = time.perf_counter()
        call_error = None
        response = None
        try:
            response = self.client.messages.create(**create_kwargs)
        except Exception as e:
            call_error = str(e)
            return None, None
        finally:
            latency = (time.perf_counter() - start) * 1000
            if ctx:
                ctx.record_llm_call(
                    call_type="sql_retry",
                    model=route.sql_model,
                    system_prompt=system_prompt,
                    messages=messages,
                    max_tokens=max_tokens,
                    response=response,
                    latency_ms=latency,
                    error=call_error,
                )

        if response.stop_reason == "max_tokens":
            return None, None

        _, thinking = _split_thinking_and_text(response)
        parsed = parse_sql_tool_use(response)
        if parsed is not None and parsed[0] == "sql":
            return parsed[1], thinking

        if ctx:
            try:
                ctx.record_warning("tool_use retry parse failed, using text fallback")
            except Exception:
                pass

        text, _ = _split_thinking_and_text(response)
        if text is None:
            return None, thinking
        text = text.strip()
        if text.startswith("```"):
            text = re.sub(r"^```\w*\n?", "", text)
            text = re.sub(r"\n?```$", "", text)
            text = text.strip()
        return text, thinking

    def _analyze_results(
        self,
        question: str,
        sql: str,
        columns: list[str],
        rows: list[tuple],
        ctx: QueryLogContext | None = None,
        route: RouteDecision | None = None,
    ) -> tuple[str, list[dict], str | None, list[dict], str | None, list[dict]]:
        """Returns (analysis_text, charts_list, tier, blocks, self_check_warning, explorations).

        Calls the `emit_response` tool. Reconstructs `analysis_text` from
        answer/paragraph/pullquote blocks for backwards compat with the log
        viewer and /q/[slug] cached pages. Extracts chart descriptors from
        any `chart`-type blocks for backwards compat with existing frontend
        chart rendering.

        On tool_use parse failure, falls back to the legacy [RESPONSE]
        envelope + [SELF_CHECK] regex parser.
        """
        route = route or RouteDecision()
        # Format results as a readable table (limit to first 30 rows for the prompt)
        display_rows = rows[:30]
        header = " | ".join(columns)
        separator = "-" * len(header)
        data_lines = []
        for row in display_rows:
            data_lines.append(" | ".join(str(v) if v is not None else "NULL" for v in row))

        results_text = f"{header}\n{separator}\n" + "\n".join(data_lines)
        if len(rows) > 30:
            results_text += f"\n... ({len(rows)} total rows, showing first 30)"

        user_message = (
            f"User question: {question}\n\n"
            f"SQL query:\n{sql}\n\n"
            f"Results ({len(rows)} rows):\n{results_text}"
        )

        messages = [{"role": "user", "content": user_message}]

        system_prompt = self.prompts.build_analysis_prompt(route)
        start = time.perf_counter()
        error = None
        response = None
        try:
            response = self.client.messages.create(
                model=route.analysis_model,
                max_tokens=MAX_ANALYSIS_TOKENS,
                system=_cached_system(system_prompt),
                messages=messages,
                tools=ANALYSIS_TOOLS,
                tool_choice={"type": "tool", "name": "emit_response"},
            )
        except Exception as e:
            error = str(e)
            raise
        finally:
            latency = (time.perf_counter() - start) * 1000
            if ctx:
                ctx.record_llm_call(
                    call_type="analysis",
                    model=route.analysis_model,
                    system_prompt=system_prompt,
                    messages=messages,
                    max_tokens=MAX_ANALYSIS_TOKENS,
                    response=response,
                    latency_ms=latency,
                    error=error,
                )

        parsed = parse_analysis_tool_use(response)
        if parsed is not None:
            tier, blocks, self_check, concern_reason, explorations = parsed
            self_check_warning = concern_reason if self_check == "concern" else None
            analysis_text = self._reconstruct_analysis(blocks, "")
            charts_list = self._extract_charts_from_blocks(blocks)
            return analysis_text, charts_list, tier, blocks, self_check_warning, explorations

        if ctx:
            try:
                ctx.record_warning("analysis tool_use parse failed, using text fallback")
            except Exception:
                pass

        return self._analyze_text_fallback(response, ctx)

    def _analyze_text_fallback(
        self,
        response,
        ctx: QueryLogContext | None,
    ) -> tuple[str, list[dict], str | None, list[dict], str | None, list[dict]]:
        """Legacy [RESPONSE] envelope + [SELF_CHECK] regex parser kept for one
        release cycle."""
        text_block = None
        for block in response.content:
            btype = getattr(block, "type", None) or (
                block.get("type") if isinstance(block, dict) else None
            )
            if btype == "text":
                text_block = getattr(block, "text", None) or (
                    block.get("text") if isinstance(block, dict) else None
                )
                if text_block:
                    break
        raw_text = (text_block or "").strip()

        self_check_warning = None
        if "[SELF_CHECK:" in raw_text:
            check_match = re.search(r"\[SELF_CHECK:\s*CONCERN:\s*(.+?)\]", raw_text)
            if check_match:
                self_check_warning = check_match.group(1).strip()
            raw_text = re.sub(r"\[SELF_CHECK:[^\]]*\]", "", raw_text).strip()

        tier, blocks = self._parse_response_envelope(raw_text, ctx)
        analysis_text = self._reconstruct_analysis(blocks, raw_text)
        charts_list = self._extract_charts_from_blocks(blocks)
        return analysis_text, charts_list, tier, blocks, self_check_warning, []

    @staticmethod
    def _parse_response_envelope(
        raw_text: str,
        ctx: QueryLogContext | None = None,
    ) -> tuple[str, list[dict]]:
        """Parse the [RESPONSE]{...}[/RESPONSE] envelope. On malformed JSON or
        missing envelope, returns a lookup-tier fallback with a single paragraph
        block containing the raw text."""
        envelope_match = re.search(
            r"\[RESPONSE\](.*?)\[/RESPONSE\]",
            raw_text,
            re.DOTALL,
        )

        def _fallback(reason: str) -> tuple[str, list[dict]]:
            if ctx:
                try:
                    ctx.record_warning(f"Analysis envelope parse failed: {reason}")
                except Exception:
                    pass
            text = raw_text.strip()
            if not text:
                text = "(analysis unavailable)"
            return "lookup", [{"type": "paragraph", "text": text}]

        if not envelope_match:
            return _fallback("no [RESPONSE] tag")

        body = envelope_match.group(1).strip()
        # Tolerate code fences around the JSON
        if body.startswith("```"):
            body = re.sub(r"^```\w*\n?", "", body)
            body = re.sub(r"\n?```$", "", body).strip()

        try:
            payload = json.loads(body)
        except (json.JSONDecodeError, ValueError) as e:
            return _fallback(f"json decode error: {e}")

        if not isinstance(payload, dict):
            return _fallback("payload not an object")

        tier = payload.get("tier")
        if tier not in ("lookup", "analytical", "editorial"):
            return _fallback(f"invalid tier: {tier!r}")

        blocks = payload.get("blocks")
        if not isinstance(blocks, list) or not blocks:
            return _fallback("blocks missing or empty")

        # Light structural validation — each block must be a dict with a string type.
        cleaned_blocks: list[dict] = []
        for b in blocks:
            if isinstance(b, dict) and isinstance(b.get("type"), str):
                cleaned_blocks.append(b)
        if not cleaned_blocks:
            return _fallback("no valid blocks")

        return tier, cleaned_blocks

    @staticmethod
    def _reconstruct_analysis(blocks: list[dict], fallback_text: str) -> str:
        """Flatten answer/paragraph/pullquote/heading/dek block text into a
        plain string for backwards compat with log viewer + /q/[slug] + cache.
        Blank lines separate blocks."""
        if not blocks:
            return fallback_text.strip()

        text_keys = {"answer", "heading", "dek", "paragraph", "pullquote"}
        parts: list[str] = []
        for b in blocks:
            btype = b.get("type")
            if btype in text_keys:
                text = b.get("text")
                if isinstance(text, str) and text.strip():
                    parts.append(text.strip())
        if not parts:
            return fallback_text.strip()
        return "\n\n".join(parts)

    @staticmethod
    def _extract_charts_from_blocks(blocks: list[dict]) -> list[dict]:
        """Collect every `chart` block's inner ChartDescriptor for backwards
        compat with the existing `response.charts` field consumed by the
        frontend's chart heuristics layer."""
        charts: list[dict] = []
        for b in blocks:
            if b.get("type") != "chart":
                continue
            chart = b.get("chart")
            if isinstance(chart, dict) and chart.get("type") and chart.get("labelColumn"):
                charts.append(chart)
        return charts
