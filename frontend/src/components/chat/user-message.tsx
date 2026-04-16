interface UserMessageProps {
  content: string;
}

export default function UserMessage({ content }: UserMessageProps) {
  return (
    <div className="flex justify-end w-full">
      <div className="bg-surface-container-high p-5 md:p-6 rounded-xl max-w-lg italic font-serif text-on-surface leading-relaxed shadow-sm">
        <p>&ldquo;{content}&rdquo;</p>
      </div>
    </div>
  );
}
