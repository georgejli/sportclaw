"use client";

import { QueryResponse } from "@/types/query";
import ArticleHeader from "./article-header";
import BlockRenderer from "./block-renderer";

interface ResearchArticleProps {
  response: QueryResponse;
}

export default function ResearchArticle({ response }: ResearchArticleProps) {
  const tier = response.tier ?? "analytical";
  const isLookup = tier === "lookup";

  const widthClass = isLookup ? "max-w-2xl" : "max-w-4xl";
  const spacingClass = isLookup ? "space-y-4" : "space-y-8";

  return (
    <article className={`flex flex-col w-full ${widthClass} ${spacingClass}`}>
      <ArticleHeader compact={isLookup} />

      <BlockRenderer blocks={response.blocks} response={response} />

      {response.response_type === "answer" && response.limitation && (
        <div className="rounded-md border border-amber-200 bg-amber-50/50 px-4 py-3">
          <p className="text-xs text-on-surface-variant">
            <span className="font-medium">Note:</span> {response.limitation}
          </p>
        </div>
      )}
    </article>
  );
}
