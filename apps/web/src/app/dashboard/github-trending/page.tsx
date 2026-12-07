"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bookmark, ExternalLink, GitBranch, RefreshCw } from "lucide-react";
import { useState } from "react";
import { QueryError } from "@/components/query-error";
import { apiFetch } from "@/lib/api";

interface RepoItem {
  id: string;
  full_name: string;
  html_url: string;
  description: string | null;
  language: string | null;
  topics: string[];
  stars_count: number;
  forks_count: number;
  license_name: string | null;
  why_trending: string | null;
  is_saved: boolean;
  project_relevant: boolean;
}

export default function GitHubTrendingPage() {
  const qc = useQueryClient();
  const [language, setLanguage] = useState("");
  const [minStars, setMinStars] = useState(0);

  const params = new URLSearchParams();
  if (language) params.set("language", language);
  if (minStars > 0) params.set("min_stars", String(minStars));

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["github-trending", language, minStars],
    queryFn: () => apiFetch<RepoItem[]>(`/radar/github-trending?${params.toString()}`),
  });

  const syncMutation = useMutation({
    mutationFn: () => apiFetch(`/radar/github-trending/sync${language ? `?language=${encodeURIComponent(language)}` : ""}`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["github-trending"] }),
  });

  const saveMutation = useMutation({
    mutationFn: (id: string) => apiFetch(`/radar/github-trending/${id}/save`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["github-trending"] }),
  });

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">GitHub Trending</h1>
          <p className="text-xs" style={{ color: "var(--sirius-text-muted)" }}>
            Real repositories from the official GitHub API. Star counts reflect popularity, not security or quality guarantees.
          </p>
        </div>
        <button
          onClick={() => syncMutation.mutate()}
          disabled={syncMutation.isPending}
          className="inline-flex items-center gap-2 rounded-lg bg-sky-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${syncMutation.isPending ? "animate-spin" : ""}`} />
          {syncMutation.isPending ? "Syncing GitHub API..." : "Sync from GitHub API"}
        </button>
      </div>

      <div className="sirius-card flex flex-wrap gap-3 p-4">
        <input
          value={language}
          onChange={(e) => setLanguage(e.target.value)}
          aria-label="Filter by programming language"
          placeholder="Language (e.g. Python, TypeScript, Rust)"
          className="rounded-lg border bg-transparent px-3 py-2 text-sm"
          style={{ borderColor: "var(--sirius-border)" }}
        />
        <select
          value={minStars}
          onChange={(e) => setMinStars(Number(e.target.value))}
          aria-label="Filter by minimum stars"
          className="rounded-lg border px-3 py-2 text-sm"
          style={{ borderColor: "var(--sirius-border)", background: "var(--sirius-surface)", color: "var(--sirius-text)" }}
        >
          <option value={0}>Any Stars</option>
          <option value={1000}>1,000+ Stars</option>
          <option value={10000}>10,000+ Stars</option>
        </select>
      </div>

      {syncMutation.error && (
        <QueryError error={syncMutation.error} title="GitHub sync failed" />
      )}

      {isLoading ? (
        <div className="text-sm" style={{ color: "var(--sirius-text-muted)" }}>Loading repositories...</div>
      ) : error ? (
        <QueryError error={error} title="Unable to load GitHub Trending" onRetry={() => refetch()} />
      ) : data && data.length === 0 ? (
        <div className="sirius-card p-6 text-sm" style={{ color: "var(--sirius-text-muted)" }}>
          No repositories synced yet. Click <strong>Sync from GitHub API</strong> to fetch live trending repositories.
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {data?.map((repo) => (
            <div key={repo.id} className="sirius-card flex flex-col justify-between p-5">
              <div>
                <div className="mb-2 flex items-center justify-between gap-2">
                  <a href={repo.html_url} target="_blank" rel="noopener noreferrer" className="flex items-center gap-1.5 text-sm font-semibold text-sky-400 hover:underline">
                    <GitBranch className="h-4 w-4" />
                    {repo.full_name}
                  </a>
                  {repo.project_relevant && (
                    <span className="rounded-full bg-emerald-500/15 px-2 py-0.5 text-[11px] font-medium text-emerald-400">
                      Matches Active Project
                    </span>
                  )}
                </div>
                <p className="mb-3 text-xs leading-relaxed" style={{ color: "var(--sirius-text-muted)" }}>
                  {repo.description || "No description provided."}
                </p>
                {repo.why_trending && (
                  <p className="mb-3 text-xs text-slate-300">{repo.why_trending}</p>
                )}
              </div>
              <div className="flex items-center justify-between border-t pt-3 text-xs" style={{ borderColor: "var(--sirius-border)" }}>
                <div className="flex items-center gap-3" style={{ color: "var(--sirius-text-muted)" }}>
                  <span>★ {repo.stars_count.toLocaleString()}</span>
                  <span>Forks: {repo.forks_count.toLocaleString()}</span>
                  <span>{repo.language || "Mixed"}</span>
                  {repo.license_name && <span>{repo.license_name}</span>}
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => saveMutation.mutate(repo.id)}
                    className={`inline-flex items-center gap-1 rounded px-2 py-1 ${repo.is_saved ? "text-sky-400" : ""}`}
                  >
                    <Bookmark className="h-3.5 w-3.5" />
                    {repo.is_saved ? "Saved" : "Save"}
                  </button>
                  <a href={repo.html_url} target="_blank" rel="noopener noreferrer" className="text-sky-400">
                    <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
