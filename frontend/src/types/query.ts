export interface QueryResponse {
  query_id?: string;
  question: string;
  response_type: "answer" | "clarification" | "limitation";
  sql: string | null;
  columns: string[];
  rows: (string | number | boolean | null)[][];
  thinking: string | null;
  analysis: string | null;
  clarification: string | null;
  limitation: string | null;
  charts: ChartDescriptor[];
  warning: string | null;
  error: string | null;
  cached?: boolean;
  slug?: string;
}

// LLM-generated chart descriptor from the analysis response
export interface ChartDescriptor {
  type: ChartType;
  title?: string;
  labelColumn: string;
  valueColumns: string[];
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  response?: QueryResponse;
  isLoading?: boolean;
}

export type ChartType = "bar" | "stacked_bar" | "line" | "pie" | "scatter" | "none";

export interface ChartConfig {
  type: ChartType;
  title?: string;
  labelColumn: string;
  valueColumns: string[];
  data: Record<string, unknown>[];
}
