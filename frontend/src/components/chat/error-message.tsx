"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";

interface ErrorMessageProps {
  error: string;
  sql?: string | null;
  onRetry: () => void;
}

export default function ErrorMessage({ error, sql, onRetry }: ErrorMessageProps) {
  const [showSql, setShowSql] = useState(false);

  return (
    <div className="flex justify-start">
      <div className="max-w-[80%] rounded-xl border border-destructive/50 bg-destructive/10 px-4 py-3 space-y-2">
        <p className="text-sm text-destructive">{error}</p>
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
