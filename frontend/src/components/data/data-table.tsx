"use client";

import { useState } from "react";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { formatColumnName, formatCellValue, isNumeric } from "@/lib/format";

type Cell = string | number | boolean | null;

interface DataTableProps {
  columns: string[];
  rows: Cell[][];
  /**
   * Optional predicate: given a row and its index, return true to apply
   * a muted highlight style. Used for the lookup-tier `table` block's
   * `highlightRowsWhere` filter (e.g. "mark the games he missed").
   */
  highlightRow?: (row: Cell[], index: number) => boolean;
}

const COLLAPSED_ROWS = 5;

export default function DataTable({ columns, rows, highlightRow }: DataTableProps) {
  const [expanded, setExpanded] = useState(false);

  if (!columns.length || !rows.length) return null;

  const displayRows = expanded ? rows : rows.slice(0, COLLAPSED_ROWS);
  const canExpand = rows.length > COLLAPSED_ROWS;

  return (
    <div className="space-y-2">
      <div className="overflow-x-auto rounded-md border">
        <Table>
          <TableHeader>
            <TableRow>
              {columns.map((col) => (
                <TableHead key={col} className="whitespace-nowrap text-xs">
                  {formatColumnName(col)}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {displayRows.map((row, i) => {
              const isHighlighted = highlightRow?.(row, i) ?? false;
              return (
              <TableRow
                key={i}
                className={isHighlighted ? "bg-primary-fixed-dim/30" : undefined}
              >
                {row.map((cell, j) => (
                  <TableCell
                    key={j}
                    className={`whitespace-nowrap text-xs ${isNumeric(cell) ? "text-right tabular-nums" : ""}`}
                  >
                    {formatCellValue(cell)}
                  </TableCell>
                ))}
              </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>
      {canExpand && (
        <Button
          variant="ghost"
          size="sm"
          onClick={() => setExpanded(!expanded)}
          className="text-xs text-muted-foreground"
        >
          {expanded ? "Show less" : `Show all ${rows.length} rows`}
        </Button>
      )}
    </div>
  );
}
