import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Clock, Copy, Download, Gift, LifeBuoy, Plus, ShieldCheck, Star, Trash2 } from "lucide-react";
import { api, download, openProtected } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Q } from "@/lib/queries";
import { Seo } from "@/lib/seo";
import { cx, date, dateTime, humanize, inr, pct } from "@/lib/format";
import { Badge, Button, ButtonLink, Card, CardHeader, Checkbox, Input, PageHeader, Select, Stat, StatusBadge, Tabs, Textarea } from "@/components/ui/core";
import { Alert, EmptyState, ErrorState, Modal, PageLoader, useConfirm, useErrorToast, useToast } from "@/components/ui/feedback";
import { DataTable } from "@/components/ui/data";
import { BarChart } from "@/components/ui/charts";

const NoIndex = ({ title }: { title: string }) => <Seo title={title} path="/app" description="PraveshIQ" noindex />;

// ---------------------------------------------------------------- preparation ----
type TestRow = { id: number; title: string; kind: string; duration_minutes: number; questions: number; locked: boolean };
type Attempt = { id: number; test_id: number; score: number | null; submitted_at: string | null; started_at: string; analysis: Record<string, unknown> };

export function PrepPage() {
  const [tab, setTab] = useState<"tests" | "practice" | "plan" | "performance">("tests");
  return (
    <>
      <NoIndex title="Preparation" />
      <PageHeader title="Exam preparation" subtitle="Reviewed questions, timed tests, weak-topic analysis and a spaced revision plan." />
      <Tabs value={tab} onChange={setTab} tabs={[{ value: "tests", label: "Mock tests" }, { value: "practice", label: "Practice" }, { value: "plan", label: "Study plan" }, { value: "performance", label: "Performance" }]} />
      <div className="mt-6">{tab === "tests" ? <TestsTab /> : tab === "practice" ? <PracticeTab /> : tab === "plan" ? <PlanTab /> : <PerformanceTab />}</div>
    </>
  );
}

function TestsTab() {
  const nav = useNavigate();
  const err = useErrorToast();
  const q = useQuery({ queryKey: ["tests"], queryFn: () => api<{ tests: TestRow[]; attempts: Attempt[] }>("/me/prep/tests") });
  const start = useMutation({ mutationFn: (id: number) => api<{ attempt_id: number }>(`/me/prep/tests/${id}/start`, { method: "POST" }),
    onSuccess: (r, id) => { sessionStorage.setItem(`attempt:${r.attempt_id}`, JSON.stringify(r)); nav(`/app/prep/attempt/${r.attempt_id}?test=${id}`); }, onError: (e) => err(e) });
  if (q.isLoading) return <PageLoader />;
  if (q.error) return <ErrorState error={q.error} />;
  return (
    <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
      {q.data!.tests.map((t) => (
        <Card key={t.id} className="card-pad">
          <Badge tone="royal">{humanize(t.kind)}</Badge><h3 className="mt-2 font-bold">{t.title}</h3>
          <p className="text-sm text-ink-500">{t.questions} questions · {t.duration_minutes} min</p>
          {t.locked ? <ButtonLink to="/app/plans" size="sm" variant="gold" className="mt-4">Unlock with a plan</ButtonLink>
            : <Button size="sm" className="mt-4" loading={start.isPending && start.variables === t.id} onClick={() => start.mutate(t.id)}>Start test</Button>}
        </Card>
      ))}
      {!q.data!.tests.length && <Card className="md:col-span-3"><EmptyState title="No tests published yet" body="Our academic team publishes tests only after every question is reviewed." /></Card>}
    </div>
  );
}

export function TestAttemptPage() {
  const { aid = "" } = useParams();
  const nav = useNavigate();
  const err = useErrorToast();
  const confirm = useConfirm();
  const data = JSON.parse(sessionStorage.getItem(`attempt:${aid}`) ?? "null") as { ends_at: string; questions: { id: number; stem: string; options: string[] }[] } | null;
  const [answers, setAnswers] = useState<Record<string, { choice: number | null; seconds: number }>>({});
  const [idx, setIdx] = useState(0);
  const [left, setLeft] = useState(0);
  const [result, setResult] = useState<Attempt | null>(null);
  const shownAt = useRef(Date.now());
  const submit = useMutation({ mutationFn: () => api<Attempt>(`/me/prep/attempts/${aid}/submit`, { body: { answers } }), onSuccess: (r) => { setResult(r); sessionStorage.removeItem(`attempt:${aid}`); }, onError: (e) => err(e) });
  useEffect(() => {
    if (!data) return;
    const t = setInterval(() => { const s = Math.max(0, Math.round((new Date(data.ends_at).getTime() - Date.now()) / 1000)); setLeft(s); if (s === 0 && !submit.isPending && !result) submit.mutate(); }, 1000);
    return () => clearInterval(t);
  }, [data, result, submit]);
  if (result) {
    const a = result.analysis as { correct: number; wrong: number; skipped: number; accuracy: number; careless_errors: number; weak_chapters: { chapter: string; wrong: number; skipped: number }[]; solutions: Record<string, { correct_index: number; explanation: string | null }> };
    return (
      <>
        <PageHeader title="Test result" actions={<ButtonLink to="/app/prep" variant="secondary">Back to tests</ButtonLink>} />
        <div className="grid gap-4 sm:grid-cols-4"><Stat label="Score" value={result.score} /><Stat label="Accuracy" value={pct(a.accuracy)} tone="green" /><Stat label="Wrong / skipped" value={`${a.wrong} / ${a.skipped}`} tone="red" /><Stat label="Likely careless errors" value={a.careless_errors} tone="gold" hint="Wrong answers given in under 25 seconds" /></div>
        <Card className="mt-6"><CardHeader title="Weak chapters" /><ul className="divide-y divide-ink-100 text-sm">{a.weak_chapters.map((w) => <li key={w.chapter} className="px-5 py-2">{w.chapter} — {w.wrong} wrong, {w.skipped} skipped</li>)}{!a.weak_chapters.length && <li className="px-5 py-4">No weak chapters in this test.</li>}</ul></Card>
        {data && <Card className="mt-6"><CardHeader title="Solutions" /><ol className="divide-y divide-ink-100">{data.questions.map((q, i) => { const s = a.solutions[String(q.id)]; const mine = answers[String(q.id)]?.choice; return (
          <li key={q.id} className="px-5 py-4 text-sm"><p className="font-medium">{i + 1}. {q.stem}</p><p className={cx("mt-1", mine === s?.correct_index ? "text-emerald-700" : "text-rose-600")}>Your answer: {mine != null ? q.options[mine] : "—"} · Correct: {q.options[s?.correct_index ?? 0]}</p>{s?.explanation && <p className="mt-1 text-ink-600">{s.explanation}</p>}</li>); })}</ol></Card>}
      </>
    );
  }
  if (!data) return <Card><EmptyState title="This attempt isn't active in this browser" action={<ButtonLink to="/app/prep">Back to tests</ButtonLink>} /></Card>;
  const q = data.questions[idx];
  const choose = (c: number) => { const spent = Math.round((Date.now() - shownAt.current) / 1000); setAnswers((s) => ({ ...s, [q.id]: { choice: c, seconds: (s[q.id]?.seconds ?? 0) + spent } })); shownAt.current = Date.now(); };
  const go = (i: number) => { shownAt.current = Date.now(); setIdx(i); };
  return (
    <>
      <div className="mb-4 flex items-center justify-between"><p className="font-bold">Question {idx + 1} / {data.questions.length}</p><Badge tone={left < 300 ? "red" : "royal"}><Clock className="h-3.5 w-3.5" />{Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}</Badge></div>
      <Card className="card-pad">
        <p className="text-lg">{q.stem}</p>
        <div className="mt-4 space-y-2">{q.options.map((o, i) => (
          <button key={i} onClick={() => choose(i)} className={cx("w-full rounded-xl border px-4 py-3 text-left", answers[q.id]?.choice === i ? "border-royal-500 bg-royal-50" : "border-ink-200 hover:bg-ink-50")}>{String.fromCharCode(65 + i)}. {o}</button>))}</div>
        <div className="mt-6 flex flex-wrap justify-between gap-2">
          <Button variant="secondary" disabled={idx === 0} onClick={() => go(idx - 1)}>Previous</Button>
          {idx < data.questions.length - 1 ? <Button onClick={() => go(idx + 1)}>Next</Button>
            : <Button loading={submit.isPending} onClick={async () => { if (await confirm({ title: "Submit test?", body: `${Object.keys(answers).length} of ${data.questions.length} answered.` })) submit.mutate(); }}>Submit</Button>}
        </div>
      </Card>
      <div className="mt-4 flex flex-wrap gap-1.5">{data.questions.map((x, i) => <button key={x.id} onClick={() => go(i)} className={cx("h-8 w-8 rounded-lg text-xs font-semibold", i === idx ? "bg-ink-900 text-white" : answers[x.id] ? "bg-emerald-100 text-emerald-700" : "bg-ink-100")}>{i + 1}</button>)}</div>
      <Button variant="ghost" className="mt-4" onClick={() => nav("/app/prep")}>Leave (progress is not saved)</Button>
    </>
  );
}

function PracticeTab() {
  const [weak, setWeak] = useState(true);
  const q = useQuery({ queryKey: ["practice", weak], queryFn: () => api<{ questions: { id: number; stem: string; options: string[]; correct_index: number; explanation: string | null }[] }>("/me/prep/practice", { query: { weak, n: 10 } }) });
  const [picked, setPicked] = useState<Record<number, number>>({});
  return (
    <div className="space-y-4">
      <div className="flex gap-2"><Checkbox label="Focus on my weak chapters" checked={weak} onChange={setWeak} /><Button size="sm" variant="secondary" onClick={() => { setPicked({}); q.refetch(); }}>New set</Button></div>
      {q.error && <ErrorState error={q.error} />}
      {q.data?.questions.map((x, n) => (
        <Card key={x.id} className="card-pad"><p className="font-medium">{n + 1}. {x.stem}</p>
          <div className="mt-3 grid gap-2 sm:grid-cols-2">{x.options.map((o, i) => { const done = picked[x.id] != null; return (
            <button key={i} disabled={done} onClick={() => setPicked((s) => ({ ...s, [x.id]: i }))} className={cx("rounded-xl border px-3 py-2 text-left text-sm", done && i === x.correct_index ? "border-emerald-500 bg-emerald-50" : done && picked[x.id] === i ? "border-rose-500 bg-rose-50" : "border-ink-200")}>{o}</button>); })}</div>
          {picked[x.id] != null && x.explanation && <p className="mt-3 text-sm text-ink-600">{x.explanation}</p>}
        </Card>
      ))}
      {q.data && !q.data.questions.length && <Card><EmptyState title="No approved questions available yet" /></Card>}
    </div>
  );
}

function PlanTab() {
  const qc = useQueryClient();
  const err = useErrorToast();
  const toast = useToast();
  const q = useQuery({ queryKey: ["plan"], queryFn: () => api<{ id: number; title: string; planned_for: string; kind: string; status: string; minutes: number }[]>("/me/prep/plan", { query: { days: 21 } }) });
  const [f, setF] = useState({ title: "", planned_for: "", kind: "study", minutes: "60" });
  const add = useMutation({ mutationFn: () => api("/me/prep/plan", { body: { ...f, minutes: Number(f.minutes), planned_for: new Date(f.planned_for).toISOString() } }), onSuccess: () => { setF({ ...f, title: "" }); qc.invalidateQueries({ queryKey: ["plan"] }); }, onError: (e) => err(e) });
  const auto = useMutation({ mutationFn: () => api<{ created: number }>("/me/prep/plan/auto", { body: { hour: 18 } }), onSuccess: (r) => { toast("success", `Added ${r.created} sessions`); qc.invalidateQueries({ queryKey: ["plan"] }); }, onError: (e) => err(e) });
  const upd = useMutation({ mutationFn: (b: { id: number; status: string }) => api(`/me/prep/plan/${b.id}`, { method: "PATCH", body: { status: b.status } }), onSuccess: () => qc.invalidateQueries({ queryKey: ["plan"] }) });
  const del = useMutation({ mutationFn: (id: number) => api(`/me/prep/plan/${id}`, { method: "DELETE" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["plan"] }) });
  return (
    <div className="space-y-4">
      <Card className="card-pad"><form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); if (f.title && f.planned_for) add.mutate(); }}>
        <Input label="Session" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} placeholder="e.g. Electrostatics revision" />
        <Input label="When" type="datetime-local" value={f.planned_for} onChange={(e) => setF({ ...f, planned_for: e.target.value })} />
        <Select label="Type" value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })} options={["study", "revision", "test"].map((k) => ({ value: k, label: humanize(k) }))} />
        <Input label="Minutes" type="number" value={f.minutes} onChange={(e) => setF({ ...f, minutes: e.target.value })} />
        <Button loading={add.isPending} icon={<Plus className="h-4 w-4" />}>Add</Button>
        <Button type="button" variant="secondary" loading={auto.isPending} onClick={() => auto.mutate()}>Auto-plan weak chapters</Button>
      </form></Card>
      <Card><DataTable loading={q.isLoading} error={q.error} rows={q.data as never[]} rowKey={(r: { id: number }) => r.id} empty={<EmptyState title="No sessions in the next 3 weeks" />} columns={[
        { key: "planned_for", header: "When", render: (r: { planned_for: string }) => dateTime(r.planned_for) }, { key: "title", header: "Session" },
        { key: "kind", header: "Type", render: (r: { kind: string }) => humanize(r.kind) }, { key: "minutes", header: "Min" }, { key: "status", header: "Status", render: (r: { status: string }) => <StatusBadge status={r.status} /> },
        { key: "x", header: "", render: (r: { id: number; status: string }) => <div className="flex gap-1">{r.status !== "done" && <Button size="sm" variant="ghost" icon={<Check className="h-4 w-4" />} onClick={() => upd.mutate({ id: r.id, status: "done" })}>Done</Button>}
          <Button size="sm" variant="ghost" aria-label="Delete" onClick={() => del.mutate(r.id)}><Trash2 className="h-4 w-4" /></Button></div> },
      ]} /></Card>
    </div>
  );
}

function PerformanceTab() {
  const q = useQuery({ queryKey: ["performance"], queryFn: () => api<{ attempts: { id: number; score: number | null; accuracy: number | null; submitted_at: string }[]; recurring_weak_chapters: [string, number][] }>("/me/prep/performance") });
  if (q.isLoading) return <PageLoader />;
  if (q.error) return <ErrorState error={q.error} />;
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card><CardHeader title="Score by test" /><div className="p-5"><BarChart data={q.data!.attempts.map((a) => ({ label: date(a.submitted_at), value: a.score ?? 0 }))} /></div></Card>
      <Card><CardHeader title="Recurring weak chapters" /><ul className="divide-y divide-ink-100 text-sm">{q.data!.recurring_weak_chapters.map(([c, n]) => <li key={c} className="flex justify-between px-5 py-2"><span>{c}</span><b>{n}</b></li>)}{!q.data!.recurring_weak_chapters.length && <li className="px-5 py-4 text-ink-500">Take a test to see analysis.</li>}</ul></Card>
    </div>
  );
}

// ---------------------------------------------------------------- appointments ----
export function AppointmentsPage() {
  const qc = useQueryClient();
  const err = useErrorToast();
  const confirm = useConfirm();
  const q = useQuery({ queryKey: ["bookings"], queryFn: () => api<{ id: number; mentor_name: string; status: string; topic: string | null; starts_at: string; meeting_url: string | null; rating: number | null }[]>("/me/bookings") });
  const cancel = useMutation({ mutationFn: (id: number) => api(`/me/bookings/${id}/cancel`, { body: { reason: "Cancelled by student" } }), onSuccess: () => qc.invalidateQueries({ queryKey: ["bookings"] }), onError: (e) => err(e) });
  const [rate, setRate] = useState<{ id: number; rating: number; feedback: string } | null>(null);
  const rateM = useMutation({ mutationFn: () => api(`/me/bookings/${rate!.id}/rate`, { body: { rating: rate!.rating, feedback: rate!.feedback } }), onSuccess: () => { setRate(null); qc.invalidateQueries({ queryKey: ["bookings"] }); }, onError: (e) => err(e) });
  return (
    <>
      <NoIndex title="Appointments" />
      <PageHeader title="Mentor appointments" actions={<ButtonLink to="/mentors">Find a mentor</ButtonLink>} />
      <Card><DataTable loading={q.isLoading} error={q.error} rows={q.data as never[]} rowKey={(r: { id: number }) => r.id} empty={<EmptyState title="No appointments yet" action={<ButtonLink to="/mentors" size="sm">Browse mentors</ButtonLink>} />} columns={[
        { key: "starts_at", header: "When", render: (r: { starts_at: string }) => dateTime(r.starts_at) }, { key: "mentor_name", header: "Mentor" }, { key: "topic", header: "Topic" },
        { key: "status", header: "Status", render: (r: { status: string }) => <StatusBadge status={r.status} /> },
        { key: "x", header: "", render: (r: { id: number; status: string; meeting_url: string | null; rating: number | null }) => (
          <div className="flex flex-wrap gap-1">
            {r.status === "pending_payment" && <ButtonLink size="sm" to={`/app/checkout?booking=${r.id}`}>Pay</ButtonLink>}
            {r.meeting_url && r.status === "confirmed" && <a className="link text-sm" href={r.meeting_url} target="_blank" rel="noopener noreferrer">Join</a>}
            {["pending_payment", "confirmed"].includes(r.status) && <Button size="sm" variant="ghost" onClick={async () => { if (await confirm({ title: "Cancel this session?", body: "Paid sessions can be cancelled up to 24 hours before start for a refund.", danger: true })) cancel.mutate(r.id); }}>Cancel</Button>}
            {r.status === "completed" && !r.rating && <Button size="sm" variant="secondary" icon={<Star className="h-4 w-4" />} onClick={() => setRate({ id: r.id, rating: 5, feedback: "" })}>Rate</Button>}
          </div>) },
      ]} /></Card>
      <Modal open={!!rate} onClose={() => setRate(null)} title="Rate your session" footer={<Button loading={rateM.isPending} onClick={() => rateM.mutate()}>Submit</Button>}>
        {rate && <div className="space-y-3"><div className="flex gap-1">{[1, 2, 3, 4, 5].map((n) => <button key={n} aria-label={`${n} stars`} onClick={() => setRate({ ...rate, rating: n })}><Star className={cx("h-7 w-7", n <= rate.rating ? "fill-saffron-500 text-saffron-500" : "text-ink-300")} /></button>)}</div>
          <Textarea label="Feedback" value={rate.feedback} onChange={(e) => setRate({ ...rate, feedback: e.target.value })} /></div>}
      </Modal>
    </>
  );
}

// ---------------------------------------------------------------- plans & checkout ----
declare global { interface Window { Razorpay?: new (o: Record<string, unknown>) => { open: () => void } } }

function loadRazorpay(): Promise<boolean> {
  return new Promise((res) => {
    if (window.Razorpay) return res(true);
    const s = document.createElement("script");
    s.src = "https://checkout.razorpay.com/v1/checkout.js";
    s.onload = () => res(true);
    s.onerror = () => res(false);
    document.body.appendChild(s);
  });
}

export function PlansPage() {
  const plans = useQuery(Q.plans());
  const { user } = useAuth();
  return (
    <>
      <NoIndex title="Plans" />
      <PageHeader title="Plans" subtitle={`Current: ${user?.entitlements.plan_codes.join(", ")}`} />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">{plans.data?.filter((p) => p.price_paise > 0).map((p) => (
        <Card key={p.code} className="card-pad flex flex-col"><h3 className="font-bold">{p.name}</h3><p className="mt-2 text-2xl font-extrabold">{inr(p.price_paise)} <span className="text-sm font-normal text-ink-500">+ GST</span></p>
          <ul className="mt-3 flex-1 space-y-1 text-sm">{p.features.map((f) => <li key={f}>• {f}</li>)}</ul>
          {user?.entitlements.plan_codes.includes(p.code) ? <Badge tone="green" className="mt-4 self-start">Active</Badge> : <ButtonLink to={`/app/checkout?plan=${p.code}`} className="mt-4">Choose</ButtonLink>}</Card>))}</div>
    </>
  );
}

type Quote = { subtotal_paise: number; discount_paise: number; credits_applied_paise: number; taxable_paise: number; cgst_paise: number; sgst_paise: number; igst_paise: number; total_paise: number; gst_rate_pct: number; coupon_code: string | null };

export function CheckoutPage() {
  const [sp] = useSearchParams();
  const nav = useNavigate();
  const toast = useToast();
  const err = useErrorToast();
  const { user, reload } = useAuth();
  const ref = useQuery(Q.reference());
  const cfg = useQuery(Q.config());
  const plan = sp.get("plan");
  const booking = sp.get("booking");
  const [coupon, setCoupon] = useState("");
  const [state, setState] = useState("");
  const [gstin, setGstin] = useState("");
  const [credits, setCredits] = useState(false);
  const body = { plan_code: plan || undefined, booking_id: booking ? Number(booking) : undefined, coupon_code: coupon || undefined, state_code: state || undefined, use_credits: credits, gstin: gstin || undefined };
  const quote = useQuery({ queryKey: ["quote", plan, booking, state, credits, coupon], queryFn: () => api<Quote>("/me/checkout/quote", { body: { ...body, coupon_code: coupon || undefined } }), enabled: !!(plan || booking), retry: false });
  const [idem] = useState(() => `web-${Date.now()}-${Math.random().toString(36).slice(2)}`);
  const pay = useMutation({
    mutationFn: () => api<{ order: { status: string; public_id: string }; razorpay: Record<string, unknown> & { key_id: string; order_id: string; amount: number } | null }>("/me/checkout", { body: { ...body, idempotency_key: idem } }),
    onSuccess: async (r) => {
      if (r.order.status === "paid") { await reload(); toast("success", "Activated!"); nav("/app/payments"); return; }
      if (!r.razorpay || !(await loadRazorpay())) return toast("error", "Could not load the payment window. Check your connection.");
      new window.Razorpay!({ key: r.razorpay.key_id, order_id: r.razorpay.order_id, amount: r.razorpay.amount, currency: "INR", name: "PraveshIQ", description: r.razorpay.description,
        prefill: r.razorpay.prefill, theme: { color: "#3742CF" },
        handler: async (resp: { razorpay_order_id: string; razorpay_payment_id: string; razorpay_signature: string }) => {
          try { await api("/me/checkout/confirm", { body: resp }); await reload(); toast("success", "Payment successful"); nav("/app/payments"); } catch (e) { err(e); }
        },
        modal: { ondismiss: () => toast("info", "Payment cancelled. You can retry any time.") } }).open();
    },
    onError: (e) => err(e),
  });
  const online = cfg.data?.features?.online_payments;
  return (
    <>
      <NoIndex title="Checkout" />
      <PageHeader title="Checkout" crumbs={[{ label: "Plans", to: "/app/plans" }, { label: "Checkout" }]} />
      {!plan && !booking && <Alert tone="warn">Choose a plan first. <Link className="link" to="/app/plans">See plans</Link></Alert>}
      <div className="grid gap-6 lg:grid-cols-[1fr_380px]">
        <Card className="card-pad space-y-4">
          <Select label="Your state (for GST)" value={state} onChange={(e) => setState(e.target.value)} placeholder="Select state" options={(ref.data?.states ?? []).map((s) => ({ value: s.code, label: s.name }))} />
          <Input label="GSTIN (optional, for business invoices)" value={gstin} onChange={(e) => setGstin(e.target.value.toUpperCase())} />
          <div className="flex items-end gap-2"><Input label="Coupon" value={coupon} onChange={(e) => setCoupon(e.target.value.toUpperCase())} className="flex-1" /></div>
          {quote.error && <Alert tone="error">{(quote.error as Error).message}</Alert>}
          <Checkbox label="Use my referral credits" checked={credits} onChange={setCredits} />
          <p className="text-xs text-ink-500">Billed to {user?.full_name} ({user?.email ?? user?.phone}). Payments are processed by Razorpay; we never see or store your card details.</p>
        </Card>
        <Card className="card-pad h-fit">
          <h2 className="font-bold">Order summary</h2>
          {quote.data ? (
            <dl className="mt-3 space-y-1.5 text-sm">
              {([["Subtotal", quote.data.subtotal_paise], ["Discount", -quote.data.discount_paise], ["Credits", -quote.data.credits_applied_paise], ["Taxable value", quote.data.taxable_paise],
                ...(quote.data.igst_paise ? [["IGST", quote.data.igst_paise]] : [["CGST", quote.data.cgst_paise], ["SGST", quote.data.sgst_paise]])] as [string, number][]).map(([k, v]) => (
                <div key={k} className="flex justify-between"><dt className="text-ink-500">{k}</dt><dd>{inr(v, { decimals: true })}</dd></div>))}
              <div className="flex justify-between border-t border-ink-100 pt-2 text-base font-bold"><dt>Total</dt><dd>{inr(quote.data.total_paise, { decimals: true })}</dd></div>
            </dl>
          ) : <p className="mt-3 text-sm text-ink-500">Select a state to calculate GST.</p>}
          {online === false && quote.data && quote.data.total_paise > 0 && <Alert tone="warn">Online payments aren't enabled yet. Contact support to pay by bank transfer.</Alert>}
          <Button className="mt-4 w-full" loading={pay.isPending} disabled={!quote.data || (online === false && quote.data.total_paise > 0)} onClick={() => pay.mutate()} icon={<ShieldCheck className="h-4 w-4" />}>
            {quote.data?.total_paise === 0 ? "Activate" : "Pay securely"}</Button>
        </Card>
      </div>
    </>
  );
}

// ---------------------------------------------------------------- payments ----
export function PaymentsPage() {
  const qc = useQueryClient();
  const err = useErrorToast();
  const toast = useToast();
  const confirm = useConfirm();
  const subs = useQuery({ queryKey: ["subs"], queryFn: () => api<{ subscriptions: { id: number; status: string; starts_at: string; ends_at: string | null; auto_renew: boolean; cancelled_at: string | null; plan: { name: string; kind: string } }[]; credits_paise: number }>("/me/subscriptions") });
  const orders = useQuery({ queryKey: ["orders"], queryFn: () => api<{ id: number; public_id: string; description: string; total_paise: number; status: string; created_at: string; paid_at: string | null }[]>("/me/orders") });
  const invoices = useQuery({ queryKey: ["invoices"], queryFn: () => api<{ id: number; number: string; kind: string; issued_at: string; totals: { total_paise: number } }[]>("/me/invoices") });
  const refunds = useQuery({ queryKey: ["refunds"], queryFn: () => api<{ id: number; order_id: number; amount_paise: number; status: string; created_at: string }[]>("/me/refunds") });
  const [refundFor, setRefundFor] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const cancel = useMutation({ mutationFn: (id: number) => api(`/me/subscriptions/${id}/cancel`, { method: "POST" }), onSuccess: () => { qc.invalidateQueries({ queryKey: ["subs"] }); toast("success", "Auto-renewal cancelled"); }, onError: (e) => err(e) });
  const refund = useMutation({ mutationFn: () => api(`/me/orders/${refundFor}/refund-request`, { body: { reason } }), onSuccess: () => { setRefundFor(null); setReason(""); qc.invalidateQueries({ queryKey: ["refunds"] }); toast("success", "Refund requested"); }, onError: (e) => err(e) });
  return (
    <>
      <NoIndex title="Payments" />
      <PageHeader title="Payments & plans" actions={<ButtonLink to="/app/plans">Upgrade</ButtonLink>} />
      <Card><CardHeader title="Subscriptions" subtitle={`Referral credits: ${inr(subs.data?.credits_paise)}`} />
        <DataTable loading={subs.isLoading} error={subs.error} rows={subs.data?.subscriptions as never[]} rowKey={(r: { id: number }) => r.id} empty={<EmptyState title="You're on the Free plan" />} columns={[
          { key: "plan", header: "Plan", render: (r: { plan: { name: string } }) => r.plan.name }, { key: "status", header: "Status", render: (r: { status: string }) => <StatusBadge status={r.status} /> },
          { key: "ends_at", header: "Valid until", render: (r: { ends_at: string | null }) => date(r.ends_at) },
          { key: "x", header: "", render: (r: { id: number; status: string; auto_renew: boolean }) => r.status === "active" && r.auto_renew ? <Button size="sm" variant="ghost" onClick={async () => { if (await confirm({ title: "Cancel auto-renewal?" })) cancel.mutate(r.id); }}>Cancel renewal</Button> : null },
        ]} /></Card>
      <Card className="mt-6"><CardHeader title="Orders" />
        <DataTable loading={orders.isLoading} error={orders.error} rows={orders.data as never[]} rowKey={(r: { id: number }) => r.id} empty={<EmptyState title="No orders yet" />} columns={[
          { key: "created_at", header: "Date", render: (r: { created_at: string }) => date(r.created_at) }, { key: "description", header: "Item" }, { key: "total_paise", header: "Total", render: (r: { total_paise: number }) => inr(r.total_paise, { decimals: true }) },
          { key: "status", header: "Status", render: (r: { status: string }) => <StatusBadge status={r.status} /> },
          { key: "x", header: "", render: (r: { public_id: string; status: string }) => r.status === "paid" ? <Button size="sm" variant="ghost" onClick={() => setRefundFor(r.public_id)}>Request refund</Button> : null },
        ]} /></Card>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card><CardHeader title="Invoices & credit notes" />
          <DataTable loading={invoices.isLoading} rows={invoices.data as never[]} rowKey={(r: { id: number }) => r.id} empty={<EmptyState title="No invoices yet" />} columns={[
            { key: "number", header: "Number" }, { key: "issued_at", header: "Date", render: (r: { issued_at: string }) => date(r.issued_at) },
            { key: "total", header: "Amount", render: (r: { totals: { total_paise: number } }) => inr(r.totals.total_paise, { decimals: true }) },
            { key: "x", header: "", render: (r: { id: number }) => <Button size="sm" variant="ghost" icon={<Download className="h-4 w-4" />} onClick={() => openProtected(`/me/invoices/${r.id}`)}>View</Button> },
          ]} /></Card>
        <Card><CardHeader title="Refunds" />
          <DataTable loading={refunds.isLoading} rows={refunds.data as never[]} rowKey={(r: { id: number }) => r.id} empty={<EmptyState title="No refund requests" />} columns={[
            { key: "created_at", header: "Requested", render: (r: { created_at: string }) => date(r.created_at) }, { key: "amount_paise", header: "Amount", render: (r: { amount_paise: number }) => inr(r.amount_paise) },
            { key: "status", header: "Status", render: (r: { status: string }) => <StatusBadge status={r.status} /> }]} /></Card>
      </div>
      <Modal open={!!refundFor} onClose={() => setRefundFor(null)} title="Request a refund" footer={<Button loading={refund.isPending} onClick={() => refund.mutate()} disabled={reason.trim().length < 5}>Submit request</Button>}>
        <Textarea label="Reason" value={reason} onChange={(e) => setReason(e.target.value)} required /><p className="mt-2 text-xs text-ink-500">See our <Link className="link" to="/refund-policy">refund policy</Link>.</p>
      </Modal>
    </>
  );
}

export function ReferralsPage() {
  const toast = useToast();
  const q = useQuery({ queryKey: ["referrals"], queryFn: () => api<{ code: string; link: string; credits_paise: number; reward_paise: number; referrals: { status: string; reward_paise: number; created_at: string }[]; ledger: { id: number; amount_paise: number; reason: string; at: string }[] }>("/me/referrals") });
  if (q.isLoading) return <PageLoader />;
  if (q.error) return <ErrorState error={q.error} />;
  const d = q.data!;
  return (
    <>
      <NoIndex title="Referrals" />
      <PageHeader title="Refer friends" subtitle={`Earn ${inr(d.reward_paise)} in credits when a friend you refer makes their first purchase.`} />
      <div className="grid gap-4 sm:grid-cols-3"><Stat label="Your code" value={d.code} icon={<Gift className="h-4 w-4" />} /><Stat label="Credits balance" value={inr(d.credits_paise)} tone="green" /><Stat label="Friends referred" value={d.referrals.length} tone="gold" /></div>
      <Card className="card-pad mt-6 flex flex-wrap items-center gap-3"><code className="flex-1 truncate rounded-xl bg-ink-50 px-3 py-2 text-sm">{d.link}</code>
        <Button icon={<Copy className="h-4 w-4" />} onClick={() => { navigator.clipboard.writeText(d.link); toast("success", "Link copied"); }}>Copy link</Button></Card>
      <Card className="mt-6"><CardHeader title="Credit history" /><DataTable rows={d.ledger as never[]} rowKey={(r: { id: number }) => r.id} empty={<EmptyState title="No credits yet" />} columns={[
        { key: "at", header: "Date", render: (r: { at: string }) => date(r.at) }, { key: "reason", header: "Reason", render: (r: { reason: string }) => humanize(r.reason) },
        { key: "amount_paise", header: "Amount", render: (r: { amount_paise: number }) => <span className={r.amount_paise < 0 ? "text-rose-600" : "text-emerald-700"}>{inr(r.amount_paise)}</span> }]} /></Card>
    </>
  );
}

// ---------------------------------------------------------------- support ----
export function SupportPage() {
  const qc = useQueryClient();
  const err = useErrorToast();
  const nav = useNavigate();
  const q = useQuery({ queryKey: ["tickets"], queryFn: () => api<{ id: number; subject: string; status: string; priority: string; updated_at: string }[]>("/me/tickets") });
  const faqs = useQuery(Q.faqs());
  const [f, setF] = useState({ subject: "", category: "general", body: "", priority: "normal" });
  const create = useMutation({ mutationFn: () => api<{ id: number }>("/me/tickets", { body: f }), onSuccess: (t) => { qc.invalidateQueries({ queryKey: ["tickets"] }); nav(`/app/support/${t.id}`); }, onError: (e) => err(e) });
  return (
    <>
      <NoIndex title="Help & support" />
      <PageHeader title="Help & support" />
      <div className="grid gap-6 lg:grid-cols-[1.2fr_1fr]">
        <Card><CardHeader title="Your tickets" icon={<LifeBuoy className="h-4 w-4" />} />
          <DataTable loading={q.isLoading} error={q.error} rows={q.data as never[]} rowKey={(r: { id: number }) => r.id} onRowClick={(r: { id: number }) => nav(`/app/support/${r.id}`)} empty={<EmptyState title="No tickets" />} columns={[
            { key: "subject", header: "Subject" }, { key: "status", header: "Status", render: (r: { status: string }) => <StatusBadge status={r.status} /> }, { key: "updated_at", header: "Updated", render: (r: { updated_at: string }) => dateTime(r.updated_at) }]} /></Card>
        <Card className="card-pad">
          <h2 className="font-bold">New ticket</h2>
          <form className="mt-4 space-y-3" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
            <Input label="Subject" required value={f.subject} onChange={(e) => setF({ ...f, subject: e.target.value })} />
            <Select label="Topic" value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })} options={["general", "account", "payments", "documents", "counselling", "data_correction"].map((x) => ({ value: x, label: humanize(x) }))} />
            <Select label="Priority" value={f.priority} onChange={(e) => setF({ ...f, priority: e.target.value })} options={["low", "normal", "high"].map((x) => ({ value: x, label: humanize(x) }))} />
            <Textarea label="Describe the issue" required value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} />
            <Button loading={create.isPending}>Submit</Button>
          </form>
        </Card>
      </div>
      <Card className="card-pad mt-6"><h2 className="font-bold">Common questions</h2>{faqs.data?.map((x) => <details key={x.id} className="border-t border-ink-100 py-3"><summary className="cursor-pointer font-medium">{x.question}</summary><p className="mt-2 text-sm text-ink-600">{x.answer}</p></details>)}</Card>
    </>
  );
}

export function TicketPage() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const err = useErrorToast();
  const q = useQuery({ queryKey: ["ticket", id], queryFn: () => api<{ ticket: { subject: string; status: string }; messages: { id: number; body: string; author_name: string; is_staff: boolean; created_at: string }[] }>(`/me/tickets/${id}`) });
  const [body, setBody] = useState("");
  const reply = useMutation({ mutationFn: () => api(`/me/tickets/${id}/messages`, { body: { body } }), onSuccess: () => { setBody(""); qc.invalidateQueries({ queryKey: ["ticket", id] }); }, onError: (e) => err(e) });
  if (q.isLoading) return <PageLoader />;
  if (q.error) return <ErrorState error={q.error} />;
  return (
    <>
      <PageHeader title={q.data!.ticket.subject} crumbs={[{ label: "Support", to: "/app/support" }, { label: `#${id}` }]} actions={<StatusBadge status={q.data!.ticket.status} />} />
      <Card className="divide-y divide-ink-100">{q.data!.messages.map((m) => <div key={m.id} className={cx("p-5", m.is_staff && "bg-royal-50/40")}><p className="text-xs text-ink-500">{m.author_name}{m.is_staff ? " · Support team" : ""} · {dateTime(m.created_at)}</p><p className="mt-1 whitespace-pre-wrap">{m.body}</p></div>)}</Card>
      <Card className="card-pad mt-4"><form onSubmit={(e) => { e.preventDefault(); if (body.trim()) reply.mutate(); }}><Textarea label="Reply" value={body} onChange={(e) => setBody(e.target.value)} /><Button className="mt-3" loading={reply.isPending}>Send</Button></form></Card>
    </>
  );
}

// ---------------------------------------------------------------- settings ----
export function SettingsLayout() {
  const tabs = [["account", "Account & security"], ["notifications", "Notifications"], ["privacy", "Privacy & data"], ["family", "Family access"]];
  return (
    <>
      <NoIndex title="Settings" />
      <PageHeader title="Settings" />
      <nav className="scrollbar-thin mb-6 flex gap-1 overflow-x-auto">{tabs.map(([to, l]) => <NavLink key={to} to={`/app/settings/${to}`} className={({ isActive }) => cx("whitespace-nowrap rounded-xl px-4 py-2 text-sm font-semibold", isActive ? "bg-ink-900 text-white" : "text-ink-600 hover:bg-ink-100")}>{l}</NavLink>)}</nav>
      <Outlet />
    </>
  );
}

export function AccountSettings() {
  const { user, reload } = useAuth();
  const toast = useToast();
  const err = useErrorToast();
  const qc = useQueryClient();
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [mfa, setMfa] = useState<{ secret: string; otpauth_uri: string } | null>(null);
  const [code, setCode] = useState("");
  const [verify, setVerify] = useState<{ target: string; sent: boolean; code: string; dev?: string } | null>(null);
  const sessions = useQuery({ queryKey: ["sessions"], queryFn: () => api<{ id: number; device: string; ip: string; last_used_at: string | null; created_at: string }[]>("/auth/sessions") });
  const change = useMutation({ mutationFn: () => api<{ access_token: string; refresh_token: string }>("/auth/password/change", { body: pw }),
    onSuccess: async (t) => { const { setTokens } = await import("@/lib/api"); setTokens(t); setPw({ current_password: "", new_password: "" }); toast("success", "Password changed. Other devices were signed out."); }, onError: (e) => err(e) });
  const setup = useMutation({ mutationFn: () => api<{ secret: string; otpauth_uri: string }>("/auth/mfa/setup", { method: "POST" }), onSuccess: setMfa, onError: (e) => err(e) });
  const enable = useMutation({ mutationFn: () => api(`/auth/mfa/${user?.mfa_enabled ? "disable" : "enable"}`, { body: { code } }), onSuccess: async () => { setMfa(null); setCode(""); await reload(); toast("success", "Two-factor settings updated"); }, onError: (e) => err(e) });
  const revoke = useMutation({ mutationFn: (id: number) => api(`/auth/sessions/${id}`, { method: "DELETE" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["sessions"] }) });
  const sendVerify = useMutation({ mutationFn: (target: string) => api<{ dev_otp?: string }>("/auth/otp/send", { body: { target, purpose: "verify" } }), onSuccess: (r, target) => setVerify({ target, sent: true, code: "", dev: r.dev_otp }), onError: (e) => err(e) });
  const doVerify = useMutation({ mutationFn: () => api("/auth/verify-contact", { body: { target: verify!.target, code: verify!.code } }), onSuccess: async () => { setVerify(null); await reload(); toast("success", "Verified"); }, onError: (e) => err(e) });
  return (
    <div className="space-y-6">
      <Card className="card-pad"><h2 className="font-bold">Contact details</h2>
        <div className="mt-3 space-y-2 text-sm">
          {user?.email && <p>{user.email} {user.email_verified ? <Badge tone="green">verified</Badge> : <Button size="sm" variant="ghost" onClick={() => sendVerify.mutate(user.email!)}>Verify</Button>}</p>}
          {user?.phone && <p>{user.phone} {user.phone_verified ? <Badge tone="green">verified</Badge> : <Button size="sm" variant="ghost" onClick={() => sendVerify.mutate(user.phone!)}>Verify</Button>}</p>}
          {verify?.sent && <div className="flex flex-wrap items-end gap-2"><Input label={`Code sent to ${verify.target}`} value={verify.code} onChange={(e) => setVerify({ ...verify, code: e.target.value })} hint={verify.dev ? `Development code: ${verify.dev}` : undefined} /><Button onClick={() => doVerify.mutate()} loading={doVerify.isPending}>Confirm</Button></div>}
        </div></Card>
      <Card className="card-pad"><h2 className="font-bold">Change password</h2>
        <form className="mt-4 grid gap-3 sm:grid-cols-3" onSubmit={(e) => { e.preventDefault(); change.mutate(); }}>
          <Input label="Current password" type="password" autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} required />
          <Input label="New password" type="password" autoComplete="new-password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} required />
          <div className="flex items-end"><Button loading={change.isPending}>Update</Button></div>
        </form></Card>
      <Card className="card-pad"><h2 className="font-bold">Two-factor authentication</h2><p className="text-sm text-ink-500">{user?.mfa_enabled ? "Enabled — you'll need your authenticator app to sign in." : "Add a second step at sign-in with an authenticator app."}</p>
        {!user?.mfa_enabled && !mfa && <Button className="mt-3" variant="secondary" loading={setup.isPending} onClick={() => setup.mutate()}>Set up</Button>}
        {mfa && <div className="mt-3 space-y-2 text-sm"><p>Add this key to your authenticator app (Google Authenticator, Microsoft Authenticator, Authy):</p><code className="block break-all rounded-xl bg-ink-50 p-3">{mfa.secret}</code>
          <a href={mfa.otpauth_uri} className="link">Open in authenticator app</a></div>}
        {(mfa || user?.mfa_enabled) && <div className="mt-3 flex flex-wrap items-end gap-2"><Input label="6-digit code" inputMode="numeric" value={code} onChange={(e) => setCode(e.target.value)} /><Button loading={enable.isPending} variant={user?.mfa_enabled ? "danger" : "primary"} onClick={() => enable.mutate()}>{user?.mfa_enabled ? "Disable" : "Enable"}</Button></div>}
      </Card>
      <Card><CardHeader title="Signed-in devices" action={<Button size="sm" variant="ghost" onClick={async () => { await api("/auth/sessions/revoke-all", { method: "POST" }); location.href = "/login"; }}>Sign out everywhere</Button>} />
        <DataTable loading={sessions.isLoading} rows={sessions.data as never[]} rowKey={(r: { id: number }) => r.id} columns={[
          { key: "device", header: "Device", render: (r: { device: string }) => <span className="line-clamp-1 max-w-xs">{r.device || "Unknown"}</span> }, { key: "ip", header: "IP" },
          { key: "last_used_at", header: "Last active", render: (r: { last_used_at: string | null }) => dateTime(r.last_used_at) },
          { key: "x", header: "", render: (r: { id: number }) => <Button size="sm" variant="ghost" onClick={() => revoke.mutate(r.id)}>Revoke</Button> }]} /></Card>
    </div>
  );
}

export function NotificationSettings() {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["prefs"], queryFn: () => api<Record<string, boolean>>("/me/notification-preferences") });
  const m = useMutation({ mutationFn: (b: Record<string, boolean>) => api("/me/notification-preferences", { method: "PUT", body: b }), onSuccess: () => { qc.invalidateQueries({ queryKey: ["prefs"] }); toast("success", "Saved"); } });
  if (q.isLoading) return <PageLoader />;
  return (
    <Card className="card-pad space-y-4">
      {[["email", "Email", "Deadlines, document reviews, receipts"], ["sms", "SMS", "Urgent deadline reminders"], ["push", "Push notifications", "On the mobile app"], ["whatsapp", "WhatsApp", "Requires your consent; uses approved templates"], ["marketing", "Product updates & offers", "Optional"]].map(([k, l, d]) => (
        <Checkbox key={k} label={l} description={d} checked={!!q.data?.[k]} onChange={(v) => m.mutate({ [k]: v })} />
      ))}
      <p className="text-xs text-ink-500">In-app notifications are always on. Official deadline alerts are sent only for verified notices.</p>
    </Card>
  );
}

export function PrivacySettings() {
  const qc = useQueryClient();
  const toast = useToast();
  const err = useErrorToast();
  const confirm = useConfirm();
  const q = useQuery({ queryKey: ["privacy"], queryFn: () => api<{ consents: Record<string, { granted: boolean; at: string }>; requests: { id: number; request_type: string; status: string; created_at: string; resolution: string | null; export_ready: boolean }[] }>("/me/privacy") });
  const mem = useQuery({ queryKey: ["memory"], queryFn: () => api<{ enabled: boolean; facts: { key: string; value: string; source: string; updated_at: string }[] }>("/me/ai/memory") });
  const consent = useMutation({ mutationFn: (b: { purpose: string; granted: boolean }) => api("/me/privacy/consents", { body: b }), onSuccess: () => { qc.invalidateQueries({ queryKey: ["privacy"] }); qc.invalidateQueries({ queryKey: ["memory"] }); } });
  const request = useMutation({ mutationFn: (b: { request_type: string; details?: string }) => api("/me/privacy/requests", { body: b }), onSuccess: () => { qc.invalidateQueries({ queryKey: ["privacy"] }); toast("success", "Request received"); }, onError: (e) => err(e) });
  const delFact = useMutation({ mutationFn: (k: string) => api(`/me/ai/memory/${encodeURIComponent(k)}`, { method: "DELETE" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["memory"] }) });
  if (q.isLoading) return <PageLoader />;
  const c = q.data!.consents;
  return (
    <div className="space-y-6">
      <Card className="card-pad space-y-3"><h2 className="font-bold">Consents</h2>
        {[["ai_memory", "Let the AI mentor remember my preferences"], ["marketing", "Product updates and offers"], ["whatsapp", "WhatsApp reminders"], ["analytics", "Anonymous usage analytics"]].map(([k, l]) => (
          <Checkbox key={k} label={l} description={c[k] ? `Last changed ${dateTime(c[k].at)}` : undefined} checked={!!c[k]?.granted} onChange={(v) => consent.mutate({ purpose: k, granted: v })} />))}
        <p className="text-xs text-ink-500">Terms and Privacy Policy accepted {c.terms ? dateTime(c.terms.at) : "—"}.</p></Card>
      <Card><CardHeader title="What the AI mentor remembers" subtitle={mem.data?.enabled ? "You can delete any fact." : "AI memory is off."} />
        <ul className="divide-y divide-ink-100 text-sm">{mem.data?.facts.map((f) => <li key={f.key} className="flex items-center justify-between px-5 py-2"><span><b>{humanize(f.key)}</b>: {f.value} <span className="text-xs text-ink-400">({f.source})</span></span><Button size="sm" variant="ghost" onClick={() => delFact.mutate(f.key)}><Trash2 className="h-4 w-4" /></Button></li>)}
          {!mem.data?.facts.length && <li className="px-5 py-4 text-ink-500">Nothing stored.</li>}</ul></Card>
      <Card className="card-pad"><h2 className="font-bold">Your data rights</h2>
        <div className="mt-3 flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => request.mutate({ request_type: "export" })}>Download my data</Button>
          <Button variant="secondary" onClick={() => request.mutate({ request_type: "correction", details: prompt("What should we correct?") ?? "" })}>Request correction</Button>
          <Button variant="secondary" onClick={() => request.mutate({ request_type: "grievance", details: prompt("Describe your concern") ?? "" })}>Raise a grievance</Button>
          <Button variant="danger" onClick={async () => { if (await confirm({ title: "Delete my account and data?", body: "Our team will erase your profile, documents and conversations. Tax invoices are retained as required by law. This cannot be undone.", danger: true, confirmLabel: "Request deletion" })) request.mutate({ request_type: "erasure" }); }}>Delete my account</Button>
        </div>
        <DataTable rows={q.data!.requests as never[]} rowKey={(r: { id: number }) => r.id} empty={<p className="mt-4 text-sm text-ink-500">No requests yet.</p>} columns={[
          { key: "request_type", header: "Request", render: (r: { request_type: string }) => humanize(r.request_type) }, { key: "status", header: "Status", render: (r: { status: string }) => <StatusBadge status={r.status} /> },
          { key: "created_at", header: "Date", render: (r: { created_at: string }) => date(r.created_at) },
          { key: "x", header: "", render: (r: { id: number; export_ready: boolean }) => r.export_ready ? <Button size="sm" variant="ghost" onClick={() => download(`/me/privacy/requests/${r.id}/download`, "my-data.json")}>Download</Button> : null }]} /></Card>
    </div>
  );
}

export function FamilySettings() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["guardians"], queryFn: () => api<{ id: number; guardian_name: string; status: string; scopes: string[]; relationship_type: string }[]>("/me/guardians") });
  const [scopes, setScopes] = useState<Record<number, string[]>>({});
  const decide = useMutation({ mutationFn: (b: { id: number; decision: string; scopes?: string[] }) => api(`/me/guardians/${b.id}/decision`, { body: b }), onSuccess: () => qc.invalidateQueries({ queryKey: ["guardians"] }) });
  const ALL = [["progress", "Exam & rank"], ["colleges", "Saved colleges & choice lists"], ["counselling", "Counselling progress & deadlines"], ["fees", "Budget"], ["documents_status", "Document status (not files)"], ["mentor", "Mentor sessions"]];
  return (
    <div className="space-y-4">
      <Alert tone="info">Parents can request access from their own account. They see only what you allow — never your chats or document files.</Alert>
      {q.data?.map((g) => {
        const sel = scopes[g.id] ?? (g.scopes.length ? g.scopes : ["progress", "counselling"]);
        return (
          <Card key={g.id} className="card-pad">
            <div className="flex items-center justify-between"><p className="font-bold">{g.guardian_name} <span className="text-sm font-normal text-ink-500">({g.relationship_type})</span></p><StatusBadge status={g.status} /></div>
            <div className="mt-3 grid gap-2 sm:grid-cols-2">{ALL.map(([k, l]) => <Checkbox key={k} label={l} checked={sel.includes(k)} onChange={(v) => setScopes({ ...scopes, [g.id]: v ? [...sel, k] : sel.filter((x) => x !== k) })} />)}</div>
            <div className="mt-4 flex gap-2">
              <Button size="sm" onClick={() => decide.mutate({ id: g.id, decision: "approve", scopes: sel })}>{g.status === "approved" ? "Update access" : "Approve"}</Button>
              {g.status === "pending" && <Button size="sm" variant="ghost" onClick={() => decide.mutate({ id: g.id, decision: "reject" })}>Decline</Button>}
              {g.status === "approved" && <Button size="sm" variant="ghost" onClick={() => decide.mutate({ id: g.id, decision: "revoke" })}>Revoke</Button>}
            </div>
          </Card>
        );
      })}
      {q.data && !q.data.length && <Card><EmptyState title="No parent or guardian requests" /></Card>}
    </div>
  );
}
