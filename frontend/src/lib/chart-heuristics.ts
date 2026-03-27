import { ChartConfig, ChartType } from "@/types/query";

const TEMPORAL_COLUMNS = new Set(["season", "week", "game_date", "year", "game_week"]);
const CATEGORICAL_COLUMNS = new Set([
  "player_name", "player_position", "team_abbr", "opponent_team_abbr",
  "split", "home_away", "tier", "position", "name", "team",
]);
const PREFERRED_VALUE_KEYWORDS = ["yards", "epa", "ppr", "td", "touchdowns", "points", "score", "pct", "rating", "avg"];
const SKIP_COLUMNS = new Set(["id", "player_id", "game_id", "gsis_id", "pfr_id", "espn_id"]);

function classifyColumn(
  colName: string,
  colIndex: number,
  rows: (string | number | boolean | null)[][],
): "temporal" | "categorical" | "numeric" | "skip" {
  if (SKIP_COLUMNS.has(colName)) return "skip";
  if (TEMPORAL_COLUMNS.has(colName)) return "temporal";
  if (CATEGORICAL_COLUMNS.has(colName)) return "categorical";

  // Check actual values
  const sampleValues = rows.slice(0, 10).map((r) => r[colIndex]).filter((v) => v !== null);
  if (sampleValues.length === 0) return "skip";

  const allNumeric = sampleValues.every((v) => typeof v === "number");
  if (allNumeric) return "numeric";

  const allString = sampleValues.every((v) => typeof v === "string");
  if (allString) {
    const distinct = new Set(sampleValues);
    if (distinct.size <= 20) return "categorical";
  }

  return "skip";
}

function scoreValueColumn(colName: string): number {
  const lower = colName.toLowerCase();
  for (const kw of PREFERRED_VALUE_KEYWORDS) {
    if (lower.includes(kw)) return 2;
  }
  return 1;
}

export function detectChartConfig(
  columns: string[],
  rows: (string | number | boolean | null)[][],
): ChartConfig | null {
  if (!rows.length || rows.length === 1 || rows.length > 30) return null;

  const classified = columns.map((col, i) => ({
    name: col,
    index: i,
    type: classifyColumn(col, i, rows),
  }));

  const temporals = classified.filter((c) => c.type === "temporal");
  const categoricals = classified.filter((c) => c.type === "categorical");
  const numerics = classified.filter((c) => c.type === "numeric");

  if (numerics.length === 0) return null;

  // Pick best value columns (up to 3)
  const sortedNumerics = [...numerics].sort((a, b) => scoreValueColumn(b.name) - scoreValueColumn(a.name));
  const valueColumns = sortedNumerics.slice(0, 3).map((c) => c.name);

  let type: ChartType = "none";
  let labelColumn = "";

  // Line chart: temporal column present
  if (temporals.length > 0 && rows.length >= 2) {
    type = "line";
    // Prefer game_date > week > season
    const pref = ["game_date", "week", "season", "year"];
    labelColumn = pref.find((p) => temporals.some((t) => t.name === p)) ?? temporals[0].name;
  }
  // Bar chart: categorical column present
  else if (categoricals.length > 0 && rows.length >= 2 && rows.length <= 20) {
    type = "bar";
    // Prefer player_name > team_abbr
    const pref = ["player_name", "name", "team_abbr", "team", "split", "tier"];
    labelColumn = pref.find((p) => categoricals.some((c) => c.name === p)) ?? categoricals[0].name;
  }

  if (type === "none") return null;

  const labelIndex = columns.indexOf(labelColumn);

  if (type === "line") {
    // Check for multi-series (e.g., player_name + season)
    const groupCol = categoricals.length > 0 ? categoricals[0] : null;

    if (groupCol && new Set(rows.map((r) => r[groupCol.index])).size >= 2) {
      // Multi-series line chart
      const groups = new Map<string, { x: string | number; y: number | null }[]>();
      for (const row of rows) {
        const groupKey = String(row[groupCol.index] ?? "Unknown");
        if (!groups.has(groupKey)) groups.set(groupKey, []);
        groups.get(groupKey)!.push({
          x: row[labelIndex] as string | number,
          y: row[columns.indexOf(valueColumns[0])] as number | null,
        });
      }

      const data = Array.from(groups.entries()).map(([id, points]) => ({
        id,
        data: points.filter((p) => p.y !== null),
      }));

      return { type: "line", labelColumn, valueColumns: [valueColumns[0]], data: data as unknown as Record<string, unknown>[] };
    }

    // Single-series line
    const data = [{
      id: valueColumns[0],
      data: rows
        .filter((r) => r[columns.indexOf(valueColumns[0])] !== null)
        .map((r) => ({
          x: r[labelIndex] as string | number,
          y: r[columns.indexOf(valueColumns[0])] as number,
        })),
    }];
    return { type: "line", labelColumn, valueColumns: [valueColumns[0]], data: data as unknown as Record<string, unknown>[] };
  }

  // Bar chart data
  const data = rows.map((row) => {
    const entry: Record<string, unknown> = { [labelColumn]: String(row[labelIndex] ?? "Unknown") };
    for (const vc of valueColumns) {
      entry[vc] = row[columns.indexOf(vc)] ?? 0;
    }
    return entry;
  });

  return { type: "bar", labelColumn, valueColumns, data };
}
