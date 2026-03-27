"use client";

import { ChartConfig } from "@/types/query";
import { ResponsiveBar } from "@nivo/bar";
import { ResponsiveLine } from "@nivo/line";
import { formatColumnName } from "@/lib/format";

interface DataChartProps {
  config: ChartConfig;
}

const CHART_COLORS = [
  "hsl(210, 70%, 50%)",
  "hsl(150, 60%, 45%)",
  "hsl(350, 65%, 55%)",
  "hsl(40, 70%, 50%)",
  "hsl(270, 50%, 55%)",
];

export default function DataChart({ config }: DataChartProps) {
  if (config.type === "bar") {
    return (
      <div className="h-[300px] w-full">
        <ResponsiveBar
          data={config.data}
          keys={config.valueColumns}
          indexBy={config.labelColumn}
          margin={{ top: 20, right: 20, bottom: 60, left: 60 }}
          padding={0.3}
          groupMode={config.valueColumns.length > 1 ? "grouped" : "stacked"}
          colors={CHART_COLORS}
          borderRadius={3}
          axisBottom={{
            tickSize: 0,
            tickPadding: 8,
            tickRotation: config.data.length > 6 ? -35 : 0,
            legend: formatColumnName(config.labelColumn),
            legendPosition: "middle",
            legendOffset: 50,
          }}
          axisLeft={{
            tickSize: 0,
            tickPadding: 8,
            format: (v: number) => (v >= 1000 ? `${(v / 1000).toFixed(1)}k` : String(v)),
          }}
          labelSkipWidth={40}
          labelSkipHeight={16}
          labelTextColor={{ from: "color", modifiers: [["darker", 2]] }}
          legends={
            config.valueColumns.length > 1
              ? [
                  {
                    dataFrom: "keys",
                    anchor: "top-right",
                    direction: "column",
                    itemWidth: 100,
                    itemHeight: 20,
                    translateX: 0,
                    translateY: -10,
                    symbolSize: 10,
                    data: config.valueColumns.map((col, i) => ({
                      id: col,
                      label: formatColumnName(col),
                      color: CHART_COLORS[i % CHART_COLORS.length],
                    })),
                  },
                ]
              : []
          }
          theme={{
            text: { fill: "hsl(0, 0%, 55%)", fontSize: 11 },
            grid: { line: { stroke: "hsl(0, 0%, 90%)", strokeWidth: 1 } },
            tooltip: {
              container: {
                background: "hsl(0, 0%, 100%)",
                borderRadius: "6px",
                boxShadow: "0 2px 8px rgba(0,0,0,0.15)",
                fontSize: 12,
              },
            },
          }}
        />
      </div>
    );
  }

  if (config.type === "line") {
    const lineData = config.data as unknown as {
      id: string;
      data: { x: string | number; y: number }[];
    }[];

    return (
      <div className="h-[300px] w-full">
        <ResponsiveLine
          data={lineData}
          margin={{ top: 20, right: 20, bottom: 60, left: 60 }}
          xScale={{ type: "point" }}
          yScale={{ type: "linear", min: "auto", max: "auto" }}
          colors={CHART_COLORS}
          pointSize={8}
          pointColor={{ theme: "background" }}
          pointBorderWidth={2}
          pointBorderColor={{ from: "serieColor" }}
          enableGridX={false}
          axisBottom={{
            tickSize: 0,
            tickPadding: 8,
            tickRotation: lineData[0]?.data.length > 8 ? -35 : 0,
            legend: formatColumnName(config.labelColumn),
            legendPosition: "middle",
            legendOffset: 50,
          }}
          axisLeft={{
            tickSize: 0,
            tickPadding: 8,
            format: (v: number) => (v >= 1000 ? `${(v / 1000).toFixed(1)}k` : String(v)),
          }}
          useMesh={true}
          legends={
            lineData.length > 1
              ? [
                  {
                    anchor: "top-right",
                    direction: "column",
                    itemWidth: 100,
                    itemHeight: 20,
                    translateX: 0,
                    translateY: -10,
                    symbolSize: 10,
                    data: lineData.map((series, i) => ({
                      id: series.id,
                      label: formatColumnName(series.id),
                      color: CHART_COLORS[i % CHART_COLORS.length],
                    })),
                  },
                ]
              : []
          }
          theme={{
            text: { fill: "hsl(0, 0%, 55%)", fontSize: 11 },
            grid: { line: { stroke: "hsl(0, 0%, 90%)", strokeWidth: 1 } },
            tooltip: {
              container: {
                background: "hsl(0, 0%, 100%)",
                borderRadius: "6px",
                boxShadow: "0 2px 8px rgba(0,0,0,0.15)",
                fontSize: 12,
              },
            },
          }}
        />
      </div>
    );
  }

  return null;
}
