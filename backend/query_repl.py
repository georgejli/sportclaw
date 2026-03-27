#!/usr/bin/env python3
"""Interactive REPL for testing the text-to-SQL query engine."""

import sys
from pathlib import Path

# Allow running from project root: python backend/query_repl.py
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.db import get_connection
from backend.query_engine import QueryEngine
from backend.query_logger import QueryLogger


def format_table(columns: list[str], rows: list[tuple], max_col_width: int = 30) -> str:
    """Format query results as an aligned text table."""
    if not rows:
        return "(no results)"

    # Convert to strings, truncate long values
    str_rows = []
    for row in rows:
        str_row = []
        for v in row:
            s = str(v) if v is not None else "NULL"
            if len(s) > max_col_width:
                s = s[: max_col_width - 3] + "..."
            str_row.append(s)
        str_rows.append(str_row)

    # Compute column widths
    widths = [min(len(c), max_col_width) for c in columns]
    for row in str_rows:
        for i, v in enumerate(row):
            widths[i] = max(widths[i], len(v))

    # Build output
    header = " | ".join(c.ljust(widths[i]) for i, c in enumerate(columns))
    separator = "-+-".join("-" * w for w in widths)
    lines = [header, separator]
    for row in str_rows:
        lines.append(" | ".join(v.ljust(widths[i]) for i, v in enumerate(row)))

    return "\n".join(lines)


def main():
    print("Connecting to database...")
    conn = get_connection()
    logger = QueryLogger()
    engine = QueryEngine(conn, logger=logger)
    print("Ready! Type a question about NFL stats (or 'quit' to exit).\n")

    while True:
        try:
            question = input("🏈 > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            break

        if not question:
            continue
        if question.lower() in ("quit", "exit", "q"):
            print("Bye!")
            break

        print("\nGenerating SQL...")
        result = engine.ask(question)

        # Show query ID for log correlation
        if result.query_id:
            print(f"\n[query_id: {result.query_id}]")

        # Show SQL
        if result.sql:
            print(f"\n--- SQL ---\n{result.sql}")

        # Show error
        if result.error:
            print(f"\n❌ Error: {result.error}")
            print()
            continue

        # Show results
        print(f"\n--- Results ({len(result.rows)} rows) ---")
        print(format_table(result.columns, result.rows))

        # Show analysis
        if result.analysis:
            print(f"\n--- Analysis ---\n{result.analysis}")

        print()


if __name__ == "__main__":
    main()
