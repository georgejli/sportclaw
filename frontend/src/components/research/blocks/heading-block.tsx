interface HeadingBlockProps {
  text: string;
}

export default function HeadingBlock({ text }: HeadingBlockProps) {
  if (!text) return null;
  return (
    <h1 className="font-serif text-4xl md:text-5xl leading-tight text-on-background">
      {text}
    </h1>
  );
}
