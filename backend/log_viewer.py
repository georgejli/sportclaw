#!/usr/bin/env python3
"""CLI tool for browsing query logs.

Usage:
    python -m backend.log_viewer                    # last 10 queries (summary)
    python -m backend.log_viewer --id <query_id>    # full detail for one query
    python -m backend.log_viewer --errors           # only failed queries
    python -m backend.log_viewer --date 2026-03-27  # queries from a specific date
    python -m backend.log_viewer --sql              # show generated SQL
    python -m backend.log_viewer --prompts          # show full prompts sent to Claude
"""

import argparse
import json
import sys
from pathlib import Path

LOG_DIR = Path(__file__).parent.parent / "logs"


def load_entries(date: str | None = None, limit: int = 50) -> list[dict]:
    """Load log entries from JSONL files, newest first."""
    if not LOG_DIR.exists():
        return []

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

    return entries


def find_entry(query_id: str) -> dict | None:
    """Find a specific entry by query_id (prefix match)."""
    if not LOG_DIR.exists():
        return None

    for f in sorted(LOG_DIR.glob("queries-*.jsonl"), reverse=True):
        for line in f.read_text().strip().split("\n"):
            if not line.strip():
                continue
            entry = json.loads(line)
            if entry.get("query_id", "").startswith(query_id):
                return entry

    return None


def print_summary(entry: dict):
    """Print a one-line summary of a query."""
    qid = entry.get("query_id", "?")[:8]
    question = entry.get("question", "?")
    latency = entry.get("total_latency_ms", 0)
    rows = entry.get("result_row_count")
    error = entry.get("final_error")

    warning = entry.get("warning")
    if error:
        status = f"ERR: {error}"
    elif warning:
        status = f"WARN: {warning}"
    else:
        status = f"{rows} rows"
    total_tokens = sum(
        c.get("input_tokens", 0) + c.get("output_tokens", 0)
        for c in entry.get("llm_calls", [])
    )

    print(f"  {qid}  {latency:6.0f}ms  {total_tokens:5d}tok  {status:30s}  {question}")


def print_detail(entry: dict, show_sql: bool = True, show_prompts: bool = False):
    """Print full detail for a query."""
    print(f"\n{'='*80}")
    print(f"Query ID:  {entry.get('query_id')}")
    print(f"Time:      {entry.get('timestamp')}")
    print(f"Question:  {entry.get('question')}")
    print(f"Latency:   {entry.get('total_latency_ms', 0):.0f}ms")

    if entry.get("final_error"):
        print(f"Error:     {entry['final_error']}")

    # LLM calls
    for i, call in enumerate(entry.get("llm_calls", [])):
        print(f"\n--- LLM Call {i+1}: {call.get('call_type')} ---")
        print(f"  Model:    {call.get('model')}")
        print(f"  Latency:  {call.get('latency_ms', 0):.0f}ms")
        print(f"  Tokens:   in={call.get('input_tokens', 0)} out={call.get('output_tokens', 0)}")

        if call.get("error"):
            print(f"  Error:    {call['error']}")

        if show_prompts:
            print(f"\n  System prompt ({len(call.get('system_prompt', ''))} chars):")
            prompt = call.get("system_prompt", "")
            # Show first 500 chars
            if len(prompt) > 500:
                print(f"    {prompt[:500]}...")
                print(f"    [...{len(prompt) - 500} more chars]")
            else:
                print(f"    {prompt}")

            print(f"\n  Messages:")
            for msg in call.get("messages", []):
                role = msg.get("role", "?")
                content = msg.get("content", "")
                if len(content) > 300:
                    content = content[:300] + f"... [{len(content) - 300} more chars]"
                print(f"    [{role}] {content}")

        if call.get("response_text"):
            text = call["response_text"]
            if len(text) > 500 and not show_prompts:
                text = text[:500] + f"... [{len(text) - 500} more chars]"
            print(f"\n  Response:\n    {text}")

    # SQL
    if show_sql and entry.get("generated_sql"):
        print(f"\n--- Generated SQL ---\n{entry['generated_sql']}")

    if entry.get("sql_validation_error"):
        print(f"\nValidation Error: {entry['sql_validation_error']}")

    if entry.get("sql_execution_error"):
        print(f"\nExecution Error: {entry['sql_execution_error']}")

    if entry.get("retry_attempted"):
        print(f"\n--- Retry SQL ---\n{entry.get('retry_sql')}")

    # Results
    if entry.get("result_row_count") is not None:
        print(f"\nResults: {entry['result_row_count']} rows")
        if entry.get("result_columns"):
            print(f"Columns: {', '.join(entry['result_columns'])}")

    # Analysis
    if entry.get("analysis"):
        analysis = entry["analysis"]
        if len(analysis) > 500:
            analysis = analysis[:500] + "..."
        print(f"\n--- Analysis ---\n{analysis}")

    print(f"\n{'='*80}")


def main():
    parser = argparse.ArgumentParser(description="Browse Sportclaw query logs")
    parser.add_argument("--id", help="Show full detail for a query (prefix match)")
    parser.add_argument("--date", help="Filter to a specific date (YYYY-MM-DD)")
    parser.add_argument("--errors", action="store_true", help="Show only failed queries")
    parser.add_argument("--warnings", action="store_true", help="Show only queries with warnings (e.g. 0 rows)")
    parser.add_argument("--sql", action="store_true", help="Show generated SQL in summaries")
    parser.add_argument("--prompts", action="store_true", help="Show full prompts sent to Claude")
    parser.add_argument("-n", "--limit", type=int, default=10, help="Number of entries (default: 10)")

    args = parser.parse_args()

    if not LOG_DIR.exists():
        print("No logs directory found. Run some queries first.")
        sys.exit(1)

    # Single query detail
    if args.id:
        entry = find_entry(args.id)
        if entry:
            print_detail(entry, show_prompts=args.prompts)
        else:
            print(f"No query found matching ID prefix: {args.id}")
            sys.exit(1)
        return

    # List queries
    entries = load_entries(date=args.date, limit=args.limit)

    if not entries:
        print("No log entries found.")
        sys.exit(0)

    if args.errors:
        entries = [e for e in entries if e.get("final_error")]
        if not entries:
            print("No failed queries found.")
            sys.exit(0)

    if args.warnings:
        entries = [e for e in entries if e.get("warning")]
        if not entries:
            print("No queries with warnings found.")
            sys.exit(0)

    print(f"\n  {'ID':8s}  {'Latency':>8s}  {'Tokens':>8s}  {'Status':30s}  Question")
    print(f"  {'─'*8}  {'─'*8}  {'─'*8}  {'─'*30}  {'─'*30}")

    for entry in entries:
        print_summary(entry)

        if args.sql and entry.get("generated_sql"):
            sql = entry["generated_sql"].replace("\n", "\n           ")
            print(f"           SQL: {sql}\n")

    print(f"\n  {len(entries)} queries shown. Use --id <prefix> for full detail.\n")


if __name__ == "__main__":
    main()
