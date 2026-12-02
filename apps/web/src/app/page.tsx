import Link from "next/link";
import { ArrowRight, Compass, Cpu, FolderGit2, ShieldCheck, Sparkles } from "lucide-react";

export default function HomePage() {
  return (
    <div className="min-h-screen flex flex-col justify-between" style={{ background: "var(--sirius-bg)", color: "var(--sirius-text)" }}>
      <header className="border-b px-6 py-4" style={{ borderColor: "var(--sirius-border)" }}>
        <div className="mx-auto flex max-w-6xl items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-sky-500/15 text-sky-400 ring-1 ring-sky-500/30">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <span className="text-base font-semibold tracking-wider">SIRIUS</span>
              <span className="ml-2 hidden text-xs sm:inline" style={{ color: "var(--sirius-text-muted)" }}>
                Personal Technology Intelligence Engine
              </span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <Link
              href="/login"
              className="rounded-lg px-4 py-2 text-sm font-medium transition-colors hover:bg-slate-800/50"
            >
              Sign In
            </Link>
            <Link
              href="/register"
              className="rounded-lg bg-sky-500 px-4 py-2 text-sm font-medium text-slate-950 transition-colors hover:bg-sky-400"
            >
              Get Started
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-20">
        <div className="max-w-3xl">
          <div className="mb-4 inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium text-sky-400" style={{ borderColor: "var(--sirius-border)", background: "var(--sirius-surface)" }}>
            <Sparkles className="h-3.5 w-3.5" />
            Stay Ahead. Build Smarter.
          </div>
          <h1 className="mb-6 text-4xl font-bold tracking-tight sm:text-5xl">
            Technology intelligence tailored to your stack, your projects, and your career.
          </h1>
          <p className="mb-8 text-lg leading-relaxed" style={{ color: "var(--sirius-text-muted)" }}>
            SIRIUS monitors official engineering blogs, GitHub repositories, release feeds, and verified career
            opportunities—ranking every signal by how it impacts what you are actually building.
          </p>
          <div className="flex flex-wrap gap-4">
            <Link
              href="/register"
              className="inline-flex items-center gap-2 rounded-lg bg-sky-500 px-5 py-3 text-sm font-semibold text-slate-950 hover:bg-sky-400"
            >
              Launch SIRIUS Dashboard
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/login"
              className="inline-flex items-center gap-2 rounded-lg border px-5 py-3 text-sm font-semibold hover:bg-slate-800/40"
              style={{ borderColor: "var(--sirius-border)" }}
            >
              Sign In
            </Link>
          </div>
        </div>

        <div className="mt-16 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
          {[
            {
              icon: Cpu,
              title: "Explainable Personalization",
              desc: "Every story is scored by topic match, active project stack, career relevance, source quality, and feedback.",
            },
            {
              icon: FolderGit2,
              title: "Project Intelligence",
              desc: "Connect GitHub or add projects manually to detect stacks and surface relevant updates & advisories.",
            },
            {
              icon: Compass,
              title: "Technology & Career Radar",
              desc: "Measurable ecosystem signals and verified India/Remote internships, jobs, and hackathons.",
            },
            {
              icon: ShieldCheck,
              title: "Privacy-First Isolation",
              desc: "Row-level database isolation, encrypted tokens, and zero unconsented LLM access to private code.",
            },
          ].map((feat) => {
            const Icon = feat.icon;
            return (
              <div key={feat.title} className="sirius-card p-5">
                <Icon className="mb-3 h-5 w-5 text-sky-400" />
                <h2 className="mb-1.5 text-sm font-semibold">{feat.title}</h2>
                <p className="text-xs leading-relaxed" style={{ color: "var(--sirius-text-muted)" }}>
                  {feat.desc}
                </p>
              </div>
            );
          })}
        </div>
      </main>

      <footer className="border-t px-6 py-6 text-center text-xs" style={{ borderColor: "var(--sirius-border)", color: "var(--sirius-text-muted)" }}>
        SIRIUS — Personal Technology Intelligence Engine • Stay Ahead. Build Smarter.
      </footer>
    </div>
  );
}
