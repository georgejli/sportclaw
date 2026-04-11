"use client";

interface ClarificationMessageProps {
  clarification: string;
}

export default function ClarificationMessage({
  clarification,
}: ClarificationMessageProps) {
  return (
    <div className="flex justify-start">
      <div className="max-w-[80%] rounded-xl border border-blue-200 bg-blue-50/50 px-4 py-3 space-y-2 dark:border-blue-900 dark:bg-blue-950/30">
        <p className="text-sm font-medium text-foreground">
          Before I answer...
        </p>
        <p className="text-sm leading-relaxed text-foreground/80">
          {clarification}
        </p>
        <p className="text-xs text-muted-foreground">
          Type your answer below to continue.
        </p>
      </div>
    </div>
  );
}
