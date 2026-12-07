"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { NewsCard } from "@/components/news-card";
import { QueryError } from "@/components/query-error";
import { apiFetch } from "@/lib/api";
import type { NewsArticleItem } from "@shared/types";

const LABELS: Record<string, string> = {
  "ai-ml-genai": "AI/ML & Generative AI",
  "backend-engineering": "Backend Engineering",
  "new-tech-stacks": "New Technology Stacks",
  "cloud-devops": "Cloud & DevOps",
  "tech-business": "Tech Business",
  cybersecurity: "Cybersecurity",
};

export default function CategoryFeedPage() {
  const params = useParams<{ slug: string }>();
  const slug = params.slug;
  const qc = useQueryClient();

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["category-feed", slug],
    queryFn: () => apiFetch<NewsArticleItem[]>(`/news/feed?category=${encodeURIComponent(slug)}`),
  });

  const saveMutation = useMutation({
    mutationFn: ({ id, saved }: { id: string; saved: boolean }) =>
      apiFetch(`/news/${id}/save`, { method: saved ? "DELETE" : "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["category-feed", slug] }),
  });

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold">{LABELS[slug] || slug}</h1>
        <p className="text-xs" style={{ color: "var(--sirius-text-muted)" }}>
          Verified intelligence filtered to {LABELS[slug] || slug} and ranked for your profile.
        </p>
      </div>

      {isLoading ? (
        <div className="text-sm" style={{ color: "var(--sirius-text-muted)" }}>Loading category intelligence...</div>
      ) : error ? (
        <QueryError error={error} title="Unable to load category intelligence" onRetry={() => refetch()} />
      ) : data && data.length === 0 ? (
        <div className="sirius-card p-6 text-sm" style={{ color: "var(--sirius-text-muted)" }}>
          No stories in this category yet. Refresh live sources on Overview to ingest new articles.
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {data?.map((article) => (
            <NewsCard
              key={article.id}
              article={article}
              onToggleSave={(id, saved) => saveMutation.mutate({ id, saved })}
            />
          ))}
        </div>
      )}
    </div>
  );
}
