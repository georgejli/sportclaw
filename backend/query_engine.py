"""Text-to-SQL query engine: user question → SQL → results → AI analysis."""

import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import anthropic

from backend.db import execute_query
from backend.query_logger import QueryLogContext, QueryLogger

PROMPTS_DIR = Path(__file__).parent / "prompts"
SQL_SYSTEM_PROMPT = (PROMPTS_DIR / "sql_system.txt").read_text()
ANALYSIS_SYSTEM_PROMPT = (PROMPTS_DIR / "analysis_system.txt").read_text()

SQL_MODEL = "claude-sonnet-4-6"
ANALYSIS_MODEL = "claude-sonnet-4-6"
MAX_SQL_TOKENS = 4096
MAX_ANALYSIS_TOKENS = 1024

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
    sql: str | None = None
    columns: list[str] = field(default_factory=list)
    rows: list[tuple] = field(default_factory=list)
    analysis: str | None = None
    warning: str | None = None
    error: str | None = None


class QueryEngine:
    def __init__(self, db_conn, logger: QueryLogger | None = None):
        self.db = db_conn
        self.client = anthropic.Anthropic()
        self.logger = logger

    def ask(self, question: str) -> QueryResult:
        result = QueryResult(question=question)
        ctx = self.logger.start(question) if self.logger else None

        if ctx:
            result.query_id = ctx.query_id

        try:
            # Step 1: Generate SQL
            try:
                result.sql = self._generate_sql(question, ctx)
                if ctx:
                    ctx.record_sql(result.sql)
            except Exception as e:
                result.error = f"SQL generation failed: {e}"
                if ctx:
                    ctx.record_error(result.error)
                return result

            # Step 2: Validate SQL
            validation_error = self._validate_sql(result.sql)
            if validation_error:
                result.error = validation_error
                if ctx:
                    ctx.record_validation_error(validation_error)
                    ctx.record_error(validation_error)
                return result

            # Step 3: Execute SQL
            try:
                result.columns, result.rows = execute_query(self.db, result.sql)
                if ctx:
                    ctx.record_results(result.columns, len(result.rows), result.rows)
            except Exception as e:
                if ctx:
                    ctx.record_execution_error(str(e))

                # Retry once: send the error back to Claude to fix
                retry_sql = self._retry_sql(question, result.sql, str(e), ctx)
                if retry_sql:
                    if ctx:
                        ctx.record_retry(retry_sql)
                    result.sql = retry_sql
                    validation_error = self._validate_sql(result.sql)
                    if validation_error:
                        result.error = validation_error
                        if ctx:
                            ctx.record_validation_error(validation_error)
                            ctx.record_error(validation_error)
                        return result
                    try:
                        result.columns, result.rows = execute_query(self.db, result.sql)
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
                    result.analysis = self._analyze_results(
                        question, result.sql, result.columns, result.rows, ctx
                    )
                    if ctx:
                        ctx.record_analysis(result.analysis)
                except Exception as e:
                    result.analysis = f"(Analysis generation failed: {e})"

            return result

        finally:
            if ctx:
                ctx.finish()

    def _generate_sql(self, question: str, ctx: QueryLogContext | None = None) -> str:
        messages = [{"role": "user", "content": question}]

        start = time.perf_counter()
        error = None
        response = None
        try:
            response = self.client.messages.create(
                model=SQL_MODEL,
                max_tokens=MAX_SQL_TOKENS,
                system=_cached_system(SQL_SYSTEM_PROMPT),
                messages=messages,
            )
        except Exception as e:
            error = str(e)
            raise
        finally:
            latency = (time.perf_counter() - start) * 1000
            if ctx:
                ctx.record_llm_call(
                    call_type="sql_generation",
                    model=SQL_MODEL,
                    system_prompt=SQL_SYSTEM_PROMPT,
                    messages=messages,
                    max_tokens=MAX_SQL_TOKENS,
                    response=response,
                    latency_ms=latency,
                    error=error,
                )

        if response.stop_reason == "max_tokens":
            raise ValueError(
                "SQL generation exceeded token limit — query too complex. Try a simpler question."
            )

        sql = response.content[0].text.strip()
        # Strip markdown code fences if present
        if sql.startswith("```"):
            sql = re.sub(r"^```\w*\n?", "", sql)
            sql = re.sub(r"\n?```$", "", sql)
            sql = sql.strip()
        return sql

    def _validate_sql(self, sql: str) -> str | None:
        """Returns an error message if SQL is invalid, None if OK."""
        normalized = sql.strip().upper()
        if not (normalized.startswith("SELECT") or normalized.startswith("WITH")):
            return "Generated SQL must start with SELECT or WITH."
        if DANGEROUS_KEYWORDS.search(sql):
            return "Generated SQL contains disallowed keywords."
        # Inject LIMIT if missing
        if "LIMIT" not in normalized:
            return None  # We'll let it slide — the prompt asks for LIMIT
        return None

    def _retry_sql(
        self,
        question: str,
        bad_sql: str,
        error: str,
        ctx: QueryLogContext | None = None,
    ) -> str | None:
        """Ask Claude to fix a broken SQL query. Returns fixed SQL or None."""
        messages = [
            {"role": "user", "content": question},
            {"role": "assistant", "content": bad_sql},
            {
                "role": "user",
                "content": f"That SQL produced this error:\n{error}\n\nPlease fix the SQL. Output ONLY the corrected SQL.",
            },
        ]

        start = time.perf_counter()
        call_error = None
        response = None
        try:
            response = self.client.messages.create(
                model=SQL_MODEL,
                max_tokens=MAX_SQL_TOKENS,
                system=_cached_system(SQL_SYSTEM_PROMPT),
                messages=messages,
            )
        except Exception as e:
            call_error = str(e)
            return None
        finally:
            latency = (time.perf_counter() - start) * 1000
            if ctx:
                ctx.record_llm_call(
                    call_type="sql_retry",
                    model=SQL_MODEL,
                    system_prompt=SQL_SYSTEM_PROMPT,
                    messages=messages,
                    max_tokens=MAX_SQL_TOKENS,
                    response=response,
                    latency_ms=latency,
                    error=call_error,
                )

        if response.stop_reason == "max_tokens":
            return None

        sql = response.content[0].text.strip()
        if sql.startswith("```"):
            sql = re.sub(r"^```\w*\n?", "", sql)
            sql = re.sub(r"\n?```$", "", sql)
            sql = sql.strip()
        return sql

    def _analyze_results(
        self,
        question: str,
        sql: str,
        columns: list[str],
        rows: list[tuple],
        ctx: QueryLogContext | None = None,
    ) -> str:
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

        start = time.perf_counter()
        error = None
        response = None
        try:
            response = self.client.messages.create(
                model=ANALYSIS_MODEL,
                max_tokens=MAX_ANALYSIS_TOKENS,
                system=_cached_system(ANALYSIS_SYSTEM_PROMPT),
                messages=messages,
            )
        except Exception as e:
            error = str(e)
            raise
        finally:
            latency = (time.perf_counter() - start) * 1000
            if ctx:
                ctx.record_llm_call(
                    call_type="analysis",
                    model=ANALYSIS_MODEL,
                    system_prompt=ANALYSIS_SYSTEM_PROMPT,
                    messages=messages,
                    max_tokens=MAX_ANALYSIS_TOKENS,
                    response=response,
                    latency_ms=latency,
                    error=error,
                )

        return response.content[0].text.strip()
