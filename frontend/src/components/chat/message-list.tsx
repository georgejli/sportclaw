"use client";

import { useEffect, useRef } from "react";
import { ChatMessage } from "@/types/query";
import UserMessage from "./user-message";
import AssistantMessage from "./assistant-message";
import LoadingMessage from "./loading-message";
import ErrorMessage from "./error-message";
import EmptyMessage from "./empty-message";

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
              onRetry={() => onRetry(msg.content)}
            />
          );
        }

        if (msg.response && !msg.response.analysis && msg.response.rows.length === 0) {
          return (
            <EmptyMessage
              key={msg.id}
              sql={msg.response.sql}
              onRetry={() => onRetry(msg.content)}
            />
          );
        }

        if (msg.response) {
          return <AssistantMessage key={msg.id} response={msg.response} />;
        }

        return null;
      })}
      <div ref={bottomRef} />
    </div>
  );
}
