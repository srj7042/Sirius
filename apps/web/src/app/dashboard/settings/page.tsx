"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { QueryError } from "@/components/query-error";
import { apiFetch } from "@/lib/api";

export default function SettingsPage() {
  const qc = useQueryClient();
  const router = useRouter();
  const [linkTokenInfo, setLinkTokenInfo] = useState<{ command: string; expires_at: string } | null>(null);

  const { data: prefs, error: prefsError } = useQuery({
    queryKey: ["preferences"],
    queryFn: () => apiFetch<{ cybersecurity_enabled: boolean; allow_llm_analysis: boolean; news_frequency: string }>("/preferences"),
  });

  const { data: tgStatus } = useQuery({
    queryKey: ["telegram-status"],
    queryFn: () => apiFetch<{ status: string; connected: boolean; telegram_username?: string }>("/telegram/status"),
  });

  const { data: sources } = useQuery({
    queryKey: ["sources"],
    queryFn: () => apiFetch<{ id: string; name: string; source_type: string; health: string }[]>("/news/sources"),
  });

  const updatePref = useMutation({
    mutationFn: (patch: Record<string, unknown>) => apiFetch("/preferences", { method: "PUT", body: JSON.stringify(patch) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["preferences"] }),
  });

  const genToken = useMutation({
    mutationFn: () => apiFetch<{ command: string; expires_at: string }>("/telegram/link-token", { method: "POST" }),
    onSuccess: (res) => setLinkTokenInfo(res),
  });

  const disconnectTg = useMutation({
    mutationFn: () => apiFetch("/telegram/disconnect", { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["telegram-status"] }),
  });

  const logoutMutation = useMutation({
    mutationFn: () => apiFetch("/auth/logout", { method: "POST" }),
    onSuccess: () => {
      qc.clear();
      router.push("/login");
    },
  });

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">Settings</h1>
          <p className="text-xs" style={{ color: "var(--sirius-text-muted)" }}>
            Manage personalization, privacy, Telegram notifications, and source health.
          </p>
        </div>
        <button
          onClick={() => logoutMutation.mutate()}
          className="rounded-lg border px-3 py-1.5 text-xs font-medium hover:bg-slate-800/40"
          style={{ borderColor: "var(--sirius-border)" }}
        >
          Sign Out
        </button>
      </div>

      {(prefsError || updatePref.error || genToken.error) && (
        <QueryError error={prefsError || updatePref.error || genToken.error} title="Settings request failed" />
      )}

      <section className="sirius-card space-y-4 p-5">
        <h2 className="text-sm font-semibold">Intelligence & Privacy Controls</h2>
        <label className="flex items-center justify-between text-xs">
          <span>Enable optional Cybersecurity advisories category</span>
          <input
            type="checkbox"
            checked={Boolean(prefs?.cybersecurity_enabled)}
            onChange={(e) => updatePref.mutate({ cybersecurity_enabled: e.target.checked })}
          />
        </label>
        <label className="flex items-center justify-between text-xs">
          <span>Allow external LLM analysis of public project metadata (private code is never sent without consent)</span>
          <input
            type="checkbox"
            checked={Boolean(prefs?.allow_llm_analysis)}
            onChange={(e) => updatePref.mutate({ allow_llm_analysis: e.target.checked })}
          />
        </label>
      </section>

      {(prefsError || updatePref.error || genToken.error) && (
        <QueryError error={prefsError || updatePref.error || genToken.error} title="Settings request failed" />
      )}

      <section className="sirius-card space-y-4 p-5">
        <h2 className="text-sm font-semibold">Telegram AI Bot</h2>
        <div className="text-xs" style={{ color: "var(--sirius-text-muted)" }}>
          Status:{" "}
          {tgStatus?.status === "awaiting_credentials" ? (
            <span className="text-amber-300">Awaiting Credentials (set TELEGRAM_BOT_TOKEN in .env)</span>
          ) : tgStatus?.connected ? (
            <span className="text-emerald-400">Connected (@{tgStatus.telegram_username || "linked"})</span>
          ) : (
            <span>Disconnected</span>
          )}
        </div>
        <div className="flex flex-wrap gap-3">
          <button
            onClick={() => genToken.mutate()}
            className="rounded-lg bg-sky-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400"
          >
            Generate Single-Use Link Token
          </button>
          {tgStatus?.connected && (
            <button
              onClick={() => disconnectTg.mutate()}
              className="rounded-lg border border-red-500/40 px-3.5 py-2 text-xs text-red-400"
            >
              Disconnect Telegram
            </button>
          )}
        </div>
        {linkTokenInfo && (
          <div className="rounded-lg border p-3 font-mono text-xs" style={{ borderColor: "var(--sirius-border)" }}>
            Send this command to your SIRIUS Telegram bot (expires in 15 min):<br />
            <strong className="text-sky-400">{linkTokenInfo.command}</strong>
          </div>
        )}
      </section>

      <section className="sirius-card space-y-3 p-5">
        <h2 className="text-sm font-semibold">Verified Ingestion Sources & Health</h2>
        <div className="grid gap-2 sm:grid-cols-2">
          {sources?.map((s) => (
            <div key={s.id} className="flex items-center justify-between rounded-lg border px-3 py-2 text-xs" style={{ borderColor: "var(--sirius-border)" }}>
              <span>{s.name}</span>
              <span className={s.health === "healthy" ? "text-emerald-400" : "text-amber-300"}>{s.health}</span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
