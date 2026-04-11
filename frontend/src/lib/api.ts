import { QueryResponse } from "@/types/query";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface ConversationMessage {
  role: "user" | "assistant";
  content: string;
}

/**
 * Extract the WHERE clause body from a generated SQL string. Returns a
 * truncated string (up to `maxChars`) containing whatever sits between
 * `WHERE` and the next clause boundary (GROUP BY / ORDER BY / HAVING / LIMIT /
 * end-of-string). Multi-line clauses are collapsed to single spaces.
 *
 * Used to anchor pronoun resolution in multi-turn conversation history — the
 * prior turn's WHERE clause names the entities ("player_name ILIKE '%hollywood
 * brown%'", "season = 2024") that a follow-up question like "how does he play
 * returning from ankle injuries" refers to.
 */
export function extractWhereClause(
  sql: string | null | undefined,
  maxChars: number = 200,
): string | null {
  if (!sql) return null;
  const match = sql.match(/WHERE\s+([\s\S]+?)(?:\s+GROUP\s+BY|\s+ORDER\s+BY|\s+HAVING|\s+LIMIT|;|$)/i);
  if (!match) return null;
  const clause = match[1].replace(/\s+/g, " ").trim();
  return clause.length > maxChars ? clause.slice(0, maxChars) + "…" : clause;
}

export async function fetchQuery(
  question: string,
  conversationHistory: ConversationMessage[] = [],
  sessionId?: string,
): Promise<QueryResponse> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 30000);

  try {
    const res = await fetch(`${API_URL}/api/query`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        conversation_history: conversationHistory,
        session_id: sessionId,
      }),
      signal: controller.signal,
    });

    if (!res.ok) {
      throw new Error(`API error: ${res.status}`);
    }

    return await res.json();
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new Error("Request timed out. The server took too long to respond.");
    }
    throw err;
  } finally {
    clearTimeout(timeout);
  }
}
