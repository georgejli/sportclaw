"""Database connection and read-only query execution for the query engine."""

import os

import psycopg2
import psycopg2.extras

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://sportclaw:sportclaw@localhost:5432/sportclaw",
)

DEFAULT_STATEMENT_TIMEOUT_MS = 5000


def get_connection():
    conn = psycopg2.connect(DATABASE_URL)
    conn.set_session(readonly=True, autocommit=True)
    return conn


def get_writable_connection():
    """Connection for cache writes. NOT for user-generated SQL."""
    conn = psycopg2.connect(DATABASE_URL)
    conn.set_session(autocommit=True)
    return conn


def execute_query(
    conn,
    sql: str,
    statement_timeout_ms: int = DEFAULT_STATEMENT_TIMEOUT_MS,
) -> tuple[list[str], list[tuple]]:
    """Execute a read-only SQL query with a per-call statement timeout.

    Returns (column_names, rows).
    Raises psycopg2.Error on failure.
    """
    with conn.cursor() as cur:
        cur.execute(f"SET statement_timeout = '{int(statement_timeout_ms)}'")
        cur.execute(sql)
        columns = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
    return columns, rows
