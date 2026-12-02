export type CategorySlug =
  | "ai-ml-genai"
  | "backend-engineering"
  | "new-tech-stacks"
  | "cloud-devops"
  | "github-trending"
  | "tech-business"
  | "career-internships"
  | "cybersecurity";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  onboarding_completed: boolean;
  timezone: string;
  created_at: string;
}

export interface ScoreBreakdown {
  vector_similarity?: number;
  topic_match: number;
  project_stack_match: number;
  career_relevance: number;
  source_quality: number;
  freshness: number;
  feedback_adjustment: number;
}

export interface NewsArticleItem {
  id: string;
  title: string;
  publisher: string;
  canonical_url: string;
  category_slug: CategorySlug;
  short_summary: string;
  published_at: string;
  ingested_at: string;
  is_verified: boolean;
  is_stale: boolean;
  importance_score: number;
  relevance_score: number;
  score_breakdown?: ScoreBreakdown;
  matched_projects: string[];
  matched_technologies?: string[];
  why_for_you?: string;
  tags: string[];
  is_saved: boolean;
  ai_analysis?: {
    key_developments?: string[];
    technical_explanation?: string;
    why_it_matters?: string;
    who_should_care?: string;
  };
}

export interface ProjectItem {
  id: string;
  name: string;
  description?: string | null;
  repo_url?: string | null;
  status: "active" | "paused" | "archived";
  domain?: string | null;
  primary_language?: string | null;
  is_private: boolean;
  last_analyzed_at?: string | null;
  technologies: {
    id: string;
    name: string;
    category: string;
    version?: string | null;
    source_file?: string | null;
    is_manual: boolean;
  }[];
}
