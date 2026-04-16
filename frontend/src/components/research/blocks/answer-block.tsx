interface AnswerBlockProps {
  text: string;
}

export default function AnswerBlock({ text }: AnswerBlockProps) {
  if (!text) return null;
  return (
    <p className="font-serif text-2xl md:text-3xl leading-tight text-on-background py-4">
      {text}
    </p>
  );
}
