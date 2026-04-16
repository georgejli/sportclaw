"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChatMessage, QueryResponse } from "@/types/query";
import { fetchQuery, ConversationMessage, extractWhereClause } from "@/lib/api";
import { useThreadsContext } from "@/lib/threads-context";
import ResearchLanding from "@/components/research/research-landing";
import ResearchArticle from "@/components/research/research-article";
import FloatingChatInput from "@/components/research/floating-chat-input";
import UserMessage from "./user-message";
import LoadingMessage from "./loading-message";
import ErrorMessage from "./error-message";
import EmptyMessage from "./empty-message";
import ClarificationMessage from "./clarification-message";
import LimitationMessage from "./limitation-message";

// Build lean conversation history for the API.
//
// Assistant turns are serialized as a JSON blob containing the prior turn's
// query topic, SQL WHERE clause, first few columns, row count, and first line
// of the analysis. The WHERE clause + columns are the load-bearing fields for
// pronoun resolution in follow-up questions.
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

function errorResponse(question: string, err: unknown): QueryResponse {
  return {
    question,
    response_type: "answer",
    sql: null,
    columns: [],
    rows: [],
    thinking: null,
    analysis: null,
    clarification: null,
    limitation: null,
    charts: [],
    warning: null,
    error: err instanceof Error ? err.message : "Something went wrong",
  };
}

export default function ChatContainer() {
  const {
    activeThread,
    activeThreadId,
    createThread,
    appendMessage,
    updateMessage,
  } = useThreadsContext();

  const [isLoading, setIsLoading] = useState(false);
  const sessionIdRef = useRef<string>("");
  const bottomRef = useRef<HTMLDivElement>(null);

  // Initialize session id lazily on the client to avoid SSR access to crypto.
  if (!sessionIdRef.current && typeof crypto !== "undefined") {
    sessionIdRef.current = crypto.randomUUID();
  }

  const messages = useMemo(
    () => activeThread?.messages ?? [],
    [activeThread],
  );

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length]);

  const handleSubmit = useCallback(
    async (question: string) => {
      // Ensure we have a thread to write into. If there's no active thread,
      // create one and use its id immediately — don't wait for React state.
      let targetThreadId = activeThreadId;
      if (!targetThreadId) {
        targetThreadId = createThread();
      }

      const userId =
        typeof crypto !== "undefined" ? crypto.randomUUID() : `u_${Date.now()}`;
      const assistantId =
        typeof crypto !== "undefined" ? crypto.randomUUID() : `a_${Date.now()}`;

      const userMsg: ChatMessage = {
        id: userId,
        role: "user",
        content: question,
      };
      const loadingMsg: ChatMessage = {
        id: assistantId,
        role: "assistant",
        content: question,
        isLoading: true,
      };

      // Snapshot history from the current thread BEFORE appending.
      const history = buildHistory(messages);

      appendMessage(targetThreadId, userMsg);
      appendMessage(targetThreadId, loadingMsg);
      setIsLoading(true);

      try {
        const response = await fetchQuery(
          question,
          history,
          sessionIdRef.current,
        );
        updateMessage(targetThreadId, assistantId, (prev) => ({
          ...prev,
          isLoading: false,
          response,
        }));
      } catch (err) {
        updateMessage(targetThreadId, assistantId, (prev) => ({
          ...prev,
          isLoading: false,
          response: errorResponse(question, err),
        }));
      } finally {
        setIsLoading(false);
      }
    },
    [activeThreadId, createThread, appendMessage, updateMessage, messages],
  );

  const hasMessages = messages.length > 0;

  // Landing view — no active thread or empty thread.
  if (!hasMessages) {
    return (
      <div className="flex h-full flex-col">
        <ResearchLanding onSubmit={handleSubmit} />
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col">
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto max-w-5xl px-4 md:px-8 py-8 pb-32 space-y-12">
          {messages.map((msg) => {
            if (msg.role === "user") {
              return <UserMessage key={msg.id} content={msg.content} />;
            }

            if (msg.isLoading) {
              return <LoadingMessage key={msg.id} />;
            }

            if (msg.response?.error) {
              return (
                <ErrorMessage
                  key={msg.id}
                  error={msg.response.error}
                  sql={msg.response.sql}
                  onRetry={() => handleSubmit(msg.content)}
                />
              );
            }

            if (
              msg.response?.response_type === "clarification" &&
              msg.response.clarification
            ) {
              return (
                <ClarificationMessage
                  key={msg.id}
                  clarification={msg.response.clarification}
                />
              );
            }

            if (
              msg.response?.response_type === "limitation" &&
              msg.response.limitation
            ) {
              return (
                <LimitationMessage
                  key={msg.id}
                  limitation={msg.response.limitation}
                />
              );
            }

            if (
              msg.response &&
              !msg.response.analysis &&
              (!msg.response.blocks || msg.response.blocks.length === 0) &&
              msg.response.rows.length === 0
            ) {
              return (
                <EmptyMessage
                  key={msg.id}
                  sql={msg.response.sql}
                  onRetry={() => handleSubmit(msg.content)}
                />
              );
            }

            if (msg.response) {
              return (
                <ResearchArticle key={msg.id} response={msg.response} />
              );
            }

            return null;
          })}
          <div ref={bottomRef} />
        </div>
      </div>

      <FloatingChatInput onSubmit={handleSubmit} disabled={isLoading} />
    </div>
  );
}
