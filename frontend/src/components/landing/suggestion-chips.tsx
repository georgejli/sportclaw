"use client";

const SUGGESTIONS = [
  "Who has played better in the playoffs - lamar or josh allen?",
  "Drake maye when playing top 10 defenses",
  "Tua in games without tyreek hill",
  "Top 10 fantasy wide receivers in 2024",
];

interface SuggestionChipsProps {
  onSelect: (question: string) => void;
}

export default function SuggestionChips({ onSelect }: SuggestionChipsProps) {
  return (
    <div className="flex flex-wrap justify-center gap-2">
      {SUGGESTIONS.map((q) => (
        <button
          key={q}
          onClick={() => onSelect(q)}
          className="rounded-full border border-border bg-card px-4 py-2 text-sm text-foreground transition-colors hover:bg-accent hover:text-accent-foreground"
        >
          {q}
        </button>
      ))}
    </div>
  );
}
