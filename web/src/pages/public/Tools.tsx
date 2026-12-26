import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowRight, BarChart3, Building2, Calculator, GitCompare, Printer, Scale, ShieldCheck, Sparkles, Table2 } from "lucide-react";
import { api, type Page } from "@/lib/api";
import { Q, type StateRuleBook } from "@/lib/queries";
import { useAuth } from "@/lib/auth";
import { Seo } from "@/lib/seo";
import { CLASS_STYLE, INSTITUTION_TYPES, cx, isStateCategory, num, rupees, stateCategories } from "@/lib/format";
import { Badge, Button, Card, Checkbox, Input, PageHeader, Select, SourceNote, Stat } from "@/components/ui/core";
import { Alert, EmptyState, ErrorState, SkeletonRows, useErrorToast } from "@/components/ui/feedback";
import { DataTable, Pagination, useDebounced, useUrlState } from "@/components/ui/data";
import { LineChart, RangeBar } from "@/components/ui/charts";
import { StateRuleBookCard } from "@/components/StateRuleBookCard";

// ---------------------------------------------------------------- rank predictor ----
type Prediction = {
  status: string; marks: number; target_year: number; expected_candidates: number | null; point_estimate?: number; range_low?: number; range_high?: number;
  confidence?: string; percentile_range?: [number, number]; percentile_note?: string; explanation?: string; disclaimer: string; assumptions: string[]; limitations: string[];
  years_used?: number[]; per_year?: { year: number; covered: boolean; historical_rank?: number; scaled_rank?: number; appeared?: number | null; reason?: string }[];
  model: { version: string; dataset_version: string; evaluation: { mape?: number; range_coverage?: number; by_band?: Record<string, { n: number; mape: number }> } | null };
  data_availability: { years_with_marks_rank_data: number[]; years_with_candidate_counts: number[] };
  category_rank?: { status: string; point_estimate?: number; range_low?: number; range_high?: number };
};

// the inputs of the last estimate are kept in the URL (with go=1), so Back from a college page
// or a refresh shows the same estimate again instead of an empty form
const PREDICT_KEYS = ["marks", "exam", "category", "domicile", "state_category", "expected"] as const;

export function RankPredictorTool({ embedded }: { embedded?: boolean }) {
  const [sp, setSp] = useSearchParams();
  const ref = useQuery(Q.reference());
  const [marks, setMarks] = useState(() => sp.get("marks") ?? "");
  const [exam, setExam] = useState(() => sp.get("exam") ?? "NEET_UG");
  const [category, setCategory] = useState(() => sp.get("category") ?? "");
  const [domicile, setDomicile] = useState(() => sp.get("domicile") ?? "");
  const [stateCategory, setStateCategory] = useState(() => sp.get("state_category") ?? "");
  const [expected, setExpected] = useState(() => sp.get("expected") ?? "");
  const [err, setErr] = useState<string>();
  // Back/Forward between two estimates: show the inputs that belong to the estimate on screen
  const spKey = sp.toString();
  useEffect(() => {
    if (sp.get("go") !== "1") return;
    setMarks(sp.get("marks") ?? ""); setExam(sp.get("exam") ?? "NEET_UG"); setCategory(sp.get("category") ?? "");
    setDomicile(sp.get("domicile") ?? ""); setStateCategory(sp.get("state_category") ?? ""); setExpected(sp.get("expected") ?? "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [spKey]);
  const submitted = useMemo(() => {
    const v = Number(sp.get("marks"));
    if (sp.get("go") !== "1" || sp.get("marks") === null || Number.isNaN(v)) return null;
    const exp = Number(sp.get("expected"));
    return { marks: v, exam_code: sp.get("exam") || "NEET_UG", category_code: sp.get("category") || undefined, expected_candidates: exp > 0 ? exp : undefined };
  }, [sp]);
  const m = useQuery({
    queryKey: ["rank-predict", submitted],
    queryFn: () => api<Prediction>("/public/rank/predict", { body: submitted! }),
    enabled: !!submitted, staleTime: 10 * 60_000, retry: false,
  });
  const exams = ref.data?.exams.filter((e) => e.rank_basis !== "percentile") ?? [];
  const maxMarks = ref.data?.exams.find((e) => e.code === exam)?.max_marks ?? 720;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const v = Number(marks);
    if (marks === "" || Number.isNaN(v) || v < -180 || v > maxMarks) return setErr(`Enter marks between -180 and ${maxMarks}.`);
    setErr(undefined);
    const next = new URLSearchParams(sp);
    const values: Record<(typeof PREDICT_KEYS)[number], string> = { marks, exam: exam === "NEET_UG" ? "" : exam, category, domicile, state_category: stateCategory, expected };
    for (const k of PREDICT_KEYS) { if (values[k]) next.set(k, values[k]); else next.delete(k); }
    next.set("go", "1");
    if (next.toString() === sp.toString()) m.refetch(); else setSp(next);
  };
  const r = m.data;
  // the result panel describes the submitted estimate (URL), not inputs edited since
  const shownDomicile = submitted ? (sp.get("domicile") ?? "") : domicile;
  const effectiveCategory = (submitted ? sp.get("category") : category) || "GEN";
  const categoryLabel = ref.data?.categories.find((c) => c.code === effectiveCategory)?.name ?? effectiveCategory;
  const states = ref.data?.states ?? [];
  const domicileLabel = states.find((s) => s.code === shownDomicile)?.name ?? shownDomicile;
  const stateCats = stateCategories(ref.data?.categories, domicile);
  const formStateCategory = stateCats.some((c) => c.code === stateCategory) ? stateCategory : "";
  const shownStateCategory = submitted ? (sp.get("state_category") ?? "") : stateCategory;
  const effectiveStateCategory = stateCategories(ref.data?.categories, shownDomicile).some((c) => c.code === shownStateCategory) ? shownStateCategory : "";
  // changing the domicile in the result panel re-checks colleges without a new estimate
  const showDomicile = (v: string) => {
    setDomicile(v);
    if (!submitted) return;
    const next = new URLSearchParams(sp);
    if (v) next.set("domicile", v); else next.delete("domicile");
    next.delete("state_category");
    setSp(next, { replace: true });
  };
  const preview = useQuery({
    // the upper end of the estimated range is used so that the list is not more optimistic than the estimate allows
    queryKey: ["rank-college-preview", r?.range_high, effectiveCategory, effectiveStateCategory, shownDomicile],
    queryFn: () => api<Analysis>("/public/eligibility/analyse", {
      body: {
        rank: r!.range_high!,
        category_code: effectiveCategory,
        state_category_code: effectiveStateCategory || undefined,
        domicile_state: shownDomicile || undefined,
        course_code: "MBBS",
      },
    }),
    enabled: r?.status === "ok" && typeof r?.range_high === "number",
  });

  const previewOptions = preview.data?.options ?? [];
  const topPreview = previewOptions.slice(0, 6);
  const summary = preview.data?.summary ?? {};
  const analysisParams = new URLSearchParams({
    rank: String(r?.range_high ?? ""),
    category: effectiveCategory,
    ...(shownDomicile ? { domicile: shownDomicile } : {}),
  }).toString();
  const analysisPath = `${embedded ? "/app/analysis" : "/admission-analysis"}?${analysisParams}`;
  const collegeBase = embedded ? "/app/colleges" : "/colleges";
  // years actually present in the matched rows (not the look-back window)
  const cutoffYears = [...new Set(previewOptions.flatMap((o) => o.history.map((h) => h.year)))].sort();
  const cutoffYearsLabel = cutoffYears.length > 1 ? `${cutoffYears[0]}–${cutoffYears[cutoffYears.length - 1]}` : cutoffYears.join("");
  const rankYearsLabel = r?.data_availability?.years_with_marks_rank_data?.join(", ") ?? "";
  const todayLabel = new Date().toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });

  return (
    <div className="grid gap-6 lg:grid-cols-[380px_1fr] print:block">
      <Card className="card-pad h-fit print:hidden">
        <form onSubmit={submit} className="space-y-4" noValidate>
          <Select label="Exam" value={exam} onChange={(e) => setExam(e.target.value)} options={exams.map((e) => ({ value: e.code, label: e.name }))} />
          <Input label="Your marks" type="number" inputMode="decimal" required value={marks} onChange={(e) => setMarks(e.target.value)} error={err} placeholder={`e.g. 612 out of ${maxMarks}`} />
          <Select label="Category" value={category} onChange={(e) => setCategory(e.target.value)} placeholder="General / Unreserved"
            options={(ref.data?.categories ?? []).filter((c) => !isStateCategory(c.code)).map((c) => ({ value: c.code, label: c.name }))} />
          <Select label="Domicile state (for state quota colleges)" value={domicile} onChange={(e) => setDomicile(e.target.value)} placeholder="All states / Not specified"
            options={states.map((s) => ({ value: s.code, label: s.name }))} />
          {stateCats.length > 0 && (
            <Select label="State category (state quota only)" value={formStateCategory} onChange={(e) => setStateCategory(e.target.value)} placeholder="Not applicable"
              options={stateCats.map((c) => ({ value: c.code, label: c.name }))} />
          )}
          <Button type="submit" className="w-full" loading={m.isFetching} icon={<Calculator className="h-4 w-4" />}>Estimate my rank range</Button>
          <p className="text-xs text-ink-500">Statistical estimate from published results. Not an official rank.</p>
        </form>
      </Card>
      <div className="space-y-4">
        {m.error && <ErrorState error={m.error} />}
        {!r && !m.error && (
          <Card className="card-pad"><EmptyState icon={<BarChart3 className="h-6 w-6" />} title="Enter your marks to see an AIR range"
            body="We compare your score with published marks-vs-rank data and match the estimated rank against verified, published college cutoffs." /></Card>
        )}
        {r && r.status !== "ok" && (
          <Alert tone="warn" title="We can't estimate this yet">{r.explanation}
            <span className="mt-2 block text-xs">Years with data: {r.data_availability.years_with_marks_rank_data.join(", ") || "none published yet"}.</span></Alert>
        )}
        {r && r.status === "ok" && (
          <div className="space-y-4">
            {/* Printable Report Banner (visible only in PDF/Print) */}
            <div className="hidden print:block rounded-2xl border border-ink-200 bg-white p-5">
              <div className="flex items-start justify-between gap-4 border-b border-ink-100 pb-3">
                <div>
                  <p className="text-xs font-bold uppercase tracking-wider text-royal-600">PraveshIQ Admission Intelligence Report</p>
                  <h2 className="mt-1 font-display text-2xl font-extrabold text-ink-950">NEET Rank &amp; College Cutoff Summary</h2>
                </div>
                <div className="text-right text-xs text-ink-500">
                  <p>Generated on {todayLabel}</p>
                  <p className="mt-0.5 font-semibold text-ink-700">{rankYearsLabel ? `Marks–rank data: ${rankYearsLabel}` : ""}{cutoffYearsLabel ? ` · Cutoffs: ${cutoffYearsLabel}` : ""}</p>
                </div>
              </div>
              <div className="mt-3 grid grid-cols-3 gap-4 text-xs">
                <div><span className="text-ink-500">Marks Entered</span><p className="font-bold text-ink-950 text-sm">{r.marks} / {maxMarks}</p></div>
                <div><span className="text-ink-500">Category</span><p className="font-bold text-ink-950 text-sm">{categoryLabel}</p></div>
                <div><span className="text-ink-500">Domicile State</span><p className="font-bold text-ink-950 text-sm">{domicileLabel || "All India / Open"}</p></div>
              </div>
            </div>

            <Card className="overflow-hidden">
              <div className="hero-bg p-6 text-white">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <p className="text-sm text-royal-200">Estimated All India Rank range · {r.target_year}</p>
                    <p className="mt-1 font-display text-4xl sm:text-5xl font-extrabold">{num(r.range_low)} – {num(r.range_high)}</p>
                    <p className="mt-2 text-sm text-royal-100">Most likely around <b className="text-saffron-300 font-bold">{num(r.point_estimate)}</b> · confidence <b className="capitalize">{r.confidence}</b></p>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    icon={<Printer className="h-4 w-4" />}
                    onClick={() => window.print()}
                    className="print:hidden bg-white/10 text-white border-white/20 hover:bg-white/20 backdrop-blur-md"
                  >
                    Download / Print Report
                  </Button>
                </div>
                <div className="mt-3">
                  <RangeBar low={r.range_low!} high={r.range_high!} point={r.point_estimate!} max={r.expected_candidates ?? r.range_high! * 4} />
                </div>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-ink-100 bg-ink-50/60 px-5 py-2.5 text-xs text-ink-600">
                <span>AIR is calculated from marks · Category <b className="text-ink-900">{categoryLabel}</b> is applied to college cutoffs below</span>
                {r.category_rank?.status === "ok" && (
                  <span>Category rank estimate: <b className="text-ink-900">{num(r.category_rank.range_low)} – {num(r.category_rank.range_high)}</b></span>
                )}
              </div>
            </Card>

            {/* Live Category-Aware Medical College Matches */}
            <Card className="overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-ink-100 px-5 py-4">
                <div className="flex items-start gap-2.5">
                  <div className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-royal-50 text-royal-600">
                    <Building2 className="h-4 w-4" />
                  </div>
                  <div>
                    <h3 className="font-display text-base font-bold text-ink-950">Matching MBBS seats{cutoffYearsLabel ? ` (${cutoffYearsLabel} cutoffs)` : ""}</h3>
                    <p className="text-xs text-ink-500">
                      Checked at AIR {num(r.range_high)} (upper end of your range) · Category: <b className="text-ink-800">{categoryLabel}</b>
                      {domicileLabel ? ` · Domicile: ${domicileLabel}` : " · All States"}
                    </p>
                  </div>
                </div>
                <div className="w-full sm:w-48 print:hidden">
                  <Select
                    aria-label="Filter by domicile state"
                    value={shownDomicile}
                    onChange={(e) => showDomicile(e.target.value)}
                    placeholder="All states (set domicile)"
                    options={states.map((s) => ({ value: s.code, label: s.name }))}
                  />
                </div>
              </div>

              {preview.isLoading ? (
                <div className="p-5"><SkeletonRows /></div>
              ) : preview.error ? (
                <div className="p-5"><ErrorState error={preview.error} /></div>
              ) : (
                <>
                  {/* Category Match Summary Pills */}
                  <div className="flex flex-wrap items-center gap-2 border-b border-ink-100 bg-ink-50/40 px-5 py-3">
                    {(["strong_match", "competitive", "aspirational", "eligibility_concern"] as const).map((k) => {
                      const count = summary[k] ?? 0;
                      if (!count && k === "eligibility_concern") return null;
                      return (
                        <span key={k} className={cx("inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ring-1 ring-inset", CLASS_STYLE[k])}>
                          {humanizeLabel(k)}: <b>{count}</b>
                        </span>
                      );
                    })}
                    {!shownDomicile && (summary.eligibility_concern ?? 0) > 0 && (
                      <span className="text-xs text-ink-500 sm:ml-auto print:hidden">
                        Tip: select your domicile state to see state-quota seats you are eligible for
                      </span>
                    )}
                  </div>

                  {topPreview.length > 0 ? (
                    <ul className="divide-y divide-ink-100">
                      {topPreview.map((o) => {
                        const latest = o.history[0];
                        return (
                          <li key={`${o.college.id}-${o.quota_code}-${o.authority_code}-${o.category_code}`} className="flex flex-col gap-2 px-5 py-3.5 sm:flex-row sm:items-center sm:justify-between hover:bg-ink-50/60 transition-colors">
                            <div className="min-w-0 flex-1">
                              <Link to={`${collegeBase}/${o.college.slug}`} className="font-semibold text-sm text-ink-950 hover:text-royal-600 line-clamp-1">
                                {o.college.name}
                              </Link>
                              <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-ink-500">
                                <span>{o.college.city ? `${o.college.city}, ` : ""}{o.college.state_code}</span>
                                <span>· {INSTITUTION_TYPES[o.college.institution_type] ?? o.college.institution_type}</span>
                                <span>· {o.authority_code} · {o.quota_code} · <b className="text-ink-700">{o.category_code}</b></span>
                                {latest?.closing_rank && (
                                  <span>· {latest.year} {latest.round} Cutoff: <b className="text-ink-800">{num(latest.closing_rank)}</b></span>
                                )}
                                {o.fees?.estimated_annual_total && (
                                  <span>· Fee: {rupees(o.fees.estimated_annual_total)}/yr</span>
                                )}
                                {o.eligibility_badge && (
                                  <Badge tone={o.classification === "eligibility_concern" ? "amber" : "green"}>{o.eligibility_badge}</Badge>
                                )}
                              </div>
                            </div>
                            <span className={cx("shrink-0 self-start sm:self-center rounded-full px-3 py-1 text-xs font-bold ring-1 ring-inset", CLASS_STYLE[o.classification])}>
                              {o.classification_label}
                            </span>
                          </li>
                        );
                      })}
                    </ul>
                  ) : (
                    <div className="p-5">
                      <EmptyState
                        title="No matching colleges at this rank in current filters"
                        body="Try selecting another category or domicile state, or explore full round cutoffs."
                      />
                    </div>
                  )}
                </>
              )}
            </Card>

            <div className="flex flex-wrap items-center gap-3 print:hidden">
              <Link
                to={analysisPath}
                className="inline-flex items-center gap-2 rounded-xl bg-royal-600 px-5 py-2.5 text-sm font-semibold text-white shadow-glow hover:bg-royal-500 transition-colors"
              >
                See all matching colleges ({previewOptions.length || "open analysis"}) <ArrowRight className="h-4 w-4" />
              </Link>
              <Button
                type="button"
                variant="secondary"
                icon={<Printer className="h-4 w-4" />}
                onClick={() => window.print()}
              >
                Download / Print Report (PDF)
              </Button>
            </div>
            <p className="hidden print:block text-[11px] text-ink-500 pt-2 border-t border-ink-200">
              {r.disclaimer} Official allotment depends on NTA/MCC/State counselling rounds.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}

function humanizeLabel(k: string) {
  return k.replace(/_/g, " ").replace(/\b\w/g, (m) => m.toUpperCase());
}

export function RankPredictorPage() {
  const model = useQuery(Q.rankModel());
  return (
    <div className="container-x py-10 print:py-0">
      <Seo title="NEET Rank Predictor 2026 – Marks vs Rank with Confidence Range" path="/rank-predictor"
        description="Estimate your NEET All India Rank range from marks using published historical marks-vs-rank data, normalised for candidate count, with transparent assumptions."
        breadcrumbs={[{ name: "Home", path: "/" }, { name: "NEET Rank Predictor", path: "/rank-predictor" }]}
        jsonLd={{ "@context": "https://schema.org", "@type": "WebApplication", name: "PraveshIQ NEET Rank Predictor", applicationCategory: "EducationalApplication", operatingSystem: "Web" }} />
      <div className="print:hidden">
        <PageHeader title="NEET Rank Predictor" subtitle="A transparent statistical estimate — shown as a range, never as false precision." crumbs={[{ label: "Home", to: "/" }, { label: "Rank predictor" }]} />
      </div>
      <RankPredictorTool />
      <Card className="card-pad mt-8 print:hidden">
        <h2 className="text-lg font-bold">Method & data coverage</h2>
        <p className="mt-2 text-sm text-ink-600">For each year we hold published marks-versus-AIR data, the engine builds a monotone curve, converts the rank at your score to a share of candidates, and scales it to the expected candidate count. Recent years carry more weight. Ranges widen by the model's measured error on held-out years. The engine never extrapolates outside the published data.</p>
        <p className="mt-2 text-sm text-ink-600">Years currently published: <b>{model.data?.years_with_data.join(", ") || "none yet"}</b> ({num(model.data?.points)} data points). <Link to="/data-sources" className="link">See all data sources</Link>.</p>
      </Card>
    </div>
  );
}

// ---------------------------------------------------------------- admission analysis ----
type AnalysisOption = {
  college: { id: number; slug: string; name: string; state_code: string; city: string | null; institution_type: string; is_sponsored: boolean };
  authority_code: string; quota_code: string; category_code: string; classification: string; classification_label: string; median_margin: number;
  category_group?: string; round_eligibility?: string; eligibility_badge?: string; smart_note?: string | null;
  history: { year: number; round: string; opening_rank?: number | null; closing_rank: number | null }[]; all_rounds?: { year: number; round: string; opening_rank?: number | null; closing_rank: number | null }[]; fees: { year: number; estimated_annual_total: number | null; is_current: boolean } | null;
  reasons: string[]; concerns: string[]; within_budget: boolean | null;
};
export type Analysis = { status: string; message?: string; options: AnalysisOption[]; summary?: Record<string, number>; rules: { status: string; message: string; description: string }[];
  state_rule_books?: StateRuleBook[]; smart_advisory?: { mode: string; covered_rule_book_states: string[]; eligible_by_college_category: Record<string, number>; highlights: string[] };
  disclaimer?: string; data_years?: [number, number]; truncated?: boolean; upgrade_note?: string | null; rank_used?: number; rank_is_estimate?: boolean };

// The submitted form lives in the URL (go=1) so Back from a college page, or a refresh, shows the same analysis.
const ANALYSIS_URL: [string, string][] = [["rank", "rank"], ["category_code", "category"], ["domicile_state", "domicile"], ["target_state", "state"],
  ["round", "round"], ["course_code", "course"], ["institution_preference", "type"], ["counselling_track", "track"], ["budget_per_year_inr", "budget"],
  ["nri_eligible", "nri"]];
const TRACK_QUOTAS: Record<string, string[]> = { AIQ: ["AIQ", "ESIC"], DEEMED: ["DEEMED"], SQ: ["SQ"] };

export function useUrlAnalysis(endpoint: string) {
  const [sp, setSp] = useSearchParams();
  const initial: Record<string, string> = {};
  for (const [field, key] of ANALYSIS_URL) { const v = sp.get(key); if (v !== null) initial[field] = v; }
  const body = useMemo(() => {
    const rank = Number(sp.get("rank"));
    if (sp.get("go") !== "1" || !(rank >= 1)) return null;
    const budget = Number(sp.get("budget"));
    return { rank, category_code: sp.get("category") || "GEN", domicile_state: sp.get("domicile") || undefined, target_state: sp.get("state") || undefined,
      round: sp.get("round") || undefined, course_code: sp.get("course") || "MBBS", institution_preference: sp.get("type") || "any",
      quotas: TRACK_QUOTAS[sp.get("track") ?? ""], nri_eligible: sp.get("nri") === "true", budget_per_year_inr: budget > 0 ? budget : undefined };
  }, [sp]);
  const q = useQuery({ queryKey: ["analysis", endpoint, body], queryFn: () => api<Analysis>(endpoint, { body: body! }), enabled: !!body, staleTime: 10 * 60_000, retry: false });
  const run = (b: Record<string, unknown>) => {
    const next = new URLSearchParams(sp);
    for (const [field, key] of ANALYSIS_URL) { const v = b[field]; if (v === undefined || v === null || v === "" || v === false) next.delete(key); else next.set(key, String(v)); }
    next.delete("show"); next.delete("p");
    next.set("go", "1");
    if (next.toString() === sp.toString()) q.refetch(); else setSp(next);
  };
  // remount the form when Back/Forward brings a different submitted analysis
  const formKey = body ? JSON.stringify(body) : "new";
  return { initial, run, q, formKey, submitted: !!body };
}

const PAGE = 10;
type Hist = { year: number; round: string; opening_rank?: number | null; closing_rank: number | null };
const ROUND_COLS: [string, string[]][] = [["Round 1", ["R1"]], ["Round 2", ["R2"]], ["Round 3 / Mop-up", ["R3", "MOPUP"]], ["Stray", ["R4", "STRAY", "FINAL"]]];
function latestIn(rows: Hist[], rounds: string[]) {
  const hit = rows.filter((h) => rounds.includes(String(h.round).toUpperCase()) && h.closing_rank).sort((a, b) => b.year - a.year)[0];
  return hit ? { rank: hit.closing_rank!, year: hit.year } : null;
}

export function AnalysisResults({ data }: { data: Analysis }) {
  const [sp, setSp] = useSearchParams();
  const filter = sp.get("show") ?? "all";
  const view = sp.get("view") === "table" ? "table" : "cards";
  const page = Math.max(1, Number(sp.get("p")) || 1);
  const patch = (k: string, v: string | null) => { const n = new URLSearchParams(sp); if (v === null) n.delete(k); else n.set(k, v); if (k !== "p") n.delete("p"); setSp(n, { replace: k !== "p" }); };
  const [showRuleBook, setShowRuleBook] = useState(false);
  const [aiAdvisory, setAiAdvisory] = useState<{ state_code: string; mode: string; advisory: string; note: string } | null>(null);
  const aiMut = useMutation({
    mutationFn: (stateCode: string) => api<{ advisory: { state_code: string; mode: string; advisory: string; note: string } }>(`/public/rule-books/${stateCode}/advisory`, {
      body: { rank: data.rank_used ?? 1, domicile_state: sp.get("domicile") || undefined, round: sp.get("round") || undefined, nri_eligible: sp.get("nri") === "true", target_state: stateCode },
    }),
    onSuccess: (r) => setAiAdvisory(r.advisory),
  });
  if (data.status !== "ok") return <Alert tone="warn">{data.message}</Alert>;
  const opts = data.options.filter((o) => filter === "all" || o.classification === filter);
  const pages = Math.max(1, Math.ceil(opts.length / PAGE));
  const cur = Math.min(page, pages);
  const shown = opts.slice((cur - 1) * PAGE, cur * PAGE);
  const goPage = (n: number) => { patch("p", n > 1 ? String(n) : null); document.getElementById("analysis-results")?.scrollIntoView({ behavior: "smooth", block: "start" }); };
  const todayLabel = new Date().toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
  const ruleBooks = data.state_rule_books ?? [];
  const advisory = data.smart_advisory;
  const buckets = (data.summary?.not_eligible ?? 0) > 0
    ? (["strong_match", "competitive", "aspirational", "eligibility_concern", "not_eligible"] as const)
    : (["strong_match", "competitive", "aspirational", "eligibility_concern"] as const);
  return (
    <div id="analysis-results" className="scroll-mt-24 space-y-4">
      <div className="hidden print:block rounded-2xl border border-ink-200 bg-white p-5">
        <div className="flex items-start justify-between gap-4 border-b border-ink-100 pb-3">
          <div>
            <p className="text-xs font-bold uppercase tracking-wider text-royal-600">PraveshIQ Admission Intelligence Report</p>
            <h2 className="mt-1 font-display text-2xl font-extrabold text-ink-950">College Matching &amp; Cutoff Analysis</h2>
          </div>
          <div className="text-right text-xs text-ink-500">
            <p>Generated on {todayLabel}</p>
            {data.rank_used && <p className="mt-0.5 font-semibold text-ink-800">AIR Used: #{num(data.rank_used)}</p>}
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 print:hidden">
        <p className="text-sm text-ink-600">
          {data.rank_used ? <>Showing matches for AIR <b className="text-ink-950">{num(data.rank_used)}</b>{data.data_years ? <> · cutoffs {data.data_years[0]}–{data.data_years[1]}</> : null}</> : "Filtered admission options"}
        </p>
        <div className="flex flex-wrap items-center gap-2">
          {ruleBooks.length > 0 && (
            <Button type="button" size="sm" variant="secondary" icon={<ShieldCheck className="h-4 w-4" />} onClick={() => setShowRuleBook((v) => !v)}>
              {showRuleBook ? "Hide state rule book" : `View ${ruleBooks.map((b) => b.state_code).join(", ")} rule book`}
            </Button>
          )}
          <Button type="button" size="sm" variant="secondary" icon={<Printer className="h-4 w-4" />} onClick={() => window.print()}>Download / Print (PDF)</Button>
        </div>
      </div>

      {advisory && advisory.highlights.length > 0 && (
        <Card className="glass-card border-royal-200/70 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-royal-700">
              <Sparkles className="h-4 w-4" /> Smart counselling &amp; domicile advisory
            </div>
            {ruleBooks[0] && (
              <Button type="button" size="sm" variant="secondary" loading={aiMut.isPending} className="print:hidden" onClick={() => aiMut.mutate(ruleBooks[0].state_code)}>
                {ruleBooks[0].state_code} AI rule summary
              </Button>
            )}
          </div>
          <ul className="mt-2 space-y-1 text-xs text-ink-700 sm:text-sm">{advisory.highlights.map((h, i) => <li key={i}>• {h}</li>)}</ul>
          {aiMut.error && <p className="mt-2 text-xs text-red-700">{(aiMut.error as Error).message}</p>}
          {aiAdvisory && (
            <div className="mt-3 whitespace-pre-line rounded-xl border border-royal-200 bg-white p-3 text-xs text-ink-700">
              <p className="mb-1 font-semibold text-royal-700">{aiAdvisory.note}</p>
              {aiAdvisory.advisory}
            </div>
          )}
        </Card>
      )}

      {showRuleBook && ruleBooks.map((b) => <StateRuleBookCard key={b.id} book={b} />)}

      <div className={cx("grid gap-3 grid-cols-2", buckets.length === 5 ? "lg:grid-cols-5" : "lg:grid-cols-4")}>
        {buckets.map((k) => (
          <button key={k} type="button" aria-pressed={filter === k} onClick={() => patch("show", filter === k ? null : k)}
            className={cx("card card-pad tilt-card text-left", filter === k && "ring-2 ring-royal-500")}>
            <span className={cx("inline-flex rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ring-inset", CLASS_STYLE[k])}>{humanizeLabel(k)}</span>
            <p className="mt-2 font-display text-2xl font-extrabold">{data.summary?.[k] ?? 0}</p>
          </button>
        ))}
      </div>
      {data.rules.some((r) => r.status === "fail") && (
        <Alert tone="error" title="Eligibility rule not met">{data.rules.filter((r) => r.status === "fail").map((r) => <p key={r.message}>{r.message}</p>)}</Alert>
      )}
      {data.upgrade_note && <div className="print:hidden"><Alert tone="info">{data.upgrade_note} <Link to="/pricing" className="link">Compare plans</Link></Alert></div>}

      <div className="flex flex-wrap items-center justify-between gap-2 print:hidden">
        <p className="text-sm text-ink-500">{num(opts.length)} option{opts.length === 1 ? "" : "s"}{filter !== "all" ? ` · ${humanizeLabel(filter)}` : ""}
          {data.truncated && <> · the {filter === "all" ? "groups show" : "group shows"} the most competitive first; narrow by state or college type to see the rest</>}</p>
        <div role="tablist" aria-label="Result view" className="inline-flex rounded-xl bg-ink-100 p-1 text-sm font-semibold">
          {(["cards", "table"] as const).map((v) => (
            <button key={v} role="tab" type="button" aria-selected={view === v} onClick={() => patch("view", v === "cards" ? null : "table")}
              className={cx("rounded-lg px-3 py-1.5 transition", view === v ? "bg-white text-ink-950 shadow-sm" : "text-ink-500 hover:text-ink-800")}>
              {v === "cards" ? "Details" : "Round-wise table"}
            </button>
          ))}
        </div>
      </div>

      {!opts.length ? <Card><EmptyState title="No options in this group" body="Try another classification or widen your preferences." /></Card>
        : view === "table" ? (
          <Card className="overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] text-left text-sm">
                <caption className="sr-only">Latest closing rank in each round, per college and quota</caption>
                <thead className="border-b border-ink-100 bg-ink-50/70 text-xs uppercase tracking-wide text-ink-500">
                  <tr>
                    <th className="px-4 py-2.5 font-semibold">College</th>
                    <th className="px-3 py-2.5 font-semibold">Quota · category</th>
                    {ROUND_COLS.map(([l]) => <th key={l} className="whitespace-nowrap px-3 py-2.5 text-right font-semibold">{l}</th>)}
                    <th className="px-3 py-2.5 font-semibold">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100">
                  {shown.map((o) => {
                    const rows = (o.all_rounds ?? o.history) as Hist[];
                    return (
                      <tr key={`t-${o.college.id}-${o.quota_code}-${o.authority_code}`} className="hover:bg-royal-50/40">
                        <td className="px-4 py-2.5">
                          <Link to={`/colleges/${o.college.slug}`} className="font-semibold text-ink-900 hover:text-royal-700">{o.college.name}</Link>
                          <p className="text-xs text-ink-500">{o.college.state_code} · {INSTITUTION_TYPES[o.college.institution_type] ?? o.college.institution_type}</p>
                        </td>
                        <td className="whitespace-nowrap px-3 py-2.5 text-ink-600">{o.authority_code} · {o.quota_code} · {o.category_code}</td>
                        {ROUND_COLS.map(([l, rs]) => { const v = latestIn(rows, rs); return (
                          <td key={l} className="whitespace-nowrap px-3 py-2.5 text-right tabular-nums text-ink-800">{v ? <>{num(v.rank)}<span className="ml-1 text-[10px] text-ink-400">{v.year}</span></> : "—"}</td>
                        ); })}
                        <td className="whitespace-nowrap px-3 py-2.5"><span className={cx("inline-flex rounded-full px-2.5 py-0.5 text-[11px] font-semibold ring-1 ring-inset", CLASS_STYLE[o.classification])}>{o.classification_label}</span></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <Pagination page={cur} pages={pages} total={opts.length} pageSize={PAGE} onPage={goPage} />
          </Card>
        ) : (
          <div className="space-y-3">
            {shown.map((o) => {
              const rows = (o.all_rounds ?? o.history) as Hist[];
              return (
                <Card key={`${o.college.id}-${o.quota_code}-${o.authority_code}`} className="card-pad tilt-card">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <Link to={`/colleges/${o.college.slug}`} className="font-display text-base font-bold hover:text-royal-700">{o.college.name}</Link>
                      <p className="text-sm text-ink-500">{o.college.city ? `${o.college.city}, ` : ""}{o.college.state_code} · {INSTITUTION_TYPES[o.college.institution_type] ?? o.college.institution_type} · {o.authority_code} · {o.quota_code} · {o.category_code}
                        {o.college.is_sponsored && <Badge tone="gold" className="ml-2">Sponsored</Badge>}</p>
                      {(o.category_group || o.eligibility_badge) && (
                        <div className="mt-1.5 flex flex-wrap gap-1.5">
                          {o.category_group && <Badge tone="royal">{o.category_group}</Badge>}
                          {o.eligibility_badge && <Badge tone={o.classification === "eligibility_concern" || o.classification === "not_eligible" ? "amber" : "green"}>{o.eligibility_badge}</Badge>}
                        </div>
                      )}
                    </div>
                    <span className={cx("rounded-full px-3 py-1 text-xs font-bold ring-1 ring-inset", CLASS_STYLE[o.classification])}>{o.classification_label}</span>
                  </div>
                  <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                    {ROUND_COLS.map(([l, rs]) => { const v = latestIn(rows, rs); return (
                      <div key={l} className="rounded-xl bg-ink-50 px-3 py-2">
                        <p className="text-[11px] font-semibold uppercase tracking-wide text-ink-400">{l}</p>
                        <p className="font-display text-sm font-bold tabular-nums text-ink-900">{v ? num(v.rank) : "—"}{v && <span className="ml-1 text-[10px] font-medium text-ink-400">{v.year}</span>}</p>
                      </div>
                    ); })}
                  </div>
                  <ul className="mt-3 space-y-1 text-sm text-ink-600">{o.reasons.map((r) => <li key={r}>• {r}</li>)}{o.concerns.map((c) => <li key={c} className="text-amber-700">⚠ {c}</li>)}</ul>
                  {o.smart_note && <p className="mt-2 text-xs text-royal-700">{o.smart_note}</p>}
                  {o.fees?.estimated_annual_total && <p className="mt-2 text-xs text-ink-500">Estimated annual cost {rupees(o.fees.estimated_annual_total)} ({o.fees.year}{o.fees.is_current ? "" : ", historical"})</p>}
                </Card>
              );
            })}
            <Card className="overflow-hidden print:hidden"><Pagination page={cur} pages={pages} total={opts.length} pageSize={PAGE} onPage={goPage} /></Card>
          </div>
        )}
      {data.disclaimer && <p className="text-xs text-ink-500">{data.disclaimer}</p>}
    </div>
  );
}

export function AnalysisForm({ onSubmit, loading, initial }: { onSubmit: (b: Record<string, unknown>) => void; loading: boolean; initial?: Record<string, string> }) {
  const ref = useQuery(Q.reference());
  const [f, setF] = useState<Record<string, string>>({
    rank: "", category_code: "GEN", domicile_state: "", target_state: "", round: "", course_code: "MBBS", institution_preference: "any", counselling_track: "", budget_per_year_inr: "", ...initial,
  });
  const [nriEligible, setNriEligible] = useState(initial?.nri_eligible === "true");
  const set = (k: string) => (e: { target: { value: string } }) => setF((s) => ({ ...s, [k]: e.target.value }));
  const [err, setErr] = useState<string>();
  const states = (ref.data?.states ?? []).map((s) => ({ value: s.code, label: s.name }));
  return (
    <form className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" noValidate onSubmit={(e) => {
      e.preventDefault();
      if (!f.rank || Number(f.rank) < 1) return setErr("Enter your AIR (or estimate it with the rank predictor).");
      setErr(undefined);
      onSubmit({
        ...f,
        rank: Number(f.rank),
        budget_per_year_inr: f.budget_per_year_inr ? Number(f.budget_per_year_inr) : undefined,
        domicile_state: f.domicile_state || undefined,
        target_state: f.target_state || undefined,
        round: f.round || undefined,
        quotas: TRACK_QUOTAS[f.counselling_track],
        nri_eligible: nriEligible,
      });
    }}>
      <Input label="All India Rank" type="number" required value={f.rank} onChange={set("rank")} error={err} />
      <Select label="Category" value={f.category_code} onChange={set("category_code")} options={(ref.data?.categories ?? []).filter((c) => !c.is_pwd && !isStateCategory(c.code)).map((c) => ({ value: c.code, label: c.name }))} />
      <Select label="Your domicile state" value={f.domicile_state} onChange={set("domicile_state")} placeholder="Not specified" options={states} />
      <Select label="Colleges in state (optional)" value={f.target_state} onChange={set("target_state")} placeholder="All states" options={states} />
      <Select label="Counselling round you are in (optional)" value={f.round} onChange={set("round")} placeholder="Any round"
        options={[{ value: "R1", label: "Round 1" }, { value: "R2", label: "Round 2" }, { value: "MOPUP", label: "Round 3 / Mop-up" }, { value: "STRAY", label: "Stray vacancy" }]} />
      <Select label="Course" value={f.course_code} onChange={set("course_code")} options={(ref.data?.courses ?? []).filter((c) => c.level === "UG").map((c) => ({ value: c.code, label: c.name }))} />
      <Select label="College type" value={f.institution_preference} onChange={set("institution_preference")} options={[{ value: "any", label: "Government & private" }, { value: "government", label: "Government only" }, { value: "private", label: "Private / deemed only" }]} />
      <Select label="Counselling track (optional)" value={f.counselling_track} onChange={set("counselling_track")}
        options={[
          { value: "", label: "All tracks (MCC + state)" },
          { value: "AIQ", label: "MCC 15% AIQ & central (AIIMS / JIPMER / ESIC)" },
          { value: "DEEMED", label: "Deemed universities (MCC)" },
          { value: "SQ", label: "State quota (85% govt & state private)" },
        ]} />
      <Input label="Budget per year (₹, optional)" type="number" value={f.budget_per_year_inr} onChange={set("budget_per_year_inr")} />
      <div className="flex items-end pb-2 sm:col-span-2 lg:col-span-3">
        <Checkbox label="Eligible for NRI quota (NRI / foreign-sponsored)" checked={nriEligible} onChange={setNriEligible} />
      </div>
      <div className="sm:col-span-2 lg:col-span-3"><Button type="submit" loading={loading} icon={<Scale className="h-4 w-4" />}>Analyse colleges</Button></div>
    </form>
  );
}

export function AdmissionAnalysisPage() {
  const a = useUrlAnalysis("/public/eligibility/analyse");
  return (
    <div className="container-x py-10 print:py-0">
      <Seo title="NEET Admission Analysis – Which Colleges Match My Rank?" path="/admission-analysis"
        description="Compare your NEET rank with published round-wise closing ranks by quota and category. See strong, competitive and aspirational options with reasons and fees."
        breadcrumbs={[{ name: "Home", path: "/" }, { name: "Admission analysis", path: "/admission-analysis" }]} />
      <div className="print:hidden">
        <PageHeader title="Admission analysis" subtitle="Historical comparison against published closing ranks — with the reason for every classification." crumbs={[{ label: "Home", to: "/" }, { label: "Admission analysis" }]} />
      </div>
      <Card className="card-pad print:hidden">
        <AnalysisForm key={a.formKey} onSubmit={a.run} loading={a.q.isFetching} initial={a.initial} />
      </Card>
      <div className="mt-6 print:mt-0">{a.q.error ? <ErrorState error={a.q.error} /> : a.q.data ? <AnalysisResults data={a.q.data} /> : null}</div>
    </div>
  );
}

// ---------------------------------------------------------------- cutoff explorer ----
type CutoffRow = { id: number; year: number; round: string; course_code: string; authority_code: string; quota_code: string; category_code: string; opening_rank: number | null;
  closing_rank: number | null; verification_status: string; college: { slug: string; name: string; state_code: string; institution_type: string }; source: { title: string; url: string | null } | null };

const CUTOFF_DEFAULTS = { page: "1", page_size: "20", sort: "closing_rank", year: "", course: "MBBS", quota: "", category: "", round: "", state: "", type: "", q: "", rank_min: "", rank_max: "" };

export function CutoffExplorer({ embedded }: { embedded?: boolean }) {
  const ref = useQuery(Q.reference());
  const [s, set] = useUrlState(CUTOFF_DEFAULTS);
  const typed = useDebounced(s, 300);
  const q = useQuery({ queryKey: ["cutoffs", typed], queryFn: () => api<Page<CutoffRow> & { years_available: number[]; plan_years_limit: number }>("/public/cutoffs", { query: typed }), placeholderData: (p) => p });
  return (
    <Card>
      <div className="grid gap-3 border-b border-ink-100 p-4 sm:grid-cols-2 lg:grid-cols-6">
        <Input aria-label="Search college" placeholder="Search college" value={s.q} onChange={(e) => set({ q: e.target.value }, true, { typing: true })} className="lg:col-span-2" />
        <Select aria-label="Year" value={s.year} onChange={(e) => set({ year: e.target.value })} placeholder="All years" options={(q.data?.years_available ?? []).map((y) => ({ value: String(y), label: String(y) }))} />
        <Select aria-label="Quota" value={s.quota} onChange={(e) => set({ quota: e.target.value })} placeholder="All quotas" options={(ref.data?.quotas ?? []).map((x) => ({ value: x.code, label: x.name }))} />
        <Select aria-label="Category" value={s.category} onChange={(e) => set({ category: e.target.value })} placeholder="All categories" options={(ref.data?.categories ?? []).map((x) => ({ value: x.code, label: x.name }))} />
        <Select aria-label="Round" value={s.round} onChange={(e) => set({ round: e.target.value })} placeholder="All rounds" options={["R1", "R2", "R3", "MOPUP", "STRAY", "FINAL"].map((x) => ({ value: x, label: x }))} />
        <Select aria-label="State" value={s.state} onChange={(e) => set({ state: e.target.value })} placeholder="All states" options={(ref.data?.states ?? []).map((x) => ({ value: x.code, label: x.name }))} />
        <Select aria-label="Course" value={s.course} onChange={(e) => set({ course: e.target.value })} options={(ref.data?.courses ?? []).map((x) => ({ value: x.code, label: x.name }))} />
        <Select aria-label="College type" value={s.type} onChange={(e) => set({ type: e.target.value })} placeholder="All types" options={Object.entries(INSTITUTION_TYPES).map(([v, l]) => ({ value: v, label: l }))} />
        <Input aria-label="Closing rank from" type="number" placeholder="Closing rank ≥" value={s.rank_min} onChange={(e) => set({ rank_min: e.target.value }, true, { typing: true })} />
        <Input aria-label="Closing rank up to" type="number" placeholder="Closing rank ≤" value={s.rank_max} onChange={(e) => set({ rank_max: e.target.value }, true, { typing: true })} />
        <Button variant="ghost" onClick={() => set(CUTOFF_DEFAULTS)}>Reset filters</Button>
      </div>
      {q.data && q.data.plan_years_limit !== -1 && <p className="px-4 pt-3 text-xs text-ink-500">Your plan shows the latest {q.data.plan_years_limit} years. <Link className="link" to="/pricing">Upgrade for full history</Link>.</p>}
      <DataTable loading={q.isFetching} error={q.error} onRetry={() => q.refetch()} rows={q.data?.items as never[]} rowKey={(r: CutoffRow) => r.id} sort={s.sort} onSort={(v) => set({ sort: v })}
        empty={<EmptyState icon={<Table2 className="h-6 w-6" />} title="No published cutoffs match" body="Cutoffs appear here only after they are imported from official documents and verified." />}
        columns={[
          { key: "college", header: "College", render: (r: CutoffRow) => <div><Link to={`/colleges/${r.college.slug}`} className="font-semibold hover:text-royal-700">{r.college.name}</Link><p className="text-xs text-ink-500">{r.college.state_code} · {INSTITUTION_TYPES[r.college.institution_type]}</p></div> },
          { key: "year", header: "Year", sortable: true },
          { key: "round", header: "Round", sortable: true },
          { key: "quota_code", header: "Quota" }, { key: "category_code", header: "Category" },
          { key: "opening_rank", header: "Opening", sortable: true, render: (r: CutoffRow) => num(r.opening_rank), hideOnMobile: true },
          { key: "closing_rank", header: "Closing", sortable: true, render: (r: CutoffRow) => <b>{num(r.closing_rank)}</b> },
          { key: "source", header: "Source", hideOnMobile: true, render: (r: CutoffRow) => <SourceNote source={r.source} /> },
        ]} />
      {q.data && <Pagination page={q.data.page} pages={q.data.pages} total={q.data.total} pageSize={q.data.page_size} onPage={(p) => set({ page: String(p) }, false)} onPageSize={(n) => set({ page_size: String(n) })} />}
      {!embedded && null}
    </Card>
  );
}

export function CutoffExplorerPage() {
  return (
    <div className="container-x py-10">
      <Seo title="NEET Cutoff Explorer – Round, Quota & Category-wise Closing Ranks" path="/cutoffs"
        description="Explore year-wise, round-wise, quota-wise and category-wise NEET closing ranks for medical colleges, each linked to its official source document."
        breadcrumbs={[{ name: "Home", path: "/" }, { name: "Cutoff explorer", path: "/cutoffs" }]} />
      <PageHeader title="Cutoff explorer" subtitle="Every record is year, round, quota and category specific — never mixed — and links to its official source." crumbs={[{ label: "Home", to: "/" }, { label: "Cutoffs" }]} />
      <CutoffExplorer />
    </div>
  );
}

// ---------------------------------------------------------------- seat matrix ----
type SeatRow = { id: number; year: number; round: string; matrix_version: number; effective_date: string | null; quota_code: string; category_code: string; seats: number; change_type: string;
  college: { slug: string; name: string; state_code: string }; source: { title: string; url: string | null; publication_date: string | null } | null };

export function SeatMatrixExplorer() {
  const ref = useQuery(Q.reference());
  const [s, set] = useUrlState({ page: "1", page_size: "20", year: "", round: "", quota: "", category: "", state: "", version: "", sort: "-year" });
  const q = useQuery({ queryKey: ["seat-matrix", s], queryFn: () => api<Page<SeatRow> & { total_seats: number; versions: { year: number; round: string; version: number; effective_date: string | null }[] }>("/public/seat-matrix", { query: s }), placeholderData: (p) => p });
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-3"><Stat label="Seats in current view" value={num(q.data?.total_seats)} /><Stat label="Published matrix versions" value={num(q.data?.versions.length)} /><Stat label="Rows" value={num(q.data?.total)} /></div>
      <Card>
        <div className="grid gap-3 border-b border-ink-100 p-4 sm:grid-cols-3 lg:grid-cols-6">
          <Select aria-label="Year" value={s.year} onChange={(e) => set({ year: e.target.value })} placeholder="All years" options={Array.from(new Set(q.data?.versions.map((v) => v.year) ?? [])).map((y) => ({ value: String(y), label: String(y) }))} />
          <Select aria-label="Round" value={s.round} onChange={(e) => set({ round: e.target.value })} placeholder="All rounds" options={["R1", "R2", "R3", "MOPUP", "STRAY"].map((x) => ({ value: x, label: x }))} />
          <Select aria-label="Version" value={s.version} onChange={(e) => set({ version: e.target.value })} placeholder="All versions" options={Array.from(new Set(q.data?.versions.map((v) => v.version) ?? [])).map((v) => ({ value: String(v), label: `Version ${v}` }))} />
          <Select aria-label="Quota" value={s.quota} onChange={(e) => set({ quota: e.target.value })} placeholder="All quotas" options={(ref.data?.quotas ?? []).map((x) => ({ value: x.code, label: x.name }))} />
          <Select aria-label="Category" value={s.category} onChange={(e) => set({ category: e.target.value })} placeholder="All categories" options={(ref.data?.categories ?? []).map((x) => ({ value: x.code, label: x.name }))} />
          <Select aria-label="State" value={s.state} onChange={(e) => set({ state: e.target.value })} placeholder="All states" options={(ref.data?.states ?? []).map((x) => ({ value: x.code, label: x.name }))} />
        </div>
        <DataTable loading={q.isFetching} error={q.error} rows={q.data?.items as never[]} rowKey={(r: SeatRow) => r.id} sort={s.sort} onSort={(v) => set({ sort: v })}
          empty={<EmptyState title="No published seat matrix yet" body="Seat matrices are imported from official publications and shown with their version and effective date." />}
          columns={[
            { key: "college", header: "College", render: (r: SeatRow) => <Link className="font-semibold hover:text-royal-700" to={`/colleges/${r.college.slug}`}>{r.college.name}</Link> },
            { key: "year", header: "Year", sortable: true }, { key: "round", header: "Round" },
            { key: "matrix_version", header: "Version", sortable: true, render: (r: SeatRow) => `v${r.matrix_version}${r.effective_date ? ` · ${r.effective_date}` : ""}` },
            { key: "quota_code", header: "Quota" }, { key: "category_code", header: "Category" },
            { key: "seats", header: "Seats", sortable: true, render: (r: SeatRow) => <b>{num(r.seats)}</b> },
            { key: "change_type", header: "Change", render: (r: SeatRow) => <Badge tone={r.change_type === "added" ? "green" : r.change_type === "withdrawn" ? "red" : "neutral"}>{r.change_type}</Badge> },
            { key: "source", header: "Source", hideOnMobile: true, render: (r: SeatRow) => <SourceNote source={r.source} /> },
          ]} />
        {q.data && <Pagination page={q.data.page} pages={q.data.pages} total={q.data.total} pageSize={q.data.page_size} onPage={(p) => set({ page: String(p) }, false)} onPageSize={(n) => set({ page_size: String(n) })} />}
      </Card>
    </div>
  );
}

export function SeatMatrixPage() {
  return (
    <div className="container-x py-10">
      <Seo title="MBBS Seat Matrix – Versioned Official Seat Positions" path="/seat-matrix" description="Round-wise and version-wise MBBS seat matrix by quota and category, with effective dates, added/withdrawn seats and official source documents."
        breadcrumbs={[{ name: "Home", path: "/" }, { name: "Seat matrix", path: "/seat-matrix" }]} />
      <PageHeader title="Seat matrix" subtitle="Shows exactly which published version you are looking at, and when it took effect. We never claim live availability." crumbs={[{ label: "Home", to: "/" }, { label: "Seat matrix" }]} />
      <SeatMatrixExplorer />
    </div>
  );
}

// ---------------------------------------------------------------- compare ----
export function CompareTool() {
  const [sp, setSp] = useSearchParams();
  const ids = (sp.get("ids") ?? "").split(",").filter(Boolean);
  const [search, setSearch] = useState("");
  const toast = useErrorToast();
  const found = useQuery({ ...Q.colleges({ q: search, page_size: "8" }), enabled: search.length > 2 });
  const cmp = useQuery({ queryKey: ["compare", ids.join(",")], queryFn: () => api<{ colleges: import("@/lib/queries").CollegeDetail[] }>("/public/compare", { query: { ids: ids.join(",") } }), enabled: ids.length > 0, retry: false });
  const setIds = (n: string[]) => { const p = new URLSearchParams(sp); if (n.length) p.set("ids", n.join(",")); else p.delete("ids"); setSp(p); };
  const add = (id: number) => { if (ids.length >= 10) return toast(new Error("You can compare up to 10 colleges.")); if (!ids.includes(String(id))) setIds([...ids, String(id)]); setSearch(""); };
  const rows = cmp.data?.colleges ?? [];
  const latestFee = (c: import("@/lib/queries").CollegeDetail) => c.fees[0];
  const latestCut = (c: import("@/lib/queries").CollegeDetail) => {
    const t = c.cutoff_trends.find((x) => x.quota_code === "AIQ" && x.category_code === "GEN") ?? c.cutoff_trends[0];
    const p = t?.points[t.points.length - 1];
    return p ? `${num(p.closing_rank)} (${p.year} ${p.round}, ${t.quota_code}/${t.category_code})` : "—";
  };
  const attrs: [string, (c: import("@/lib/queries").CollegeDetail) => string][] = [
    ["Type", (c) => INSTITUTION_TYPES[c.college.institution_type] ?? c.college.institution_type],
    ["Location", (c) => `${c.college.city ?? ""}${c.college.city ? ", " : ""}${c.college.state_name ?? c.college.state_code}`],
    ["Established", (c) => String(c.college.established_year ?? "—")],
    ["MBBS intake", (c) => { const i = c.intake.find((x) => x.course_code === "MBBS"); return i ? `${num(i.intake)} (${i.year})` : "—"; }],
    ["Latest closing rank", latestCut],
    ["Tuition / year", (c) => latestFee(c) ? `${rupees(latestFee(c).tuition_per_year)} (${latestFee(c).year})` : "—"],
    ["Hostel / year", (c) => latestFee(c) ? rupees(latestFee(c).hostel_per_year) : "—"],
    ["Hospital beds", (c) => num(c.college.hospital_beds as number | null)],
    ["Bond", (c) => (c.college.bond_years ? `${c.college.bond_years} yrs${c.college.bond_penalty_inr ? `, ₹${num(c.college.bond_penalty_inr as number)}` : ""}` : "None recorded")],
    ["Recognition", (c) => String(c.college.recognition_status ?? "—")],
    ["Verification", (c) => c.college.verification_status],
  ];
  return (
    <div className="space-y-4">
      <Card className="card-pad">
        <Input label="Add a college" placeholder="Type at least 3 letters…" value={search} onChange={(e) => setSearch(e.target.value)} />
        {found.data && search.length > 2 && (
          <ul className="mt-2 divide-y divide-ink-100 rounded-xl border border-ink-200">
            {found.data.items.map((c) => <li key={c.id}><button className="w-full px-3 py-2 text-left text-sm hover:bg-ink-50" onClick={() => add(c.id)}>{c.name} <span className="text-ink-400">· {c.state_code}</span></button></li>)}
            {!found.data.items.length && <li className="px-3 py-2 text-sm text-ink-500">No published colleges match.</li>}
          </ul>
        )}
      </Card>
      {cmp.error && <ErrorState error={cmp.error} />}
      {!ids.length && <Card><EmptyState icon={<GitCompare className="h-6 w-6" />} title="Pick colleges to compare" body="Fees, cutoffs, intake, bonds and recognition — side by side, each with its year." /></Card>}
      {cmp.isLoading && <Card><SkeletonRows /></Card>}
      {!!rows.length && (
        <Card className="scrollbar-thin overflow-x-auto">
          <table className="w-full min-w-[720px] text-sm">
            <thead><tr><th className="w-44 px-4 py-3" />{rows.map((c) => (
              <th key={c.college.id} className="px-4 py-3 text-left align-top"><Link to={`/colleges/${c.college.slug}`} className="font-display font-bold hover:text-royal-700">{c.college.name}</Link>
                <button className="ml-2 text-xs text-rose-600" onClick={() => setIds(ids.filter((x) => x !== String(c.college.id)))}>Remove</button></th>))}</tr></thead>
            <tbody className="divide-y divide-ink-100">{attrs.map(([label, fn]) => <tr key={label}><th scope="row" className="px-4 py-3 text-left font-medium text-ink-500">{label}</th>{rows.map((c) => <td key={c.college.id} className="px-4 py-3">{fn(c)}</td>)}</tr>)}</tbody>
          </table>
          <p className="p-4 text-xs text-ink-500">Values are year-specific; historical fees are labelled with their year.</p>
        </Card>
      )}
    </div>
  );
}

export function ComparePage() {
  return (
    <div className="container-x py-10">
      <Seo title="Compare Medical Colleges – Fees, Cutoffs, Intake & Bond" path="/compare" description="Compare up to 10 medical colleges side by side: closing ranks, intake, year-specific fees, hostel, bond conditions, hospital beds and recognition."
        breadcrumbs={[{ name: "Home", path: "/" }, { name: "Compare colleges", path: "/compare" }]} />
      <PageHeader title="Compare colleges" crumbs={[{ label: "Home", to: "/" }, { label: "Compare" }]} />
      <CompareTool />
    </div>
  );
}

export function useGoLogin() {
  const nav = useNavigate();
  const { user } = useAuth();
  return useMemo(() => (next: string) => { if (!user) nav(`/login?next=${encodeURIComponent(next)}`); return !!user; }, [user, nav]);
}

export { LineChart };
