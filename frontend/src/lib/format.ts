const ABBREVIATIONS: Record<string, string> = {
  epa: "EPA",
  ppr: "PPR",
  cpoe: "CPOE",
  qbr: "QBR",
  pct: "%",
  tds: "TDs",
  td: "TD",
  yds: "Yds",
  avg: "Avg",
  yac: "YAC",
  adot: "aDOT",
  wopr: "WOPR",
  ppg: "PPG",
};

export function formatColumnName(col: string): string {
  return col
    .split("_")
    .map((word) => ABBREVIATIONS[word.toLowerCase()] ?? word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

export function formatCellValue(value: unknown): string {
  if (value === null || value === undefined) return "\u2014";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "number") {
    if (Number.isInteger(value)) return value.toLocaleString();
    return value.toFixed(2);
  }
  return String(value);
}

export function isNumeric(value: unknown): boolean {
  return typeof value === "number" && !isNaN(value);
}
