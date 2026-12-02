"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Bookmark,
  Briefcase,
  Cloud,
  Compass,
  Cpu,
  FolderGit2,
  GitBranch,
  LayoutDashboard,
  Layers,
  Menu,
  Moon,
  Server,
  Settings,
  Sparkles,
  Sun,
  TrendingUp,
  X,
} from "lucide-react";
import { useState } from "react";
import { useTheme } from "./providers";

export const SIDEBAR_ITEMS = [
  { label: "Overview", href: "/dashboard", icon: LayoutDashboard },
  { label: "For You", href: "/dashboard/for-you", icon: Sparkles },
  { label: "AI & GenAI", href: "/dashboard/category/ai-ml-genai", icon: Cpu },
  { label: "Backend Engineering", href: "/dashboard/category/backend-engineering", icon: Server },
  { label: "New Tech Stacks", href: "/dashboard/category/new-tech-stacks", icon: Layers },
  { label: "Cloud & DevOps", href: "/dashboard/category/cloud-devops", icon: Cloud },
  { label: "GitHub Trending", href: "/dashboard/github-trending", icon: GitBranch },
  { label: "Tech Business", href: "/dashboard/category/tech-business", icon: TrendingUp },
  { label: "Career Radar", href: "/dashboard/career-radar", icon: Briefcase },
  { label: "My Projects", href: "/dashboard/projects", icon: FolderGit2 },
  { label: "Technology Radar", href: "/dashboard/technology-radar", icon: Compass },
  { label: "Saved Intelligence", href: "/dashboard/saved", icon: Bookmark },
  { label: "Settings", href: "/dashboard/settings", icon: Settings },
];

export function Sidebar() {
  const pathname = usePathname();
  const { theme, toggleTheme } = useTheme();
  const [mobileOpen, setMobileOpen] = useState(false);

  const navContent = (
    <div className="flex h-full flex-col justify-between p-4">
      <div>
        <div className="mb-6 flex items-center justify-between px-2">
          <Link href="/dashboard" className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-500/15 text-sky-400 ring-1 ring-sky-500/30">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <div className="text-sm font-semibold tracking-wider text-slate-100 dark:text-slate-100" style={{ color: "var(--sirius-text)" }}>
                SIRIUS
              </div>
              <div className="text-[10px] tracking-tight" style={{ color: "var(--sirius-text-muted)" }}>
                Stay Ahead. Build Smarter.
              </div>
            </div>
          </Link>
          <button
            onClick={() => setMobileOpen(false)}
            className="rounded-md p-1 lg:hidden"
            aria-label="Close navigation"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="space-y-1">
          {SIDEBAR_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/dashboard"
                ? pathname === "/dashboard"
                : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${
                  active
                    ? "bg-sky-500/15 font-medium text-sky-400"
                    : "hover:bg-slate-800/40"
                }`}
                style={active ? undefined : { color: "var(--sirius-text-muted)" }}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="border-t pt-4" style={{ borderColor: "var(--sirius-border)" }}>
        <button
          onClick={toggleTheme}
          className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-xs font-medium transition-colors hover:bg-slate-800/30"
          style={{ color: "var(--sirius-text-muted)" }}
        >
          <span>{theme === "dark" ? "Dark Mode" : "Light Mode"}</span>
          {theme === "dark" ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
        </button>
      </div>
    </div>
  );

  return (
    <>
      <div className="flex items-center justify-between border-b px-4 py-3 lg:hidden" style={{ borderColor: "var(--sirius-border)", background: "var(--sirius-surface)" }}>
        <Link href="/dashboard" className="text-sm font-semibold tracking-wider">
          SIRIUS
        </Link>
        <button
          onClick={() => setMobileOpen(true)}
          className="rounded-md p-1.5"
          aria-label="Open navigation"
        >
          <Menu className="h-5 w-5" />
        </button>
      </div>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/60" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 w-64 border-r" style={{ background: "var(--sirius-surface)", borderColor: "var(--sirius-border)" }}>
            {navContent}
          </aside>
        </div>
      )}

      <aside
        className="hidden w-64 shrink-0 border-r lg:block"
        style={{ background: "var(--sirius-surface)", borderColor: "var(--sirius-border)" }}
      >
        {navContent}
      </aside>
    </>
  );
}
