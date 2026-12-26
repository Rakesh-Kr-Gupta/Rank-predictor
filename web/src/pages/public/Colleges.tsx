import { useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BedDouble, Building2, Heart, MapPin, School } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Q, type CollegeCard } from "@/lib/queries";
import { Seo } from "@/lib/seo";
import { INSTITUTION_TYPES, date, humanize, num, rupees } from "@/lib/format";
import { Badge, Button, ButtonLink, Card, CardHeader, Checkbox, Input, PageHeader, Select, SourceNote, StatusBadge } from "@/components/ui/core";
import { Alert, EmptyState, ErrorState, PageLoader, Skeleton, useErrorToast, useToast } from "@/components/ui/feedback";
import { DataTable, Pagination, useDebounced, useUrlState } from "@/components/ui/data";
import { LineChart } from "@/components/ui/charts";
import { StateRuleBookCard } from "@/components/StateRuleBookCard";

const DEFAULTS = { page: "1", page_size: "24", sort: "name", q: "", state: "", type: "", course: "", hostel: "", max_tuition: "", min_beds: "", no_bond: "", rank: "", category: "", quota: "" };

export function SaveButton({ collegeId }: { collegeId: number }) {
  const { user } = useAuth();
  const loc = useLocation();
  const qc = useQueryClient();
  const toast = useToast();
  const err = useErrorToast();
  const saved = useQuery({ queryKey: ["saved"], queryFn: () => api<{ college: { id: number } }[]>("/me/saved-colleges"), enabled: !!user && user.permissions.includes("portal:student") });
  const isSaved = saved.data?.some((s) => s.college.id === collegeId);
  const m = useMutation({
    mutationFn: () => (isSaved ? api(`/me/saved-colleges/${collegeId}`, { method: "DELETE" }) : api("/me/saved-colleges", { body: { college_id: collegeId } })),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["saved"] }); toast("success", isSaved ? "Removed from saved colleges" : "Saved"); },
    onError: (e) => err(e),
  });
  if (!user) return <ButtonLink size="sm" variant="secondary" to={`/login?next=${encodeURIComponent(loc.pathname)}`} icon={<Heart className="h-4 w-4" />}>Save</ButtonLink>;
  if (!user.permissions.includes("portal:student")) return null;
  return <Button size="sm" variant={isSaved ? "outline" : "secondary"} loading={m.isPending} onClick={() => m.mutate()} icon={<Heart className={isSaved ? "h-4 w-4 fill-current" : "h-4 w-4"} />}>{isSaved ? "Saved" : "Save"}</Button>;
}

export function CollegeCardView({ c }: { c: CollegeCard }) {
  return (
    <Card className="card-pad tilt-card flex flex-col">
      <div className="flex items-start justify-between gap-2">
        <Badge tone={c.institution_type === "private" || c.institution_type === "deemed" ? "gold" : "royal"}>{INSTITUTION_TYPES[c.institution_type] ?? c.institution_type}</Badge>
        {c.is_sponsored && <Badge tone="gold">Sponsored</Badge>}
      </div>
      <Link to={`/colleges/${c.slug}`} className="mt-3 font-display text-[17px] font-bold leading-snug hover:text-royal-700">{c.name}</Link>
      <p className="mt-1 flex items-center gap-1 text-sm text-ink-500"><MapPin className="h-3.5 w-3.5" />{c.city ? `${c.city}, ` : ""}{c.state_code}</p>
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-500">
        {c.established_year && <span>Est. {c.established_year}</span>}
        {c.hospital_beds && <span className="inline-flex items-center gap-1"><BedDouble className="h-3.5 w-3.5" />{num(c.hospital_beds)} beds</span>}
        {c.courses.length > 0 && <span>{c.courses.join(", ")}</span>}
      </div>
      <div className="mt-auto flex items-center justify-between pt-4">
        <span className="text-xs text-ink-400">{c.last_verified_at ? `Verified ${date(c.last_verified_at)}` : humanize(c.verification_status)}</span>
        <SaveButton collegeId={c.id} />
      </div>
    </Card>
  );
}

// filters on details (fees, facilities) that official sources publish for only some colleges
const detailFilters = (s: typeof DEFAULTS) => [s.max_tuition && "Tuition", s.min_beds && "Hospital beds", s.hostel && "Hostel"].filter(Boolean) as string[];

export function CollegeFinder() {
  const ref = useQuery(Q.reference());
  const [s, set] = useUrlState(DEFAULTS);
  const typed = useDebounced(s, 300);
  const params = Object.fromEntries(Object.entries(typed).filter(([, v]) => v !== ""));
  const q = useQuery({ ...Q.colleges(params), placeholderData: (p) => p });
  return (
    <div className="grid gap-6 lg:grid-cols-[280px_1fr]">
      <Card className="card-pad h-fit space-y-4 lg:sticky lg:top-20">
        <Input label="Search" placeholder="College, city or code" value={s.q} onChange={(e) => set({ q: e.target.value }, true, { typing: true })} />
        <Select label="State" value={s.state} onChange={(e) => set({ state: e.target.value })} placeholder="All states" options={(ref.data?.states ?? []).map((x) => ({ value: x.code, label: x.name }))} />
        <Select label="Type" value={s.type} onChange={(e) => set({ type: e.target.value })} placeholder="All types" options={Object.entries(INSTITUTION_TYPES).map(([v, l]) => ({ value: v, label: l }))} />
        <Select label="Course" value={s.course} onChange={(e) => set({ course: e.target.value })} placeholder="Any course" options={(ref.data?.courses ?? []).map((x) => ({ value: x.code, label: x.name }))} />
        <Input label="Max tuition / year (₹)" type="number" value={s.max_tuition} onChange={(e) => set({ max_tuition: e.target.value }, true, { typing: true })} />
        <Input label="Min hospital beds" type="number" value={s.min_beds} onChange={(e) => set({ min_beds: e.target.value }, true, { typing: true })} />
        <div className="space-y-2 rounded-xl bg-ink-50 p-3">
          <p className="text-sm font-semibold">Match my rank</p>
          <Input aria-label="Your AIR" type="number" placeholder="Your AIR" value={s.rank} onChange={(e) => set({ rank: e.target.value }, true, { typing: true })} />
          <Select aria-label="Quota" value={s.quota} onChange={(e) => set({ quota: e.target.value })} placeholder="Any quota" options={(ref.data?.quotas ?? []).map((x) => ({ value: x.code, label: x.name }))} />
          <Select aria-label="Category" value={s.category} onChange={(e) => set({ category: e.target.value })} placeholder="Any category" options={(ref.data?.categories ?? []).map((x) => ({ value: x.code, label: x.name }))} />
          <p className="text-xs text-ink-500">Shows colleges whose closing rank in their latest published year (regular rounds) was at or above your rank. NRI, minority and other restricted quotas count only when you pick that quota.</p>
        </div>
        <Checkbox label="Hostel available" checked={s.hostel === "true"} onChange={(v) => set({ hostel: v ? "true" : "" })} />
        <Checkbox label="No service bond" checked={s.no_bond === "true"} onChange={(v) => set({ no_bond: v ? "true" : "" })} />
        <Button variant="ghost" className="w-full" onClick={() => set(DEFAULTS)}>Clear filters</Button>
      </Card>
      <div>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm text-ink-500">{q.data ? `${num(q.data.total)} colleges` : "Loading…"}</p>
          <Select aria-label="Sort" value={s.sort} onChange={(e) => set({ sort: e.target.value })} options={[{ value: "name", label: "Name A–Z" }, { value: "-established_year", label: "Newest first" }, { value: "established_year", label: "Oldest first" }, { value: "-hospital_beds", label: "Most hospital beds" }]} />
        </div>
        {q.error && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
        {q.isLoading && <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-48" />)}</div>}
        {q.data && !q.data.items.length && <Card><EmptyState icon={<School className="h-6 w-6" />} title="No colleges match these filters"
          body={detailFilters(s).length
            ? `${detailFilters(s).join(", ")} ${detailFilters(s).length > 1 ? "are" : "is"} recorded only for colleges whose official fee or facility details have been published, so this filter hides every college without that record. Remove it to see all matches.`
            : "Only verified, published college records are listed. Try removing a filter."} /></Card>}
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{q.data?.items.map((c) => <CollegeCardView key={c.id} c={c} />)}</div>
        {q.data && <Card className="mt-4"><Pagination page={q.data.page} pages={q.data.pages} total={q.data.total} pageSize={q.data.page_size} onPage={(p) => set({ page: String(p) }, false)} onPageSize={(n) => set({ page_size: String(n) })} /></Card>}
      </div>
    </div>
  );
}

export function CollegeFinderPage() {
  return (
    <div className="container-x py-10">
      <Seo title="Medical College Finder – Verified MBBS, BDS & AYUSH Colleges in India" path="/colleges"
        description="Search verified medical colleges by state, type, course, fees, hospital beds, bond and your NEET rank. Every profile shows its official source and last verification date."
        breadcrumbs={[{ name: "Home", path: "/" }, { name: "Colleges", path: "/colleges" }]} />
      <PageHeader title="College finder" subtitle="Verified college profiles with official sources and last-verified dates." crumbs={[{ label: "Home", to: "/" }, { label: "Colleges" }]} />
      <CollegeFinder />
    </div>
  );
}

export function CollegeDetailView({ slug }: { slug: string }) {
  const q = useQuery(Q.college(slug));
  const [trendKey, setTrendKey] = useState<string>("");
  const [yearFilter, setYearFilter] = useState<string>("all");
  if (q.isLoading) return <PageLoader />;
  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data!;
  const c = d.college;
  const trends = d.cutoff_trends;
  const key = trendKey || (trends[0] ? `${trends[0].course_code}|${trends[0].authority_code}|${trends[0].quota_code}|${trends[0].category_code}` : "");
  const t = trends.find((x) => `${x.course_code}|${x.authority_code}|${x.quota_code}|${x.category_code}` === key);
  const facts: [string, string][] = [
    ["Type", INSTITUTION_TYPES[c.institution_type] ?? c.institution_type], ["Management", String(c.management ?? "—")], ["University", String(c.university ?? "—")],
    ["Established", String(c.established_year ?? "—")], ["Recognition", String(c.recognition_status ?? "—")], ["Accreditation", String(c.accreditation ?? "—")],
    ["Hospital", String(c.hospital_name ?? "—")], ["Hospital beds", num(c.hospital_beds as number | null)], ["Hostel", c.hostel_available == null ? "—" : c.hostel_available ? "Available" : "Not available"],
    ["Service bond", c.bond_years ? `${c.bond_years} years${c.bond_penalty_inr ? ` · penalty ₹${num(c.bond_penalty_inr as number)}` : ""}` : "None recorded"],
    ["Official code", String(c.official_code ?? "—")], ["Website", String(c.website ?? "—")],
  ];
  return (
    <div className="space-y-6">
      <Seo title={`${c.name} – Cutoff, Fees, Seats & Admission`} path={`/colleges/${c.slug}`}
        description={`${c.name}, ${c.city ?? ""} ${c.state_name ?? ""}: year-wise closing ranks by quota and category, year-specific fees, intake, seat matrix and bond details with official sources.`}
        breadcrumbs={[{ name: "Home", path: "/" }, { name: "Colleges", path: "/colleges" }, ...(c.state_name ? [{ name: c.state_name, path: `/states/${String(c.state_name).toLowerCase().replace(/[^a-z0-9]+/g, "-")}` }] : []), { name: c.name, path: `/colleges/${c.slug}` }]}
        jsonLd={{ "@context": "https://schema.org", "@type": "CollegeOrUniversity", name: c.name, url: c.website || undefined, foundingDate: c.established_year ? String(c.established_year) : undefined,
          address: { "@type": "PostalAddress", addressLocality: c.city || undefined, addressRegion: c.state_name || undefined, addressCountry: "IN" } }} />
      <button type="button" onClick={() => window.history.back()} className="inline-flex items-center gap-1.5 rounded-lg border border-ink-200 bg-white px-3.5 py-2 text-sm font-medium text-ink-700 hover:bg-ink-50">
        ← Back to results
      </button>
      <Card className="overflow-hidden">
        <div className="hero-bg px-6 py-8 text-white">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="flex flex-wrap gap-2"><Badge tone="royal">{INSTITUTION_TYPES[c.institution_type] ?? c.institution_type}</Badge><StatusBadge status={c.verification_status} />{c.is_sponsored && <Badge tone="gold">Sponsored listing</Badge>}</div>
              <h1 className="mt-3 text-2xl font-extrabold text-white sm:text-3xl">{c.name}</h1>
              <p className="mt-1 flex items-center gap-1 text-royal-100"><MapPin className="h-4 w-4" />{[c.address, c.city, c.state_name].filter(Boolean).join(", ")}</p>
            </div>
            <div className="flex gap-2"><SaveButton collegeId={c.id} /><ButtonLink size="sm" variant="gold" to={`/compare?ids=${c.id}`}>Compare</ButtonLink></div>
          </div>
        </div>
        <div className="px-6 py-3"><SourceNote source={d.source} verification={c.last_verified_at ? `last verified ${date(c.last_verified_at)}` : undefined} /></div>
      </Card>
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Closing rank trend" subtitle="Last regular round (R1–R3 / mop-up) of each year; stray rounds only where a year has nothing else. Lower is more competitive." />
          <div className="p-5">
            {trends.length ? (
              <>
                <Select aria-label="Trend series" value={key} onChange={(e) => setTrendKey(e.target.value)} options={trends.map((x) => ({ value: `${x.course_code}|${x.authority_code}|${x.quota_code}|${x.category_code}`, label: `${x.course_code} · ${x.authority_code} · ${x.quota_code} · ${x.category_code}` }))} />
                <div className="mt-4"><LineChart invertY series={[{ name: "Closing rank", points: (t?.points ?? []).map((p) => ({ x: p.year, y: p.closing_rank })) }]} yLabel="closing rank" /></div>
                <Link to={`/cutoffs?q=${encodeURIComponent(c.name)}${t && t.course_code !== "MBBS" ? `&course=${t.course_code}` : ""}`} className="link text-sm">All round-wise cutoffs for this college →</Link>
              </>
            ) : <EmptyState title="No published cutoffs yet" body="This college's cutoffs will appear once official allotment data is imported and verified." />}
          </div>
        </Card>
        <Card>
          <CardHeader title="Key facts" icon={<Building2 className="h-4 w-4" />} />
          <dl className="divide-y divide-ink-100 px-5">{facts.map(([k, v]) => <div key={k} className="flex justify-between gap-4 py-2.5 text-sm"><dt className="text-ink-500">{k}</dt><dd className="text-right font-medium">{v}</dd></div>)}</dl>
        </Card>
      </div>
      {trends.length > 0 && (() => {
        const allYears = Array.from(new Set(trends.flatMap((tr) => (tr.points ?? []).map((p: any) => p.year)))).sort((a, b) => b - a);
        const rows = trends.flatMap((tr) =>
          (tr.points ?? [])
            .filter((p: any) => yearFilter === "all" || String(p.year) === yearFilter)
            .map((p: any) => ({
              year: p.year,
              course: tr.course_code,
              quota: tr.quota_code,
              category: tr.category_code,
              round: p.round,
              opening: p.opening_rank,
              closing: p.closing_rank,
            }))
        ).sort((a, b) => b.year - a.year || a.category.localeCompare(b.category) || String(a.round).localeCompare(String(b.round)));
        return (
          <Card className="card-pad">
            <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
              <div>
                <h2 className="text-lg font-bold text-ink-950">Year-wise &amp; Category-wise Opening / Closing Ranks</h2>
                <p className="text-xs text-ink-500">All recorded rounds for this college</p>
              </div>
              <select
                value={yearFilter}
                onChange={(e) => setYearFilter(e.target.value)}
                className="rounded-lg border border-ink-200 bg-white px-3 py-1.5 text-sm font-medium text-ink-800"
              >
                <option value="all">All years</option>
                {allYears.map((y) => (
                  <option key={y} value={String(y)}>{y}</option>
                ))}
              </select>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-ink-200 text-xs font-semibold uppercase text-ink-500">
                    <th className="py-2 pr-3">Year</th>
                    <th className="py-2 pr-3">Course</th>
                    <th className="py-2 pr-3">Category</th>
                    <th className="py-2 pr-3">Round</th>
                    <th className="py-2 pr-3">Opening Rank</th>
                    <th className="py-2">Closing Rank</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100">
                  {rows.map((r, i) => (
                    <tr key={i} className="hover:bg-ink-50/50">
                      <td className="py-2 pr-3 font-medium text-ink-900">{r.year}</td>
                      <td className="py-2 pr-3 text-ink-700">{r.course}</td>
                      <td className="py-2 pr-3 font-semibold text-ink-800">{r.category}</td>
                      <td className="py-2 pr-3 text-ink-700">{r.round}</td>
                      <td className="py-2 pr-3 tabular-nums text-ink-700">{r.opening ? num(r.opening) : "—"}</td>
                      <td className="py-2 tabular-nums font-semibold text-ink-950">{r.closing ? num(r.closing) : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        );
      })()}
      <Card>
        <CardHeader title="Fees" subtitle="Year-specific. Historical fees are labelled — confirm current fees with the college." />
        <DataTable rowKey={(f: { year: number; quota_code: string; course_code: string }) => `${f.year}-${f.quota_code}-${f.course_code}`} rows={d.fees as never[]}
          empty={<EmptyState title="No verified fee records yet" />} columns={[
            { key: "year", header: "Year", render: (f: { year: number; is_historical: boolean }) => <span>{f.year} {f.is_historical && <Badge>historical</Badge>}</span> },
            { key: "course_code", header: "Course" }, { key: "quota_code", header: "Quota" },
            { key: "tuition_per_year", header: "Tuition / yr", render: (f: { tuition_per_year: number | null }) => rupees(f.tuition_per_year) },
            { key: "hostel_per_year", header: "Hostel / yr", render: (f: { hostel_per_year: number | null }) => rupees(f.hostel_per_year) },
            { key: "security_deposit", header: "Deposit", render: (f: { security_deposit: number | null }) => rupees(f.security_deposit), hideOnMobile: true },
            { key: "source", header: "Source", hideOnMobile: true, render: (f: { source: import("@/lib/queries").CollegeDetail["source"] }) => <SourceNote source={f.source} /> },
          ]} />
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Intake" subtitle="Approved annual intake by year" />
          <DataTable rowKey={(i: { year: number; course_code: string }) => `${i.year}-${i.course_code}`} rows={d.intake as never[]} empty={<EmptyState title="No verified intake records yet" />}
            columns={[{ key: "course_code", header: "Course" }, { key: "year", header: "Year" }, { key: "intake", header: "Seats", render: (i: { intake: number | null }) => num(i.intake) }]} />
        </Card>
        <Card>
          <CardHeader title={`Seat matrix ${d.seat_matrix.year ?? ""}`} subtitle="Published version and effective date shown per row" />
          <DataTable rowKey={(s: { round: string; version: number; quota_code: string; category_code: string }) => `${s.round}-${s.version}-${s.quota_code}-${s.category_code}`} rows={d.seat_matrix.entries as never[]}
            empty={<EmptyState title="No published seat matrix yet" />}
            columns={[{ key: "round", header: "Round" }, { key: "version", header: "Ver." }, { key: "quota_code", header: "Quota" }, { key: "category_code", header: "Category" }, { key: "seats", header: "Seats" }]} />
        </Card>
      </div>
      <Alert tone="info">{d.disclaimer}</Alert>
    </div>
  );
}

export function CollegeDetailPage() {
  const { slug = "" } = useParams();
  return <div className="container-x py-8"><CollegeDetailView slug={slug} /></div>;
}

export function StatePage() {
  const { slug = "" } = useParams();
  const q = useQuery(Q.statePage(slug));
  if (q.isLoading) return <PageLoader />;
  if (q.error) return <div className="container-x py-10"><ErrorState error={q.error} /></div>;
  const d = q.data!;
  return (
    <div className="container-x py-10">
      <Seo title={`Medical Colleges in ${d.state.name} – Government & Private`} path={`/states/${d.state.slug}`}
        description={`${d.college_count} verified medical colleges in ${d.state.name}: government, private and deemed institutions with cutoffs, fees and seat information.`}
        breadcrumbs={[{ name: "Home", path: "/" }, { name: "Colleges", path: "/colleges" }, { name: d.state.name, path: `/states/${d.state.slug}` }]}
        noindex={d.college_count === 0} />
      <PageHeader title={`Medical colleges in ${d.state.name}`} subtitle={`${d.college_count} verified, published college profiles.`} crumbs={[{ label: "Home", to: "/" }, { label: "Colleges", to: "/colleges" }, { label: d.state.name }]} />
      <div className="mb-6 flex flex-wrap gap-2">{Object.entries(d.by_type).map(([k, v]) => <Badge key={k} tone="royal">{INSTITUTION_TYPES[k] ?? k}: {v}</Badge>)}</div>
      {d.authorities.length > 0 && <Card className="card-pad mb-6"><p className="text-sm">State counselling authority: {d.authorities.map((a) => <span key={a.code} className="font-semibold">{a.name}{a.website && <> · <a className="link" href={a.website} rel="noopener nofollow" target="_blank">official site</a></>}</span>)}</p></Card>}
      {d.rule_book && <div className="mb-6"><StateRuleBookCard book={d.rule_book} /></div>}
      {d.colleges.length ? <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{d.colleges.map((c) => <CollegeCardView key={c.id} c={c} />)}</div>
        : <Card><EmptyState title="No verified colleges published for this state yet" body="Our data team publishes colleges only after verifying them against official sources." /></Card>}
    </div>
  );
}

export { DataTable };
