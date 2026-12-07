"use client";

import { useQuery } from "@tanstack/react-query";
import { Compass, ExternalLink } from "lucide-react";
import { QueryError } from "@/components/query-error";
import { apiFetch } from "@/lib/api";

interface TechProfile {
  id: string;
  name: string;
  category: string;
  ring: string;
  description: string;
  official_website: string | null;
  github_repo: string | null;
  latest_release: string | null;
  verified_signals: Record<string, string>;
  estimated_signals: Record<string, string>;
  related_technologies: string[];
  learning_resources: { title: string; url: string }[];
}

export default function TechnologyRadarPage() {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["tech-radar"],
    queryFn: () => apiFetch<TechProfile[]>("/radar/technologies"),
  });

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Technology Radar</h1>
        <p className="text-xs" style={{ color: "var(--sirius-text-muted)" }}>
          Verified ecosystem adoption signals separated clearly from estimates.
        </p>
      </div>

      {isLoading ? (
        <div className="text-sm" style={{ color: "var(--sirius-text-muted)" }}>Loading radar...</div>
      ) : error ? (
        <QueryError error={error} title="Unable to load Technology Radar" onRetry={() => refetch()} />
      ) : data && data.length === 0 ? (
        <div className="sirius-card p-6 text-sm" style={{ color: "var(--sirius-text-muted)" }}>
          No technology profiles available yet.
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {data?.map((tech) => (
            <div key={tech.id} className="sirius-card flex flex-col justify-between p-5">
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <div className="flex items-center gap-2 font-semibold">
                    <Compass className="h-4 w-4 text-sky-400" />
                    {tech.name}
                  </div>
                  <span className="rounded-full bg-sky-500/15 px-2.5 py-0.5 text-[11px] font-semibold uppercase text-sky-400">
                    {tech.ring}
                  </span>
                </div>
                <p className="mb-3 text-xs leading-relaxed" style={{ color: "var(--sirius-text-muted)" }}>
                  {tech.description}
                </p>
                <div className="mb-3 space-y-1 text-xs">
                  <div>
                    <span className="font-semibold text-emerald-400">Verified Signals: </span>
                    <span style={{ color: "var(--sirius-text-muted)" }}>
                      Release {tech.latest_release || "N/A"} • {Object.entries(tech.verified_signals).map(([k, v]) => `${k}: ${v}`).join(", ")}
                    </span>
                  </div>
                  <div>
                    <span className="font-semibold text-amber-300">Estimated Trend: </span>
                    <span style={{ color: "var(--sirius-text-muted)" }}>
                      {Object.values(tech.estimated_signals).join(", ") || "N/A"}
                    </span>
                  </div>
                </div>
              </div>

              <div className="flex items-center justify-between border-t pt-3 text-xs" style={{ borderColor: "var(--sirius-border)" }}>
                <span style={{ color: "var(--sirius-text-muted)" }}>{tech.related_technologies.join(" • ")}</span>
                {tech.official_website && (
                  <a href={tech.official_website} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-sky-400 hover:underline">
                    Official Docs <ExternalLink className="h-3 w-3" />
                  </a>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
