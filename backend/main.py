"""FastAPI backend for the NFL analytics query engine."""

import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend.db import get_connection
from backend.query_engine import QueryEngine
from backend.query_logger import LOG_DIR, QueryLogger

engine: QueryEngine | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global engine
    conn = get_connection()
    logger = QueryLogger()
    engine = QueryEngine(conn, logger=logger)
    yield
    conn.close()


app = FastAPI(title="Sportclaw NFL Analytics", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class QueryRequest(BaseModel):
    question: str


class QueryResponse(BaseModel):
    query_id: str | None = None
    question: str
    sql: str | None = None
    columns: list[str] = []
    rows: list[list] = []
    analysis: str | None = None
    warning: str | None = None
    error: str | None = None


@app.post("/api/query", response_model=QueryResponse)
async def query(req: QueryRequest):
    result = engine.ask(req.question)
    return QueryResponse(
        query_id=result.query_id,
        question=result.question,
        sql=result.sql,
        columns=result.columns,
        rows=[list(row) for row in result.rows],
        analysis=result.analysis,
        warning=result.warning,
        error=result.error,
    )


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
