"use client";

import { Zap } from "lucide-react";

interface ArticleHeaderProps {
  topic?: string;
  model?: string;
  compact?: boolean;
}

export default function ArticleHeader({
  topic = "NFL Data",
  model = "Synthetica Research",
  compact = false,
}: ArticleHeaderProps) {
  if (compact) {
    return (
      <div className="flex items-center gap-3 mb-2">
        <div className="w-8 h-8 rounded-full bg-primary flex items-center justify-center text-white">
          <Zap className="h-4 w-4" strokeWidth={2} />
        </div>
        <span className="text-[0.75rem] font-bold uppercase tracking-widest text-primary">
          Synthetica Intelligence
        </span>
      </div>
    );
  }

  return (
    <div className="flex items-center gap-4">
      <div className="bg-primary h-10 w-10 rounded-lg flex items-center justify-center">
        <Zap className="h-5 w-5 text-white" strokeWidth={2} />
      </div>
      <div>
        <h2 className="text-xl font-serif italic text-on-surface">
          Synthetica Intelligence
        </h2>
        <div className="flex gap-2 mt-1 flex-wrap">
          <span className="bg-tertiary-container/20 text-tertiary text-[10px] px-3 py-0.5 rounded-full font-bold uppercase tracking-widest">
            {topic}
          </span>
          <span className="bg-surface-container-highest text-on-surface-variant text-[10px] px-3 py-0.5 rounded-full font-bold uppercase tracking-widest">
            {model}
          </span>
        </div>
      </div>
    </div>
  );
}
