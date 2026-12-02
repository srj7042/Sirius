"use client";

import { Bookmark, ExternalLink, FolderGit2, ThumbsDown, ThumbsUp } from "lucide-react";
import type { NewsArticleItem } from "@shared/types";

interface NewsCardProps {
  article: NewsArticleItem;
  onToggleSave?: (id: string, currentlySaved: boolean) => void;
  onFeedback?: (id: string, action: "upvote" | "dismiss") => void;
}

export function NewsCard({ article, onToggleSave, onFeedback }: NewsCardProps) {
  const pubDate = new Date(article.published_at).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });

  const scorePct = Math.round(article.relevance_score * 100);

  return (
    <article className="sirius-card flex flex-col justify-between p-5 transition-colors hover:border-sky-500/40">
      <div>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs" style={{ color: "var(--sirius-text-muted)" }}>
          <div className="flex items-center gap-2">
            <span className="font-medium text-sky-400">{article.publisher}</span>
            <span>•</span>
            <span>{pubDate}</span>
            <span>•</span>
            <span className="rounded-full bg-slate-800/70 px-2 py-0.5 text-[11px] uppercase tracking-wide text-slate-300">
              {article.category_slug}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <span
              className="rounded-full bg-sky-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-sky-400"
              title={
                article.score_breakdown
                  ? `Topic: ${Math.round(article.score_breakdown.topic_match * 100)}% | Project: ${Math.round(
                      article.score_breakdown.project_stack_match * 100
                    )}% | Freshness: ${Math.round(article.score_breakdown.freshness * 100)}%`
                  : "Personalized relevance score"
              }
            >
              {scorePct}% Match
            </span>
          </div>
        </div>

        <h3 className="mb-2 text-base font-semibold leading-snug">
          <a
            href={article.canonical_url}
            target="_blank"
            rel="noopener noreferrer"
            className="hover:text-sky-400 transition-colors"
          >
            {article.title}
          </a>
        </h3>

        <p className="mb-3 text-sm leading-relaxed" style={{ color: "var(--sirius-text-muted)" }}>
          {article.short_summary}
        </p>

        {article.matched_projects.length > 0 && (
          <div className="mb-3 flex flex-wrap items-center gap-1.5">
            {article.matched_projects.map((proj) => (
              <span
                key={proj}
                className="inline-flex items-center gap-1 rounded-md bg-emerald-500/10 px-2 py-0.5 text-xs font-medium text-emerald-400 ring-1 ring-emerald-500/25"
              >
                <FolderGit2 className="h-3 w-3" />
                Impacts: {proj}
              </span>
            ))}
          </div>
        )}

        {(article.why_for_you || article.score_breakdown) && (
          <div
            className="mb-3 rounded-lg border p-3 text-xs"
            style={{ background: "var(--sirius-surface-elevated)", borderColor: "var(--sirius-border)" }}
          >
            <div className="mb-1 font-semibold text-sky-400">Why this is for you</div>
            {article.why_for_you && (
              <p className="mb-2 leading-relaxed" style={{ color: "var(--sirius-text-muted)" }}>
                {article.why_for_you}
              </p>
            )}
            {article.score_breakdown && (
              <div className="flex flex-wrap gap-1.5 text-[11px]" style={{ color: "var(--sirius-text-muted)" }}>
                {article.score_breakdown.vector_similarity !== undefined && (
                  <span className="rounded bg-slate-800/70 px-1.5 py-0.5">
                    Semantic {Math.round(article.score_breakdown.vector_similarity * 100)}%
                  </span>
                )}
                <span className="rounded bg-slate-800/70 px-1.5 py-0.5">
                  Project {Math.round(article.score_breakdown.project_stack_match * 100)}%
                </span>
                <span className="rounded bg-slate-800/70 px-1.5 py-0.5">
                  Topic {Math.round(article.score_breakdown.topic_match * 100)}%
                </span>
                <span className="rounded bg-slate-800/70 px-1.5 py-0.5">
                  Freshness {Math.round(article.score_breakdown.freshness * 100)}%
                </span>
              </div>
            )}
          </div>
        )}

        {article.tags.length > 0 && (
          <div className="mb-4 flex flex-wrap gap-1.5">
            {article.tags.slice(0, 5).map((tag) => (
              <span
                key={tag}
                className="rounded px-1.5 py-0.5 text-[11px]"
                style={{ background: "var(--sirius-surface-elevated)", color: "var(--sirius-text-muted)" }}
              >
                #{tag}
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="flex items-center justify-between border-t pt-3" style={{ borderColor: "var(--sirius-border)" }}>
        <div className="flex items-center gap-1.5">
          {onToggleSave && (
            <button
              onClick={() => onToggleSave(article.id, article.is_saved)}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                article.is_saved ? "bg-sky-500/20 text-sky-400" : "hover:bg-slate-800/50"
              }`}
              style={article.is_saved ? undefined : { color: "var(--sirius-text-muted)" }}
              aria-label={article.is_saved ? "Remove bookmark" : "Bookmark article"}
            >
              <Bookmark className="h-3.5 w-3.5" />
              {article.is_saved ? "Saved" : "Save"}
            </button>
          )}
          {onFeedback && (
            <>
              <button
                onClick={() => onFeedback(article.id, "upvote")}
                className="rounded-md p-1.5 hover:bg-slate-800/50"
                style={{ color: "var(--sirius-text-muted)" }}
                title="More like this"
                aria-label="Upvote article"
              >
                <ThumbsUp className="h-3.5 w-3.5" />
              </button>
              <button
                onClick={() => onFeedback(article.id, "dismiss")}
                className="rounded-md p-1.5 hover:bg-slate-800/50"
                style={{ color: "var(--sirius-text-muted)" }}
                title="Dismiss / less like this"
                aria-label="Dismiss article"
              >
                <ThumbsDown className="h-3.5 w-3.5" />
              </button>
            </>
          )}
        </div>

        <a
          href={article.canonical_url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 text-xs font-medium text-sky-400 hover:underline"
        >
          Read Original
          <ExternalLink className="h-3 w-3" />
        </a>
      </div>
    </article>
  );
}
