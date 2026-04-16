import { AlertTriangle } from "lucide-react";

type Direction = "up" | "down" | "flat";

interface ComparisonRow {
  name: string;
  before: string;
  after: string;
  direction: Direction;
}

interface ComparisonTableBlockProps {
  label: string;
  title: string;
  rows: ComparisonRow[];
  warning?: { label: string; text: string };
}

const DIRECTION_COLOR: Record<Direction, string> = {
  up: "text-tertiary",
  down: "text-error",
  flat: "text-outline",
};

export default function ComparisonTableBlock({
  label,
  title,
  rows,
  warning,
}: ComparisonTableBlockProps) {
  if (!Array.isArray(rows) || rows.length === 0) return null;

  return (
    <div className="bg-surface-container-lowest p-6 rounded-xl border border-outline-variant/20 flex flex-col gap-5">
      <div>
        <span className="text-[0.75rem] font-bold uppercase tracking-widest text-outline">
          {label}
        </span>
        <h3 className="text-lg font-bold tracking-tight mt-1 text-on-surface">
          {title}
        </h3>
      </div>

      <div className="space-y-1">
        {rows.map((row, i) => (
          <div
            key={`${row.name}-${i}`}
            className="flex justify-between items-center py-2 border-b border-outline-variant/20 last:border-b-0"
          >
            <span className="text-sm font-medium text-on-surface">
              {row.name}
            </span>
            <div className="flex items-center gap-3">
              <span className="text-xs text-outline line-through tabular-nums">
                {row.before}
              </span>
              <span
                className={`text-sm font-bold tabular-nums ${DIRECTION_COLOR[row.direction] ?? "text-on-surface"}`}
              >
                {row.after}
              </span>
            </div>
          </div>
        ))}
      </div>

      {warning && (
        <div className="mt-2 p-4 bg-error-container rounded-lg">
          <div className="flex items-center gap-2 text-error font-bold text-xs uppercase mb-1">
            <AlertTriangle className="h-3.5 w-3.5" strokeWidth={2} />
            {warning.label}
          </div>
          <p className="text-xs text-on-error-container leading-snug">
            {warning.text}
          </p>
        </div>
      )}
    </div>
  );
}
