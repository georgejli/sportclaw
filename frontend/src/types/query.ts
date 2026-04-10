export interface QueryResponse {
  question: string;
  sql: string | null;
  columns: string[];
  rows: (string | number | boolean | null)[][];
  analysis: string | null;
  warning: string | null;
  error: string | null;
  cached?: boolean;
  slug?: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  response?: QueryResponse;
  isLoading?: boolean;
}

export type ChartType = "bar" | "line" | "none";

export interface ChartConfig {
  type: ChartType;
  labelColumn: string;
  valueColumns: string[];
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  data: any[];
}
