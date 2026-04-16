"use client";

import { useState, useCallback, KeyboardEvent } from "react";
import { Send } from "lucide-react";

interface ResearchLandingProps {
  onSubmit: (question: string) => void;
}

const QUICK_PROMPTS: string[] = [
  "How did Tua play without Tyreek Hill?",
  "Compare Lamar vs Josh Allen EPA this season",
  "Most injury-prone WR of the last decade",
];

export default function ResearchLanding({ onSubmit }: ResearchLandingProps) {
  const [value, setValue] = useState("");

  const handleSubmit = useCallback(() => {
    const trimmed = value.trim();
    if (!trimmed) return;
    setValue("");
    onSubmit(trimmed);
  }, [value, onSubmit]);

  const handleKeyDown = useCallback(
    (e: KeyboardEvent<HTMLTextAreaElement>) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        handleSubmit();
      }
    },
    [handleSubmit],
  );

  return (
    <section className="flex flex-1 flex-col items-center justify-center px-6 py-12 max-w-4xl mx-auto w-full">
      <div className="text-center mb-12">
        <h1 className="font-serif text-5xl md:text-7xl font-light text-on-surface mb-4 tracking-tight leading-none">
          Define the <span className="italic">Future.</span>
        </h1>
        <p className="text-on-surface-variant text-sm md:text-base max-w-lg mx-auto opacity-70 leading-relaxed">
          Synthetica combines neural intelligence with complete NFL telemetry
          to deliver narrative-driven research in real time.
        </p>
      </div>

      <div className="w-full relative group">
        <div className="bg-surface-container shadow-2xl rounded-2xl p-2 transition-all">
          <div className="flex items-end space-x-2 bg-surface-container-lowest p-4 rounded-xl">
            <textarea
              value={value}
              onChange={(e) => setValue(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask the Intelligence about player trends, injuries, splits, or predictions..."
              rows={3}
              className="flex-1 bg-transparent border-none focus:ring-0 focus:outline-none text-lg resize-none leading-relaxed min-h-[120px] pt-1 text-on-surface placeholder:text-outline/60"
            />
            <button
              type="button"
              onClick={handleSubmit}
              disabled={!value.trim()}
              className="bg-gradient-to-br from-primary to-primary-container text-white p-3 rounded-lg shadow-lg hover:shadow-primary/20 disabled:opacity-40 transition-all flex items-center justify-center"
              aria-label="Send"
            >
              <Send className="h-5 w-5" strokeWidth={1.75} />
            </button>
          </div>
        </div>

        <div className="flex flex-wrap gap-2 mt-6 justify-center">
          {QUICK_PROMPTS.map((prompt) => (
            <button
              type="button"
              key={prompt}
              onClick={() => onSubmit(prompt)}
              className="px-4 py-2 bg-surface-container-low hover:bg-surface-container-highest rounded-full text-[11px] font-bold uppercase tracking-widest text-on-surface-variant/70 border border-outline-variant/30 transition-all"
            >
              {prompt}
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}
