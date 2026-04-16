interface StatCalloutBlockProps {
  label: string;
  title: string;
  before: { label: string; value: string };
  after: { label: string; value: string };
  caption?: string;
  adjacency?: "lead" | "side" | "solo";
}

/**
 * Extract a leading numeric value from a string like "14.2%", "+2200",
 * "$3.5M", "1,293". Returns NaN if no number is found. Used only to
 * compute relative bar heights — the original string is always
 * displayed verbatim to preserve fidelity.
 */
function parseNumeric(s: string): number {
  if (!s) return NaN;
  const match = s.replace(/[,\s$]/g, "").match(/-?\d+(?:\.\d+)?/);
  if (!match) return NaN;
  return parseFloat(match[0]);
}

export default function StatCalloutBlock({
  label,
  title,
  before,
  after,
  caption,
  adjacency = "solo",
}: StatCalloutBlockProps) {
  if (!before || !after) return null;

  const beforeNum = parseNumeric(before.value);
  const afterNum = parseNumeric(after.value);

  // Bar heights relative to the larger of the two magnitudes.
  // Minimum floor of 15% so the smaller bar is always visible.
  const maxMag = Math.max(Math.abs(beforeNum), Math.abs(afterNum));
  const safe = Number.isFinite(maxMag) && maxMag > 0;
  const beforeHeight = safe
    ? Math.max(15, Math.round((Math.abs(beforeNum) / maxMag) * 100))
    : 85;
  const afterHeight = safe
    ? Math.max(15, Math.round((Math.abs(afterNum) / maxMag) * 100))
    : 45;

  // Color direction: if after >= before, treat as improvement (tertiary);
  // otherwise treat as decline (primary-container for before, error for after).
  const isDecline = Number.isFinite(beforeNum) && Number.isFinite(afterNum)
    ? afterNum < beforeNum
    : true;

  const containerClasses =
    adjacency === "side"
      ? "bg-surface-container-low p-6 rounded-xl flex flex-col gap-6 relative overflow-hidden"
      : "bg-surface-container-low p-6 md:p-8 rounded-xl flex flex-col gap-6 relative overflow-hidden";

  return (
    <div className={containerClasses}>
      <div>
        <span className="text-[0.75rem] font-bold uppercase tracking-widest text-outline">
          {label}
        </span>
        <h3 className="font-serif text-2xl mt-1 text-on-surface">{title}</h3>
      </div>

      <div className="flex items-end gap-8 md:gap-12 h-44 mb-2">
        {/* Before bar */}
        <div className="flex flex-col items-center gap-4 w-full">
          <div className="w-full bg-primary-container/20 rounded-t-lg relative overflow-hidden h-full">
            <div
              className="absolute bottom-0 w-full bg-primary-container"
              style={{ height: `${beforeHeight}%` }}
            />
            <span className="absolute top-4 left-1/2 -translate-x-1/2 font-bold text-primary text-sm md:text-base whitespace-nowrap">
              {before.value}
            </span>
          </div>
          <span className="text-[0.7rem] font-bold uppercase tracking-tight text-on-surface-variant text-center">
            {before.label}
          </span>
        </div>

        {/* After bar */}
        <div className="flex flex-col items-center gap-4 w-full">
          <div
            className={
              (isDecline ? "bg-error/10" : "bg-tertiary/10") +
              " w-full rounded-t-lg relative overflow-hidden h-full"
            }
          >
            <div
              className={
                (isDecline ? "bg-error" : "bg-tertiary") +
                " absolute bottom-0 w-full"
              }
              style={{ height: `${afterHeight}%` }}
            />
            <span
              className={
                (isDecline ? "text-error" : "text-tertiary") +
                " absolute top-4 left-1/2 -translate-x-1/2 font-bold text-sm md:text-base whitespace-nowrap"
              }
            >
              {after.value}
            </span>
          </div>
          <span className="text-[0.7rem] font-bold uppercase tracking-tight text-on-surface-variant text-center">
            {after.label}
          </span>
        </div>
      </div>

      {caption && (
        <div className="bg-surface-container-highest p-4 rounded-lg">
          <p className="text-sm text-on-surface-variant italic">{caption}</p>
        </div>
      )}
    </div>
  );
}
