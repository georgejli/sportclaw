// Phase 1 rebuild — block-based editorial content model.
// The backend emits a `tier` + `blocks[]` array. `analysis` and `charts` are
// kept for backwards compat with cached /q/[slug] responses from before this
// change. See backend/prompts/analysis_system.txt for the emitter contract.

export type Tier = "lookup" | "analytical" | "editorial";

export type Block =
  | { type: "answer"; text: string }
  | { type: "heading"; text: string }
  | { type: "dek"; text: string }
  | { type: "paragraph"; text: string }
  | {
      type: "chart";
      chart: ChartDescriptor;
      caption?: string;
    }
  | {
      type: "stat_callout";
      label: string;
      title: string;
      before: { label: string; value: string };
      after: { label: string; value: string };
      caption?: string;
    }
  | {
      type: "comparison_table";
      label: string;
      title: string;
      rows: {
        name: string;
        before: string;
        after: string;
        direction: "up" | "down" | "flat";
      }[];
      warning?: { label: string; text: string };
    }
  | {
      type: "case_studies";
      label: string;
      title: string;
      intro: string;
      cases: { tag: string; name: string; meta: string; body: string }[];
    }
  | { type: "pullquote"; text: string }
  | {
      type: "table";
      highlightRowsWhere?: Record<string, unknown>;
    };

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
  // Phase 1 rebuild: block-based editorial content model. Optional for
  // backwards compat with cached /q/[slug] responses from before this change —
  // renderers fall back to the flat `analysis` + `charts` fields when
  // `blocks` is absent or empty.
  tier?: Tier | null;
  blocks?: Block[];
  warning: string | null;
  error: string | null;
  cached?: boolean;
  slug?: string;
}

// LLM-generated chart descriptor. Unchanged schema — charts become one of
// several block types but the inner `chart` payload is still the same shape
// the frontend `buildChartFromDescriptor` helper consumes.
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
