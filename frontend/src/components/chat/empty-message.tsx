"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";

interface EmptyMessageProps {
  sql?: string | null;
  onRetry: () => void;
}

export default function EmptyMessage({ sql, onRetry }: EmptyMessageProps) {
  const [showSql, setShowSql] = useState(false);

  return (
    <div className="flex justify-start">
      <div className="max-w-[80%] rounded-xl border border-border bg-muted/50 px-4 py-3 space-y-2">
        <p className="text-sm font-medium text-foreground">
          Hmm... no results found
        </p>
        <p className="text-sm text-muted-foreground">
          We couldn&apos;t find data matching that query. We&apos;re looking into this.
        </p>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={onRetry}>
            Try again
          </Button>
          {sql && (
            <Button
              variant="ghost"
              size="sm"
              className="text-xs text-muted-foreground"
              onClick={() => setShowSql(!showSql)}
            >
              {showSql ? "Hide SQL" : "Show SQL"}
            </Button>
          )}
        </div>
        {showSql && sql && (
          <pre className="mt-2 max-h-64 overflow-auto rounded bg-muted p-3 text-xs text-muted-foreground">
            <code>{sql}</code>
          </pre>
        )}
      </div>
    </div>
  );
}
