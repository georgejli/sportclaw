import { notFound } from "next/navigation";
import type { Metadata } from "next";
import { fetchCachedQuery } from "@/lib/cache-api";
import CachedResponse from "@/components/cached-response";

interface PageProps {
  params: Promise<{ slug: string }>;
}

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { slug } = await params;
  const data = await fetchCachedQuery(slug);

  if (!data) {
    return { title: "Not Found — Sportclaw" };
  }

  const question = data._cache_meta?.question || data.question;
  const description = data.analysis
    ? data.analysis.slice(0, 160).replace(/\n/g, " ")
    : `NFL analytics for: ${question}`;

  return {
    title: `${question} — Sportclaw NFL Analytics`,
    description,
    openGraph: {
      title: question,
      description,
      type: "article",
      siteName: "Sportclaw",
    },
    twitter: {
      card: "summary",
      title: question,
      description,
    },
  };
}

export default async function CachedQueryPage({ params }: PageProps) {
  const { slug } = await params;
  const data = await fetchCachedQuery(slug);

  if (!data) {
    notFound();
  }

  const question = data._cache_meta?.question || data.question;
  const updatedAt = data._cache_meta?.updated_at || new Date().toISOString();

  return (
    <main className="min-h-full">
      <CachedResponse
        question={question}
        response={{
          question: data.question,
          response_type: data.response_type || "answer",
          sql: data.sql,
          columns: data.columns || [],
          rows: data.rows || [],
          thinking: data.thinking || null,
          analysis: data.analysis,
          clarification: data.clarification || null,
          limitation: data.limitation || null,
          charts: data.charts || [],
          warning: data.warning,
          error: data.error,
        }}
        updatedAt={updatedAt}
      />
    </main>
  );
}
