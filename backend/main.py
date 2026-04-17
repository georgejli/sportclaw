"""FastAPI backend for the NFL analytics query engine."""

import dataclasses
import json
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend.cache import QueryCache, regenerate_in_background
from backend.db import get_connection, get_writable_connection
from backend.query_engine import QueryEngine
from backend.query_logger import LOG_DIR, QueryLogger

engine: QueryEngine | None = None
cache: QueryCache | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global engine, cache
    conn = get_connection()
    w_conn = get_writable_connection()
    logger = QueryLogger()
    engine = QueryEngine(conn, logger=logger)
    cache = QueryCache(w_conn)
    yield
    conn.close()
    w_conn.close()


app = FastAPI(title="Sportclaw NFL Analytics", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class QueryRequest(BaseModel):
    question: str
    conversation_history: list[dict] = []  # [{role: "user"|"assistant", content: str}]
    session_id: str | None = None  # For rate limiting


class QueryResponse(BaseModel):
    query_id: str | None = None
    question: str
    response_type: str = "answer"  # "answer" | "clarification" | "limitation"

    # SQL layer
    sql: str | None = None
    columns: list[str] = []
    rows: list[list] = []

    # Intelligence layer
    thinking: str | None = None      # Internal reasoning (expandable in UI)
    analysis: str | None = None      # User-visible prose
    clarification: str | None = None  # Follow-up question if ambiguous
    clarification_options: list[str] = []  # Candidate answers as clickable chips
    limitation: str | None = None    # Data limitation explanation
    limitation_alternative: str | None = None  # What we CAN offer instead

    # Visualization layer (list of chart descriptors from LLM)
    charts: list[dict] = []

    # Phase 1 rebuild: block-based editorial content model
    tier: str | None = None  # "lookup" | "analytical" | "editorial"
    blocks: list[dict] = []
    explorations: list[dict] = []  # Follow-up question suggestions

    # Router decision (Haiku classifier output) — surfaced for debugging + UI badges
    route: dict | None = None

    warning: str | None = None
    error: str | None = None
    cached: bool = False
    slug: str | None = None


class RateLimiter:
    """Simple in-memory rate limiter. Tracks timestamps per session_id."""

    def __init__(self, max_requests: int = 20, window_seconds: int = 600):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._requests: dict[str, list[float]] = defaultdict(list)

    def is_allowed(self, session_id: str | None) -> bool:
        """Check if a request is allowed. Returns True if allowed."""
        if session_id is None:
            return True
        now = time.time()
        cutoff = now - self.window_seconds
        # Clean up old timestamps and check
        timestamps = self._requests[session_id]
        self._requests[session_id] = [t for t in timestamps if t > cutoff]
        if len(self._requests[session_id]) >= self.max_requests:
            return False
        self._requests[session_id].append(now)
        return True


rate_limiter = RateLimiter(max_requests=20, window_seconds=600)


@app.post("/api/query", response_model=QueryResponse)
async def query(req: QueryRequest):
    # Rate limit check
    if not rate_limiter.is_allowed(req.session_id):
        return QueryResponse(
            question=req.question,
            error="Rate limit exceeded. Please wait before sending more queries.",
        )

    # Check cache first
    cached_response, is_stale = cache.get(req.question)
    if cached_response and not is_stale:
        cached_response["cached"] = True
        return QueryResponse(**{k: v for k, v in cached_response.items() if k != "_cache_meta"})

    if cached_response and is_stale:
        # Serve stale, regenerate in background
        regenerate_in_background(cache, engine, req.question)
        cached_response["cached"] = True
        return QueryResponse(**{k: v for k, v in cached_response.items() if k != "_cache_meta"})

    # Cache miss — run the full pipeline
    result = engine.ask(req.question, conversation_history=req.conversation_history or None)
    response = QueryResponse(
        query_id=result.query_id,
        question=result.question,
        response_type=result.response_type,
        sql=result.sql,
        columns=result.columns,
        rows=[list(row) for row in result.rows],
        thinking=result.thinking,
        analysis=result.analysis,
        clarification=result.clarification,
        clarification_options=result.clarification_options,
        limitation=result.limitation,
        limitation_alternative=result.limitation_alternative,
        charts=result.charts,
        tier=result.tier,
        blocks=result.blocks,
        explorations=result.explorations,
        route=dataclasses.asdict(result.route) if result.route is not None else None,
        warning=result.warning,
        error=result.error,
    )

    # Cache successful responses (no errors)
    if not result.error:
        slug = cache.put_unique_slug(req.question, response.model_dump())
        response.slug = slug

    return response


@app.get("/api/cache/{slug}")
async def get_cached(slug: str):
    """Fetch a cached response by slug — used by frontend SSR."""
    entry = cache.get_by_slug(slug)
    if not entry:
        return {"error": "Not found", "slug": slug}
    return entry


@app.get("/api/cache")
async def list_cached(sort: str = "popular", limit: int = 50):
    """List cached queries for sitemap/discovery pages."""
    if sort == "recent":
        return {"queries": cache.list_recent(limit)}
    return {"queries": cache.list_popular(limit)}


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/api/debug/queries")
async def debug_queries(limit: int = 20, date: str | None = None):
    """Return recent query log entries for debugging."""
    if not LOG_DIR.exists():
        return {"entries": []}

    if date:
        log_files = [LOG_DIR / f"queries-{date}.jsonl"]
    else:
        log_files = sorted(LOG_DIR.glob("queries-*.jsonl"), reverse=True)

    entries = []
    for f in log_files:
        if not f.exists():
            continue
        lines = f.read_text().strip().split("\n")
        for line in reversed(lines):
            if line.strip():
                entries.append(json.loads(line))
            if len(entries) >= limit:
                break
        if len(entries) >= limit:
            break

    return {"entries": entries}


@app.get("/api/debug/queries/{query_id}")
async def debug_query_detail(query_id: str):
    """Return full log for a specific query by ID."""
    if not LOG_DIR.exists():
        return {"error": "No logs found"}

    for f in sorted(LOG_DIR.glob("queries-*.jsonl"), reverse=True):
        for line in f.read_text().strip().split("\n"):
            if not line.strip():
                continue
            entry = json.loads(line)
            if entry.get("query_id") == query_id:
                return entry

    return {"error": "Query not found"}
