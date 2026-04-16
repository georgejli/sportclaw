interface Case {
  tag: string;
  name: string;
  meta: string;
  body: string;
}

interface CaseStudiesBlockProps {
  label: string;
  title: string;
  intro: string;
  cases: Case[];
}

export default function CaseStudiesBlock({
  label,
  title,
  intro,
  cases,
}: CaseStudiesBlockProps) {
  if (!Array.isArray(cases) || cases.length === 0) return null;

  const trimmed = cases.slice(0, 4);
  const gridCols =
    trimmed.length >= 3 ? "sm:grid-cols-3" : "sm:grid-cols-2";

  return (
    <div className="bg-surface-container-low p-8 md:p-10 rounded-xl">
      <div className="flex flex-col md:flex-row gap-8 md:gap-12 items-start">
        <div className="md:w-1/3">
          <span className="text-[0.75rem] font-bold uppercase tracking-widest text-outline mb-4 block">
            {label}
          </span>
          <h3 className="font-serif text-3xl leading-tight mb-4 text-on-surface">
            {title}
          </h3>
          {intro && (
            <p className="text-sm text-on-surface-variant leading-relaxed">
              {intro}
            </p>
          )}
        </div>

        <div className={`md:w-2/3 grid grid-cols-1 ${gridCols} gap-4 md:gap-6 w-full`}>
          {trimmed.map((c, i) => (
            <div
              key={`${c.name}-${i}`}
              className="bg-surface-container-lowest p-5 md:p-6 rounded-lg shadow-sm"
            >
              <span className="text-[0.65rem] font-bold uppercase tracking-widest text-primary mb-2 block">
                {c.tag}
              </span>
              <div className="font-serif text-xl font-bold mb-1 text-on-surface">
                {c.name}
              </div>
              <div className="text-[0.7rem] font-bold uppercase text-outline">
                {c.meta}
              </div>
              <div className="mt-4 pt-4 border-t border-outline-variant/20 text-xs text-on-surface-variant leading-relaxed">
                {c.body}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
