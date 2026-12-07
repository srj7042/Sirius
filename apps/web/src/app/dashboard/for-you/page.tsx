"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useState } from "react";
import { NewsCard } from "@/components/news-card";
import { QueryError } from "@/components/query-error";
import { apiFetch } from "@/lib/api";
import type { NewsArticleItem } from "@shared/types";

export default function ForYouPage() {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [category, setCategory] = useState("");
  const [technology, setTechnology] = useState("");

  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (category) params.set("category", category);
  if (technology) params.set("technology", technology);

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["feed", q, category, technology],
    queryFn: () => apiFetch<NewsArticleItem[]>(`/news/feed?${params.toString()}`),
  });

  const saveMutation = useMutation({
    mutationFn: ({ id, saved }: { id: string; saved: boolean }) =>
      apiFetch(`/news/${id}/save`, { method: saved ? "DELETE" : "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["feed"] }),
  });

  const feedbackMutation = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "upvote" | "dismiss" }) =>
      apiFetch(`/news/${id}/feedback`, { method: "POST", body: JSON.stringify({ action }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["feed"] }),
  });

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold">For You</h1>
        <p className="text-xs" style={{ color: "var(--sirius-text-muted)" }}>
          Explainable personalized intelligence ranked by your interests, projects, skills, and feedback.
        </p>
      </div>

      <div className="sirius-card flex flex-wrap gap-3 p-4">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="absolute left-3 top-2.5 h-4 w-4" style={{ color: "var(--sirius-text-muted)" }} />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            aria-label="Search intelligence feed"
            placeholder="Search headlines, summaries, tags..."
            className="w-full rounded-lg border bg-transparent pl-9 pr-3 py-2 text-sm outline-none focus:border-sky-500"
            style={{ borderColor: "var(--sirius-border)" }}
          />
        </div>
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          aria-label="Filter by category"
          className="rounded-lg border px-3 py-2 text-sm"
          style={{ borderColor: "var(--sirius-border)", background: "var(--sirius-surface)", color: "var(--sirius-text)" }}
        >
          <option value="">All Enabled Categories</option>
          <option value="ai-ml-genai">AI/ML & Generative AI</option>
          <option value="backend-engineering">Backend Engineering</option>
          <option value="new-tech-stacks">New Technology Stacks</option>
          <option value="cloud-devops">Cloud & DevOps</option>
          <option value="tech-business">Tech Business</option>
          <option value="career-internships">Career & Internships</option>
          <option value="cybersecurity">Cybersecurity</option>
        </select>
        <input
          value={technology}
          onChange={(e) => setTechnology(e.target.value)}
          aria-label="Filter by technology"
          placeholder="Filter tech (e.g. python)"
          className="rounded-lg border bg-transparent px-3 py-2 text-sm outline-none focus:border-sky-500"
          style={{ borderColor: "var(--sirius-border)" }}
        />
      </div>

      {isLoading ? (
        <div className="text-sm" style={{ color: "var(--sirius-text-muted)" }}>Ranking personalized feed...</div>
      ) : error ? (
        <QueryError error={error} title="Unable to load personalized feed" onRetry={() => refetch()} />
      ) : data && data.length === 0 ? (
        <div className="sirius-card p-6 text-sm" style={{ color: "var(--sirius-text-muted)" }}>
          No matching articles found. Try clearing filters or refreshing sources on the Overview page.
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {data?.map((article) => (
            <NewsCard
              key={article.id}
              article={article}
              onToggleSave={(id, saved) => saveMutation.mutate({ id, saved })}
              onFeedback={(id, action) => feedbackMutation.mutate({ id, action })}
            />
          ))}
        </div>
      )}
    </div>
  );
}
