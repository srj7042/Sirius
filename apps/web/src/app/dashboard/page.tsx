"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { Briefcase, FolderGit2, GitBranch, RefreshCw, Sparkles } from "lucide-react";
import { NewsCard } from "@/components/news-card";
import { apiFetch } from "@/lib/api";
import type { NewsArticleItem } from "@shared/types";

interface OverviewData {
  briefing_date: string;
  top_stories: NewsArticleItem[];
  project_recommendations: {
    project_name: string;
    title: string;
    why_relevant: string;
    benefits: string;
    official_source: string;
  }[];
  github_discoveries: {
    id: string;
    full_name: string;
    html_url: string;
    description: string | null;
    language: string | null;
    stars_count: number;
  }[];
  career_opportunities: {
    id: string;
    title: string;
    company: string;
    location: string;
    opportunity_type: string;
    application_url: string;
  }[];
  stats: {
    active_projects: number;
    saved_articles: number;
    stories_ranked: number;
  };
}

export default function OverviewPage() {
  const qc = useQueryClient();
  const { data, isLoading, error } = useQuery({
    queryKey: ["overview"],
    queryFn: () => apiFetch<OverviewData>("/news/overview"),
  });

  const ingestMutation = useMutation({
    mutationFn: () => apiFetch("/news/ingest", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["overview"] }),
  });

  const saveMutation = useMutation({
    mutationFn: ({ id, saved }: { id: string; saved: boolean }) =>
      apiFetch(`/news/${id}/save`, { method: saved ? "DELETE" : "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["overview"] }),
  });

  if (isLoading) {
    return <div className="py-12 text-sm" style={{ color: "var(--sirius-text-muted)" }}>Loading SIRIUS intelligence overview...</div>;
  }

  if (error) {
    return (
      <div className="sirius-card p-6">
        <p className="mb-3 text-sm text-red-400">Unable to load overview: {error.message}</p>
        <Link href="/login" className="text-xs font-medium text-sky-400 hover:underline">
          Sign in to access your SIRIUS dashboard →
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">SIRIUS Daily Intelligence</h1>
          <p className="text-xs" style={{ color: "var(--sirius-text-muted)" }}>
            Briefing for {data?.briefing_date} • Personalized to your active projects, skills & interests
          </p>
        </div>
        <button
          onClick={() => ingestMutation.mutate()}
          disabled={ingestMutation.isPending}
          className="inline-flex items-center gap-2 rounded-lg border px-3.5 py-2 text-xs font-medium hover:border-sky-500/50"
          style={{ borderColor: "var(--sirius-border)", background: "var(--sirius-surface)" }}
        >
          <RefreshCw className={`h-3.5 w-3.5 ${ingestMutation.isPending ? "animate-spin" : ""}`} />
          {ingestMutation.isPending ? "Ingesting Sources..." : "Refresh Live Sources"}
        </button>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <div className="sirius-card p-4">
          <div className="text-xs" style={{ color: "var(--sirius-text-muted)" }}>Active Projects Monitored</div>
          <div className="mt-1 text-2xl font-bold">{data?.stats.active_projects ?? 0}</div>
        </div>
        <div className="sirius-card p-4">
          <div className="text-xs" style={{ color: "var(--sirius-text-muted)" }}>Stories Ranked Today</div>
          <div className="mt-1 text-2xl font-bold">{data?.stats.stories_ranked ?? 0}</div>
        </div>
        <div className="sirius-card p-4">
          <div className="text-xs" style={{ color: "var(--sirius-text-muted)" }}>Saved Intelligence</div>
          <div className="mt-1 text-2xl font-bold">{data?.stats.saved_articles ?? 0}</div>
        </div>
      </div>

      <section>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="flex items-center gap-2 text-base font-semibold">
            <Sparkles className="h-4 w-4 text-sky-400" />
            Top Personalized Developments
          </h2>
          <Link href="/dashboard/for-you" className="text-xs text-sky-400 hover:underline">
            View full feed →
          </Link>
        </div>
        {data?.top_stories.length === 0 ? (
          <div className="sirius-card p-6 text-sm" style={{ color: "var(--sirius-text-muted)" }}>
            No articles ingested yet. Click <strong>Refresh Live Sources</strong> above to fetch verified RSS/Atom and Hacker News stories.
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {data?.top_stories.map((article) => (
              <NewsCard
                key={article.id}
                article={article}
                onToggleSave={(id, saved) => saveMutation.mutate({ id, saved })}
              />
            ))}
          </div>
        )}
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="sirius-card p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold">
              <FolderGit2 className="h-4 w-4 text-emerald-400" />
              Project-Specific Recommendations
            </h2>
            <Link href="/dashboard/projects" className="text-xs text-sky-400 hover:underline">
              Manage Projects
            </Link>
          </div>
          {data?.project_recommendations.length === 0 ? (
            <p className="text-xs" style={{ color: "var(--sirius-text-muted)" }}>
              Add an active project in My Projects to receive stack-aware architecture and library intelligence.
            </p>
          ) : (
            <ul className="space-y-3">
              {data?.project_recommendations.map((rec, i) => (
                <li key={i} className="rounded-lg border p-3 text-xs" style={{ borderColor: "var(--sirius-border)" }}>
                  <div className="font-semibold text-emerald-400">{rec.project_name}</div>
                  <div className="mt-0.5 font-medium">{rec.title}</div>
                  <div className="mt-1" style={{ color: "var(--sirius-text-muted)" }}>{rec.why_relevant}</div>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="sirius-card p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold">
              <Briefcase className="h-4 w-4 text-sky-400" />
              Career Radar Highlights
            </h2>
            <Link href="/dashboard/career-radar" className="text-xs text-sky-400 hover:underline">
              Explore All
            </Link>
          </div>
          <ul className="space-y-3">
            {data?.career_opportunities.map((c) => (
              <li key={c.id} className="rounded-lg border p-3 text-xs" style={{ borderColor: "var(--sirius-border)" }}>
                <a href={c.application_url} target="_blank" rel="noopener noreferrer" className="font-semibold hover:text-sky-400">
                  {c.title}
                </a>
                <div className="mt-0.5" style={{ color: "var(--sirius-text-muted)" }}>
                  {c.company} • {c.location}
                </div>
              </li>
            ))}
          </ul>
        </section>
      </div>

      {data && data.github_discoveries.length > 0 && (
        <section className="sirius-card p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold">
              <GitBranch className="h-4 w-4 text-sky-400" />
              GitHub Discoveries
            </h2>
            <Link href="/dashboard/github-trending" className="text-xs text-sky-400 hover:underline">
              Open GitHub Trending →
            </Link>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {data.github_discoveries.map((repo) => (
              <a
                key={repo.id}
                href={repo.html_url}
                target="_blank"
                rel="noopener noreferrer"
                className="rounded-lg border p-3 text-xs hover:border-sky-500/40"
                style={{ borderColor: "var(--sirius-border)" }}
              >
                <div className="font-semibold text-sky-400">{repo.full_name}</div>
                <p className="mt-1 line-clamp-2" style={{ color: "var(--sirius-text-muted)" }}>
                  {repo.description || "No description"}
                </p>
                <div className="mt-2 font-medium">★ {repo.stars_count.toLocaleString()} • {repo.language || "Mixed"}</div>
              </a>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
