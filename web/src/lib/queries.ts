/** Shared query keys + fetchers, used by pages AND by the build-time prerenderer (same data, same markup). */
import type { QueryClient } from "@tanstack/react-query";
import { api, type Page } from "./api";

export type Reference = {
  states: { code: string; name: string; slug: string; kind: string }[];
  exams: { code: string; name: string; stream: string; max_marks: number | null; rank_basis: string }[];
  courses: { code: string; name: string; level: string; stream: string; exam_code: string | null }[];
  categories: { code: string; name: string; is_pwd: boolean }[];
  quotas: { code: string; name: string; requires_domicile: boolean }[];
  authorities: { code: string; name: string; level: string; state_code: string | null; website: string | null }[];
};
export type CollegeCard = { id: number; slug: string; name: string; state_code: string; city: string | null; district: string | null; institution_type: string;
  established_year: number | null; hospital_beds: number | null; hostel_available: boolean | null; bond_years: number | null; verification_status: string;
  last_verified_at: string | null; is_sponsored: boolean; courses: string[] };
export type Plan = { id: number; code: string; name: string; kind: string; tier: number; description: string | null; price_paise: number; gst_paise: number;
  price_with_gst_paise: number; billing_period_days: number | null; gst_rate_pct: number; features: string[]; entitlements: Record<string, unknown> };

export const Q = {
  reference: () => ({ queryKey: ["reference"], queryFn: () => api<Reference>("/public/reference"), staleTime: 3_600_000 }),
  config: () => ({ queryKey: ["config"], queryFn: () => api<{ features: Record<string, unknown>; settings: Record<string, Record<string, string>>; app_name: string }>("/public/config"), staleTime: 300_000 }),
  colleges: (params: Record<string, unknown>) => ({ queryKey: ["colleges", params], queryFn: () => api<Page<CollegeCard>>("/public/colleges", { query: params }) }),
  college: (slug: string) => ({ queryKey: ["college", slug], queryFn: () => api<CollegeDetail>(`/public/colleges/${slug}`) }),
  statePage: (slug: string) => ({ queryKey: ["state", slug], queryFn: () => api<StatePageData>(`/public/states/${slug}`) }),
  plans: () => ({ queryKey: ["plans"], queryFn: () => api<Plan[]>("/public/plans") }),
  faqs: () => ({ queryKey: ["faqs"], queryFn: () => api<{ id: number; question: string; answer: string; topic: string }[]>("/public/faqs") }),
  blog: (params: Record<string, unknown>) => ({ queryKey: ["blog", params], queryFn: () => api<Page<BlogCard>>("/public/blog", { query: params }) }),
  post: (slug: string) => ({ queryKey: ["post", slug], queryFn: () => api<{ post: BlogCard & { body_md: string }; related: { slug: string; title: string; excerpt: string }[] }>(`/public/blog/${slug}`) }),
  mentors: (params: Record<string, unknown>) => ({ queryKey: ["mentors", params], queryFn: () => api<Page<MentorCard>>("/public/mentors", { query: params }) }),
  dataStatus: () => ({ queryKey: ["data-status"], queryFn: () => api<DataStatus>("/public/data-status") }),
  ruleBooks: () => ({ queryKey: ["rule-books"], queryFn: () => api<{ items: StateRuleBook[] }>("/public/rule-books") }),
  ruleBook: (stateCode: string) => ({ queryKey: ["rule-book", stateCode], queryFn: () => api<StateRuleBook>(`/public/rule-books/${stateCode}`) }),
  rankModel: () => ({ queryKey: ["rank-model"], queryFn: () => api<{ model: { metrics: Record<string, unknown>; version: string; dataset_version: string } | null; years_with_data: number[]; points: number; candidate_counts: Record<string, number> }>("/public/rank/model") }),
};

export type CollegeDetail = {
  college: Record<string, unknown> & { id: number; name: string; slug: string; state_code: string; state_name: string | null; city: string | null; institution_type: string; verification_status: string; last_verified_at: string | null; is_sponsored: boolean };
  source: { title: string; url: string | null; publication_date: string | null; data_year: number | null } | null;
  intake: { course_code: string; year: number; intake: number | null }[];
  fees: { year: number; course_code: string; quota_code: string; tuition_per_year: number | null; hostel_per_year: number | null; admission_fee: number | null; security_deposit: number | null; misc_per_year: number | null; is_historical: boolean; verification_status: string; source: CollegeDetail["source"] }[];
  cutoff_trends: { course_code: string; authority_code: string; quota_code: string; category_code: string; points: { year: number; round: string; closing_rank: number | null; opening_rank: number | null }[] }[];
  seat_matrix: { year: number | null; entries: { round: string; version: number; quota_code: string; category_code: string; seats: number; change_type: string; effective_date: string | null }[] };
  disclaimer: string;
};
export type StateRuleBook = {
  id: number;
  state_code: string;
  state_name: string;
  exam_code: string;
  course_code: string;
  effective_year: number;
  authority_code: string | null;
  state_policy: string;
  aiq_percent: number;
  state_quota_percent: number;
  private_aiq_applicable: boolean;
  nri_quota_percent: number;
  summary: string;
  verification_status: string;
  rules_payload: {
    official_portal?: string;
    central_and_aiims?: { authority?: string; domicile_required?: boolean; note?: string };
    deemed_universities?: { authority?: string; domicile_required?: boolean; note?: string };
    state_government?: { authority?: string; aiq_percent?: number; state_quota_percent?: number; domicile_required_for_sq?: boolean; note?: string };
    state_private?: { authority?: string; no_aiq?: boolean; domicile_required_r1_r2?: boolean; non_domicile_open_from_round?: string | null; nri_quota_percent?: number; nri_open_to_non_domicile?: boolean; note?: string };
    round_rules?: Record<string, string>;
    nri_rules?: { quota_percent?: number; eligibility?: string; fee_note?: string };
    key_notes?: string[];
  };
};
export type StatePageData = { state: { code: string; name: string; slug: string }; college_count: number; by_type: Record<string, number>; colleges: CollegeCard[]; authorities: Reference["authorities"]; rule_book?: StateRuleBook | null };
export type BlogCard = { id: number; slug: string; title: string; excerpt: string | null; category: string | null; tags: string[]; author_name: string | null; cover_image_url: string | null; cover_image_alt: string | null; published_at: string | null; updated_at: string; seo_title: string | null; seo_description: string | null; canonical_url: string | null; kind: string };
export type MentorCard = { user_id: number; name: string; headline: string; bio: string | null; qualifications: string | null; specializations: string[]; languages: string[]; experience_years: number; session_price_paise: number; session_minutes: number; rating_avg: number; rating_count: number };
export type DataStatus = { window: [number, number]; datasets: Record<string, { years: { year: number; records: number; verified: number; published: number }[]; missing_years_last_15: number[] }>;
  colleges: { total: number; with_cutoffs: number; without_cutoffs: number; published: number }; states: { code: string; name: string; colleges: number }[]; states_without_colleges: string[];
  verification: Record<string, Record<string, number>>; conflicts: number; unverified: number; last_successful_import: string | null; sources_by_status: Record<string, number>; note: string };

/** Route → data prefetch used by the prerenderer. Keep in sync with page queries. */
export async function prefetchForPath(qc: QueryClient, path: string): Promise<number> {
  const tasks: Promise<unknown>[] = [qc.prefetchQuery(Q.reference())];
  let m: RegExpMatchArray | null;
  if ((m = path.match(/^\/colleges\/([a-z0-9-]+)$/))) tasks.push(qc.prefetchQuery(Q.college(m[1])));
  else if ((m = path.match(/^\/states\/([a-z0-9-]+)$/))) tasks.push(qc.prefetchQuery(Q.statePage(m[1])));
  else if ((m = path.match(/^\/blog\/([a-z0-9-]+)$/))) tasks.push(qc.prefetchQuery(Q.post(m[1])));
  else if (path === "/colleges") tasks.push(qc.prefetchQuery(Q.colleges({ page: "1", page_size: "24", sort: "name" })));
  else if (path === "/blog") tasks.push(qc.prefetchQuery(Q.blog({ page: "1", page_size: "12" })));
  else if (path === "/pricing") tasks.push(qc.prefetchQuery(Q.plans()));
  else if (path === "/faq") tasks.push(qc.prefetchQuery(Q.faqs()));
  else if (path === "/mentors") tasks.push(qc.prefetchQuery(Q.mentors({ page: "1", page_size: "12" })));
  else if (path === "/data-sources") tasks.push(qc.prefetchQuery(Q.dataStatus()));
  else if (path === "/rank-predictor") tasks.push(qc.prefetchQuery(Q.rankModel()));
  await Promise.all(tasks);
  const failed = qc.getQueryCache().getAll().filter((q) => q.state.status === "error").length;
  return failed;
}
