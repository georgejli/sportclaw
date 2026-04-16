"use client";

import { ChartConfig } from "@/types/query";
import { ResponsiveBar, BarDatum } from "@nivo/bar";
import { ResponsiveLine } from "@nivo/line";
import { ResponsivePie } from "@nivo/pie";
import { ResponsiveScatterPlot } from "@nivo/scatterplot";
import { formatColumnName } from "@/lib/format";

interface DataChartProps {
  config: ChartConfig;
}

// Aligned with the Synthetica V4 palette in globals.css. Primary = #0058be,
// Primary Fixed Dim = #adc6ff, Tertiary = #186a22, Outline = #727785.
const CHART_COLORS = [
  "#0058be",
  "#adc6ff",
  "#186a22",
  "#727785",
  "#c2c6d6",
];

const NIVO_THEME = {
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
};

function ChartTitle({ title }: { title?: string }) {
  if (!title) return null;
  return (
    <p className="mb-2 text-sm font-medium text-muted-foreground">{title}</p>
  );
}

export default function DataChart({ config }: DataChartProps) {
  if (config.type === "pie") {
    const pieData = config.data as unknown as {
      id: string;
      label: string;
      value: number;
    }[];

    return (
      <div className="w-full">
        <ChartTitle title={config.title} />
        <div className="h-[300px] w-full">
          <ResponsivePie
            data={pieData}
            margin={{ top: 20, right: 80, bottom: 40, left: 80 }}
            innerRadius={0.5}
            padAngle={0.7}
            cornerRadius={3}
            activeOuterRadiusOffset={8}
            colors={CHART_COLORS}
            borderWidth={1}
            borderColor={{ from: "color", modifiers: [["darker", 0.2]] }}
            arcLinkLabelsSkipAngle={10}
            arcLinkLabelsTextColor="hsl(0, 0%, 55%)"
            arcLinkLabelsThickness={2}
            arcLinkLabelsColor={{ from: "color" }}
            arcLabelsSkipAngle={10}
            arcLabelsTextColor={{ from: "color", modifiers: [["darker", 2]] }}
            theme={NIVO_THEME}
          />
        </div>
      </div>
    );
  }

  if (config.type === "scatter") {
    const scatterData = config.data as unknown as {
      id: string;
      data: { x: number; y: number }[];
    }[];

    return (
      <div className="w-full">
        <ChartTitle title={config.title} />
        <div className="h-[300px] w-full">
          <ResponsiveScatterPlot
            data={scatterData}
            margin={{ top: 20, right: 20, bottom: 60, left: 60 }}
            xScale={{ type: "linear", min: "auto", max: "auto" }}
            yScale={{ type: "linear", min: "auto", max: "auto" }}
            colors={CHART_COLORS}
            nodeSize={8}
            axisBottom={{
              tickSize: 0,
              tickPadding: 8,
              legend: config.valueColumns[0]
                ? formatColumnName(config.valueColumns[0])
                : "",
              legendPosition: "middle",
              legendOffset: 46,
            }}
            axisLeft={{
              tickSize: 0,
              tickPadding: 8,
              legend: config.valueColumns[1]
                ? formatColumnName(config.valueColumns[1])
                : "",
              legendPosition: "middle",
              legendOffset: -50,
            }}
            useMesh={true}
            theme={NIVO_THEME}
          />
        </div>
      </div>
    );
  }

  if (config.type === "bar" || config.type === "stacked_bar") {
    // "stacked_bar" always stacks multiple value columns onto one bar per
    // label. "bar" with multiple value columns groups them side-by-side.
    // Single-column bars render identically either way.
    const groupMode: "grouped" | "stacked" =
      config.type === "stacked_bar"
        ? "stacked"
        : config.valueColumns.length > 1
          ? "grouped"
          : "stacked";
    return (
      <div className="w-full">
        <ChartTitle title={config.title} />
        <div className="h-[300px] w-full">
          <ResponsiveBar
            data={config.data as BarDatum[]}
            keys={config.valueColumns}
            indexBy={config.labelColumn}
            margin={{ top: 20, right: 20, bottom: 60, left: 60 }}
            padding={0.3}
            groupMode={groupMode}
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
              format: (v: number) =>
                v >= 1000 ? `${(v / 1000).toFixed(1)}k` : String(v),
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
            theme={NIVO_THEME}
          />
        </div>
      </div>
    );
  }

  if (config.type === "line") {
    const lineData = config.data as unknown as {
      id: string;
      data: { x: string | number; y: number }[];
    }[];

    return (
      <div className="w-full">
        <ChartTitle title={config.title} />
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
              format: (v: number) =>
                v >= 1000 ? `${(v / 1000).toFixed(1)}k` : String(v),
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
            theme={NIVO_THEME}
          />
        </div>
      </div>
    );
  }

  return null;
}
