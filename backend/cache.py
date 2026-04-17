"""Query response cache for SSR/SEO.

Stores full query responses in Postgres keyed by a URL-friendly slug.
Serves cached results instantly; regenerates stale entries (>7 days) in background.
"""

import json
import logging
import re
import threading
import unicodedata
from datetime import datetime, timedelta, timezone

import psycopg2.extras

logger = logging.getLogger("sportclaw.cache")

STALE_THRESHOLD = timedelta(days=7)
MAX_SLUG_LENGTH = 180


def normalize_question(question: str) -> str:
    """Normalize a question for dedup: lowercase, strip punctuation, collapse whitespace."""
    text = question.lower().strip()
    text = re.sub(r"[^\w\s]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text


def slugify(question: str) -> str:
    """Convert a question to a URL-friendly slug."""
    text = unicodedata.normalize("NFKD", question)
    text = text.encode("ascii", "ignore").decode("ascii")
    text = text.lower().strip()
    # Remove common filler words for shorter slugs
    text = re.sub(r"\b(what|how|did|does|do|is|are|was|were|the|a|an|in|of|for|to|and|or|by|with|on|at)\b", "", text)
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[-\s]+", "-", text).strip("-")
    if len(text) > MAX_SLUG_LENGTH:
        text = text[:MAX_SLUG_LENGTH].rsplit("-", 1)[0]
    return text or "query"


class QueryCache:
    def __init__(self, writable_conn):
        self.conn = writable_conn

    def get(self, question: str) -> tuple[dict | None, bool]:
        """Look up a cached response by question.

        Returns (response_dict, is_stale). Returns (None, False) on miss.
        """
        normalized = normalize_question(question)
        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """SELECT slug, response_json, updated_at, hit_count
                   FROM query_cache
                   WHERE question_normalized = %s""",
                (normalized,),
            )
            row = cur.fetchone()

        if not row:
            return None, False

        # Bump hit count
        with self.conn.cursor() as cur:
            cur.execute(
                "UPDATE query_cache SET hit_count = hit_count + 1 WHERE question_normalized = %s",
                (normalized,),
            )

        response = row["response_json"]
        age = datetime.now(timezone.utc) - row["updated_at"]
        is_stale = age > STALE_THRESHOLD
        return response, is_stale

    def get_by_slug(self, slug: str) -> dict | None:
        """Look up a cached response by slug (for SSR page rendering)."""
        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """SELECT question, response_json, updated_at, hit_count
                   FROM query_cache
                   WHERE slug = %s""",
                (slug,),
            )
            row = cur.fetchone()

        if not row:
            return None

        # Bump hit count
        with self.conn.cursor() as cur:
            cur.execute(
                "UPDATE query_cache SET hit_count = hit_count + 1 WHERE slug = %s",
                (slug,),
            )

        response = row["response_json"]
        response["_cache_meta"] = {
            "slug": slug,
            "question": row["question"],
            "updated_at": row["updated_at"].isoformat(),
            "hit_count": row["hit_count"] + 1,
        }
        return response

    def put(self, question: str, response: dict) -> str:
        """Store a query response in cache. Returns the slug."""
        normalized = normalize_question(question)
        slug = slugify(question)
        response_json = json.dumps(response, default=str)

        with self.conn.cursor() as cur:
            cur.execute(
                """INSERT INTO query_cache (slug, question, question_normalized, response_json)
                   VALUES (%s, %s, %s, %s::jsonb)
                   ON CONFLICT (question_normalized) DO UPDATE SET
                       response_json = EXCLUDED.response_json,
                       updated_at = NOW(),
                       hit_count = query_cache.hit_count + 1
                   RETURNING slug""",
                (slug, question, normalized, response_json),
            )
            # If slug conflicts (different question, same slug), append a suffix
            result = cur.fetchone()

        logger.info("Cached response for '%s' → /q/%s", question[:60], slug)
        return slug

    def put_unique_slug(self, question: str, response: dict) -> str:
        """Store with slug collision handling."""
        normalized = normalize_question(question)
        base_slug = slugify(question)
        slug = base_slug
        response_json = json.dumps(response, default=str)

        for i in range(10):
            try:
                with self.conn.cursor() as cur:
                    cur.execute(
                        """INSERT INTO query_cache (slug, question, question_normalized, response_json)
                           VALUES (%s, %s, %s, %s::jsonb)
                           ON CONFLICT (question_normalized) DO UPDATE SET
                               response_json = EXCLUDED.response_json,
                               updated_at = NOW(),
                               hit_count = query_cache.hit_count + 1
                           RETURNING slug""",
                        (slug, question, normalized, response_json),
                    )
                    return cur.fetchone()[0]
            except psycopg2.errors.UniqueViolation:
                # Slug collision with a different question — append suffix
                self.conn.rollback() if not self.conn.autocommit else None
                slug = f"{base_slug}-{i + 2}"

        return slug

    def list_popular(self, limit: int = 50) -> list[dict]:
        """Return most-hit cached queries for sitemap/discovery."""
        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """SELECT slug, question, hit_count, updated_at
                   FROM query_cache
                   ORDER BY hit_count DESC
                   LIMIT %s""",
                (limit,),
            )
            rows = cur.fetchall()

        return [
            {
                "slug": r["slug"],
                "question": r["question"],
                "hit_count": r["hit_count"],
                "updated_at": r["updated_at"].isoformat(),
            }
            for r in rows
        ]

    def list_recent(self, limit: int = 50) -> list[dict]:
        """Return recently updated cached queries."""
        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """SELECT slug, question, hit_count, updated_at
                   FROM query_cache
                   ORDER BY updated_at DESC
                   LIMIT %s""",
                (limit,),
            )
            rows = cur.fetchall()

        return [
            {
                "slug": r["slug"],
                "question": r["question"],
                "hit_count": r["hit_count"],
                "updated_at": r["updated_at"].isoformat(),
            }
            for r in rows
        ]


def regenerate_in_background(cache: "QueryCache", engine, question: str):
    """Fire-and-forget: re-run the query and update the cache."""
    def _run():
        try:
            logger.info("Background regenerating: %s", question[:60])
            result = engine.ask(question)
            if not result.error:
                import dataclasses
                response = {
                    "query_id": result.query_id,
                    "question": result.question,
                    "response_type": result.response_type,
                    "sql": result.sql,
                    "columns": result.columns,
                    "rows": [list(row) for row in result.rows],
                    "thinking": result.thinking,
                    "analysis": result.analysis,
                    "clarification": result.clarification,
                    "clarification_options": result.clarification_options,
                    "limitation": result.limitation,
                    "limitation_alternative": result.limitation_alternative,
                    "charts": result.charts,
                    "tier": result.tier,
                    "blocks": result.blocks,
                    "explorations": result.explorations,
                    "route": dataclasses.asdict(result.route) if result.route else None,
                    "warning": result.warning,
                    "error": result.error,
                }
                cache.put_unique_slug(question, response)
                logger.info("Background regeneration complete: %s", question[:60])
            else:
                logger.warning("Background regeneration failed: %s — %s", question[:60], result.error)
        except Exception:
            logger.exception("Background regeneration error: %s", question[:60])

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
