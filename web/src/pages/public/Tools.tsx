import { useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { BarChart3, Calculator, GitCompare, Info, Scale, Table2 } from "lucide-react";
import { api, type Page } from "@/lib/api";
import { Q } from "@/lib/queries";
import { useAuth } from "@/lib/auth";
import { Seo } from "@/lib/seo";
import { CLASS_STYLE, INSTITUTION_TYPES, cx, num, pct, rupees } from "@/lib/format";
import { Badge, Button, Card, CardHeader, Input, PageHeader, Select, SourceNote, Stat } from "@/components/ui/core";
import { Alert, EmptyState, ErrorState, SkeletonRows, useErrorToast } from "@/components/ui/feedback";
import { DataTable, Pagination, useUrlState } from "@/components/ui/data";
import { LineChart, RangeBar } from "@/components/ui/charts";

// ---------------------------------------------------------------- rank predictor ----
type Prediction = {
  status: string; marks: number; target_year: number; expected_candidates: number | null; point_estimate?: number; range_low?: number; range_high?: number;
  confidence?: string; percentile_range?: [number, number]; percentile_note?: string; explanation?: string; disclaimer: string; assumptions: string[]; limitations: string[];
  years_used?: number[]; per_year?: { year: number; covered: boolean; historical_rank?: number; scaled_rank?: number; appeared?: number | null; reason?: string }[];
  model: { version: string; dataset_version: string; evaluation: { mape?: number; range_coverage?: number; by_band?: Record<string, { n: number; mape: number }> } | null };
  data_availability: { years_with_marks_rank_data: number[]; years_with_candidate_counts: number[] };
  category_rank?: { status: string; point_estimate?: number; range_low?: number; range_high?: number };
};

export function RankPredictorTool({ embedded }: { embedded?: boolean }) {
  const ref = useQuery(Q.reference());
  const [marks, setMarks] = useState("");
  const [exam, setExam] = useState("NEET_UG");
  const [category, setCategory] = useState("");
  const [expected, setExpected] = useState("");
  const [err, setErr] = useState<string>();
  const m = useMutation({ mutationFn: (b: Record<string, unknown>) => api<Prediction>("/public/rank/predict", { body: b }) });
  const exams = ref.data?.exams.filter((e) => e.rank_basis !== "percentile") ?? [];
  const maxMarks = ref.data?.exams.find((e) => e.code === exam)?.max_marks ?? 720;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const v = Number(marks);
    if (marks === "" || Number.isNaN(v) || v < -180 || v > maxMarks) return setErr(`Enter marks between -180 and ${maxMarks}.`);
    setErr(undefined);
    m.mutate({ marks: v, exam_code: exam, category_code: category || undefined, expected_candidates: expected ? Number(expected) : undefined });
  };
  const r = m.data;
  return (
    <div className="grid gap-6 lg:grid-cols-[380px_1fr]">
      <Card className="card-pad h-fit">
        <form onSubmit={submit} className="space-y-4" noValidate>
          <Select label="Exam" value={exam} onChange={(e) => setExam(e.target.value)} options={exams.map((e) => ({ value: e.code, label: e.name }))} />
          <Input label="Your marks" type="number" inputMode="decimal" required value={marks} onChange={(e) => setMarks(e.target.value)} error={err} placeholder={`e.g. 612 out of ${maxMarks}`} />
          <Select label="Category (optional)" value={category} onChange={(e) => setCategory(e.target.value)} placeholder="Not specified"
            options={(ref.data?.categories ?? []).map((c) => ({ value: c.code, label: c.name }))} />
          <Input label="Expected candidates (optional)" type="number" value={expected} onChange={(e) => setExpected(e.target.value)} hint="Leave blank to use the latest published appeared count." />
          <Button type="submit" className="w-full" loading={m.isPending} icon={<Calculator className="h-4 w-4" />}>Estimate my rank range</Button>
          <p className="text-xs text-ink-500">Statistical estimate from published results. Not an official rank.</p>
        </form>
      </Card>
      <div className="space-y-4">
        {m.error && <ErrorState error={m.error} />}
        {!r && !m.error && (
          <Card className="card-pad"><EmptyState icon={<BarChart3 className="h-6 w-6" />} title="Enter your marks to see an AIR range"
            body="We compare your score with every year of published marks-vs-rank data we hold, normalise for the number of candidates and show a range with a confidence level." /></Card>
        )}
        {r && r.status !== "ok" && (
          <Alert tone="warn" title="We can't estimate this yet">{r.explanation}
            <span className="mt-2 block text-xs">Years with data: {r.data_availability.years_with_marks_rank_data.join(", ") || "none published yet"}.</span></Alert>
        )}
        {r && r.status === "ok" && (
          <>
            <Card className="overflow-hidden">
              <div className="hero-bg p-6 text-white">
                <p className="text-sm text-royal-200">Estimated All India Rank range · {r.target_year}</p>
                <p className="mt-1 font-display text-4xl font-extrabold">{num(r.range_low)} – {num(r.range_high)}</p>
                <p className="mt-1 text-sm text-royal-100">Most likely around <b className="text-saffron-300">{num(r.point_estimate)}</b> · confidence <b className="capitalize">{r.confidence}</b></p>
                <RangeBar low={r.range_low!} high={r.range_high!} point={r.point_estimate!} max={r.expected_candidates ?? r.range_high! * 4} />
              </div>
              <div className="grid gap-4 p-5 sm:grid-cols-3">
                <div><p className="text-xs text-ink-500">Approx. percentile</p><p className="font-bold">{r.percentile_range ? `${r.percentile_range[0].toFixed(2)} – ${r.percentile_range[1].toFixed(2)}` : "—"}</p></div>
                <div><p className="text-xs text-ink-500">Years used</p><p className="font-bold">{r.years_used?.join(", ")}</p></div>
                <div><p className="text-xs text-ink-500">Model accuracy (held-out years)</p><p className="font-bold">{r.model.evaluation?.mape != null ? `±${pct(r.model.evaluation.mape)} avg error` : "not evaluated"}</p></div>
              </div>
              {r.category_rank?.status === "ok" && <p className="px-5 pb-4 text-sm">Category rank estimate: <b>{num(r.category_rank.range_low)} – {num(r.category_rank.range_high)}</b></p>}
            </Card>
            <Card>
              <CardHeader title="How this was calculated" subtitle={r.explanation} icon={<Info className="h-4 w-4" />} />
              <DataTable rowKey={(x: { year: number }) => x.year} rows={r.per_year ?? []} columns={[
                { key: "year", header: "Year" },
                { key: "historical_rank", header: "Rank at your score", render: (x: { historical_rank?: number; covered: boolean; reason?: string }) => x.covered ? num(x.historical_rank) : <span className="text-ink-400">{x.reason}</span> },
                { key: "appeared", header: "Appeared", render: (x: { appeared?: number | null }) => num(x.appeared) },
                { key: "scaled_rank", header: `Scaled to ${r.target_year}`, render: (x: { scaled_rank?: number }) => num(x.scaled_rank) },
              ]} />
              <div className="space-y-1 border-t border-ink-100 p-4 text-xs text-ink-500">
                {r.assumptions.map((a) => <p key={a}>Assumption: {a}</p>)}
                {r.limitations.map((a) => <p key={a}>Limitation: {a}</p>)}
                <p>Model {r.model.version} · dataset {r.model.dataset_version}. {r.disclaimer}</p>
              </div>
            </Card>
            {!embedded && <div className="flex flex-wrap gap-2"><Link to={`/admission-analysis?rank=${r.point_estimate}`} className="link">See colleges for this rank →</Link></div>}
          </>
        )}
      </div>
    </div>
  );
}

export function RankPredictorPage() {
  const model = useQuery(Q.rankModel());
  return (
    <div className="container-x py-10">
      <Seo title="NEET Rank Predictor 2026 – Marks vs Rank with Confidence Range" path="/rank-predictor"
        description="Estimate your NEET All India Rank range from marks using published historical marks-vs-rank data, normalised for candidate count, with transparent assumptions."
        breadcrumbs={[{ name: "Home", path: "/" }, { name: "NEET Rank Predictor", path: "/rank-predictor" }]}
        jsonLd={{ "@context": "https://schema.org", "@type": "WebApplication", name: "PraveshIQ NEET Rank Predictor", applicationCategory: "EducationalApplication", operatingSystem: "Web" }} />
      <PageHeader title="NEET Rank Predictor" subtitle="A transparent statistical estimate — shown as a range, never as false precision." crumbs={[{ label: "Home", to: "/" }, { label: "Rank predictor" }]} />
      <RankPredictorTool />
      <Card className="card-pad mt-8">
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
  history: { year: number; round: string; closing_rank: number | null }[]; fees: { year: number; estimated_annual_total: number | null; is_current: boolean } | null;
  reasons: string[]; concerns: string[]; within_budget: boolean | null;
};
export type Analysis = { status: string; message?: string; options: AnalysisOption[]; summary?: Record<string, number>; rules: { status: string; message: string; description: string }[];
  disclaimer?: string; data_years?: [number, number]; truncated?: boolean; upgrade_note?: string | null; rank_used?: number; rank_is_estimate?: boolean };

export function AnalysisResults({ data }: { data: Analysis }) {
  const [filter, setFilter] = useState("all");
  if (data.status !== "ok") return <Alert tone="warn">{data.message}</Alert>;
  const opts = data.options.filter((o) => filter === "all" || o.classification === filter);
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {(["strong_match", "competitive", "aspirational", "eligibility_concern"] as const).map((k) => (
          <button key={k} onClick={() => setFilter(filter === k ? "all" : k)} className={cx("card card-pad text-left transition hover:shadow-lift", filter === k && "ring-2 ring-royal-500")}>
            <span className={cx("inline-flex rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ring-inset", CLASS_STYLE[k])}>{k.replace("_", " ")}</span>
            <p className="mt-2 font-display text-2xl font-extrabold">{data.summary?.[k] ?? 0}</p>
          </button>
        ))}
      </div>
      {data.rules.some((r) => r.status === "fail") && (
        <Alert tone="error" title="Eligibility rule not met">{data.rules.filter((r) => r.status === "fail").map((r) => <p key={r.message}>{r.message}</p>)}</Alert>
      )}
      {data.upgrade_note && <Alert tone="info">{data.upgrade_note} <Link to="/pricing" className="link">Compare plans</Link></Alert>}
      <div className="space-y-3">
        {opts.map((o) => (
          <Card key={`${o.college.id}-${o.quota_code}-${o.authority_code}`} className="card-pad">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <Link to={`/colleges/${o.college.slug}`} className="font-display text-base font-bold hover:text-royal-700">{o.college.name}</Link>
                <p className="text-sm text-ink-500">{o.college.city ? `${o.college.city}, ` : ""}{o.college.state_code} · {INSTITUTION_TYPES[o.college.institution_type] ?? o.college.institution_type} · {o.authority_code} · {o.quota_code} · {o.category_code}
                  {o.college.is_sponsored && <Badge tone="gold" className="ml-2">Sponsored</Badge>}</p>
              </div>
              <span className={cx("rounded-full px-3 py-1 text-xs font-bold ring-1 ring-inset", CLASS_STYLE[o.classification])}>{o.classification_label}</span>
            </div>
            <ul className="mt-3 space-y-1 text-sm text-ink-600">{o.reasons.map((r) => <li key={r}>• {r}</li>)}{o.concerns.map((c) => <li key={c} className="text-amber-700">⚠ {c}</li>)}</ul>
            {o.fees?.estimated_annual_total && <p className="mt-2 text-xs text-ink-500">Estimated annual cost {rupees(o.fees.estimated_annual_total)} ({o.fees.year}{o.fees.is_current ? "" : ", historical"})</p>}
          </Card>
        ))}
        {!opts.length && <Card><EmptyState title="No options in this group" body="Try another classification or widen your preferences." /></Card>}
      </div>
      <p className="text-xs text-ink-500">{data.disclaimer} Data years {data.data_years?.join("–")}.</p>
    </div>
  );
}

export function AnalysisForm({ onSubmit, loading, initial }: { onSubmit: (b: Record<string, unknown>) => void; loading: boolean; initial?: Record<string, string> }) {
  const ref = useQuery(Q.reference());
  const [f, setF] = useState<Record<string, string>>({ rank: "", category_code: "GEN", domicile_state: "", course_code: "MBBS", institution_preference: "any", budget_per_year_inr: "", ...initial });
  const set = (k: string) => (e: { target: { value: string } }) => setF((s) => ({ ...s, [k]: e.target.value }));
  const [err, setErr] = useState<string>();
  return (
    <form className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" noValidate onSubmit={(e) => {
      e.preventDefault();
      if (!f.rank || Number(f.rank) < 1) return setErr("Enter your AIR (or estimate it with the rank predictor).");
      setErr(undefined);
      onSubmit({ ...f, rank: Number(f.rank), budget_per_year_inr: f.budget_per_year_inr ? Number(f.budget_per_year_inr) : undefined, domicile_state: f.domicile_state || undefined });
    }}>
      <Input label="All India Rank" type="number" required value={f.rank} onChange={set("rank")} error={err} />
      <Select label="Category" value={f.category_code} onChange={set("category_code")} options={(ref.data?.categories ?? []).filter((c) => !c.is_pwd).map((c) => ({ value: c.code, label: c.name }))} />
      <Select label="Domicile state" value={f.domicile_state} onChange={set("domicile_state")} placeholder="Select state" options={(ref.data?.states ?? []).map((s) => ({ value: s.code, label: s.name }))} />
      <Select label="Course" value={f.course_code} onChange={set("course_code")} options={(ref.data?.courses ?? []).filter((c) => c.level === "UG").map((c) => ({ value: c.code, label: c.name }))} />
      <Select label="College type" value={f.institution_preference} onChange={set("institution_preference")} options={[{ value: "any", label: "Government & private" }, { value: "government", label: "Government only" }, { value: "private", label: "Private / deemed only" }]} />
      <Input label="Budget per year (₹, optional)" type="number" value={f.budget_per_year_inr} onChange={set("budget_per_year_inr")} />
      <div className="sm:col-span-2 lg:col-span-3"><Button type="submit" loading={loading} icon={<Scale className="h-4 w-4" />}>Analyse colleges</Button></div>
    </form>
  );
}

export function AdmissionAnalysisPage() {
  const [sp] = useSearchParams();
  const m = useMutation({ mutationFn: (b: Record<string, unknown>) => api<Analysis>("/public/eligibility/analyse", { body: b }) });
  return (
    <div className="container-x py-10">
      <Seo title="NEET Admission Analysis – Which Colleges Match My Rank?" path="/admission-analysis"
        description="Compare your NEET rank with published round-wise closing ranks by quota and category. See strong, competitive and aspirational options with reasons and fees."
        breadcrumbs={[{ name: "Home", path: "/" }, { name: "Admission analysis", path: "/admission-analysis" }]} />
      <PageHeader title="Admission analysis" subtitle="Historical comparison against published closing ranks — with the reason for every classification." crumbs={[{ label: "Home", to: "/" }, { label: "Admission analysis" }]} />
      <Card className="card-pad"><AnalysisForm onSubmit={(b) => m.mutate(b)} loading={m.isPending} initial={{ rank: sp.get("rank") ?? "" }} /></Card>
      <div className="mt-6">{m.error ? <ErrorState error={m.error} /> : m.data ? <AnalysisResults data={m.data} /> : null}</div>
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
  const q = useQuery({ queryKey: ["cutoffs", s], queryFn: () => api<Page<CutoffRow> & { years_available: number[]; plan_years_limit: number }>("/public/cutoffs", { query: s }), placeholderData: (p) => p });
  return (
    <Card>
      <div className="grid gap-3 border-b border-ink-100 p-4 sm:grid-cols-2 lg:grid-cols-6">
        <Input aria-label="Search college" placeholder="Search college" value={s.q} onChange={(e) => set({ q: e.target.value })} className="lg:col-span-2" />
        <Select aria-label="Year" value={s.year} onChange={(e) => set({ year: e.target.value })} placeholder="All years" options={(q.data?.years_available ?? []).map((y) => ({ value: String(y), label: String(y) }))} />
        <Select aria-label="Quota" value={s.quota} onChange={(e) => set({ quota: e.target.value })} placeholder="All quotas" options={(ref.data?.quotas ?? []).map((x) => ({ value: x.code, label: x.name }))} />
        <Select aria-label="Category" value={s.category} onChange={(e) => set({ category: e.target.value })} placeholder="All categories" options={(ref.data?.categories ?? []).map((x) => ({ value: x.code, label: x.name }))} />
        <Select aria-label="Round" value={s.round} onChange={(e) => set({ round: e.target.value })} placeholder="All rounds" options={["R1", "R2", "R3", "MOPUP", "STRAY", "FINAL"].map((x) => ({ value: x, label: x }))} />
        <Select aria-label="State" value={s.state} onChange={(e) => set({ state: e.target.value })} placeholder="All states" options={(ref.data?.states ?? []).map((x) => ({ value: x.code, label: x.name }))} />
        <Select aria-label="Course" value={s.course} onChange={(e) => set({ course: e.target.value })} options={(ref.data?.courses ?? []).map((x) => ({ value: x.code, label: x.name }))} />
        <Select aria-label="College type" value={s.type} onChange={(e) => set({ type: e.target.value })} placeholder="All types" options={Object.entries(INSTITUTION_TYPES).map(([v, l]) => ({ value: v, label: l }))} />
        <Input aria-label="Closing rank from" type="number" placeholder="Closing rank ≥" value={s.rank_min} onChange={(e) => set({ rank_min: e.target.value })} />
        <Input aria-label="Closing rank up to" type="number" placeholder="Closing rank ≤" value={s.rank_max} onChange={(e) => set({ rank_max: e.target.value })} />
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
