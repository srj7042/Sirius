"use client";

import Link from "next/link";
import { AlertCircle, RefreshCw } from "lucide-react";

interface QueryErrorProps {
  error: unknown;
  title?: string;
  onRetry?: () => void;
}

export function QueryError({ error, title = "Unable to load data", onRetry }: QueryErrorProps) {
  const message = error instanceof Error ? error.message : "An unexpected error occurred.";
  const isAuthError = /authentication|unauthorized|expired|401/i.test(message);

  return (
    <div
      role="alert"
      className="sirius-card flex flex-wrap items-center justify-between gap-4 border-red-500/30 bg-red-500/5 p-5"
    >
      <div className="flex items-start gap-3">
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
        <div className="text-xs">
          <div className="font-semibold text-red-400">{title}</div>
          <p className="mt-1" style={{ color: "var(--sirius-text-muted)" }}>
            {message}
          </p>
        </div>
      </div>

      <div className="flex items-center gap-3">
        {isAuthError && (
          <Link
            href="/login"
            className="rounded-lg bg-sky-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-sky-400"
          >
            Sign In
          </Link>
        )}
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium hover:border-sky-500/50"
            style={{ borderColor: "var(--sirius-border)" }}
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </button>
        )}
      </div>
    </div>
  );
}
