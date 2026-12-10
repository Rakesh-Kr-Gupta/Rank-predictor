import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, CalendarClock, CheckCircle2, Circle, FileCheck2, GraduationCap, Heart, ListChecks, Plus, Scale, Sparkles, Target, Trash2 } from "lucide-react";
import { api, type Page } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Q } from "@/lib/queries";
import { Seo } from "@/lib/seo";
import { dateTime, humanize, isStateCategory, num, rupees, stateCategories } from "@/lib/format";
import { Badge, Button, ButtonLink, Card, CardHeader, Checkbox, Input, PageHeader, Select, StatusBadge, Textarea } from "@/components/ui/core";
import { Alert, EmptyState, ErrorState, PageLoader, useErrorToast, useToast } from "@/components/ui/feedback";
import { DataTable, Pagination, useUrlState } from "@/components/ui/data";
import { Meter } from "@/components/ui/charts";
import { AnalysisForm, AnalysisResults, CompareTool, CutoffExplorer, RankPredictorTool, SeatMatrixExplorer, type Analysis } from "@/pages/public/Tools";
import { CollegeFinder, CollegeDetailView } from "@/pages/public/Colleges";

const NoIndex = ({ title }: { title: string }) => <Seo title={title} path="/app" description="PraveshIQ student dashboard" noindex />;

type Dash = {
  profile_completion: { percent: number; missing: string[] }; exam: { exam: string; year: number | null; marks: number | null; air: number | null; result_verified: boolean };
  last_rank_estimate: { range_low?: number; range_high?: number; status: string } | null; saved_colleges: number; documents: Record<string, number>;
  counselling: { id: number; authority: string; year: number; stage_label: string; progress: number; next_actions: string[] }[];
  upcoming_deadlines: { title: string; ends_at: string; authority: string }[]; tasks: { id: number; title: string; due_at: string | null; source: string }[];
  unread_notifications: number; recommended_actions: { label: string; link: string; why: string }[]; eligible_routes: { quota: string; options: number }[];
  entitlements: { plan_codes: string[]; tier: number };
};

export function DashboardPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["dashboard"], queryFn: () => api<Dash>("/me/dashboard") });
  const toggle = useMutation({ mutationFn: (id: number) => api(`/me/tasks/${id}`, { method: "PATCH", body: { status: "done" } }), onSuccess: () => qc.invalidateQueries({ queryKey: ["dashboard"] }) });
  if (q.isLoading) return <PageLoader />;
  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data!;
  const docsTotal = Object.values(d.documents).reduce((a, b) => a + b, 0);

  return (
    <div className="space-y-8 animate-fade-up">
      <NoIndex title="Dashboard" />

      {/* Hero Welcome Banner */}
      <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-ink-950 via-royal-950 to-indigo-950 p-6 sm:p-8 text-white shadow-lift border border-ink-800">
        <div className="absolute -right-16 -top-16 h-72 w-72 rounded-full bg-royal-500/20 blur-3xl pointer-events-none" />
        <div className="relative z-10 flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="max-w-2xl space-y-2">
            <div className="inline-flex items-center gap-2 rounded-full bg-royal-500/20 border border-royal-400/30 px-3 py-1 text-xs font-semibold text-royal-200">
              <Sparkles className="h-3.5 w-3.5 text-saffron-400" /> {d.exam.exam ?? "NEET UG"} admission journey{d.exam.year ? ` · ${d.exam.year}` : ""}
            </div>
            <h1 className="font-display text-2xl sm:text-3xl font-extrabold tracking-tight text-white">
              Welcome back, {user?.full_name.split(" ")[0]} 👋
            </h1>
            <p className="text-sm sm:text-base text-ink-300">
              Track your real-time counselling schedule, official round cutoffs, and AI-predicted government college matches.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <ButtonLink
              to="/app/mentor"
              icon={<Sparkles className="h-4 w-4" />}
              className="shadow-glow hover:scale-[1.02] transition-transform"
            >
              Ask AI Mentor
            </ButtonLink>
            <ButtonLink
              to="/app/rank-predictor"
              variant="secondary"
              className="bg-white/10 text-white border-white/20 hover:bg-white/20 backdrop-blur-md"
            >
              Rank Predictor
            </ButtonLink>
          </div>
        </div>
      </div>

      {/* Heavy Metric Stat Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {/* Profile Completion */}
        <div className="group relative overflow-hidden rounded-2xl border border-ink-100 bg-white p-5 shadow-sm transition-all duration-150 hover:border-royal-400 hover:shadow-card">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-ink-500">Profile Readiness</span>
            <div className="grid h-10 w-10 place-items-center rounded-xl bg-gradient-to-br from-royal-500 to-indigo-600 text-white shadow-sm">
              <Target className="h-5 w-5" />
            </div>
          </div>
          <p className="mt-3 font-display text-3xl font-extrabold text-ink-950">{d.profile_completion.percent}%</p>
          <div className="mt-2 flex items-center justify-between text-xs text-ink-500">
            <span>{d.profile_completion.missing.length ? `${d.profile_completion.missing.length} fields remaining` : "Profile complete"}</span>
            <Link to="/app/profile" className="font-semibold text-royal-600 hover:text-royal-700">Edit →</Link>
          </div>
        </div>

        {/* Exam Score / Rank */}
        <div className="group relative overflow-hidden rounded-2xl border border-ink-100 bg-white p-5 shadow-sm transition-all duration-150 hover:border-saffron-400 hover:shadow-card">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-ink-500">Exam AIR / Score</span>
            <div className="grid h-10 w-10 place-items-center rounded-xl bg-gradient-to-br from-saffron-500 to-amber-600 text-white shadow-sm">
              <GraduationCap className="h-5 w-5" />
            </div>
          </div>
          <p className="mt-3 font-display text-3xl font-extrabold text-ink-950">
            {d.exam.air ? `AIR ${num(d.exam.air)}` : d.exam.marks != null ? `${d.exam.marks} marks` : "Not added"}
          </p>
          <p className="mt-2 text-xs text-ink-500">
            {d.exam.air
              ? (d.exam.result_verified ? "Verified from scorecard" : "Self-reported")
              : d.last_rank_estimate?.range_low
                ? `Estimate: ${num(d.last_rank_estimate.range_low)}–${num(d.last_rank_estimate.range_high)}`
                : "Add score to predict colleges"}
          </p>
        </div>

        {/* Saved Colleges */}
        <div className="group relative overflow-hidden rounded-2xl border border-ink-100 bg-white p-5 shadow-sm transition-all duration-150 hover:border-rose-400 hover:shadow-card">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-ink-500">Saved Colleges</span>
            <div className="grid h-10 w-10 place-items-center rounded-xl bg-gradient-to-br from-rose-500 to-red-600 text-white shadow-sm">
              <Heart className="h-5 w-5" />
            </div>
          </div>
          <p className="mt-3 font-display text-3xl font-extrabold text-ink-950">{d.saved_colleges}</p>
          <div className="mt-2 flex items-center justify-between text-xs text-ink-500">
            <span>Target preference list</span>
            <Link to="/app/saved" className="font-semibold text-royal-600 hover:text-royal-700">View →</Link>
          </div>
        </div>

        {/* Documents */}
        <div className="group relative overflow-hidden rounded-2xl border border-ink-100 bg-white p-5 shadow-sm transition-all duration-150 hover:border-emerald-400 hover:shadow-card">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-ink-500">Documents</span>
            <div className="grid h-10 w-10 place-items-center rounded-xl bg-gradient-to-br from-emerald-500 to-teal-600 text-white shadow-sm">
              <FileCheck2 className="h-5 w-5" />
            </div>
          </div>
          <p className="mt-3 font-display text-3xl font-extrabold text-ink-950">{docsTotal}</p>
          <p className="mt-2 text-xs text-emerald-600 font-medium">
            {d.documents.verified ? `${d.documents.verified} verified & counselling ready` : "Ready for verification"}
          </p>
        </div>
      </div>

      {/* Main Content Grid */}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2 rounded-2xl border border-ink-100 shadow-sm overflow-hidden">
          <CardHeader title="Recommended Next Steps" subtitle="Actionable items tailored to your admission status" icon={<ListChecks className="h-4 w-4" />} />
          <ul className="divide-y divide-ink-100">
            {d.recommended_actions.map((a) => (
              <li key={a.label}>
                <Link to={a.link} className="flex items-center justify-between gap-3 px-5 py-4 hover:bg-ink-50 transition-colors">
                  <div>
                    <p className="font-semibold text-ink-900">{a.label}</p>
                    <p className="text-sm text-ink-500">{a.why}</p>
                  </div>
                  <div className="grid h-8 w-8 place-items-center rounded-full bg-royal-50 text-royal-600 font-bold">→</div>
                </Link>
              </li>
            ))}
            {!d.recommended_actions.length && <li className="px-5 py-6 text-sm text-ink-500">You're all caught up with your recommended actions.</li>}
          </ul>
        </Card>

        <Card className="rounded-2xl border border-ink-100 shadow-sm overflow-hidden">
          <CardHeader title="Upcoming Deadlines" subtitle="Verified official dates only" icon={<CalendarClock className="h-4 w-4" />} />
          <ul className="divide-y divide-ink-100">
            {d.upcoming_deadlines.map((x) => (
              <li key={x.title + x.ends_at} className="px-5 py-3.5">
                <p className="text-sm font-semibold text-ink-900">{x.title}</p>
                <p className="text-xs text-ink-500 mt-0.5">{x.authority} · {dateTime(x.ends_at)}</p>
              </li>
            ))}
            {!d.upcoming_deadlines.length && (
              <li className="px-5 py-6 text-sm text-ink-500">
                No verified deadlines in the next 30 days{d.counselling.length ? "" : " — start a counselling tracker to get alerts"}.
              </li>
            )}
          </ul>
        </Card>

        <Card className="lg:col-span-2 rounded-2xl border border-ink-100 shadow-sm overflow-hidden">
          <CardHeader title="Counselling Progress" subtitle="Multi-round seat allotment tracking" action={<ButtonLink size="sm" variant="secondary" to="/app/counselling">Open tracker</ButtonLink>} />
          <div className="space-y-5 p-5">
            {d.counselling.map((c) => (
              <div key={c.id}>
                <Meter label={`${c.authority} ${c.year} · ${c.stage_label}`} value={c.progress} />
                {c.next_actions[0] && <p className="mt-1.5 text-xs text-ink-500">Next: {c.next_actions[0]}</p>}
              </div>
            ))}
            {!d.counselling.length && (
              <EmptyState title="No counselling tracker yet" action={<ButtonLink size="sm" to="/app/counselling">Start tracking</ButtonLink>} />
            )}
          </div>
        </Card>

        <Card className="rounded-2xl border border-ink-100 shadow-sm overflow-hidden">
          <CardHeader title="My Tasks" subtitle="Counselling & document reminders" />
          <ul className="divide-y divide-ink-100">
            {d.tasks.map((t) => (
              <li key={t.id} className="flex items-start gap-3 px-5 py-3.5">
                <button aria-label="Mark done" onClick={() => toggle.mutate(t.id)} className="mt-0.5 text-ink-400 hover:text-emerald-600 transition-colors">
                  <Circle className="h-5 w-5" />
                </button>
                <div>
                  <p className="text-sm font-medium text-ink-900">{t.title}</p>
                  <p className="text-xs text-ink-500 mt-0.5">{t.due_at ? dateTime(t.due_at) : "No due date"} · {t.source}</p>
                </div>
              </li>
            ))}
            {!d.tasks.length && <li className="px-5 py-6 text-sm text-ink-500">No open tasks right now.</li>}
          </ul>
        </Card>

        {!!d.eligible_routes.length && (
          <Card className="lg:col-span-3 rounded-2xl border border-ink-100 shadow-sm overflow-hidden">
            <CardHeader title="Admission Routes with Strong or Competitive Options" subtitle="Historical matching based on your score profile" />
            <div className="flex flex-wrap gap-3 p-5">
              {d.eligible_routes.map((r) => (
                <Link key={r.quota} to="/app/analysis" className="rounded-xl border border-ink-200 bg-ink-50/50 px-4 py-3 hover:border-royal-300 hover:bg-white transition-all">
                  <p className="text-xs text-ink-500 font-semibold">{r.quota}</p>
                  <p className="text-lg font-bold text-royal-600">{r.options} options</p>
                </Link>
              ))}
            </div>
          </Card>
        )}
      </div>

      {d.entitlements.tier === 0 && (
        <Alert tone="info" title="You're on the Free plan">
          Detailed analysis, the choice-filling simulator and document AI are on paid plans.{" "}
          <Link to="/app/plans" className="link font-semibold">
            See plans & upgrade →
          </Link>
        </Alert>
      )}
    </div>
  );
}

type ProfileResp = { user: { full_name: string; email: string | null; phone: string | null; preferred_language: string }; profile: Record<string, unknown>; completion: { percent: number; missing: string[] } };

export function ProfilePage() {
  const ref = useQuery(Q.reference());
  const q = useQuery({ queryKey: ["profile"], queryFn: () => api<ProfileResp>("/me/profile") });
  const qc = useQueryClient();
  const toast = useToast();
  const err = useErrorToast();
  const [sp] = useSearchParams();
  const [f, setF] = useState<Record<string, unknown>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [dirty, setDirty] = useState(false);
  useEffect(() => { if (q.data) { setF({ full_name: q.data.user.full_name, preferred_language: q.data.user.preferred_language, ...q.data.profile }); setDirty(false); } }, [q.data]);
  useEffect(() => {
    const h = (e: BeforeUnloadEvent) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } };
    window.addEventListener("beforeunload", h);
    return () => window.removeEventListener("beforeunload", h);
  }, [dirty]);
  const save = useMutation({
    mutationFn: () => {
      const keys = ["full_name", "preferred_language", "date_of_birth", "gender", "nationality", "domicile_state", "category_code", "state_category_code", "is_pwd", "board", "class12_year", "class12_pcb_percent", "class12_overall_percent",
        "target_exam", "exam_year", "exam_roll_no", "marks", "air", "category_rank", "percentile", "preferred_courses", "preferred_states", "institution_preference", "budget_per_year_inr", "goals", "guardian_name", "guardian_phone"];
      const nums = new Set(["class12_year", "class12_pcb_percent", "class12_overall_percent", "exam_year", "marks", "air", "category_rank", "percentile", "budget_per_year_inr"]);
      const body: Record<string, unknown> = {};
      for (const k of keys) { let v = f[k]; if (v === "" || v === undefined) v = null; if (v != null && nums.has(k)) v = Number(v); body[k] = v; }
      return api<ProfileResp>("/me/profile", { method: "PUT", body });
    },
    onSuccess: () => { toast("success", "Profile saved"); setDirty(false); qc.invalidateQueries({ queryKey: ["profile"] }); qc.invalidateQueries({ queryKey: ["dashboard"] }); },
    onError: (e) => setErrors(err(e)),
  });
  if (q.isLoading) return <PageLoader />;
  if (q.error) return <ErrorState error={q.error} />;
  const set = (k: string) => (e: { target: { value: string } }) => { setF((s) => ({ ...s, [k]: e.target.value })); setDirty(true); };
  const v = (k: string) => (f[k] == null ? "" : String(f[k]));
  const multi = (k: string, val: string) => { const cur = (f[k] as string[]) ?? []; setF((s) => ({ ...s, [k]: cur.includes(val) ? cur.filter((x) => x !== val) : [...cur, val] })); setDirty(true); };
  return (
    <>
      <NoIndex title="My profile" />
      <PageHeader title="My profile" subtitle="Only what's needed for accurate eligibility and recommendations. You can update it any time." actions={<Button onClick={() => save.mutate()} loading={save.isPending} disabled={!dirty}>Save changes</Button>} />
      {sp.get("welcome") && <Alert tone="success" title="Welcome to PraveshIQ!">Add your exam details and preferences to unlock personalised analysis.</Alert>}
      <Card className="card-pad mt-4"><Meter label="Profile completion" value={q.data!.completion.percent} />{!!q.data!.completion.missing.length && <p className="mt-2 text-xs text-ink-500">Missing: {q.data!.completion.missing.map(humanize).join(", ")}</p>}</Card>
      <form className="mt-6 space-y-6" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Card><CardHeader title="Personal" />
          <div className="grid gap-4 p-5 sm:grid-cols-2 lg:grid-cols-3">
            <Input label="Full name" value={v("full_name")} onChange={set("full_name")} error={errors.full_name} required />
            <Input label="Date of birth" type="date" value={v("date_of_birth")} onChange={set("date_of_birth")} />
            <Select label="Gender" value={v("gender")} onChange={set("gender")} placeholder="Prefer not to say" options={[{ value: "female", label: "Female" }, { value: "male", label: "Male" }, { value: "other", label: "Other" }]} />
            <Select label="Nationality" value={v("nationality")} onChange={set("nationality")} options={[{ value: "indian", label: "Indian" }, { value: "oci", label: "OCI" }, { value: "pio", label: "PIO" }, { value: "foreign", label: "Foreign national" }]} />
            <Select label="Domicile state" value={v("domicile_state")} onChange={set("domicile_state")} placeholder="Select" options={(ref.data?.states ?? []).map((s) => ({ value: s.code, label: s.name }))} />
            <Select label="Category (central list)" value={v("category_code")} onChange={set("category_code")} placeholder="Select" options={(ref.data?.categories ?? []).filter((c) => !c.is_pwd && !isStateCategory(c.code)).map((c) => ({ value: c.code, label: c.name }))} />
            {stateCategories(ref.data?.categories, v("domicile_state")).length > 0 && (
              <Select label="State category (for state quota)" value={v("state_category_code")} onChange={set("state_category_code")} placeholder="Not applicable"
                options={stateCategories(ref.data?.categories, v("domicile_state")).map((c) => ({ value: c.code, label: c.name }))} />
            )}
            <Select label="Language" value={v("preferred_language")} onChange={set("preferred_language")} options={[{ value: "en", label: "English" }, { value: "hi", label: "हिन्दी" }]} />
            <div className="flex items-end"><Checkbox label="Person with benchmark disability (PwD)" checked={!!f.is_pwd} onChange={(x) => { setF((s) => ({ ...s, is_pwd: x })); setDirty(true); }} /></div>
          </div>
        </Card>
        <Card><CardHeader title="Academic & exam" />
          <div className="grid gap-4 p-5 sm:grid-cols-2 lg:grid-cols-3">
            <Input label="Class 12 board" value={v("board")} onChange={set("board")} />
            <Input label="Class 12 year" type="number" value={v("class12_year")} onChange={set("class12_year")} />
            <Input label="Class 12 PCB %" type="number" step="0.01" value={v("class12_pcb_percent")} onChange={set("class12_pcb_percent")} error={errors.class12_pcb_percent} />
            <Select label="Target exam" value={v("target_exam")} onChange={set("target_exam")} options={(ref.data?.exams ?? []).map((e) => ({ value: e.code, label: e.name }))} />
            <Input label="Exam year" type="number" value={v("exam_year")} onChange={set("exam_year")} />
            <Input label="Roll number (optional)" value={v("exam_roll_no")} onChange={set("exam_roll_no")} />
            <Input label="Marks" type="number" step="0.01" value={v("marks")} onChange={set("marks")} error={errors.marks} />
            <Input label="All India Rank" type="number" value={v("air")} onChange={set("air")} error={errors.air} hint={f.result_verified ? "Verified from your reviewed scorecard" : "Self-reported until your scorecard is verified"} />
            <Input label="Category rank" type="number" value={v("category_rank")} onChange={set("category_rank")} />
          </div>
        </Card>
        <Card><CardHeader title="Preferences" />
          <div className="space-y-4 p-5">
            <div><p className="label">Courses</p><div className="flex flex-wrap gap-2">{(ref.data?.courses ?? []).filter((c) => c.level === "UG").map((c) => (
              <button type="button" key={c.code} onClick={() => multi("preferred_courses", c.code)} className={`rounded-full border px-3 py-1 text-sm ${((f.preferred_courses as string[]) ?? []).includes(c.code) ? "border-royal-500 bg-royal-50 text-royal-700" : "border-ink-200"}`}>{c.name}</button>))}</div></div>
            <div><p className="label">Preferred states</p><div className="flex max-h-40 flex-wrap gap-2 overflow-y-auto">{(ref.data?.states ?? []).map((s) => (
              <button type="button" key={s.code} onClick={() => multi("preferred_states", s.code)} className={`rounded-full border px-3 py-1 text-sm ${((f.preferred_states as string[]) ?? []).includes(s.code) ? "border-royal-500 bg-royal-50 text-royal-700" : "border-ink-200"}`}>{s.name}</button>))}</div></div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Select label="College type" value={v("institution_preference")} onChange={set("institution_preference")} options={[{ value: "any", label: "Government & private" }, { value: "government", label: "Government only" }, { value: "private", label: "Private / deemed" }]} />
              <Input label="Budget per year (₹)" type="number" value={v("budget_per_year_inr")} onChange={set("budget_per_year_inr")} />
            </div>
            <Textarea label="Goals (optional)" value={v("goals")} onChange={set("goals")} />
          </div>
        </Card>
        <Card><CardHeader title="Parent / guardian contact (optional)" subtitle="Parents get access only if you approve them in Settings → Family." />
          <div className="grid gap-4 p-5 sm:grid-cols-2"><Input label="Name" value={v("guardian_name")} onChange={set("guardian_name")} /><Input label="Phone" value={v("guardian_phone")} onChange={set("guardian_phone")} /></div>
        </Card>
        <div className="flex justify-end"><Button type="submit" loading={save.isPending} disabled={!dirty}>Save changes</Button></div>
      </form>
    </>
  );
}

export function AnalysisPage() {
  const [sp] = useSearchParams();
  const prof = useQuery({ queryKey: ["profile"], queryFn: () => api<ProfileResp>("/me/profile") });
  const m = useMutation({ mutationFn: (b: Record<string, unknown>) => api<Analysis>("/me/analysis", { body: b }) });
  const sim = useMutation({ mutationFn: (b: Record<string, unknown>) => api<{ base: { summary: Record<string, number> }; scenarios: { label: string; summary: Record<string, number>; explanation: string }[] }>("/me/analysis/simulate", { body: b }) });
  const p = prof.data?.profile ?? {};
  const [budget, setBudget] = useState("");
  return (
    <>
      <NoIndex title="Admission analysis" />
      <div className="print:hidden">
        <PageHeader title="Admission analysis" subtitle="Uses your saved profile; change any field below to explore." />
      </div>
      {prof.data && (
        <Card className="card-pad print:hidden"><AnalysisForm loading={m.isPending} onSubmit={(b) => m.mutate(b)} initial={{ rank: sp.get("rank") ?? (p.air ? String(p.air) : ""), category_code: sp.get("category") ?? String(p.category_code ?? "GEN"), domicile_state: sp.get("domicile") ?? String(p.domicile_state ?? ""),
          institution_preference: String(p.institution_preference ?? "any"), budget_per_year_inr: p.budget_per_year_inr ? String(p.budget_per_year_inr) : "" }} /></Card>
      )}
      <div className="mt-6 print:mt-0">{m.error ? <ErrorState error={m.error} /> : m.data && <AnalysisResults data={m.data} />}</div>
      <Card className="mt-8 print:hidden">
        <CardHeader title="Scenario simulator" subtitle="See how options change under different choices. Uses your profile rank." icon={<Scale className="h-4 w-4" />} />
        <div className="flex flex-wrap items-end gap-3 p-5">
          <Input label="Alternative budget (₹/yr)" type="number" value={budget} onChange={(e) => setBudget(e.target.value)} />
          <Button loading={sim.isPending} onClick={() => sim.mutate({ scenarios: [
            { label: "Government colleges only", institution_preference: "government" },
            { label: "Include private & deemed", institution_preference: "any" },
            ...(budget ? [{ label: `Budget ₹${Number(budget).toLocaleString("en-IN")}/yr`, budget_per_year_inr: Number(budget) }] : []),
            { label: "Cutoffs tighten by 10%", rank_shift_pct: 10 }, { label: "Cutoffs relax by 10%", rank_shift_pct: -10 },
          ] })}>Run scenarios</Button>
        </div>
        {sim.error && <ErrorState error={sim.error} />}
        {sim.data && (
          <DataTable rowKey={(r: { label: string }) => r.label} rows={[{ label: "Your current profile", summary: sim.data.base.summary, explanation: "Baseline" }, ...sim.data.scenarios] as never[]} columns={[
            { key: "label", header: "Scenario", render: (r: { label: string }) => <b>{r.label}</b> },
            ...(["strong_match", "competitive", "aspirational", "eligibility_concern"] as const).map((k) => ({ key: k, header: humanize(k), render: (r: { summary: Record<string, number> }) => r.summary[k] ?? 0 })),
            { key: "explanation", header: "What changed", render: (r: { explanation: string }) => <span className="text-xs text-ink-500">{r.explanation}</span> },
          ]} />
        )}
      </Card>
    </>
  );
}

export function FeesCalculatorPage() {
  const [s, setS] = useState({ tuition: "", hostel: "", misc: "", years: "5.5", inflation: "0", deposit: "" });
  const n = (k: keyof typeof s) => Number(s[k] || 0);
  const years = Math.max(1, n("years"));
  let total = n("deposit");
  const rows: { year: number; amount: number }[] = [];
  for (let i = 0; i < Math.ceil(years); i++) {
    const frac = i + 1 > years ? years - i : 1;
    const amt = (n("tuition") + n("hostel") + n("misc")) * Math.pow(1 + n("inflation") / 100, i) * frac;
    rows.push({ year: i + 1, amount: Math.round(amt) });
    total += amt;
  }
  return (
    <>
      <NoIndex title="Fees calculator" />
      <PageHeader title="Fees calculator" subtitle="Estimate the full course cost from the year-specific fees on a college's page. This is your own calculation, not an official fee." />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="card-pad grid gap-4 sm:grid-cols-2">
          <Input label="Tuition per year (₹)" type="number" value={s.tuition} onChange={(e) => setS({ ...s, tuition: e.target.value })} />
          <Input label="Hostel per year (₹)" type="number" value={s.hostel} onChange={(e) => setS({ ...s, hostel: e.target.value })} />
          <Input label="Other charges per year (₹)" type="number" value={s.misc} onChange={(e) => setS({ ...s, misc: e.target.value })} />
          <Input label="One-time deposit (₹)" type="number" value={s.deposit} onChange={(e) => setS({ ...s, deposit: e.target.value })} />
          <Input label="Course duration (years)" type="number" step="0.5" value={s.years} onChange={(e) => setS({ ...s, years: e.target.value })} />
          <Input label="Assumed annual increase (%)" type="number" value={s.inflation} onChange={(e) => setS({ ...s, inflation: e.target.value })} hint="Your assumption; colleges may revise fees differently." />
        </Card>
        <Card className="card-pad"><p className="text-sm text-ink-500">Estimated total</p><p className="font-display text-4xl font-extrabold">{rupees(Math.round(total))}</p>
          <ul className="mt-4 divide-y divide-ink-100 text-sm">{rows.map((r) => <li key={r.year} className="flex justify-between py-2"><span>Year {r.year}</span><b>{rupees(r.amount)}</b></li>)}</ul></Card>
      </div>
    </>
  );
}

export function EligibilityPage() {
  const prof = useQuery({ queryKey: ["profile"], queryFn: () => api<ProfileResp>("/me/profile") });
  const rules = useMutation({ mutationFn: () => api<Analysis>("/public/eligibility/analyse", { body: { rank: Number(prof.data?.profile.air ?? 1), category_code: prof.data?.profile.category_code ?? "GEN",
    domicile_state: prof.data?.profile.domicile_state ?? undefined, marks: prof.data?.profile.marks ?? undefined, exam_year: prof.data?.profile.exam_year ?? undefined,
    class12_pcb_percent: prof.data?.profile.class12_pcb_percent ?? undefined, is_pwd: !!prof.data?.profile.is_pwd } }) });
  return (
    <>
      <NoIndex title="Eligibility" />
      <PageHeader title="Eligibility check" subtitle="Checks your profile against eligibility rules published in our verified database." actions={<Button onClick={() => rules.mutate()} loading={rules.isPending}>Check now</Button>} />
      {rules.error && <ErrorState error={rules.error} />}
      {rules.data && (
        <Card>
          <ul className="divide-y divide-ink-100">{rules.data.rules.map((r, i) => <li key={i} className="flex items-start gap-3 px-5 py-3"><StatusBadge status={r.status} /><div><p className="text-sm font-medium">{r.description}</p><p className="text-sm text-ink-500">{r.message}</p></div></li>)}</ul>
          {!rules.data.rules.length && <EmptyState title="No published eligibility rules yet" body="Rules appear once our counselling team publishes them from official brochures. Always read the official information bulletin." />}
        </Card>
      )}
      <Alert tone="info">Official information bulletins and counselling brochures always prevail over this check.</Alert>
    </>
  );
}

export function SavedCollegesPage() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["saved"], queryFn: () => api<{ id: number; note: string | null; saved_at: string; college: { id: number; slug: string; name: string; state_code: string; city: string | null; institution_type: string } }[]>("/me/saved-colleges") });
  const rm = useMutation({ mutationFn: (id: number) => api(`/me/saved-colleges/${id}`, { method: "DELETE" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["saved"] }) });
  const ids = q.data?.map((s) => s.college.id).slice(0, 10).join(",");
  return (
    <>
      <NoIndex title="Saved colleges" />
      <PageHeader title="Saved colleges" actions={ids ? <ButtonLink to={`/app/compare?ids=${ids}`} variant="secondary">Compare saved</ButtonLink> : undefined} />
      <Card>
        <DataTable loading={q.isLoading} error={q.error} rows={q.data as never[]} rowKey={(r: { id: number }) => r.id}
          empty={<EmptyState icon={<Heart className="h-6 w-6" />} title="No saved colleges yet" action={<ButtonLink to="/app/colleges" size="sm">Find colleges</ButtonLink>} />}
          columns={[
            { key: "college", header: "College", render: (r: { college: { slug: string; name: string; city: string | null; state_code: string } }) => <div><Link className="font-semibold hover:text-royal-700" to={`/app/colleges/${r.college.slug}`}>{r.college.name}</Link><p className="text-xs text-ink-500">{r.college.city} {r.college.state_code}</p></div> },
            { key: "saved_at", header: "Saved", render: (r: { saved_at: string }) => dateTime(r.saved_at) },
            { key: "x", header: "", render: (r: { college: { id: number } }) => <Button size="sm" variant="ghost" onClick={() => rm.mutate(r.college.id)} icon={<Trash2 className="h-4 w-4" />}>Remove</Button> },
          ]} />
      </Card>
    </>
  );
}

export function NotificationsPage() {
  const qc = useQueryClient();
  const [s, set] = useUrlState({ page: "1", page_size: "20", unread: "" });
  const q = useQuery({ queryKey: ["notifications", s], queryFn: () => api<Page<{ id: number; title: string; body: string; link: string | null; created_at: string; read_at: string | null }>>("/me/notifications", { query: s }) });
  const read = useMutation({ mutationFn: (ids?: number[]) => api("/me/notifications/read", { body: { ids } }), onSuccess: () => { qc.invalidateQueries({ queryKey: ["notifications"] }); qc.invalidateQueries({ queryKey: ["unread"] }); } });
  return (
    <>
      <NoIndex title="Notifications" />
      <PageHeader title="Notifications" actions={<><Button variant="secondary" onClick={() => set({ unread: s.unread ? "" : "true" })}>{s.unread ? "Show all" : "Unread only"}</Button><Button onClick={() => read.mutate(undefined)} loading={read.isPending}>Mark all read</Button></>} />
      <Card>
        {q.error && <ErrorState error={q.error} />}
        <ul className="divide-y divide-ink-100">
          {q.data?.items.map((n) => (
            <li key={n.id} className={`flex gap-3 px-5 py-4 ${n.read_at ? "" : "bg-royal-50/40"}`}>
              {n.read_at ? <CheckCircle2 className="mt-0.5 h-5 w-5 text-ink-300" /> : <Bell className="mt-0.5 h-5 w-5 text-royal-600" />}
              <div className="flex-1"><p className="font-semibold">{n.title}</p><p className="text-sm text-ink-600">{n.body}</p><p className="mt-1 text-xs text-ink-400">{dateTime(n.created_at)}</p></div>
              <div className="flex flex-col gap-1">{n.link && <Link to={n.link} className="link text-sm" onClick={() => !n.read_at && read.mutate([n.id])}>Open</Link>}
                {!n.read_at && <button className="text-xs text-ink-500 hover:text-ink-900" onClick={() => read.mutate([n.id])}>Mark read</button>}</div>
            </li>
          ))}
        </ul>
        {q.data && !q.data.items.length && <EmptyState icon={<Bell className="h-6 w-6" />} title="No notifications" />}
        {q.data && <Pagination page={q.data.page} pages={q.data.pages} total={q.data.total} pageSize={q.data.page_size} onPage={(p) => set({ page: String(p) }, false)} />}
      </Card>
    </>
  );
}

export function TasksQuickAdd() {
  const qc = useQueryClient();
  const [t, setT] = useState("");
  const m = useMutation({ mutationFn: () => api("/me/tasks", { body: { title: t } }), onSuccess: () => { setT(""); qc.invalidateQueries({ queryKey: ["dashboard"] }); } });
  return <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (t.trim()) m.mutate(); }}><Input aria-label="New task" value={t} onChange={(e) => setT(e.target.value)} placeholder="Add a task" /><Button icon={<Plus className="h-4 w-4" />} loading={m.isPending}>Add</Button></form>;
}

// Tool wrappers inside the portal
export const AppRankPredictor = () => (<><NoIndex title="Rank predictor" /><div className="print:hidden"><PageHeader title="Rank predictor" /></div><RankPredictorTool embedded /></>);
export const AppColleges = () => (<><NoIndex title="Explore colleges" /><PageHeader title="Explore colleges" /><CollegeFinder /></>);
export const AppCollegeDetail = () => { const { slug = "" } = useParams(); return <CollegeDetailView slug={slug} />; };
export const AppCompare = () => (<><NoIndex title="Compare colleges" /><PageHeader title="Compare colleges" /><CompareTool /></>);
export const AppCutoffs = () => (<><NoIndex title="Cutoff explorer" /><PageHeader title="Cutoff & allotment explorer" /><CutoffExplorer embedded /></>);
export const AppSeatMatrix = () => (<><NoIndex title="Seat matrix" /><PageHeader title="Seat matrix" /><SeatMatrixExplorer /></>);
export { Badge };
