"use client";

import dynamic from "next/dynamic";
import { QueryResponse } from "@/types/query";
import { detectChartConfig } from "@/lib/chart-heuristics";
import DataTable from "@/components/data/data-table";
import Link from "next/link";

const DataChart = dynamic(() => import("@/components/data/data-chart"), {
  ssr: false,
  loading: () => (
    <div className="h-[300px] w-full animate-pulse rounded-md bg-muted" />
  ),
});

interface CachedResponseProps {
  question: string;
  response: QueryResponse;
  updatedAt: string;
}

export default function CachedResponse({
  question,
  response,
  updatedAt,
}: CachedResponseProps) {
  const chartConfig =
    response.columns.length > 0
      ? detectChartConfig(response.columns, response.rows)
      : null;

  const updatedDate = new Date(updatedAt);
  const formattedDate = updatedDate.toLocaleDateString("en-US", {
    month: "long",
    day: "numeric",
    year: "numeric",
  });

  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:px-6 lg:px-8">
      {/* Header */}
      <div className="mb-8">
        <Link
          href="/"
          className="text-sm text-muted-foreground hover:text-foreground transition-colors"
        >
          &larr; Ask a new question
        </Link>
        <h1 className="mt-4 text-2xl font-semibold tracking-tight text-foreground sm:text-3xl">
          {question}
        </h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Last updated {formattedDate}
        </p>
      </div>

      {/* Analysis */}
      {response.analysis && (
        <div className="mb-8 space-y-3 text-base leading-relaxed text-foreground">
          {response.analysis.split("\n\n").map((paragraph, i) => (
            <p key={i}>{paragraph}</p>
          ))}
        </div>
      )}

      {/* Chart */}
      {chartConfig && (
        <div className="mb-8">
          <DataChart config={chartConfig} />
        </div>
      )}

      {/* Data table */}
      {response.columns.length > 0 && response.rows.length > 0 && (
        <div className="mb-8">
          <DataTable columns={response.columns} rows={response.rows} />
        </div>
      )}

      {/* SQL toggle */}
      {response.sql && (
        <details className="mt-4 rounded-lg border border-border p-4">
          <summary className="cursor-pointer text-sm font-medium text-muted-foreground hover:text-foreground">
            Show SQL query
          </summary>
          <pre className="mt-3 overflow-x-auto rounded-md bg-muted p-3 text-xs">
            <code>{response.sql}</code>
          </pre>
        </details>
      )}

      {/* Footer CTA */}
      <div className="mt-12 rounded-lg border border-border bg-muted/30 p-6 text-center">
        <p className="text-sm text-muted-foreground">
          Want to ask your own NFL question?
        </p>
        <Link
          href="/"
          className="mt-2 inline-block rounded-md bg-foreground px-4 py-2 text-sm font-medium text-background hover:bg-foreground/90 transition-colors"
        >
          Try Sportclaw
        </Link>
      </div>
    </div>
  );
}
