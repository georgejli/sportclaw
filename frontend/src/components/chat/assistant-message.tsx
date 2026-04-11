"use client";

import { useState } from "react";
import dynamic from "next/dynamic";
import { QueryResponse, ChartConfig } from "@/types/query";
import { detectChartConfig, buildChartFromDescriptor } from "@/lib/chart-heuristics";
import DataTable from "@/components/data/data-table";
import { Button } from "@/components/ui/button";

const DataChart = dynamic(() => import("@/components/data/data-chart"), {
  ssr: false,
  loading: () => <div className="h-[300px] w-full animate-pulse rounded-md bg-muted" />,
});

interface AssistantMessageProps {
  response: QueryResponse;
}

export default function AssistantMessage({ response }: AssistantMessageProps) {
  const [showThinking, setShowThinking] = useState(false);

  // Primary: use LLM-suggested chart descriptors if available
  // Fallback: use heuristic detection (existing detectChartConfig)
  const chartConfigs: ChartConfig[] = [];

  if (response.charts && response.charts.length > 0) {
    for (const descriptor of response.charts) {
      const config = buildChartFromDescriptor(
        descriptor,
        response.columns,
        response.rows,
      );
      if (config) chartConfigs.push(config);
    }
  }

  if (chartConfigs.length === 0 && response.columns.length > 0) {
    const heuristic = detectChartConfig(response.columns, response.rows);
    if (heuristic) chartConfigs.push(heuristic);
  }

  return (
    <div className="flex justify-start">
      <div className="max-w-full space-y-4 sm:max-w-[85%]">
        {/* Thinking toggle */}
        {response.thinking && (
          <div>
            <Button
              variant="ghost"
              size="sm"
              className="text-xs text-muted-foreground"
              onClick={() => setShowThinking(!showThinking)}
            >
              {showThinking ? "Hide thinking" : "Show thinking"}
            </Button>
            {showThinking && (
              <div className="mt-1 rounded-md border border-border bg-muted/50 p-3">
                <p className="whitespace-pre-wrap text-xs leading-relaxed text-muted-foreground">
                  {response.thinking}
                </p>
              </div>
            )}
          </div>
        )}

        {/* Analysis */}
        {response.analysis && (
          <div className="space-y-2 text-sm leading-relaxed text-foreground">
            {response.analysis.split("\n\n").map((paragraph, i) => (
              <p key={i}>{paragraph}</p>
            ))}
          </div>
        )}

        {/* Inline limitation note (when response_type is "answer" but there is also a limitation) */}
        {response.response_type === "answer" && response.limitation && (
          <div className="rounded-md border border-amber-200 bg-amber-50/50 px-3 py-2 dark:border-amber-900 dark:bg-amber-950/30">
            <p className="text-xs text-foreground/70">
              <span className="font-medium">Note:</span> {response.limitation}
            </p>
          </div>
        )}

        {/* Charts */}
        {chartConfigs.map((config, i) => (
          <DataChart key={i} config={config} />
        ))}

        {/* Data table */}
        {response.columns.length > 0 && response.rows.length > 0 && (
          <DataTable columns={response.columns} rows={response.rows} />
        )}
      </div>
    </div>
  );
}
