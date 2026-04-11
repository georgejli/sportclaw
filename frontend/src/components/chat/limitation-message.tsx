"use client";

interface LimitationMessageProps {
  limitation: string;
}

export default function LimitationMessage({
  limitation,
}: LimitationMessageProps) {
  return (
    <div className="flex justify-start">
      <div className="max-w-[80%] rounded-xl border border-amber-200 bg-amber-50/50 px-4 py-3 space-y-2 dark:border-amber-900 dark:bg-amber-950/30">
        <p className="text-sm font-medium text-foreground">
          Data limitation
        </p>
        <p className="text-sm leading-relaxed text-foreground/80">
          {limitation}
        </p>
        <p className="text-xs text-muted-foreground">
          Try asking about stats from the 2020-2024 seasons, where we have the
          most complete data including EPA, CPOE, and advanced metrics.
        </p>
      </div>
    </div>
  );
}
