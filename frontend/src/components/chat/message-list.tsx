"use client";

import { useEffect, useRef } from "react";
import { ChatMessage } from "@/types/query";
import UserMessage from "./user-message";
import AssistantMessage from "./assistant-message";
import LoadingMessage from "./loading-message";
import ErrorMessage from "./error-message";
import EmptyMessage from "./empty-message";
import ClarificationMessage from "./clarification-message";
import LimitationMessage from "./limitation-message";

interface MessageListProps {
  messages: ChatMessage[];
  onRetry: (question: string) => void;
}

export default function MessageList({ messages, onRetry }: MessageListProps) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  return (
    <div className="flex-1 space-y-6 overflow-y-auto px-4 py-6">
      {messages.map((msg) => {
        // 1. User messages
        if (msg.role === "user") {
          return <UserMessage key={msg.id} content={msg.content} />;
        }

        // 2. Loading state
        if (msg.isLoading) {
          return <LoadingMessage key={msg.id} />;
        }

        // 3. Error
        if (msg.response?.error) {
          return (
            <ErrorMessage
              key={msg.id}
              error={msg.response.error}
              sql={msg.response.sql}
              onRetry={() => onRetry(msg.content)}
            />
          );
        }

        // 4. Clarification
        if (msg.response?.response_type === "clarification" && msg.response.clarification) {
          return (
            <ClarificationMessage
              key={msg.id}
              clarification={msg.response.clarification}
            />
          );
        }

        // 5. Limitation (as primary response type -- no data to show)
        if (msg.response?.response_type === "limitation" && msg.response.limitation) {
          return (
            <LimitationMessage
              key={msg.id}
              limitation={msg.response.limitation}
            />
          );
        }

        // 6. Empty (0 rows, no analysis)
        if (msg.response && !msg.response.analysis && msg.response.rows.length === 0) {
          return (
            <EmptyMessage
              key={msg.id}
              sql={msg.response.sql}
              onRetry={() => onRetry(msg.content)}
            />
          );
        }

        // 7. Normal assistant message
        if (msg.response) {
          return <AssistantMessage key={msg.id} response={msg.response} />;
        }

        return null;
      })}
      <div ref={bottomRef} />
    </div>
  );
}
