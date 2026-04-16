interface ParagraphBlockProps {
  text: string;
}

export default function ParagraphBlock({ text }: ParagraphBlockProps) {
  if (!text) return null;
  return (
    <p className="text-base leading-relaxed text-on-surface-variant max-w-3xl">
      {text}
    </p>
  );
}
