"""Structured query lifecycle logging for the text-to-SQL pipeline.

Logs every query to daily JSONL files in logs/ with full LLM call details,
SQL, errors, timing, and token counts.
"""

import json
import logging
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger("sportclaw")

LOG_DIR = Path(__file__).parent.parent / "logs"


@dataclass
class LLMCallRecord:
    """One Claude API call."""

    call_type: str  # sql_generation, sql_retry, analysis
    model: str
    system_prompt: str
    messages: list[dict]
    max_tokens: int = 0
    response_text: str | None = None
    response_id: str | None = None
    response_model: str | None = None
    stop_reason: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    latency_ms: float = 0.0
    error: str | None = None
    tool_uses: list[dict] = field(default_factory=list)


@dataclass
class QueryLogEntry:
    """Complete log for one query lifecycle."""

    query_id: str = ""
    timestamp: str = ""
    question: str = ""
    llm_calls: list[LLMCallRecord] = field(default_factory=list)
    generated_sql: str | None = None
    sql_validation_error: str | None = None
    sql_execution_error: str | None = None
    retry_attempted: bool = False
    retry_sql: str | None = None
    result_row_count: int | None = None
    result_columns: list[str] | None = None
    result_sample_rows: list[list] | None = None
    analysis: str | None = None
    total_latency_ms: float = 0.0
    warning: str | None = None
    final_error: str | None = None


class QueryLogContext:
    """Accumulates logging data for a single query. Created per-request."""

    def __init__(self, question: str, log_dir: Path):
        self._log_dir = log_dir
        self._start_time = time.perf_counter()
        self.entry = QueryLogEntry(
            query_id=str(uuid.uuid4()),
            timestamp=datetime.now(timezone.utc).isoformat(),
            question=question,
        )

    @property
    def query_id(self) -> str:
        return self.entry.query_id

    def record_llm_call(
        self,
        call_type: str,
        model: str,
        system_prompt: str,
        messages: list[dict],
        max_tokens: int = 0,
        response=None,
        latency_ms: float = 0.0,
        error: str | None = None,
    ):
        """Record a Claude API call with full request/response details."""
        record = LLMCallRecord(
            call_type=call_type,
            model=model,
            system_prompt=system_prompt,
            messages=messages,
            max_tokens=max_tokens,
            latency_ms=latency_ms,
            error=error,
        )

        if response is not None:
            # Extract text + tool_use blocks from response content
            texts = []
            tool_uses = []
            for block in response.content:
                btype = getattr(block, "type", None)
                if btype == "text":
                    texts.append(block.text)
                elif btype == "tool_use":
                    tool_uses.append({
                        "name": getattr(block, "name", None),
                        "input": getattr(block, "input", None),
                    })
            record.response_text = "\n".join(texts) if texts else None
            if tool_uses:
                record.tool_uses = tool_uses

            # Response metadata
            record.response_id = getattr(response, "id", None)
            record.response_model = getattr(response, "model", None)
            record.stop_reason = getattr(response, "stop_reason", None)

            # Extract token usage (including prompt cache metrics)
            if hasattr(response, "usage") and response.usage:
                record.input_tokens = response.usage.input_tokens
                record.output_tokens = response.usage.output_tokens
                record.cache_creation_input_tokens = getattr(
                    response.usage, "cache_creation_input_tokens", 0
                ) or 0
                record.cache_read_input_tokens = getattr(
                    response.usage, "cache_read_input_tokens", 0
                ) or 0

        self.entry.llm_calls.append(record)

        # Console logging
        cache_info = ""
        if record.cache_read_input_tokens:
            cache_info = f" cache_read={record.cache_read_input_tokens}"
        elif record.cache_creation_input_tokens:
            cache_info = f" cache_write={record.cache_creation_input_tokens}"
        tokens = f"in={record.input_tokens} out={record.output_tokens}{cache_info}"
        if error:
            logger.warning(
                "[%s] LLM %s FAILED (%.0fms, %s): %s",
                self.entry.query_id[:8],
                call_type,
                latency_ms,
                tokens,
                error,
            )
        else:
            logger.info(
                "[%s] LLM %s OK (%.0fms, %s)",
                self.entry.query_id[:8],
                call_type,
                latency_ms,
                tokens,
            )

    def record_sql(self, sql: str):
        self.entry.generated_sql = sql

    def record_validation_error(self, error: str):
        self.entry.sql_validation_error = error
        logger.warning("[%s] SQL validation failed: %s", self.entry.query_id[:8], error)

    def record_execution_error(self, error: str):
        self.entry.sql_execution_error = error
        logger.warning("[%s] SQL execution failed: %s", self.entry.query_id[:8], error)

    def record_retry(self, retry_sql: str):
        self.entry.retry_attempted = True
        self.entry.retry_sql = retry_sql
        logger.info("[%s] Retrying with fixed SQL", self.entry.query_id[:8])

    def record_results(self, columns: list[str], row_count: int, sample_rows: list[tuple] | None = None):
        self.entry.result_columns = columns
        self.entry.result_row_count = row_count
        if sample_rows:
            self.entry.result_sample_rows = [
                [str(v) if v is not None else None for v in row]
                for row in sample_rows[:5]
            ]
        logger.info(
            "[%s] Query returned %d rows", self.entry.query_id[:8], row_count
        )

    def record_analysis(self, analysis: str):
        self.entry.analysis = analysis

    def record_warning(self, warning: str):
        self.entry.warning = warning
        logger.warning("[%s] %s", self.entry.query_id[:8], warning)

    def record_error(self, error: str):
        self.entry.final_error = error

    def finish(self):
        """Compute total latency and flush entry to JSONL file."""
        self.entry.total_latency_ms = (
            time.perf_counter() - self._start_time
        ) * 1000

        # Write to daily JSONL file
        self._log_dir.mkdir(parents=True, exist_ok=True)
        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        log_file = self._log_dir / f"queries-{date_str}.jsonl"

        entry_dict = asdict(self.entry)
        with open(log_file, "a") as f:
            f.write(json.dumps(entry_dict, default=str) + "\n")

        logger.info(
            "[%s] Query complete (%.0fms total)%s",
            self.entry.query_id[:8],
            self.entry.total_latency_ms,
            f" ERROR: {self.entry.final_error}" if self.entry.final_error else "",
        )


class QueryLogger:
    """Factory that creates per-request QueryLogContext instances."""

    def __init__(self, log_dir: Path | None = None):
        self.log_dir = log_dir or LOG_DIR
        self.log_dir.mkdir(parents=True, exist_ok=True)

        # Configure console logging if not already configured
        if not logger.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(
                logging.Formatter("%(asctime)s %(levelname)s %(message)s")
            )
            logger.addHandler(handler)
            logger.setLevel(logging.INFO)

    def start(self, question: str) -> QueryLogContext:
        """Begin tracking a new query. Returns a context to accumulate data."""
        ctx = QueryLogContext(question, self.log_dir)
        logger.info("[%s] New query: %s", ctx.query_id[:8], question)
        return ctx
