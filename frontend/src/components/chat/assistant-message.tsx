"use client";

import dynamic from "next/dynamic";
import { QueryResponse } from "@/types/query";
import { detectChartConfig } from "@/lib/chart-heuristics";
import DataTable from "@/components/data/data-table";

const DataChart = dynamic(() => import("@/components/data/data-chart"), {
  ssr: false,
  loading: () => <div className="h-[300px] w-full animate-pulse rounded-md bg-muted" />,
});

interface AssistantMessageProps {
  response: QueryResponse;
}

export default function AssistantMessage({ response }: AssistantMessageProps) {
  const chartConfig = response.columns.length > 0
    ? detectChartConfig(response.columns, response.rows)
    : null;

  return (
    <div className="flex justify-start">
      <div className="max-w-full space-y-4 sm:max-w-[85%]">
        {/* Analysis */}
        {response.analysis && (
          <div className="space-y-2 text-sm leading-relaxed text-foreground">
            {response.analysis.split("\n\n").map((paragraph, i) => (
              <p key={i}>{paragraph}</p>
            ))}
          </div>
        )}

        {/* Chart */}
        {chartConfig && <DataChart config={chartConfig} />}

        {/* Data table */}
        {response.columns.length > 0 && response.rows.length > 0 && (
          <DataTable columns={response.columns} rows={response.rows} />
        )}


      </div>
    </div>
  );
}
