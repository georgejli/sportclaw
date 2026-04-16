interface PullquoteBlockProps {
  text: string;
}

export default function PullquoteBlock({ text }: PullquoteBlockProps) {
  if (!text) return null;
  return (
    <blockquote className="max-w-4xl py-6 border-l-2 border-primary-container pl-8 italic">
      <p className="font-serif text-2xl text-on-surface-variant leading-relaxed">
        {text}
      </p>
    </blockquote>
  );
}
