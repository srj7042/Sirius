"use client";

import { useQuery } from "@tanstack/react-query";
import { Briefcase, CheckCircle2, ExternalLink } from "lucide-react";
import { useState } from "react";
import { QueryError } from "@/components/query-error";
import { apiFetch } from "@/lib/api";

interface CareerItem {
  id: string;
  title: string;
  company: string;
  opportunity_type: string;
  location: string;
  is_remote: boolean;
  is_india: boolean;
  eligibility: string | null;
  compensation_verified: string | null;
  skills_required: string[];
  matched_skills: string[];
  skill_gaps: string[];
  application_url: string;
  original_source: string;
  is_verified: boolean;
  is_expired: boolean;
  last_verified_at: string;
}

export default function CareerRadarPage() {
  const [indiaOnly, setIndiaOnly] = useState(false);
  const [remoteOnly, setRemoteOnly] = useState(false);
  const [oppType, setOppType] = useState("");

  const params = new URLSearchParams();
  if (indiaOnly) params.set("india_only", "true");
  if (remoteOnly) params.set("remote_only", "true");
  if (oppType) params.set("opportunity_type", oppType);

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["career-radar", indiaOnly, remoteOnly, oppType],
    queryFn: () => apiFetch<CareerItem[]>(`/radar/career?${params.toString()}`),
  });

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Career Radar</h1>
        <p className="text-xs" style={{ color: "var(--sirius-text-muted)" }}>
          Verified internships, jobs, hackathons & open-source programs prioritizing India and Remote.
        </p>
      </div>

      <div className="sirius-card flex flex-wrap items-center gap-4 p-4 text-xs">
        <select
          value={oppType}
          onChange={(e) => setOppType(e.target.value)}
          aria-label="Filter by opportunity type"
          className="rounded-lg border px-3 py-2 text-sm"
          style={{ borderColor: "var(--sirius-border)", background: "var(--sirius-surface)", color: "var(--sirius-text)" }}
        >
          <option value="">All Opportunity Types</option>
          <option value="internship">Internships</option>
          <option value="full_time">Full-time Jobs</option>
          <option value="oss_program">Open-Source Programs</option>
          <option value="hackathon">Hackathons</option>
        </select>

        <label className="flex items-center gap-2">
          <input type="checkbox" checked={indiaOnly} onChange={(e) => setIndiaOnly(e.target.checked)} />
          <span>India Eligible</span>
        </label>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={remoteOnly} onChange={(e) => setRemoteOnly(e.target.checked)} />
          <span>Remote Only</span>
        </label>
      </div>

      {isLoading ? (
        <div className="text-sm" style={{ color: "var(--sirius-text-muted)" }}>Loading verified opportunities...</div>
      ) : error ? (
        <QueryError error={error} title="Unable to load Career Radar" onRetry={() => refetch()} />
      ) : data && data.length === 0 ? (
        <div className="sirius-card p-6 text-sm" style={{ color: "var(--sirius-text-muted)" }}>
          No matching verified opportunities found for the current filters.
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {data?.map((opp) => (
            <div key={opp.id} className="sirius-card flex flex-col justify-between p-5">
              <div>
                <div className="mb-2 flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-xs font-medium text-sky-400">
                    <Briefcase className="h-3.5 w-3.5" />
                    {opp.company}
                  </span>
                  {opp.is_verified && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2 py-0.5 text-[11px] text-emerald-400">
                      <CheckCircle2 className="h-3 w-3" /> Verified Source
                    </span>
                  )}
                </div>
                <h3 className="mb-1 text-base font-semibold">{opp.title}</h3>
                <p className="mb-2 text-xs" style={{ color: "var(--sirius-text-muted)" }}>
                  {opp.location} • {opp.opportunity_type}
                </p>
                {opp.eligibility && (
                  <p className="mb-2 text-xs" style={{ color: "var(--sirius-text-muted)" }}>
                    <strong>Eligibility:</strong> {opp.eligibility}
                  </p>
                )}
                {opp.compensation_verified && (
                  <p className="mb-2 text-xs text-emerald-400">
                    <strong>Compensation:</strong> {opp.compensation_verified}
                  </p>
                )}
                {opp.matched_skills.length > 0 && (
                  <div className="mb-2 flex flex-wrap gap-1">
                    {opp.matched_skills.map((s) => (
                      <span key={s} className="rounded bg-emerald-500/15 px-2 py-0.5 text-[11px] text-emerald-400">
                        ✓ {s}
                      </span>
                    ))}
                  </div>
                )}
                {opp.skill_gaps.length > 0 && (
                  <div className="mb-3 flex flex-wrap gap-1">
                    {opp.skill_gaps.map((s) => (
                      <span key={s} className="rounded bg-amber-500/10 px-2 py-0.5 text-[11px] text-amber-300">
                        Gap: {s}
                      </span>
                    ))}
                  </div>
                )}
              </div>

              <div className="flex items-center justify-between border-t pt-3 text-xs" style={{ borderColor: "var(--sirius-border)" }}>
                <span style={{ color: "var(--sirius-text-muted)" }}>Source: {opp.original_source}</span>
                <a
                  href={opp.application_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 font-medium text-sky-400 hover:underline"
                >
                  Apply / Official Page <ExternalLink className="h-3 w-3" />
                </a>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
