"use client";

import dynamic from "next/dynamic";
import { ChartDescriptor } from "@/types/query";
import { buildChartFromDescriptor } from "@/lib/chart-heuristics";

const DataChart = dynamic(() => import("@/components/data/data-chart"), {
  ssr: false,
  loading: () => (
    <div className="h-[300px] w-full animate-pulse rounded-md bg-surface-container" />
  ),
});

interface ChartBlockProps {
  chart: ChartDescriptor;
  caption?: string;
  columns: string[];
  rows: (string | number | boolean | null)[][];
  adjacency?: "lead" | "side" | "solo";
}

export default function ChartBlock({
  chart,
  caption,
  columns,
  rows,
  adjacency = "solo",
}: ChartBlockProps) {
  const config = buildChartFromDescriptor(chart, columns, rows);
  if (!config) return null;

  const containerClasses =
    adjacency === "side"
      ? "bg-surface-container-low p-6 rounded-xl flex flex-col gap-4"
      : "bg-surface-container-low p-6 md:p-8 rounded-xl flex flex-col gap-4";

  return (
    <div className={containerClasses}>
      <div>
        <span className="text-[0.75rem] font-bold uppercase tracking-widest text-outline">
          {adjacency === "side" ? "Supporting View" : "Data View"}
        </span>
        {chart.title && (
          <h3 className="font-serif text-2xl mt-1 text-on-surface">
            {chart.title}
          </h3>
        )}
      </div>
      <DataChart config={config} />
      {caption && (
        <div className="bg-surface-container-highest p-4 rounded-lg">
          <p className="text-sm text-on-surface-variant italic">{caption}</p>
        </div>
      )}
    </div>
  );
}
