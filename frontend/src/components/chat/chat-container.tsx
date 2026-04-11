"use client";

import { useState, useCallback, useRef } from "react";
import { ChatMessage } from "@/types/query";
import { fetchQuery, ConversationMessage, extractWhereClause } from "@/lib/api";
import LandingHero from "@/components/landing/landing-hero";
import SuggestionChips from "@/components/landing/suggestion-chips";
import ChatInput from "./chat-input";
import MessageList from "./message-list";

// Build lean conversation history for the API.
//
// Assistant turns are serialized as a JSON blob containing the prior turn's
// query topic, SQL WHERE clause, first few columns, row count, and first line
// of the analysis. The WHERE clause + columns are the load-bearing fields for
// pronoun resolution in follow-up questions — they name the entities and
// metrics that "he", "that stat", or "what about 2022" refer back to. Without
// them, Claude only has free-form prose to disambiguate against, which loses
// entity information that the SQL itself makes explicit.
function buildHistory(messages: ChatMessage[]): ConversationMessage[] {
  return messages
    .filter((m) => (!m.isLoading && m.response !== undefined) || m.role === "user")
    .map((m) => {
      if (m.role === "user") {
        return { role: "user" as const, content: m.content };
      }
      const response = m.response;
      return {
        role: "assistant" as const,
        content: JSON.stringify({
          query_topic: response?.question || m.content,
          sql_where: extractWhereClause(response?.sql, 200),
          columns: response?.columns?.slice(0, 8) ?? [],
          result_summary: `${response?.rows?.length || 0} rows`,
          key_finding:
            (response?.analysis?.split("\n")[0] ||
              response?.clarification ||
              response?.limitation ||
              "").slice(0, 150),
        }),
      };
    });
}

export default function ChatContainer() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const sessionIdRef = useRef<string>(crypto.randomUUID());

  const handleSubmit = useCallback(
    async (question: string) => {
      const userMsg: ChatMessage = {
        id: crypto.randomUUID(),
        role: "user",
        content: question,
      };

      const assistantId = crypto.randomUUID();
      const loadingMsg: ChatMessage = {
        id: assistantId,
        role: "assistant",
        content: question,
        isLoading: true,
      };

      setMessages((prev) => [...prev, userMsg, loadingMsg]);
      setIsLoading(true);

      try {
        // Build history from messages before this submission
        const history = buildHistory(messages);
        const response = await fetchQuery(question, history, sessionIdRef.current);
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId ? { ...m, isLoading: false, response } : m,
          ),
        );
      } catch (err) {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  isLoading: false,
                  response: {
                    question,
                    response_type: "answer" as const,
                    sql: null,
                    columns: [],
                    rows: [],
                    thinking: null,
                    analysis: null,
                    clarification: null,
                    limitation: null,
                    charts: [],
                    warning: null,
                    error:
                      err instanceof Error ? err.message : "Something went wrong",
                  },
                }
              : m,
          ),
        );
      } finally {
        setIsLoading(false);
      }
    },
    [messages],
  );

  const hasMessages = messages.length > 0;

  return (
    <div className="flex h-full flex-col">
      {!hasMessages ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-8 px-4">
          <LandingHero />
          <div className="w-full max-w-2xl space-y-4">
            <ChatInput onSubmit={handleSubmit} disabled={isLoading} />
            <SuggestionChips onSelect={handleSubmit} />
          </div>
        </div>
      ) : (
        <>
          <MessageList messages={messages} onRetry={handleSubmit} />
          <div className="sticky bottom-0 border-t bg-background px-4 py-3">
            <div className="mx-auto max-w-3xl">
              <ChatInput onSubmit={handleSubmit} disabled={isLoading} />
            </div>
          </div>
        </>
      )}
    </div>
  );
}
