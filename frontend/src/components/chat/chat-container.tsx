"use client";

import { useState, useCallback } from "react";
import { ChatMessage } from "@/types/query";
import { fetchQuery } from "@/lib/api";
import LandingHero from "@/components/landing/landing-hero";
import SuggestionChips from "@/components/landing/suggestion-chips";
import ChatInput from "./chat-input";
import MessageList from "./message-list";

export default function ChatContainer() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isLoading, setIsLoading] = useState(false);

  const handleSubmit = useCallback(async (question: string) => {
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
      const response = await fetchQuery(question);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantId
            ? { ...m, isLoading: false, response }
            : m
        )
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
                  sql: null,
                  columns: [],
                  rows: [],
                  analysis: null,
                  warning: null,
                  error: err instanceof Error ? err.message : "Something went wrong",
                },
              }
            : m
        )
      );
    } finally {
      setIsLoading(false);
    }
  }, []);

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
