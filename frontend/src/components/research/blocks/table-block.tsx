"use client";

import DataTable from "@/components/data/data-table";

type Cell = string | number | boolean | null;

interface TableBlockProps {
  columns: string[];
  rows: Cell[][];
  highlightRowsWhere?: Record<string, unknown>;
}

/**
 * Build a predicate that returns true when every key in the filter object
 * matches the corresponding column's cell value. Keys that don't resolve
 * to a column are ignored. Used for the lookup-tier "mark the games he
 * missed" UX — the LLM declares `{did_not_play: true}` or similar and we
 * apply a muted highlight to matching rows.
 */
function buildHighlighter(
  columns: string[],
  where?: Record<string, unknown>,
): ((row: Cell[], i: number) => boolean) | undefined {
  if (!where || typeof where !== "object") return undefined;
  const keys = Object.keys(where);
  if (keys.length === 0) return undefined;

  const indices = keys
    .map((k) => ({ key: k, idx: columns.indexOf(k) }))
    .filter((pair) => pair.idx !== -1);
  if (indices.length === 0) return undefined;

  return (row: Cell[]) => {
    for (const { key, idx } of indices) {
      const target = where[key];
      const actual = row[idx];
      // Loose equality for primitive coercion (e.g. 1 vs "1", true vs "true").
      if (actual == null && target == null) continue;
      if (actual == null || target == null) return false;
      if (String(actual).toLowerCase() !== String(target).toLowerCase()) {
        return false;
      }
    }
    return true;
  };
}

export default function TableBlock({
  columns,
  rows,
  highlightRowsWhere,
}: TableBlockProps) {
  if (!columns?.length || !rows?.length) return null;
  const highlightRow = buildHighlighter(columns, highlightRowsWhere);
  return (
    <DataTable columns={columns} rows={rows} highlightRow={highlightRow} />
  );
}
