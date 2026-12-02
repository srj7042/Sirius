"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { Sparkles } from "lucide-react";
import { apiFetch } from "@/lib/api";

const TOPICS = ["AI Agents", "LLMs", "MCP", "FastAPI", "Next.js", "PostgreSQL", "Kubernetes", "Rust", "Python", "System Design"];
const LANGUAGES = ["Python", "TypeScript", "JavaScript", "Go", "Java", "Rust", "C++"];

export default function OnboardingPage() {
  const router = useRouter();
  const [selectedTopics, setSelectedTopics] = useState<string[]>(["AI Agents", "Python"]);
  const [selectedLanguages, setSelectedLanguages] = useState<string[]>(["Python", "TypeScript"]);
  const [stacks, setStacks] = useState("FastAPI, Next.js, PostgreSQL, Docker");
  const [careerGoals, setCareerGoals] = useState("Backend & AI Systems Engineering");
  const [experience, setExperience] = useState("intermediate");
  const [frequency, setFrequency] = useState("daily");
  const [cybersecurity, setCybersecurity] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function toggleItem(list: string[], setList: (v: string[]) => void, item: string) {
    setList(list.includes(item) ? list.filter((x) => x !== item) : [...list, item]);
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await apiFetch("/preferences", {
        method: "PUT",
        body: JSON.stringify({
          experience_level: experience,
          news_frequency: frequency,
          preferred_languages: selectedLanguages,
          preferred_stacks: stacks.split(",").map((s) => s.trim()).filter(Boolean),
          career_goals: careerGoals.split(",").map((s) => s.trim()).filter(Boolean),
          cybersecurity_enabled: cybersecurity,
          interests: selectedTopics.map((topic) => ({ topic, weight: 8 })),
          skills: selectedLanguages.map((skill_name) => ({ skill_name, proficiency: experience, is_target_skill: false })),
          complete_onboarding: true,
        }),
      });
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save onboarding");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen px-4 py-12" style={{ background: "var(--sirius-bg)" }}>
      <div className="sirius-card mx-auto max-w-2xl p-8">
        <div className="mb-6 flex items-center gap-2.5">
          <Sparkles className="h-5 w-5 text-sky-400" />
          <div>
            <h1 className="text-xl font-semibold">Personalize SIRIUS</h1>
            <p className="text-xs" style={{ color: "var(--sirius-text-muted)" }}>
              Your feed, project alerts, and career radar adapt directly to these signals.
            </p>
          </div>
        </div>

        {error && <div className="mb-4 rounded-lg bg-red-500/10 p-3 text-xs text-red-400">{error}</div>}

        <form onSubmit={handleSubmit} className="space-y-6">
          <div>
            <label className="mb-2 block text-xs font-semibold uppercase tracking-wider">Areas of Interest</label>
            <div className="flex flex-wrap gap-2">
              {TOPICS.map((t) => (
                <button
                  type="button"
                  key={t}
                  onClick={() => toggleItem(selectedTopics, setSelectedTopics, t)}
                  className={`rounded-full px-3 py-1 text-xs font-medium transition-colors ${
                    selectedTopics.includes(t)
                      ? "bg-sky-500 text-slate-950"
                      : "border hover:border-sky-500/50"
                  }`}
                  style={selectedTopics.includes(t) ? undefined : { borderColor: "var(--sirius-border)" }}
                >
                  {t}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="mb-2 block text-xs font-semibold uppercase tracking-wider">Programming Languages</label>
            <div className="flex flex-wrap gap-2">
              {LANGUAGES.map((l) => (
                <button
                  type="button"
                  key={l}
                  onClick={() => toggleItem(selectedLanguages, setSelectedLanguages, l)}
                  className={`rounded-full px-3 py-1 text-xs font-medium transition-colors ${
                    selectedLanguages.includes(l)
                      ? "bg-sky-500 text-slate-950"
                      : "border hover:border-sky-500/50"
                  }`}
                  style={selectedLanguages.includes(l) ? undefined : { borderColor: "var(--sirius-border)" }}
                >
                  {l}
                </button>
              ))}
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-medium">Preferred Technology Stacks</label>
              <input
                value={stacks}
                onChange={(e) => setStacks(e.target.value)}
                className="w-full rounded-lg border bg-transparent px-3 py-2 text-sm"
                style={{ borderColor: "var(--sirius-border)" }}
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium">Career Goals</label>
              <input
                value={careerGoals}
                onChange={(e) => setCareerGoals(e.target.value)}
                className="w-full rounded-lg border bg-transparent px-3 py-2 text-sm"
                style={{ borderColor: "var(--sirius-border)" }}
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-medium">Experience Level</label>
              <select
                value={experience}
                onChange={(e) => setExperience(e.target.value)}
                className="w-full rounded-lg border bg-slate-900 px-3 py-2 text-sm text-slate-100"
                style={{ borderColor: "var(--sirius-border)" }}
              >
                <option value="student">Student / Intern</option>
                <option value="junior">Junior Engineer</option>
                <option value="intermediate">Intermediate Engineer</option>
                <option value="senior">Senior / Staff</option>
              </select>
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium">News Frequency</label>
              <select
                value={frequency}
                onChange={(e) => setFrequency(e.target.value)}
                className="w-full rounded-lg border bg-slate-900 px-3 py-2 text-sm text-slate-100"
                style={{ borderColor: "var(--sirius-border)" }}
              >
                <option value="daily">Daily Briefing</option>
                <option value="realtime">Real-Time Alerts</option>
                <option value="weekly">Weekly Digest</option>
              </select>
            </div>
          </div>

          <label className="flex items-center gap-2.5 text-xs">
            <input
              type="checkbox"
              checked={cybersecurity}
              onChange={(e) => setCybersecurity(e.target.checked)}
              className="h-4 w-4 rounded"
            />
            <span>Enable optional Cybersecurity advisories category (disabled by default)</span>
          </label>

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-sky-500 py-2.5 text-sm font-semibold text-slate-950 hover:bg-sky-400"
          >
            {loading ? "Saving profile..." : "Enter SIRIUS Dashboard"}
          </button>
        </form>
      </div>
    </div>
  );
}
