"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { NewsCard } from "@/components/news-card";
import { QueryError } from "@/components/query-error";
import { apiFetch } from "@/lib/api";
import type { NewsArticleItem } from "@shared/types";

export default function SavedIntelligencePage() {
  const qc = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["saved-articles"],
    queryFn: () => apiFetch<NewsArticleItem[]>("/news/saved"),
  });

  const unsaveMutation = useMutation({
    mutationFn: (id: string) => apiFetch(`/news/${id}/save`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["saved-articles"] }),
  });

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Saved Intelligence</h1>
        <p className="text-xs" style={{ color: "var(--sirius-text-muted)" }}>
          Bookmarked stories, technical deep-dives, and architecture updates.
        </p>
      </div>

      {isLoading ? (
        <div className="text-sm" style={{ color: "var(--sirius-text-muted)" }}>Loading saved articles...</div>
      ) : error ? (
        <QueryError error={error} title="Unable to load saved articles" onRetry={() => refetch()} />
      ) : data && data.length === 0 ? (
        <div className="sirius-card p-6 text-sm" style={{ color: "var(--sirius-text-muted)" }}>
          You haven&apos;t saved any articles yet. Click Save on any intelligence card to bookmark it here.
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {data?.map((article) => (
            <NewsCard
              key={article.id}
              article={article}
              onToggleSave={(id) => unsaveMutation.mutate(id)}
            />
          ))}
        </div>
      )}
    </div>
  );
}
