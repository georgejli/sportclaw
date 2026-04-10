const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

/** Server-side fetch for cached query by slug. */
export async function fetchCachedQuery(slug: string) {
  const res = await fetch(`${API_URL}/api/cache/${slug}`, {
    next: { revalidate: 3600 },
  });
  if (!res.ok) return null;
  const data = await res.json();
  if (data.error) return null;
  return data;
}

/** Server-side fetch for popular/recent cached queries. */
export async function fetchCachedQueries(
  sort: "popular" | "recent" = "popular",
  limit = 50
) {
  const res = await fetch(`${API_URL}/api/cache?sort=${sort}&limit=${limit}`, {
    next: { revalidate: 300 },
  });
  if (!res.ok) return [];
  const data = await res.json();
  return data.queries || [];
}
