interface DekBlockProps {
  text: string;
}

export default function DekBlock({ text }: DekBlockProps) {
  if (!text) return null;
  return (
    <p className="font-serif italic text-lg md:text-xl text-on-surface-variant leading-relaxed max-w-2xl">
      {text}
    </p>
  );
}
