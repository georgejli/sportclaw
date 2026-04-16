"use client";

import { useState, useCallback, KeyboardEvent } from "react";
import { Plus, Send } from "lucide-react";

interface FloatingChatInputProps {
  onSubmit: (question: string) => void;
  disabled?: boolean;
}

export default function FloatingChatInput({
  onSubmit,
  disabled = false,
}: FloatingChatInputProps) {
  const [value, setValue] = useState("");

  const handleSubmit = useCallback(() => {
    const trimmed = value.trim();
    if (!trimmed || disabled) return;
    setValue("");
    onSubmit(trimmed);
  }, [value, disabled, onSubmit]);

  const handleKeyDown = useCallback(
    (e: KeyboardEvent<HTMLInputElement>) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        handleSubmit();
      }
    },
    [handleSubmit],
  );

  return (
    <div className="fixed bottom-0 left-0 right-0 lg:left-64 p-4 md:p-6 bg-gradient-to-t from-background via-background to-transparent z-40">
      <div className="max-w-3xl mx-auto">
        <div className="bg-surface-container-lowest shadow-2xl rounded-2xl flex items-center p-2 border border-outline-variant/30">
          <button
            type="button"
            className="p-3 text-outline hover:text-primary transition-colors"
            aria-label="Attach"
            disabled
          >
            <Plus className="h-5 w-5" strokeWidth={1.75} />
          </button>
          <input
            type="text"
            value={value}
            onChange={(e) => setValue(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask Synthetica for further data synthesis..."
            disabled={disabled}
            className="flex-1 bg-transparent border-none focus:ring-0 focus:outline-none text-sm px-2 text-on-surface placeholder:text-outline/60 disabled:opacity-50"
          />
          <button
            type="button"
            onClick={handleSubmit}
            disabled={disabled || !value.trim()}
            className="bg-primary p-3 rounded-xl text-white shadow-lg hover:shadow-primary/20 transition-all active:scale-95 disabled:opacity-40"
            aria-label="Send"
          >
            <Send className="h-5 w-5" strokeWidth={1.75} />
          </button>
        </div>
        <div className="flex justify-center gap-4 mt-3">
          <span className="text-[10px] font-bold text-outline uppercase tracking-widest cursor-default">
            Cite Sources
          </span>
          <span className="text-[10px] font-bold text-outline uppercase tracking-widest cursor-default">
            Compare Eras
          </span>
          <span className="text-[10px] font-bold text-outline uppercase tracking-widest cursor-default">
            Export PDF
          </span>
        </div>
      </div>
    </div>
  );
}
