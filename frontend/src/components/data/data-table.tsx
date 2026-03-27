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

interface DataTableProps {
  columns: string[];
  rows: (string | number | boolean | null)[][];
}

const COLLAPSED_ROWS = 5;

export default function DataTable({ columns, rows }: DataTableProps) {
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
            {displayRows.map((row, i) => (
              <TableRow key={i}>
                {row.map((cell, j) => (
                  <TableCell
                    key={j}
                    className={`whitespace-nowrap text-xs ${isNumeric(cell) ? "text-right tabular-nums" : ""}`}
                  >
                    {formatCellValue(cell)}
                  </TableCell>
                ))}
              </TableRow>
            ))}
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
