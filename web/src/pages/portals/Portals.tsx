import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarPlus, Eye, Trash2 } from "lucide-react";
import { api, openProtected } from "@/lib/api";
import { Seo } from "@/lib/seo";
import { cx, dateTime, humanize, inr } from "@/lib/format";
import { Badge, Button, Card, CardHeader, Input, PageHeader, Select, Stat, StatusBadge, Textarea } from "@/components/ui/core";
import { Alert, EmptyState, ErrorState, PageLoader, useErrorToast, useToast } from "@/components/ui/feedback";
import { DataTable } from "@/components/ui/data";

const NoIndex = ({ title }: { title: string }) => <Seo title={title} path="/portal" description="PraveshIQ" noindex />;

type Summary = { student: { id: number; name: string }; scopes: string[]; progress?: Record<string, unknown>; saved_colleges?: { name: string; slug: string }[];
  choice_lists?: { name: string; authority: string; status: string; items: number }[]; counselling?: { authority: string; year: number; stage: string; next_actions: string[]; deadlines: { title: string; ends_at: string }[] }[];
  budget_per_year_inr?: number | null; documents?: Record<string, number>; mentor_sessions?: { status: string; starts_at: string; mentor: string }[] };

function StudentSummary({ s }: { s: Summary }) {
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      {s.progress && <Card className="card-pad"><h3 className="font-bold">Exam & profile</h3><dl className="mt-2 space-y-1 text-sm">{Object.entries(s.progress).map(([k, v]) => <div key={k} className="flex justify-between"><dt className="text-ink-500">{humanize(k)}</dt><dd>{v == null ? "—" : String(v)}</dd></div>)}</dl></Card>}
      {s.counselling && <Card className="card-pad"><h3 className="font-bold">Counselling</h3>{s.counselling.map((c) => <div key={c.authority + c.year} className="mt-2 text-sm"><p><b>{c.authority} {c.year}</b> — {c.stage}</p>{c.next_actions.map((a) => <p key={a} className="text-ink-500">• {a}</p>)}{c.deadlines.map((d) => <p key={d.title}>⏰ {d.title} · {dateTime(d.ends_at)}</p>)}</div>)}{!s.counselling.length && <p className="text-sm text-ink-500">Not started.</p>}</Card>}
      {s.saved_colleges && <Card className="card-pad"><h3 className="font-bold">Saved colleges</h3><ul className="mt-2 text-sm">{s.saved_colleges.map((c) => <li key={c.slug}><Link className="link" to={`/colleges/${c.slug}`}>{c.name}</Link></li>)}{!s.saved_colleges.length && <li className="text-ink-500">None.</li>}</ul>
        {s.choice_lists?.map((l) => <p key={l.name} className="mt-2 text-sm">Choice list <b>{l.name}</b> ({l.authority}) · {l.items} choices · <StatusBadge status={l.status} /></p>)}</Card>}
      {s.documents && <Card className="card-pad"><h3 className="font-bold">Documents</h3><div className="mt-2 flex flex-wrap gap-2">{Object.entries(s.documents).map(([k, v]) => <Badge key={k}>{humanize(k)}: {v}</Badge>)}{!Object.keys(s.documents).length && <p className="text-sm text-ink-500">None uploaded.</p>}</div></Card>}
      {s.budget_per_year_inr !== undefined && <Card className="card-pad"><h3 className="font-bold">Budget</h3><p className="text-sm">{s.budget_per_year_inr ? `₹${s.budget_per_year_inr.toLocaleString("en-IN")} per year` : "Not set"}</p></Card>}
      {s.mentor_sessions && <Card className="card-pad"><h3 className="font-bold">Mentor sessions</h3>{s.mentor_sessions.map((m, i) => <p key={i} className="text-sm">{dateTime(m.starts_at)} · {m.mentor} · {humanize(m.status)}</p>)}</Card>}
    </div>
  );
}

// ---------------------------------------------------------------- parent ----
export function ParentHome() {
  const qc = useQueryClient();
  const toast = useToast();
  const err = useErrorToast();
  const q = useQuery({ queryKey: ["children"], queryFn: () => api<{ link_id: number; status: string; scopes: string[]; student_name: string | null; student_id: number | null }[]>("/parent/students") });
  const [ident, setIdent] = useState("");
  const link = useMutation({ mutationFn: () => api<{ message: string }>("/parent/links", { body: { student_identifier: ident } }), onSuccess: (r) => { toast("success", r.message); setIdent(""); qc.invalidateQueries({ queryKey: ["children"] }); }, onError: (e) => err(e) });
  return (
    <>
      <NoIndex title="Parent portal" />
      <PageHeader title="Parent portal" subtitle="Follow your child's admission progress with their permission." />
      <Card className="card-pad"><form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); link.mutate(); }}>
        <Input label="Your child's registered email or mobile" value={ident} onChange={(e) => setIdent(e.target.value)} required /><Button loading={link.isPending}>Request access</Button></form>
        <p className="mt-2 text-xs text-ink-500">Your child approves the request and chooses what you can see.</p></Card>
      {q.error && <ErrorState error={q.error} />}
      <div className="mt-6 grid gap-4 md:grid-cols-2">{q.data?.map((c) => (
        <Card key={c.link_id} className="card-pad flex items-center justify-between"><div><p className="font-bold">{c.student_name ?? "Awaiting approval"}</p><StatusBadge status={c.status} /></div>
          {c.status === "approved" && c.student_id && <Link className="link" to={`/parent/students/${c.student_id}`}>View progress →</Link>}</Card>))}</div>
      {q.data && !q.data.length && <Card className="mt-6"><EmptyState title="No linked students yet" /></Card>}
    </>
  );
}

export function ParentStudent() {
  const { id = "" } = useParams();
  const q = useQuery({ queryKey: ["child", id], queryFn: () => api<Summary>(`/parent/students/${id}`) });
  if (q.isLoading) return <PageLoader />;
  if (q.error) return <ErrorState error={q.error} />;
  return (<><PageHeader title={q.data!.student.name} subtitle={`Shared with you: ${q.data!.scopes.map(humanize).join(", ") || "nothing yet"}`} crumbs={[{ label: "Parent portal", to: "/parent" }, { label: q.data!.student.name }]} /><StudentSummary s={q.data!} /></>);
}

// ---------------------------------------------------------------- mentor ----
export function MentorHome() {
  const qc = useQueryClient();
  const toast = useToast();
  const err = useErrorToast();
  const prof = useQuery({ queryKey: ["mprof"], queryFn: () => api<Record<string, unknown> | null>("/mentor/profile") });
  const slots = useQuery({ queryKey: ["slots"], queryFn: () => api<{ id: number; starts_at: string; status: string }[]>("/mentor/slots") });
  const bookings = useQuery({ queryKey: ["mbookings"], queryFn: () => api<{ id: number; student_name: string; student_id: number; starts_at: string; status: string; topic: string | null; meeting_url: string | null; mentor_notes: string | null }[]>("/mentor/bookings") });
  const earnings = useQuery({ queryKey: ["earnings"], queryFn: () => api<{ totals_paise: Record<string, number> }>("/mentor/earnings") });
  const [f, setF] = useState<Record<string, string>>({});
  const p = prof.data ?? {};
  const val = (k: string) => f[k] ?? (Array.isArray(p[k]) ? (p[k] as string[]).join(", ") : p[k] == null ? "" : String(p[k]));
  const save = useMutation({ mutationFn: () => api("/mentor/profile", { method: "PUT", body: { headline: val("headline"), bio: val("bio") || null, qualifications: val("qualifications") || null,
    specializations: val("specializations").split(",").map((s) => s.trim()).filter(Boolean), languages: val("languages").split(",").map((s) => s.trim()).filter(Boolean),
    experience_years: Number(val("experience_years") || 0), session_price_paise: Math.round(Number(val("price_rupees") || (Number(p.session_price_paise ?? 0) / 100)) * 100), session_minutes: Number(val("session_minutes") || 30) } }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["mprof"] }); toast("success", "Profile saved"); }, onError: (e) => err(e) });
  const [slotAt, setSlotAt] = useState("");
  const addSlot = useMutation({ mutationFn: () => api<{ created: number }>("/mentor/slots", { body: { starts_at: [new Date(slotAt).toISOString()] } }), onSuccess: () => { qc.invalidateQueries({ queryKey: ["slots"] }); setSlotAt(""); }, onError: (e) => err(e) });
  const delSlot = useMutation({ mutationFn: (id: number) => api(`/mentor/slots/${id}`, { method: "DELETE" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["slots"] }), onError: (e) => err(e) });
  const upd = useMutation({ mutationFn: (b: { id: number; body: Record<string, unknown> }) => api(`/mentor/bookings/${b.id}`, { method: "PATCH", body: b.body }), onSuccess: () => { qc.invalidateQueries({ queryKey: ["mbookings"] }); toast("success", "Updated"); }, onError: (e) => err(e) });
  if (prof.isLoading) return <PageLoader />;
  return (
    <>
      <NoIndex title="Mentor portal" />
      <PageHeader title="Mentor portal" subtitle={p.verification_status ? `Verification: ${humanize(String(p.verification_status))}${p.is_listed ? " · listed publicly" : ""}` : "Create your profile to apply."} />
      <div className="grid gap-4 sm:grid-cols-3">{["pending", "approved", "paid"].map((k) => <Stat key={k} label={`Earnings ${k}`} value={inr(earnings.data?.totals_paise?.[k] ?? 0)} />)}</div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card className="card-pad"><h2 className="font-bold">Profile</h2>
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <Input label="Headline" className="sm:col-span-2" value={val("headline")} onChange={(e) => setF({ ...f, headline: e.target.value })} />
            <Textarea label="Bio" className="sm:col-span-2" value={val("bio")} onChange={(e) => setF({ ...f, bio: e.target.value })} />
            <Textarea label="Qualifications (verified by our team)" className="sm:col-span-2" value={val("qualifications")} onChange={(e) => setF({ ...f, qualifications: e.target.value })} />
            <Input label="Specialisations (comma-separated)" value={val("specializations")} onChange={(e) => setF({ ...f, specializations: e.target.value })} />
            <Input label="Languages" value={val("languages")} onChange={(e) => setF({ ...f, languages: e.target.value })} />
            <Input label="Experience (years)" type="number" value={val("experience_years")} onChange={(e) => setF({ ...f, experience_years: e.target.value })} />
            <Input label="Price per session (₹)" type="number" value={f.price_rupees ?? (p.session_price_paise != null ? String(Number(p.session_price_paise) / 100) : "")} onChange={(e) => setF({ ...f, price_rupees: e.target.value })} />
            <Input label="Session length (min)" type="number" value={val("session_minutes")} onChange={(e) => setF({ ...f, session_minutes: e.target.value })} />
          </div>
          <Button className="mt-4" loading={save.isPending} onClick={() => save.mutate()}>Save profile</Button></Card>
        <Card><CardHeader title="Availability" />
          <form className="flex flex-wrap items-end gap-2 px-5 pt-4" onSubmit={(e) => { e.preventDefault(); if (slotAt) addSlot.mutate(); }}><Input label="Slot start" type="datetime-local" value={slotAt} onChange={(e) => setSlotAt(e.target.value)} /><Button icon={<CalendarPlus className="h-4 w-4" />} loading={addSlot.isPending}>Add slot</Button></form>
          <ul className="divide-y divide-ink-100 p-2">{slots.data?.map((s) => <li key={s.id} className="flex items-center justify-between px-3 py-2 text-sm">{dateTime(s.starts_at)} <span className="flex items-center gap-2"><StatusBadge status={s.status} />{s.status === "open" && <button aria-label="Delete slot" onClick={() => delSlot.mutate(s.id)}><Trash2 className="h-4 w-4 text-ink-400" /></button>}</span></li>)}</ul></Card>
      </div>
      <Card className="mt-6"><CardHeader title="Sessions" />
        <DataTable loading={bookings.isLoading} rows={bookings.data as never[]} rowKey={(r: { id: number }) => r.id} empty={<EmptyState title="No bookings yet" />} columns={[
          { key: "starts_at", header: "When", render: (r: { starts_at: string }) => dateTime(r.starts_at) },
          { key: "student_name", header: "Student", render: (r: { student_name: string; student_id: number; status: string }) => ["confirmed", "completed"].includes(r.status) ? <Link className="link" to={`/mentor/students/${r.student_id}`}>{r.student_name}</Link> : r.student_name },
          { key: "topic", header: "Topic" }, { key: "status", header: "Status", render: (r: { status: string }) => <StatusBadge status={r.status} /> },
          { key: "x", header: "", render: (r: { id: number; status: string; meeting_url: string | null }) => r.status === "confirmed" ? (
            <div className="flex flex-wrap gap-1"><Button size="sm" variant="secondary" onClick={() => { const u = prompt("Video meeting link (https://…)", r.meeting_url ?? ""); if (u !== null) upd.mutate({ id: r.id, body: { meeting_url: u } }); }}>Meeting link</Button>
              <Button size="sm" onClick={() => upd.mutate({ id: r.id, body: { status: "completed" } })}>Mark completed</Button><Button size="sm" variant="ghost" onClick={() => upd.mutate({ id: r.id, body: { status: "no_show" } })}>No-show</Button></div>) : null },
        ]} /></Card>
    </>
  );
}

function RecommendationForm({ studentId, base }: { studentId: string; base: "/mentor" | "/counsellor" }) {
  const toast = useToast();
  const err = useErrorToast();
  const qc = useQueryClient();
  const [f, setF] = useState({ topic: "general", body: "", follow_up_task: "" });
  const m = useMutation({ mutationFn: () => api(`${base}/students/${studentId}/recommendations`, { body: { ...f, follow_up_task: f.follow_up_task || null } }), onSuccess: () => { setF({ topic: "general", body: "", follow_up_task: "" }); toast("success", "Recommendation sent"); qc.invalidateQueries(); }, onError: (e) => err(e) });
  return (
    <Card className="card-pad"><h3 className="font-bold">Add a recommendation</h3><p className="text-xs text-ink-500">Logged and visible to the student. Cite the rule or document you relied on.</p>
      <div className="mt-3 space-y-3"><Select label="Topic" value={f.topic} onChange={(e) => setF({ ...f, topic: e.target.value })} options={["general", "document", "choice_list", "eligibility"].map((x) => ({ value: x, label: humanize(x) }))} />
        <Textarea label="Recommendation" value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} required /><Input label="Follow-up task for student (optional)" value={f.follow_up_task} onChange={(e) => setF({ ...f, follow_up_task: e.target.value })} />
        <Button loading={m.isPending} disabled={f.body.length < 5} onClick={() => m.mutate()}>Send</Button></div></Card>
  );
}

export function MentorStudent() {
  const { id = "" } = useParams();
  const q = useQuery({ queryKey: ["mstudent", id], queryFn: () => api<Summary & { shared_documents: { id: number; doc_type: string; filename: string; status: string }[]; recommendations: { id: number; topic: string; body: string; created_at: string }[] }>(`/mentor/students/${id}`) });
  if (q.isLoading) return <PageLoader />;
  if (q.error) return <ErrorState error={q.error} />;
  return (
    <>
      <PageHeader title={q.data!.student.name} crumbs={[{ label: "Mentor portal", to: "/mentor" }, { label: q.data!.student.name }]} />
      <StudentSummary s={q.data!} />
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card><CardHeader title="Documents shared with you" /><ul className="divide-y divide-ink-100">{q.data!.shared_documents.map((d) => <li key={d.id} className="flex items-center justify-between px-5 py-2 text-sm"><span>{humanize(d.doc_type)} · <StatusBadge status={d.status} /></span>
          <Button size="sm" variant="ghost" icon={<Eye className="h-4 w-4" />} onClick={() => openProtected(`/mentor/students/${id}/documents/${d.id}/file`)}>View</Button></li>)}{!q.data!.shared_documents.length && <li className="px-5 py-4 text-sm text-ink-500">The student hasn't shared documents.</li>}</ul></Card>
        <RecommendationForm studentId={id} base="/mentor" />
      </div>
    </>
  );
}

// ---------------------------------------------------------------- counsellor ----
export function CounsellorCases() {
  const [stage, setStage] = useState("");
  const q = useQuery({ queryKey: ["ccases", stage], queryFn: () => api<{ id: number; student_name: string; authority_code: string; year: number; stage_label: string; updated_at: string }[]>("/counsellor/cases", { query: { stage } }) });
  return (
    <>
      <NoIndex title="Counsellor portal" />
      <PageHeader title="My counselling cases" actions={<Link to="/counsellor/review" className="link">Document review queue →</Link>} />
      <Card><div className="p-4"><Select aria-label="Stage" value={stage} onChange={(e) => setStage(e.target.value)} placeholder="All stages" options={["not_started", "registered", "fee_paid", "choices_filled", "choices_locked", "allotted", "reported", "joined"].map((s) => ({ value: s, label: humanize(s) }))} /></div>
        <DataTable loading={q.isLoading} error={q.error} rows={q.data as never[]} rowKey={(r: { id: number }) => r.id} empty={<EmptyState title="No cases assigned to you" />} columns={[
          { key: "student_name", header: "Student", render: (r: { id: number; student_name: string }) => <Link className="link" to={`/counsellor/cases/${r.id}`}>{r.student_name}</Link> },
          { key: "authority_code", header: "Counselling", render: (r: { authority_code: string; year: number }) => `${r.authority_code} ${r.year}` }, { key: "stage_label", header: "Stage" }, { key: "updated_at", header: "Updated", render: (r: { updated_at: string }) => dateTime(r.updated_at) }]} /></Card>
    </>
  );
}

type CaseChoiceList = { id: number; name: string; status: string; validation: { errors?: string[]; warnings?: string[] }; items: { position: number; college: string; quota: string; classification: string | null }[] };

export function CounsellorCase() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["ccase", id], queryFn: () => api<Omit<Summary, "choice_lists"> & { case: { id: number; notes: string | null; user_id: number }; choice_lists: CaseChoiceList[];
    documents: { id: number; doc_type: string; status: string }[] }>(`/counsellor/cases/${id}`) });
  const [notes, setNotes] = useState<string | null>(null);
  const saveNotes = useMutation({ mutationFn: () => api(`/counsellor/cases/${id}`, { method: "PATCH", body: { notes } }), onSuccess: () => toast("success", "Notes saved") });
  const review = useMutation({ mutationFn: (b: { lid: number; note: string }) => api(`/counsellor/choice-lists/${b.lid}/review`, { body: { note: b.note } }), onSuccess: () => { qc.invalidateQueries({ queryKey: ["ccase", id] }); toast("success", "Review sent"); } });
  if (q.isLoading) return <PageLoader />;
  if (q.error) return <ErrorState error={q.error} />;
  const d = q.data!;
  return (
    <>
      <PageHeader title={d.student.name} crumbs={[{ label: "Cases", to: "/counsellor" }, { label: d.student.name }]} />
      <StudentSummary s={{ ...d, choice_lists: undefined, documents: d.documents.reduce<Record<string, number>>((acc, x) => ({ ...acc, [x.status]: (acc[x.status] ?? 0) + 1 }), {}) }} />
      <div className="mt-6 space-y-6">
        {d.choice_lists.map((l) => (
          <Card key={l.id}><CardHeader title={`Choice list: ${l.name}`} subtitle={`${l.items.length} choices · ${humanize(l.status)}`} action={<Button size="sm" onClick={() => { const n = prompt("Review note for the student"); if (n) review.mutate({ lid: l.id, note: n }); }}>Send review</Button>} />
            {!!l.validation.warnings?.length && <div className="px-5 pt-3"><Alert tone="warn">{l.validation.warnings.slice(0, 4).map((w) => <p key={w}>{w}</p>)}</Alert></div>}
            <ol className="max-h-72 divide-y divide-ink-100 overflow-y-auto text-sm">{l.items.map((i) => <li key={i.position} className="px-5 py-2">{i.position}. {i.college} · {i.quota} {i.classification && <Badge>{humanize(i.classification)}</Badge>}</li>)}</ol></Card>
        ))}
        <div className="grid gap-6 lg:grid-cols-2">
          <Card className="card-pad"><h3 className="font-bold">Case notes (internal)</h3><Textarea value={notes ?? d.case.notes ?? ""} onChange={(e) => setNotes(e.target.value)} /><Button className="mt-3" loading={saveNotes.isPending} onClick={() => saveNotes.mutate()}>Save notes</Button></Card>
          <RecommendationForm studentId={String(d.student.id)} base="/counsellor" />
        </div>
      </div>
    </>
  );
}

// ---------------------------------------------------------------- document review queue ----
export function ReviewQueue() {
  const [status, setStatus] = useState("pending_manual_review");
  const [sel, setSel] = useState<number | null>(null);
  const q = useQuery({ queryKey: ["review", status], queryFn: () => api<{ id: number; student_name: string; doc_label: string; status: string; created_at: string; checks: { status: string }[] }[]>("/review/documents", { query: { status } }) });
  return (
    <>
      <NoIndex title="Document review" />
      <PageHeader title="Document review queue" subtitle="Automated checks assist you; your decision is the verification of record." />
      <div className="grid gap-6 lg:grid-cols-[1fr_1.2fr]">
        <Card><div className="p-4"><Select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value)} options={["pending_manual_review", "correction_required", "verified", "rejected"].map((s) => ({ value: s, label: humanize(s) }))} /></div>
          <ul className="divide-y divide-ink-100">{q.data?.map((d) => (
            <li key={d.id}><button onClick={() => setSel(d.id)} className={cx("w-full px-5 py-3 text-left hover:bg-ink-50", sel === d.id && "bg-royal-50")}>
              <p className="font-semibold">{d.student_name} · {d.doc_label}</p><p className="text-xs text-ink-500">{dateTime(d.created_at)} · {d.checks.filter((c) => c.status === "fail").length} failed checks</p></button></li>))}</ul>
          {q.data && !q.data.length && <EmptyState title="Queue is empty" />}</Card>
        {sel ? <ReviewPanel id={sel} onDone={() => setSel(null)} /> : <Card><EmptyState title="Select a document" /></Card>}
      </div>
    </>
  );
}

function ReviewPanel({ id, onDone }: { id: number; onDone: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const err = useErrorToast();
  const q = useQuery({ queryKey: ["reviewdoc", id], queryFn: () => api<{ document: { doc_type: string; filename: string; checks: { code: string; status: string; message: string }[]; extracted: Record<string, unknown> }; ocr_text: string; student: Record<string, unknown> }>(`/review/documents/${id}`) });
  const [comment, setComment] = useState("");
  const decide = useMutation({ mutationFn: (decision: string) => api(`/review/documents/${id}/decision`, { body: { decision, comment: comment || null } }), onSuccess: () => { toast("success", "Decision recorded"); qc.invalidateQueries({ queryKey: ["review"] }); onDone(); }, onError: (e) => err(e) });
  if (q.isLoading) return <Card><PageLoader /></Card>;
  if (q.error) return <ErrorState error={q.error} />;
  const d = q.data!;
  return (
    <Card className="card-pad space-y-4">
      <div className="flex items-center justify-between"><h2 className="font-bold">{humanize(d.document.doc_type)}</h2><Button size="sm" variant="secondary" icon={<Eye className="h-4 w-4" />} onClick={() => openProtected(`/review/documents/${id}/file`)}>Open file</Button></div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div><p className="text-sm font-semibold">Profile</p><dl className="text-sm">{Object.entries(d.student).map(([k, v]) => <div key={k} className="flex justify-between"><dt className="text-ink-500">{humanize(k)}</dt><dd>{String(v ?? "—")}</dd></div>)}</dl></div>
        <div><p className="text-sm font-semibold">Extracted</p><dl className="text-sm">{Object.entries(d.document.extracted).map(([k, v]) => <div key={k} className="flex justify-between"><dt className="text-ink-500">{humanize(k)}</dt><dd>{String(v)}</dd></div>)}</dl></div>
      </div>
      <ul className="space-y-1 text-sm">{d.document.checks.map((c) => <li key={c.code} className="flex gap-2"><StatusBadge status={c.status} />{c.message}</li>)}</ul>
      <details><summary className="cursor-pointer text-sm font-semibold">OCR text</summary><pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap rounded-xl bg-ink-50 p-3 text-xs">{d.ocr_text || "(none)"}</pre></details>
      <Textarea label="Comment to student (required to reject or request correction)" value={comment} onChange={(e) => setComment(e.target.value)} />
      <div className="flex flex-wrap gap-2"><Button loading={decide.isPending} onClick={() => decide.mutate("verified")}>Verify</Button><Button variant="secondary" onClick={() => decide.mutate("correction_required")}>Request correction</Button><Button variant="danger" onClick={() => decide.mutate("rejected")}>Reject</Button></div>
    </Card>
  );
}
