import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Bot, Camera, Copy, Download, FileUp, Mic, Plus, Send, ThumbsDown, ThumbsUp, Trash2, Upload, Volume2 } from "lucide-react";
import { api, download, openProtected, API_BASE } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Q } from "@/lib/queries";
import { Seo } from "@/lib/seo";
import { CLASS_STYLE, cx, date, dateTime, humanize } from "@/lib/format";
import { Markdown } from "@/lib/markdown";
import { Badge, Button, ButtonLink, Card, CardHeader, Checkbox, Input, PageHeader, Select, StatusBadge, Textarea } from "@/components/ui/core";
import { Alert, EmptyState, ErrorState, Modal, PageLoader, Spinner, useConfirm, useErrorToast, useToast } from "@/components/ui/feedback";

const NoIndex = ({ title }: { title: string }) => <Seo title={title} path="/app" description="PraveshIQ" noindex />;

// ---------------------------------------------------------------- choice filling ----
type ChoiceItem = { id: number; position: number; college_id: number; quota_code: string; classification: string | null; reason: { why?: string[]; latest_closing_rank?: number };
  college: { name: string; slug: string; state_code: string; institution_type: string } | null };
type ChoiceList = { id: number; name: string; authority_code: string; course_code: string; year: number; round: string; strategy: string; status: string; confirmed_at: string | null;
  validation: { valid?: boolean; errors?: string[]; warnings?: string[]; count?: number }; reviewer_note: string | null; items: ChoiceItem[] };

export function ChoiceFillingPage() {
  const ref = useQuery(Q.reference());
  const qc = useQueryClient();
  const toast = useToast();
  const err = useErrorToast();
  const confirm = useConfirm();
  const q = useQuery({ queryKey: ["choice-lists"], queryFn: () => api<{ strategies: Record<string, string>; lists: ChoiceList[] }>("/me/choice-lists") });
  const [selected, setSelected] = useState<number | null>(null);
  const [creating, setCreating] = useState(false);
  const [nf, setNf] = useState({ name: "Round 1 plan", authority_code: "MCC", course_code: "MBBS", year: String(new Date().getFullYear()), round: "R1" });
  const [strategy, setStrategy] = useState("preference_first");
  const [excluded, setExcluded] = useState<{ college: string; quota: string; reason: string }[]>([]);
  const list = q.data?.lists.find((l) => l.id === selected) ?? q.data?.lists[0];
  const refresh = () => qc.invalidateQueries({ queryKey: ["choice-lists"] });
  const create = useMutation({ mutationFn: () => api<ChoiceList>("/me/choice-lists", { body: { ...nf, year: Number(nf.year) } }), onSuccess: (l) => { setCreating(false); setSelected(l.id); refresh(); }, onError: (e) => err(e) });
  const gen = useMutation({ mutationFn: () => api<ChoiceList & { excluded: typeof excluded }>(`/me/choice-lists/${list!.id}/generate`, { body: { strategy } }),
    onSuccess: (r) => { setExcluded(r.excluded); refresh(); toast("success", `Generated ${r.items.length} choices`); }, onError: (e) => err(e) });
  const save = useMutation({ mutationFn: (items: { college_id: number; quota_code: string }[]) => api(`/me/choice-lists/${list!.id}/items`, { method: "PUT", body: { items } }), onSuccess: refresh, onError: (e) => err(e) });
  const conf = useMutation({ mutationFn: () => api(`/me/choice-lists/${list!.id}/confirm`, { body: { i_understand_this_is_not_an_official_submission: true } }), onSuccess: () => { refresh(); toast("success", "List marked as final"); }, onError: (e) => err(e) });
  const dup = useMutation({ mutationFn: () => api<ChoiceList>(`/me/choice-lists/${list!.id}/duplicate`, { method: "POST" }), onSuccess: (l) => { setSelected(l.id); refresh(); } });
  const del = useMutation({ mutationFn: (id: number) => api(`/me/choice-lists/${id}`, { method: "DELETE" }), onSuccess: () => { setSelected(null); refresh(); } });
  const move = (idx: number, dir: -1 | 1) => {
    if (!list) return;
    const items = list.items.map((i) => ({ college_id: i.college_id, quota_code: i.quota_code }));
    const j = idx + dir;
    if (j < 0 || j >= items.length) return;
    [items[idx], items[j]] = [items[j], items[idx]];
    save.mutate(items);
  };
  const remove = (idx: number) => list && save.mutate(list.items.filter((_, i) => i !== idx).map((i) => ({ college_id: i.college_id, quota_code: i.quota_code })));
  if (q.isLoading) return <PageLoader />;
  if (q.error) return <ErrorState error={q.error} />;
  const locked = list?.status === "confirmed";
  return (
    <>
      <NoIndex title="Choice filling" />
      <PageHeader title="Choice-filling simulator" subtitle="Plan and validate your preference list. You fill and lock choices yourself on the official portal." actions={<Button icon={<Plus className="h-4 w-4" />} onClick={() => setCreating(true)}>New list</Button>} />
      {!q.data!.lists.length && <Card><EmptyState title="No choice lists yet" body="Create a list for a counselling round, generate options from a strategy, then reorder and validate." action={<Button onClick={() => setCreating(true)}>Create first list</Button>} /></Card>}
      {list && (
        <div className="grid gap-6 lg:grid-cols-[260px_1fr]">
          <Card className="h-fit p-2">
            {q.data!.lists.map((l) => (
              <button key={l.id} onClick={() => setSelected(l.id)} className={cx("w-full rounded-xl px-3 py-2.5 text-left", l.id === list.id ? "bg-royal-50" : "hover:bg-ink-50")}>
                <p className="text-sm font-semibold">{l.name}</p><p className="text-xs text-ink-500">{l.authority_code} · {l.year} · {l.round} · {l.items.length} choices</p><StatusBadge status={l.status} />
              </button>
            ))}
          </Card>
          <div className="space-y-4">
            <Card className="card-pad">
              <div className="flex flex-wrap items-end gap-3">
                <Select label="Strategy" value={strategy} onChange={(e) => setStrategy(e.target.value)} options={Object.entries(q.data!.strategies).map(([k]) => ({ value: k, label: humanize(k) }))} disabled={locked} />
                <Button onClick={() => gen.mutate()} loading={gen.isPending} disabled={locked}>Generate from strategy</Button>
                <Button variant="secondary" onClick={() => download(`/me/choice-lists/${list.id}/export`, `choice-list-${list.id}.csv`)} icon={<Download className="h-4 w-4" />}>Export CSV</Button>
                <Button variant="secondary" onClick={() => dup.mutate()} icon={<Copy className="h-4 w-4" />}>Duplicate</Button>
                <Button variant="ghost" onClick={async () => { if (await confirm({ title: "Delete this list?", danger: true, confirmLabel: "Delete" })) del.mutate(list.id); }} icon={<Trash2 className="h-4 w-4" />}>Delete</Button>
              </div>
              <p className="mt-2 text-xs text-ink-500">{q.data!.strategies[strategy]}</p>
            </Card>
            {list.validation?.errors?.length ? <Alert tone="error" title="Fix before confirming">{list.validation.errors.map((e) => <p key={e}>{e}</p>)}</Alert> : null}
            {list.validation?.warnings?.length ? <Alert tone="warn" title="Review these">{list.validation.warnings.slice(0, 6).map((e) => <p key={e}>{e}</p>)}</Alert> : null}
            {list.reviewer_note && <Alert tone="info" title="Counsellor review">{list.reviewer_note}</Alert>}
            <Card>
              <CardHeader title={`${list.name} · ${list.items.length} choices`} subtitle={locked ? `Confirmed ${dateTime(list.confirmed_at)} — duplicate it to make changes.` : "Use the arrows to reorder. Allotment always gives your highest available preference."}
                action={!locked && list.items.length > 0 && <Button size="sm" onClick={async () => { if (await confirm({ title: "Mark this list as final?", body: "This does NOT submit or lock choices on the official counselling portal. You must enter and lock them there yourself before the deadline.", confirmLabel: "I understand — confirm" })) conf.mutate(); }} loading={conf.isPending}>Confirm list</Button>} />
              {save.isPending && <div className="px-5 pt-3"><Spinner /></div>}
              <ol className="divide-y divide-ink-100">
                {list.items.map((it, idx) => (
                  <li key={it.id} className="flex items-start gap-3 px-4 py-3">
                    <span className="mt-0.5 w-8 shrink-0 text-right font-display font-bold text-ink-400">{it.position}</span>
                    <div className="min-w-0 flex-1">
                      <Link to={`/app/colleges/${it.college?.slug}`} className="font-semibold hover:text-royal-700">{it.college?.name}</Link>
                      <p className="text-xs text-ink-500">{it.college?.state_code} · {it.quota_code}{it.reason?.latest_closing_rank ? ` · last closing ${it.reason.latest_closing_rank.toLocaleString("en-IN")}` : ""}</p>
                      {it.reason?.why && <p className="mt-1 text-xs text-ink-500">{it.reason.why.slice(1, 3).join(" ")}</p>}
                    </div>
                    {it.classification && <span className={cx("hidden rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset sm:inline", CLASS_STYLE[it.classification])}>{humanize(it.classification)}</span>}
                    {!locked && <div className="flex shrink-0 gap-1">
                      <button aria-label="Move up" className="rounded-lg p-1.5 hover:bg-ink-100 disabled:opacity-30" disabled={idx === 0} onClick={() => move(idx, -1)}><ArrowUp className="h-4 w-4" /></button>
                      <button aria-label="Move down" className="rounded-lg p-1.5 hover:bg-ink-100 disabled:opacity-30" disabled={idx === list.items.length - 1} onClick={() => move(idx, 1)}><ArrowDown className="h-4 w-4" /></button>
                      <button aria-label="Remove" className="rounded-lg p-1.5 text-rose-600 hover:bg-rose-50" onClick={() => remove(idx)}><Trash2 className="h-4 w-4" /></button>
                    </div>}
                  </li>
                ))}
              </ol>
              {!list.items.length && <EmptyState title="Empty list" body="Generate from a strategy to start. Your profile AIR is used." />}
            </Card>
            {excluded.length > 0 && <Card><CardHeader title="Excluded options" subtitle="Not eligible under verified rules" /><ul className="divide-y divide-ink-100 text-sm">{excluded.map((x, i) => <li key={i} className="px-5 py-2">{x.college} · {x.quota} — {x.reason}</li>)}</ul></Card>}
          </div>
        </div>
      )}
      <Modal open={creating} onClose={() => setCreating(false)} title="New choice list" footer={<><Button variant="secondary" onClick={() => setCreating(false)}>Cancel</Button><Button loading={create.isPending} onClick={() => create.mutate()}>Create</Button></>}>
        <div className="grid gap-4 sm:grid-cols-2">
          <Input label="Name" value={nf.name} onChange={(e) => setNf({ ...nf, name: e.target.value })} className="sm:col-span-2" />
          <Select label="Counselling" value={nf.authority_code} onChange={(e) => setNf({ ...nf, authority_code: e.target.value })} options={(ref.data?.authorities ?? []).map((a) => ({ value: a.code, label: a.name }))} />
          <Select label="Course" value={nf.course_code} onChange={(e) => setNf({ ...nf, course_code: e.target.value })} options={(ref.data?.courses ?? []).map((c) => ({ value: c.code, label: c.name }))} />
          <Input label="Year" type="number" value={nf.year} onChange={(e) => setNf({ ...nf, year: e.target.value })} />
          <Select label="Round" value={nf.round} onChange={(e) => setNf({ ...nf, round: e.target.value })} options={["R1", "R2", "R3", "MOPUP", "STRAY"].map((r) => ({ value: r, label: r }))} />
        </div>
      </Modal>
    </>
  );
}

// ---------------------------------------------------------------- counselling tracker ----
type Case = { id: number; authority_code: string; course_code: string; year: number; stage: string; stage_label: string; registration_no: string | null; registration_fee_paid: boolean;
  current_round: string | null; reported: boolean; joined: boolean; notes: string | null; reporting_deadline: string | null; allotted_college?: { name: string; slug: string } | null; allotted_quota: string | null;
  stages: { key: string; label: string; done: boolean }[]; next_actions: string[]; upcoming_deadlines: { id: number; title: string; event_type: string; ends_at: string }[]; events: { id: number; at: string; kind: string; detail: Record<string, string> }[] };

export function CounsellingPage() {
  const ref = useQuery(Q.reference());
  const qc = useQueryClient();
  const err = useErrorToast();
  const toast = useToast();
  const q = useQuery({ queryKey: ["cases"], queryFn: () => api<Case[]>("/me/counselling") });
  const [nf, setNf] = useState({ authority_code: "MCC", course_code: "MBBS", year: String(new Date().getFullYear()) });
  const [edit, setEdit] = useState<Case | null>(null);
  const [ef, setEf] = useState<Record<string, unknown>>({});
  const create = useMutation({ mutationFn: () => api("/me/counselling", { body: { ...nf, year: Number(nf.year) } }), onSuccess: () => qc.invalidateQueries({ queryKey: ["cases"] }), onError: (e) => err(e) });
  const upd = useMutation({ mutationFn: (b: { id: number; body: Record<string, unknown> }) => api(`/me/counselling/${b.id}`, { method: "PATCH", body: b.body }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["cases"] }); setEdit(null); toast("success", "Tracker updated"); }, onError: (e) => err(e) });
  if (q.isLoading) return <PageLoader />;
  return (
    <>
      <NoIndex title="Counselling tracker" />
      <PageHeader title="Counselling tracker" subtitle="Track each counselling process. Reminders are sent only for verified official deadlines." />
      <Card className="card-pad mb-6">
        <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
          <Select label="Counselling" value={nf.authority_code} onChange={(e) => setNf({ ...nf, authority_code: e.target.value })} options={(ref.data?.authorities ?? []).map((a) => ({ value: a.code, label: a.name }))} />
          <Select label="Course" value={nf.course_code} onChange={(e) => setNf({ ...nf, course_code: e.target.value })} options={(ref.data?.courses ?? []).map((c) => ({ value: c.code, label: c.name }))} />
          <Input label="Year" type="number" value={nf.year} onChange={(e) => setNf({ ...nf, year: e.target.value })} />
          <Button loading={create.isPending} icon={<Plus className="h-4 w-4" />}>Track this counselling</Button>
        </form>
      </Card>
      {q.error && <ErrorState error={q.error} />}
      <div className="space-y-6">
        {q.data?.map((c) => (
          <Card key={c.id}>
            <CardHeader title={`${c.authority_code} · ${c.course_code} · ${c.year}`} subtitle={`Stage: ${c.stage_label}${c.registration_no ? ` · Reg. ${c.registration_no}` : ""}`}
              action={<Button size="sm" variant="secondary" onClick={() => { setEdit(c); setEf({ stage: c.stage, registration_no: c.registration_no ?? "", current_round: c.current_round ?? "", reporting_deadline: c.reporting_deadline?.slice(0, 16) ?? "", notes: c.notes ?? "" }); }}>Update</Button>} />
            <div className="scrollbar-thin flex gap-2 overflow-x-auto p-5">
              {c.stages.map((s, i) => (
                <div key={s.key} className="flex min-w-[120px] items-center gap-2">
                  <span className={cx("grid h-7 w-7 shrink-0 place-items-center rounded-full text-xs font-bold", s.done ? "bg-emerald-500 text-white" : "bg-ink-100 text-ink-500")}>{i + 1}</span>
                  <span className={cx("text-xs font-medium", s.done ? "text-ink-900" : "text-ink-400")}>{s.label}</span>
                </div>
              ))}
            </div>
            <div className="grid gap-6 border-t border-ink-100 p-5 md:grid-cols-2">
              <div><p className="text-sm font-bold">Next actions</p><ul className="mt-2 space-y-1 text-sm text-ink-600">{c.next_actions.map((a) => <li key={a}>• {a}</li>)}{!c.next_actions.length && <li>Nothing pending.</li>}</ul>
                {c.allotted_college && <p className="mt-3 text-sm">Allotted: <Link className="link" to={`/app/colleges/${c.allotted_college.slug}`}>{c.allotted_college.name}</Link> ({c.allotted_quota})</p>}</div>
              <div><p className="text-sm font-bold">Verified upcoming deadlines</p><ul className="mt-2 space-y-1 text-sm">{c.upcoming_deadlines.map((d) => <li key={d.id}><b>{d.title}</b> — {dateTime(d.ends_at)}</li>)}{!c.upcoming_deadlines.length && <li className="text-ink-500">None published for the next 60 days.</li>}</ul></div>
            </div>
            <details className="border-t border-ink-100 px-5 py-3 text-sm"><summary className="cursor-pointer font-semibold">History</summary>
              <ul className="mt-2 space-y-1 text-ink-600">{c.events.map((e) => <li key={e.id}>{dateTime(e.at)} — {humanize(e.kind)} {Object.entries(e.detail).map(([k, v]) => `${k}: ${v}`).join(", ")}</li>)}</ul></details>
          </Card>
        ))}
        {!q.data?.length && <Card><EmptyState title="No counselling tracked yet" body="Add the counselling processes you're registering for (e.g. MCC and your state)." /></Card>}
      </div>
      <Modal open={!!edit} onClose={() => setEdit(null)} title="Update tracker" footer={<><Button variant="secondary" onClick={() => setEdit(null)}>Cancel</Button><Button loading={upd.isPending} onClick={() => upd.mutate({ id: edit!.id, body: { ...ef, current_round: ef.current_round || null, reporting_deadline: ef.reporting_deadline ? new Date(String(ef.reporting_deadline)).toISOString() : null } })}>Save</Button></>}>
        {edit && <div className="grid gap-4 sm:grid-cols-2">
          <Select label="Stage" value={String(ef.stage)} onChange={(e) => setEf({ ...ef, stage: e.target.value })} options={edit.stages.map((s) => ({ value: s.key, label: s.label })).concat([{ value: "withdrawn", label: "Withdrawn / resigned" }])} />
          <Input label="Registration number" value={String(ef.registration_no)} onChange={(e) => setEf({ ...ef, registration_no: e.target.value })} />
          <Select label="Current round" value={String(ef.current_round)} onChange={(e) => setEf({ ...ef, current_round: e.target.value })} placeholder="—" options={["R1", "R2", "R3", "MOPUP", "STRAY"].map((r) => ({ value: r, label: r }))} />
          <Input label="Reporting deadline" type="datetime-local" value={String(ef.reporting_deadline)} onChange={(e) => setEf({ ...ef, reporting_deadline: e.target.value })} />
          <Textarea label="Notes" className="sm:col-span-2" value={String(ef.notes)} onChange={(e) => setEf({ ...ef, notes: e.target.value })} />
        </div>}
      </Modal>
    </>
  );
}

// ---------------------------------------------------------------- documents ----
type Doc = { id: number; doc_type: string; filename: string; mime: string; size_bytes: number; status: string; checks: { code: string; status: string; message: string }[];
  extracted: Record<string, unknown>; reviewer_comment: string | null; created_at: string; share_with_mentor: boolean; detected_type: string | null };

function uploadWithProgress(form: FormData, onProgress: (p: number) => void): Promise<Doc> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE}/me/documents`);
    const token = (window as unknown as { __piqAccess?: string }).__piqAccess;
    if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(Math.round((e.loaded / e.total) * 100));
    xhr.onload = () => { const body = JSON.parse(xhr.responseText || "{}"); if (xhr.status < 300) resolve(body); else reject(new Error(body?.error?.message ?? "Upload failed")); };
    xhr.onerror = () => reject(new Error("Network error during upload"));
    xhr.send(form);
  });
}

export function DocumentsPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const err = useErrorToast();
  const confirm = useConfirm();
  const q = useQuery({ queryKey: ["documents"], queryFn: () => api<{ types: Record<string, string>; documents: Doc[] }>("/me/documents"),
    refetchInterval: (query) => (query.state.data?.documents.some((d) => d.status === "processing") ? 4000 : false) });
  const [docType, setDocType] = useState("neet_scorecard");
  const [progress, setProgress] = useState<number | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const camRef = useRef<HTMLInputElement>(null);
  const del = useMutation({ mutationFn: (id: number) => api(`/me/documents/${id}`, { method: "DELETE" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["documents"] }) });
  const share = useMutation({ mutationFn: (d: Doc) => api(`/me/documents/${d.id}`, { method: "PATCH", body: { share_with_mentor: !d.share_with_mentor } }), onSuccess: () => qc.invalidateQueries({ queryKey: ["documents"] }) });
  const onFile = async (f: File | undefined, replaces?: number) => {
    if (!f) return;
    if (f.size > 10 * 1024 * 1024) return toast("error", "File is larger than 10 MB.");
    const form = new FormData();
    form.append("doc_type", docType);
    form.append("file", f);
    if (replaces) form.append("replaces_id", String(replaces));
    setProgress(0);
    try {
      await api("/auth/me"); // ensures a fresh access token before the raw XHR
      await uploadWithProgress(form, setProgress);
      toast("success", "Uploaded. Checks are running.");
      qc.invalidateQueries({ queryKey: ["documents"] });
    } catch (e) { err(e); } finally { setProgress(null); if (fileRef.current) fileRef.current.value = ""; }
  };
  return (
    <>
      <NoIndex title="Documents" />
      <PageHeader title="Document centre" subtitle="Automatic checks help you catch problems early. A trained reviewer confirms — automated checks are never official verification." />
      <Card className="card-pad">
        <div className="flex flex-wrap items-end gap-3">
          <Select label="Document type" value={docType} onChange={(e) => setDocType(e.target.value)} options={Object.entries(q.data?.types ?? {}).map(([v, l]) => ({ value: v, label: l }))} />
          <input ref={fileRef} type="file" accept="application/pdf,image/jpeg,image/png,image/webp" className="hidden" onChange={(e) => onFile(e.target.files?.[0])} />
          <input ref={camRef} type="file" accept="image/*" capture="environment" className="hidden" onChange={(e) => onFile(e.target.files?.[0])} />
          <Button icon={<Upload className="h-4 w-4" />} onClick={() => fileRef.current?.click()} loading={progress !== null}>Upload file</Button>
          <Button variant="secondary" icon={<Camera className="h-4 w-4" />} onClick={() => camRef.current?.click()}>Use camera</Button>
        </div>
        {progress !== null && <div className="mt-3 h-2 overflow-hidden rounded-full bg-ink-100"><div className="h-full bg-royal-600 transition-all" style={{ width: `${progress}%` }} /></div>}
        <p className="mt-2 text-xs text-ink-500">PDF, JPG, PNG or WEBP up to 10 MB. Photos are re-encoded to remove location metadata.</p>
      </Card>
      {q.error && <ErrorState error={q.error} />}
      <div className="mt-6 grid gap-4 md:grid-cols-2">
        {q.data?.documents.map((d) => (
          <Card key={d.id} className="card-pad">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0"><p className="font-bold">{q.data!.types[d.doc_type]}</p><p className="truncate text-xs text-ink-500">{d.filename} · {(d.size_bytes / 1024).toFixed(0)} KB · {date(d.created_at)}</p></div>
              <StatusBadge status={d.status} />
            </div>
            {d.status === "processing" && <p className="mt-3 flex items-center gap-2 text-sm text-ink-500"><Spinner className="h-4 w-4" />Running checks…</p>}
            <ul className="mt-3 space-y-1.5 text-sm">{d.checks.map((c) => <li key={c.code} className="flex gap-2"><StatusBadge status={c.status} /><span className="text-ink-700">{c.message}</span></li>)}</ul>
            {d.reviewer_comment && <Alert tone={d.status === "verified" ? "success" : "warn"} title="Reviewer">{d.reviewer_comment}</Alert>}
            <div className="mt-4 flex flex-wrap gap-2">
              <Button size="sm" variant="secondary" onClick={() => openProtected(`/me/documents/${d.id}/file`)}>View</Button>
              {["correction_required", "rejected"].includes(d.status) && <Button size="sm" icon={<FileUp className="h-4 w-4" />} onClick={() => { setDocType(d.doc_type); const i = document.createElement("input"); i.type = "file"; i.accept = "application/pdf,image/*"; i.onchange = () => onFile(i.files?.[0], d.id); i.click(); }}>Re-upload</Button>}
              <Button size="sm" variant="ghost" onClick={() => share.mutate(d)}>{d.share_with_mentor ? "Stop sharing with mentor" : "Share with mentor"}</Button>
              <Button size="sm" variant="ghost" onClick={async () => { if (await confirm({ title: "Delete document?", body: "The file is permanently removed.", danger: true, confirmLabel: "Delete" })) del.mutate(d.id); }} icon={<Trash2 className="h-4 w-4" />}>Delete</Button>
            </div>
          </Card>
        ))}
      </div>
      {q.data && !q.data.documents.length && <Card className="mt-6"><EmptyState title="No documents yet" body="Start with your NEET scorecard, Class 10 and 12 marksheets, ID proof, photograph and signature." /></Card>}
    </>
  );
}

// ---------------------------------------------------------------- AI mentor ----
type Msg = { id: number; role: string; content: string; citations: { title?: string; url?: string; year?: number }[]; tool_calls: { name: string; ok: boolean }[]; mode: string; created_at: string; feedback?: number | null };

type SpeechRec = { lang: string; interimResults: boolean; start: () => void; onresult: (e: { results: { 0: { transcript: string } }[] }) => void; onerror: () => void; onend: () => void };

export function AiMentorPage() {
  const { id } = useParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const err = useErrorToast();
  const { user } = useAuth();
  const convs = useQuery({ queryKey: ["convs"], queryFn: () => api<{ id: number; title: string; updated_at: string }[]>("/me/ai/conversations") });
  const conv = useQuery({ queryKey: ["conv", id], queryFn: () => api<{ messages: Msg[] }>(`/me/ai/conversations/${id}`), enabled: !!id });
  const [text, setText] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [listening, setListening] = useState(false);
  const bottom = useRef<HTMLDivElement>(null);
  const ask = useMutation({
    mutationFn: (message: string) => api<{ conversation_id: number; message: Msg; remaining_today: number | null }>("/me/ai/ask", { body: { message, conversation_id: id ? Number(id) : undefined } }),
    onMutate: (m) => setPending(m),
    onSuccess: (r) => { setPending(null); qc.invalidateQueries({ queryKey: ["convs"] }); if (!id) nav(`/app/mentor/${r.conversation_id}`); else qc.invalidateQueries({ queryKey: ["conv", id] }); },
    onError: (e) => { setPending(null); err(e); },
  });
  const fb = useMutation({ mutationFn: (b: { id: number; value: number }) => api(`/me/ai/messages/${b.id}/feedback`, { body: { value: b.value } }), onSuccess: () => qc.invalidateQueries({ queryKey: ["conv", id] }) });
  const delConv = useMutation({ mutationFn: (cid: number) => api(`/me/ai/conversations/${cid}`, { method: "DELETE" }), onSuccess: () => { qc.invalidateQueries({ queryKey: ["convs"] }); nav("/app/mentor"); } });
  useEffect(() => bottom.current?.scrollIntoView({ behavior: "smooth" }), [conv.data, pending]);
  const msgs = id ? conv.data?.messages ?? [] : [];
  const send = () => { const t = text.trim(); if (!t || ask.isPending) return; setText(""); ask.mutate(t); };
  const SR = typeof window !== "undefined" ? ((window as unknown as { SpeechRecognition?: new () => SpeechRec; webkitSpeechRecognition?: new () => SpeechRec }).SpeechRecognition ?? (window as unknown as { webkitSpeechRecognition?: new () => SpeechRec }).webkitSpeechRecognition) : undefined;
  const listen = () => {
    if (!SR) return;
    const r = new SR();
    r.lang = user?.preferred_language === "hi" ? "hi-IN" : "en-IN";
    r.interimResults = false;
    r.onresult = (e) => setText((t) => `${t} ${e.results[0][0].transcript}`.trim());
    r.onerror = () => setListening(false);
    r.onend = () => setListening(false);
    setListening(true);
    r.start();
  };
  const speak = (t: string) => { if (!("speechSynthesis" in window)) return; const u = new SpeechSynthesisUtterance(t.replace(/[*_#>`]/g, "")); u.lang = /[ऀ-ॿ]/.test(t) ? "hi-IN" : "en-IN"; speechSynthesis.cancel(); speechSynthesis.speak(u); };
  return (
    <>
      <NoIndex title="AI mentor" />
      <div className="grid h-[calc(100vh-7.5rem)] gap-4 lg:grid-cols-[260px_1fr]">
        <Card className="hidden flex-col overflow-hidden lg:flex">
          <div className="border-b border-ink-100 p-3"><ButtonLink to="/app/mentor" size="sm" className="w-full" icon={<Plus className="h-4 w-4" />}>New chat</ButtonLink></div>
          <ul className="flex-1 overflow-y-auto p-2">{convs.data?.map((c) => (
            <li key={c.id} className="group flex items-center">
              <Link to={`/app/mentor/${c.id}`} className={cx("flex-1 truncate rounded-lg px-3 py-2 text-sm", String(c.id) === id ? "bg-royal-50 font-semibold" : "hover:bg-ink-50")}>{c.title}</Link>
              <button aria-label="Delete conversation" className="invisible p-1 text-ink-400 hover:text-rose-600 group-hover:visible" onClick={() => delConv.mutate(c.id)}><Trash2 className="h-3.5 w-3.5" /></button>
            </li>))}</ul>
          <Link to="/app/settings/privacy" className="border-t border-ink-100 p-3 text-xs text-ink-500 hover:text-ink-900">Manage what the mentor remembers →</Link>
        </Card>
        <Card className="flex min-h-0 flex-col">
          <div className="flex-1 space-y-4 overflow-y-auto p-4 sm:p-6" aria-live="polite">
            {!msgs.length && !pending && (
              <EmptyState icon={<Bot className="h-6 w-6" />} title="Ask anything about your admission" body="English, हिन्दी or Hinglish. Answers use our verified database and cite sources." action={
                <div className="flex flex-wrap justify-center gap-2">{["Mere 600 marks pe kitni rank aayegi?", "Which colleges match my profile?", "What documents am I missing?", "Upcoming counselling deadlines?"].map((s) => (
                  <button key={s} onClick={() => ask.mutate(s)} className="rounded-full border border-ink-200 px-3 py-1.5 text-sm hover:border-royal-300 hover:bg-royal-50">{s}</button>))}</div>} />
            )}
            {msgs.map((m) => (
              <div key={m.id} className={cx("flex", m.role === "user" ? "justify-end" : "justify-start")}>
                <div className={cx("max-w-[88%] rounded-2xl px-4 py-3", m.role === "user" ? "bg-royal-600 text-white" : "border border-ink-200 bg-white")}>
                  {m.role === "user" ? <p className="whitespace-pre-wrap text-[15px]">{m.content}</p> : <Markdown source={m.content} className="prose-piq text-[15px] [&_p]:my-1.5" />}
                  {m.role === "assistant" && (
                    <div className="mt-2 space-y-2 border-t border-ink-100 pt-2">
                      {m.mode === "tools_only" && <Badge tone="amber">Data lookup (AI model unavailable)</Badge>}
                      {!!m.citations.length && <div className="text-xs text-ink-500">Sources: {m.citations.map((c, i) => <span key={i}>{c.url ? <a href={c.url} target="_blank" rel="noopener nofollow noreferrer" className="link">{c.title ?? "source"}</a> : c.title}{c.year ? ` (${c.year})` : ""}{i < m.citations.length - 1 ? "; " : ""}</span>)}</div>}
                      {!!m.tool_calls.length && <p className="text-[11px] text-ink-400">Checked: {m.tool_calls.map((t) => humanize(t.name)).join(", ")}</p>}
                      <div className="flex gap-1">
                        <button aria-label="Helpful" onClick={() => fb.mutate({ id: m.id, value: 1 })} className={cx("rounded-lg p-1.5 hover:bg-ink-100", m.feedback === 1 && "text-emerald-600")}><ThumbsUp className="h-4 w-4" /></button>
                        <button aria-label="Not helpful" onClick={() => fb.mutate({ id: m.id, value: -1 })} className={cx("rounded-lg p-1.5 hover:bg-ink-100", m.feedback === -1 && "text-rose-600")}><ThumbsDown className="h-4 w-4" /></button>
                        <button aria-label="Read aloud" onClick={() => speak(m.content)} className="rounded-lg p-1.5 hover:bg-ink-100"><Volume2 className="h-4 w-4" /></button>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            ))}
            {pending && <><div className="flex justify-end"><div className="max-w-[88%] rounded-2xl bg-royal-600 px-4 py-3 text-white">{pending}</div></div>
              <div className="flex items-center gap-2 text-sm text-ink-500"><Spinner className="h-4 w-4" />Checking verified data…</div></>}
            <div ref={bottom} />
          </div>
          <form className="flex items-end gap-2 border-t border-ink-100 p-3" onSubmit={(e) => { e.preventDefault(); send(); }}>
            <label htmlFor="ai-input" className="sr-only">Message</label>
            <textarea id="ai-input" rows={1} value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }}
              placeholder="Type your question…" className="input max-h-40 min-h-[46px] flex-1 resize-none" maxLength={4000} />
            {SR && <Button type="button" variant="secondary" aria-label="Voice input" onClick={listen} className={listening ? "ring-2 ring-rose-400" : ""}><Mic className="h-4 w-4" /></Button>}
            <Button type="submit" aria-label="Send" loading={ask.isPending} disabled={!text.trim()}><Send className="h-4 w-4" /></Button>
          </form>
          <p className="px-4 pb-3 text-[11px] text-ink-400">The mentor can make mistakes and never guarantees admission. Confirm decisions with official notices or a human mentor.</p>
        </Card>
      </div>
    </>
  );
}

export { Checkbox };
