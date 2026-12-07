"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FolderGit2, GitBranch, Plus, Trash2 } from "lucide-react";
import { FormEvent, useState } from "react";
import { QueryError } from "@/components/query-error";
import { apiFetch } from "@/lib/api";
import type { ProjectItem } from "@shared/types";

interface ProjectWithRecs extends ProjectItem {
  recommendations?: {
    title: string;
    why_relevant: string;
    benefits: string;
    risks: string;
    official_source: string;
  }[];
}

export default function ProjectsPage() {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [language, setLanguage] = useState("Python");
  const [stacks, setStacks] = useState("FastAPI, PostgreSQL");
  const [manifestName, setManifestName] = useState("requirements.txt");
  const [manifestContent, setManifestContent] = useState("");
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(null);

  const { data: projects, isLoading, error, refetch } = useQuery({
    queryKey: ["projects"],
    queryFn: () => apiFetch<ProjectWithRecs[]>("/projects"),
  });

  const { data: ghStatus } = useQuery({
    queryKey: ["github-status"],
    queryFn: () => apiFetch<{ status: string; connected: boolean; github_username?: string }>("/projects/github/status"),
  });

  const connectGithubMutation = useMutation({
    mutationFn: () => apiFetch<{ authorize_url: string }>("/projects/github/authorize"),
    onSuccess: (res) => {
      window.location.href = res.authorize_url;
    },
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch("/projects", {
        method: "POST",
        body: JSON.stringify({
          name,
          description,
          primary_language: language,
          technologies: stacks.split(",").map((s) => s.trim()).filter(Boolean),
        }),
      }),
    onSuccess: () => {
      setName("");
      setDescription("");
      qc.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      apiFetch(`/projects/${id}`, { method: "PATCH", body: JSON.stringify({ status }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["projects"] }),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => apiFetch(`/projects/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["projects"] }),
  });

  const analyzeMutation = useMutation({
    mutationFn: () =>
      apiFetch(`/projects/${selectedProjectId}/analyze-manifest`, {
        method: "POST",
        body: JSON.stringify({ filename: manifestName, content: manifestContent }),
      }),
    onSuccess: () => {
      setManifestContent("");
      setSelectedProjectId(null);
      qc.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  function handleCreate(e: FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    createMutation.mutate();
  }

  return (
    <div className="mx-auto max-w-6xl space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">My Projects</h1>
          <p className="text-xs" style={{ color: "var(--sirius-text-muted)" }}>
            SIRIUS monitors your active projects and explains how new releases, libraries, and advisories impact them.
          </p>
        </div>

        <div className="sirius-card flex items-center gap-3 px-4 py-2 text-xs">
          <GitBranch className="h-4 w-4 text-sky-400" />
          {ghStatus?.status === "awaiting_credentials" ? (
            <span className="text-amber-300">GitHub OAuth: Awaiting Credentials</span>
          ) : ghStatus?.connected ? (
            <span className="text-emerald-400">Connected as @{ghStatus.github_username}</span>
          ) : (
            <button
              type="button"
              onClick={() => connectGithubMutation.mutate()}
              disabled={connectGithubMutation.isPending}
              className="font-medium text-sky-400 hover:underline"
            >
              {connectGithubMutation.isPending ? "Redirecting to GitHub..." : "Connect GitHub"}
            </button>
          )}
        </div>
      </div>

      <form onSubmit={handleCreate} className="sirius-card space-y-4 p-5">
        <h2 className="flex items-center gap-2 text-sm font-semibold">
          <Plus className="h-4 w-4 text-sky-400" /> Add Project Manually
        </h2>
        <div className="grid gap-3 sm:grid-cols-3">
          <input
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Project Name (e.g. VisionAPI)"
            className="rounded-lg border bg-transparent px-3 py-2 text-sm"
            style={{ borderColor: "var(--sirius-border)" }}
          />
          <input
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
            placeholder="Primary Language"
            className="rounded-lg border bg-transparent px-3 py-2 text-sm"
            style={{ borderColor: "var(--sirius-border)" }}
          />
          <input
            value={stacks}
            onChange={(e) => setStacks(e.target.value)}
            placeholder="Stacks (comma-separated)"
            className="rounded-lg border bg-transparent px-3 py-2 text-sm"
            style={{ borderColor: "var(--sirius-border)" }}
          />
        </div>
        <div className="flex flex-wrap gap-3">
          <input
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Brief project description..."
            className="flex-1 rounded-lg border bg-transparent px-3 py-2 text-sm"
            style={{ borderColor: "var(--sirius-border)" }}
          />
          <button
            type="submit"
            disabled={createMutation.isPending}
            className="rounded-lg bg-sky-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400"
          >
            {createMutation.isPending ? "Adding..." : "Add Project"}
          </button>
        </div>
      </form>

      {(createMutation.error || analyzeMutation.error) && (
        <QueryError error={createMutation.error || analyzeMutation.error} title="Project action failed" />
      )}

      {selectedProjectId && (
        <div className="sirius-card space-y-3 p-5">
          <h3 className="text-sm font-semibold">Analyze Untrusted Manifest File</h3>
          <div className="flex flex-wrap gap-3">
            <select
              value={manifestName}
              onChange={(e) => setManifestName(e.target.value)}
              aria-label="Manifest file type"
              className="rounded-lg border px-3 py-2 text-xs"
              style={{ borderColor: "var(--sirius-border)", background: "var(--sirius-surface)", color: "var(--sirius-text)" }}
            >
              <option value="requirements.txt">requirements.txt</option>
              <option value="package.json">package.json</option>
              <option value="pyproject.toml">pyproject.toml</option>
              <option value="pom.xml">pom.xml</option>
              <option value="go.mod">go.mod</option>
              <option value="Cargo.toml">Cargo.toml</option>
              <option value="Dockerfile">Dockerfile</option>
            </select>
            <button
              type="button"
              onClick={() => analyzeMutation.mutate()}
              className="rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-950"
            >
              Detect Dependencies
            </button>
            <button
              type="button"
              onClick={() => setSelectedProjectId(null)}
              className="text-xs underline"
              style={{ color: "var(--sirius-text-muted)" }}
            >
              Cancel
            </button>
          </div>
          <textarea
            rows={4}
            value={manifestContent}
            onChange={(e) => setManifestContent(e.target.value)}
            placeholder="Paste manifest contents here..."
            className="w-full rounded-lg border bg-transparent p-3 font-mono text-xs"
            style={{ borderColor: "var(--sirius-border)" }}
          />
        </div>
      )}

      {isLoading ? (
        <div className="text-sm" style={{ color: "var(--sirius-text-muted)" }}>Loading projects...</div>
      ) : error ? (
        <QueryError error={error} title="Unable to load projects" onRetry={() => refetch()} />
      ) : projects && projects.length === 0 ? (
        <div className="sirius-card p-6 text-sm" style={{ color: "var(--sirius-text-muted)" }}>
          No projects yet. Add your first project above to unlock project-aware news ranking and stack recommendations.
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {projects?.map((proj) => (
            <div key={proj.id} className="sirius-card flex flex-col justify-between p-5">
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <div className="flex items-center gap-2 font-semibold">
                    <FolderGit2 className="h-4 w-4 text-sky-400" />
                    {proj.name}
                  </div>
                  <div className="flex items-center gap-2">
                    <select
                      value={proj.status}
                      onChange={(e) => statusMutation.mutate({ id: proj.id, status: e.target.value })}
                      aria-label={`Project status for ${proj.name}`}
                      className="rounded border px-2 py-1 text-xs"
                      style={{ borderColor: "var(--sirius-border)", background: "var(--sirius-surface)", color: "var(--sirius-text)" }}
                    >
                      <option value="active">Active</option>
                      <option value="paused">Paused</option>
                      <option value="archived">Archived</option>
                    </select>
                    <button
                      onClick={() => deleteMutation.mutate(proj.id)}
                      className="rounded p-1 text-red-400 hover:bg-red-500/10"
                      aria-label="Delete project"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>

                {proj.description && (
                  <p className="mb-3 text-xs" style={{ color: "var(--sirius-text-muted)" }}>
                    {proj.description}
                  </p>
                )}

                <div className="mb-3 flex flex-wrap gap-1.5">
                  {proj.technologies.map((t) => (
                    <span key={t.id} className="rounded-md bg-sky-500/10 px-2 py-0.5 text-[11px] text-sky-300">
                      {t.name}{t.version ? ` (${t.version})` : ""}
                    </span>
                  ))}
                </div>

                {proj.recommendations && proj.recommendations.length > 0 && (
                  <div className="mb-3 space-y-2 border-t pt-3" style={{ borderColor: "var(--sirius-border)" }}>
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-emerald-400">
                      Project Intelligence
                    </div>
                    {proj.recommendations.slice(0, 2).map((r, idx) => (
                      <div key={idx} className="text-xs">
                        <div className="font-medium">{r.title}</div>
                        <div style={{ color: "var(--sirius-text-muted)" }}>{r.benefits}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <button
                onClick={() => setSelectedProjectId(proj.id)}
                className="mt-2 self-start text-xs font-medium text-sky-400 hover:underline"
              >
                + Analyze Manifest (package.json / requirements.txt / etc.)
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
