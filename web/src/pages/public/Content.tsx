import { useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Bot, Check, ClipboardList, Database, FileSearch, GraduationCap, Mail, Star, UserRound } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Q } from "@/lib/queries";
import { Seo } from "@/lib/seo";
import { Markdown } from "@/lib/markdown";
import { date, dateTime, inr, num } from "@/lib/format";
import { Badge, Button, ButtonLink, Card, CardHeader, Checkbox, Input, PageHeader, Select, Textarea } from "@/components/ui/core";
import { Alert, EmptyState, ErrorState, PageLoader, useErrorToast, useToast } from "@/components/ui/feedback";
import { Pagination, useUrlState } from "@/components/ui/data";

function Shell({ title, subtitle, path, description, children, crumbs }: { title: string; subtitle?: string; path: string; description: string; children: ReactNode; crumbs?: string }) {
  return (
    <div className="container-x py-10">
      <Seo title={title} path={path} description={description} breadcrumbs={[{ name: "Home", path: "/" }, { name: crumbs ?? title, path }]} />
      <PageHeader title={title} subtitle={subtitle} crumbs={[{ label: "Home", to: "/" }, { label: crumbs ?? title }]} />
      {children}
    </div>
  );
}

function Landing({ path, title, seoTitle, description, icon, points, cta, children }: { path: string; title: string; seoTitle: string; description: string; icon: ReactNode; points: string[]; cta: { to: string; label: string }; children?: ReactNode }) {
  return (
    <Shell title={seoTitle} crumbs={title} path={path} description={description}>
      <div className="grid gap-8 lg:grid-cols-[1.2fr_1fr]">
        <Card className="card-pad">
          <div className="grid h-12 w-12 place-items-center rounded-2xl bg-royal-600 text-white shadow-glow">{icon}</div>
          <p className="mt-4 text-lg text-ink-700">{description}</p>
          <ul className="mt-6 space-y-3">{points.map((p) => <li key={p} className="flex gap-3 text-ink-700"><Check className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />{p}</li>)}</ul>
          <ButtonLink to={cta.to} className="mt-8">{cta.label}</ButtonLink>
        </Card>
        <div className="space-y-4">{children}</div>
      </div>
    </Shell>
  );
}

export const AiMentorLanding = () => (
  <Landing path="/ai-mentor" title="AI Mentor" seoTitle="AI Admission Mentor – NEET Counselling Answers with Sources" icon={<Bot className="h-6 w-6" />}
    description="Ask about ranks, colleges, cutoffs, eligibility, fees, documents and deadlines in English, Hindi or Hinglish. The mentor uses our verified database and tells you the source, year and uncertainty."
    points={["Calculations come from our statistical engines — the AI explains, it never invents ranks", "Every factual answer cites the official document and year", "Knows your profile, saved colleges and counselling stage (with your permission)", "Escalates high-stakes or uncertain questions to a human mentor", "You can view, correct, export or delete what it remembers"]}
    cta={{ to: "/app/mentor", label: "Ask the AI mentor" }}>
    <Card className="card-pad text-sm"><p className="font-semibold">Example questions</p><ul className="mt-2 space-y-2 text-ink-600"><li>“Mere 610 marks hain, MH domicile, OBC — government MBBS ke options?”</li><li>“Compare fees and bond of two colleges I saved.”</li><li>“Which documents am I still missing for MCC round 1?”</li></ul></Card>
    <Alert tone="info">The AI never guarantees admission and never claims to be an official counselling authority.</Alert>
  </Landing>
);

export const CounsellingLanding = () => (
  <Landing path="/counselling" title="Counselling" seoTitle="NEET Counselling Tracker & Choice-Filling Simulator" icon={<ClipboardList className="h-6 w-6" />}
    description="Track MCC and state counselling from registration to joining, get reminders only for verified official deadlines, and plan your choice list with seven strategies and rule validation."
    points={["Stage tracker: registration → fee → choices → locking → allotment → reporting → joining", "Deadline alerts from verified official notices only", "Choice list strategies: preference, budget, government-first, location, historical rank, broad, custom", "Scenario simulator: what if government only, a bigger budget, more states or tighter cutoffs?", "Export your list — you fill and lock choices yourself on the official portal"]}
    cta={{ to: "/app/counselling", label: "Start tracking" }} />
);

export const DocumentLanding = () => (
  <Landing path="/document-assistance" title="Document assistance" seoTitle="Counselling Document Check – OCR + Human Review" icon={<FileSearch className="h-6 w-6" />}
    description="Upload your scorecard, marksheets and certificates. We check legibility, document type, name/DOB/marks consistency and expiry, then a trained reviewer confirms."
    points={["Secure upload: type checks, active-content blocking, metadata stripping, encrypted text at rest", "Cross-document checks for name, date of birth, category and marks", "Expiry and validity warnings for income and category certificates", "Human review for every document — OCR is never treated as official verification", "Share specific documents with your mentor only when you choose"]}
    cta={{ to: "/app/documents", label: "Check my documents" }} />
);

export const PreparationLanding = () => (
  <Landing path="/preparation" title="Exam preparation" seoTitle="NEET Mock Tests, Weak-Topic Analysis & Study Planner" icon={<GraduationCap className="h-6 w-6" />}
    description="Chapter-wise and full-length tests with explanations, accuracy and speed analysis, careless-error detection and a spaced revision planner built around your weak chapters."
    points={["Questions are reviewed by our academic team before they go live", "Distinguishes concept gaps from fast, careless mistakes", "Spaced revision plan (1-3-7-14 days) for weak chapters", "Performance trend across tests"]}
    cta={{ to: "/app/prep", label: "Open preparation" }} />
);

export const AboutPage = () => (
  <Shell title="About PraveshIQ" path="/about" description="PraveshIQ helps Indian students and parents make admission decisions with verified data, transparent estimates and accountable human guidance.">
    <div className="grid gap-6 lg:grid-cols-3">
      <Card className="card-pad lg:col-span-2">
        <div className="prose-piq">
          <p>Admission counselling in India is high-stakes and confusing: dozens of authorities, quotas, categories and rounds, and information scattered across PDFs. PraveshIQ brings it together — but with one rule we don't break: <strong>every important number must trace back to an official source</strong>, and anything estimated is labelled as an estimate.</p>
          <h2>What we believe</h2>
          <ul><li>Accurate data matters more than more AI features.</li><li>Ranges and reasons beat false precision.</li><li>Recommendations must never be for sale.</li><li>Students own their data — and can export or delete it.</li></ul>
          <h2>Who we serve</h2>
          <p>Students and parents preparing for NEET UG first, and progressively NEET PG, INI-CET, BDS, AYUSH, nursing and engineering admissions — plus coaching institutes and schools through institutional plans.</p>
        </div>
      </Card>
      <Card className="card-pad"><h2 className="font-bold">Independent</h2><p className="mt-2 text-sm text-ink-600">PraveshIQ is not affiliated with NTA, MCC, NMC, NBEMS or any state counselling authority. Always confirm decisions against official notices.</p>
        <ButtonLink to="/data-sources" variant="secondary" className="mt-4">Our data sources</ButtonLink></Card>
    </div>
  </Shell>
);

export const HowItWorksPage = () => (
  <Shell title="How It Works – Methods Behind Every Number" crumbs="How it works" path="/how-it-works" description="How PraveshIQ collects, verifies and uses admission data; how the rank predictor and admission analysis work; and how the AI mentor stays grounded.">
    <div className="grid gap-6 md:grid-cols-2">
      {[["1. Data pipeline", "Official documents (seat matrices, allotment lists, results, fee notices) are archived with a checksum, parsed, normalised, de-duplicated and validated. Conflicts are flagged, never silently resolved. A data admin verifies records before they are published, and every change is versioned."],
        ["2. Rank prediction", "For each year with published marks-vs-rank data, we build a monotone curve, convert your rank to a share of appeared candidates and scale it to the expected count. Recent years weigh more. The range widens by the model's measured leave-one-year-out error."],
        ["3. Admission analysis", "We check published eligibility rules (qualifying cut-off, domicile, PCB %, age, category), then compare your rank with the last-round closing rank in each year for every college, quota and category you can compete in."],
        ["4. Choice planning", "Strategies order eligible options; validation flags duplicates, ineligible options and better options buried below safer ones. Allotment always gives your highest available preference — so order by preference."],
        ["5. AI mentor", "A tool-using orchestrator calls our engines and verified database. Tool outputs are treated as data, tools are restricted to your own records, and every answer is logged with its sources for quality review."],
        ["6. Human review", "Documents, high-stakes eligibility questions and conflicting information go to accountable human reviewers and mentors, whose recommendations are logged."]].map(([t, b]) => (
        <Card key={t} className="card-pad"><h2 className="text-lg font-bold">{t}</h2><p className="mt-2 text-sm text-ink-600">{b}</p></Card>
      ))}
    </div>
  </Shell>
);

export function PricingPage() {
  const plans = useQuery(Q.plans());
  const { user } = useAuth();
  const nav = useNavigate();
  const subs = plans.data?.filter((p) => p.kind === "subscription") ?? [];
  const oneTime = plans.data?.filter((p) => p.kind === "one_time") ?? [];
  const buy = (code: string) => nav(user ? `/app/checkout?plan=${code}` : `/register?next=${encodeURIComponent(`/app/checkout?plan=${code}`)}`);
  return (
    <Shell title="Plans & Pricing" path="/pricing" description="Free rank estimates and college search. Paid plans add detailed admission analysis, choice-filling simulator, document AI, full cutoff history and human mentors.">
      {plans.isLoading && <PageLoader />}
      {plans.error && <ErrorState error={plans.error} />}
      <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-5">
        {subs.map((p) => (
          <Card key={p.code} className={`card-pad flex flex-col ${p.code === "premium" ? "ring-2 ring-royal-500" : ""}`}>
            {p.code === "premium" && <Badge tone="royal" className="mb-2 self-start">Most complete</Badge>}
            <h2 className="text-lg font-bold">{p.name}</h2>
            <p className="mt-3 font-display text-3xl font-extrabold">{p.price_paise ? inr(p.price_paise) : "Free"}</p>
            <p className="text-xs text-ink-500">{p.price_paise ? `+ ${p.gst_rate_pct}% GST (${inr(p.price_with_gst_paise)} total)${p.billing_period_days ? ` · ${p.billing_period_days} days` : ""}` : "No card needed"}</p>
            <ul className="mt-5 flex-1 space-y-2 text-sm">{p.features.map((f) => <li key={f} className="flex gap-2"><Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />{f}</li>)}</ul>
            <Button className="mt-6 w-full" variant={p.code === "premium" ? "primary" : "secondary"} onClick={() => (p.price_paise ? buy(p.code) : nav(user ? "/app" : "/register"))}>{p.price_paise ? `Choose ${p.name}` : "Start free"}</Button>
          </Card>
        ))}
      </div>
      {!!oneTime.length && (
        <div className="mt-10"><h2 className="text-xl font-bold">One-time services</h2>
          <div className="mt-4 grid gap-4 md:grid-cols-3">{oneTime.map((p) => (
            <Card key={p.code} className="card-pad"><h3 className="font-bold">{p.name}</h3><p className="mt-1 text-2xl font-extrabold">{inr(p.price_paise)}<span className="text-sm font-normal text-ink-500"> + GST</span></p>
              <ul className="mt-3 space-y-1 text-sm text-ink-600">{p.features.map((f) => <li key={f}>• {f}</li>)}</ul><Button variant="secondary" className="mt-4" onClick={() => buy(p.code)}>Buy</Button></Card>))}</div>
        </div>
      )}
      <Card className="card-pad mt-10"><h2 className="font-bold">Institutions & coaching centres</h2><p className="mt-1 text-sm text-ink-600">Student seats, staff accounts, progress dashboards and bulk onboarding with tenant-isolated data. <Link to="/contact?type=institution" className="link">Talk to us</Link>.</p></Card>
      <p className="mt-6 text-xs text-ink-500">Prices are exclusive of GST unless stated. See the <Link to="/refund-policy" className="link">refund policy</Link>. Payments are processed by a PCI-DSS compliant gateway; we never store card details.</p>
    </Shell>
  );
}

export function FaqPage() {
  const q = useQuery(Q.faqs());
  return (
    <Shell title="Frequently Asked Questions" crumbs="FAQs" path="/faq" description="Answers about the rank predictor, cutoffs data, choice filling, documents, privacy, payments and refunds on PraveshIQ.">
      {q.isLoading ? <PageLoader /> : q.error ? <ErrorState error={q.error} /> : (
        <>
          <Seo title="Frequently Asked Questions" path="/faq" description="Answers about the rank predictor, cutoffs data, choice filling, documents, privacy, payments and refunds on PraveshIQ."
            jsonLd={{ "@context": "https://schema.org", "@type": "FAQPage", mainEntity: (q.data ?? []).map((f) => ({ "@type": "Question", name: f.question, acceptedAnswer: { "@type": "Answer", text: f.answer } })) }} />
          <div className="space-y-3">{q.data!.map((f) => (
            <details key={f.id} className="card group card-pad"><summary className="cursor-pointer list-none font-semibold marker:hidden">{f.question}</summary><p className="mt-3 text-ink-600">{f.answer}</p></details>
          ))}{!q.data!.length && <Card><EmptyState title="No FAQs published yet" /></Card>}</div>
        </>
      )}
    </Shell>
  );
}

export function BlogPage({ kind }: { kind?: "resource" }) {
  const [s, set] = useUrlState({ page: "1", page_size: "12", category: "" });
  const q = useQuery(Q.blog({ ...s, kind }));
  const path = kind ? "/resources" : "/blog";
  return (
    <Shell title={kind ? "Resources" : "Guides & News"} path={path} description={kind ? "Checklists, official links and explainers for medical admission counselling." : "Admission guides, counselling explainers and updates from the PraveshIQ team."}>
      {q.error && <ErrorState error={q.error} />}
      <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
        {q.data?.items.map((p) => (
          <Link key={p.slug} to={`/blog/${p.slug}`} className="card overflow-hidden transition hover:-translate-y-0.5 hover:shadow-lift">
            {p.cover_image_url && <img src={p.cover_image_url} alt={p.cover_image_alt ?? ""} loading="lazy" className="aspect-[16/9] w-full object-cover" />}
            <div className="card-pad">{p.category && <Badge tone="royal">{p.category}</Badge>}<h2 className="mt-2 font-display text-lg font-bold">{p.title}</h2>
              <p className="mt-1 line-clamp-3 text-sm text-ink-500">{p.excerpt}</p><p className="mt-3 text-xs text-ink-400">{date(p.published_at)}{p.author_name ? ` · ${p.author_name}` : ""}</p></div>
          </Link>
        ))}
      </div>
      {q.data && !q.data.items.length && <Card><EmptyState title="No articles published yet" body="Our editorial team publishes only reviewed, accurate guides." /></Card>}
      {q.data && <Card className="mt-4"><Pagination page={q.data.page} pages={q.data.pages} total={q.data.total} pageSize={q.data.page_size} onPage={(p) => set({ page: String(p) }, false)} /></Card>}
    </Shell>
  );
}

export function BlogPostPage() {
  const { slug = "" } = useParams();
  const q = useQuery(Q.post(slug));
  if (q.isLoading) return <PageLoader />;
  if (q.error) return <div className="container-x py-10"><ErrorState error={q.error} /></div>;
  const { post, related } = q.data!;
  return (
    <article className="container-x max-w-3xl py-10">
      <Seo title={post.seo_title || post.title} path={`/blog/${post.slug}`} description={post.seo_description || post.excerpt || post.title} type="article"
        breadcrumbs={[{ name: "Home", path: "/" }, { name: "Guides", path: "/blog" }, { name: post.title, path: `/blog/${post.slug}` }]}
        jsonLd={{ "@context": "https://schema.org", "@type": "Article", headline: post.title, datePublished: post.published_at, dateModified: post.updated_at, author: { "@type": "Organization", name: post.author_name || "PraveshIQ" } }} />
      <nav aria-label="Breadcrumb" className="text-sm text-ink-500"><Link to="/blog">Guides</Link> / {post.category}</nav>
      <h1 className="mt-3 text-3xl font-extrabold sm:text-4xl">{post.title}</h1>
      <p className="mt-2 text-sm text-ink-500">{date(post.published_at)}{post.author_name ? ` · ${post.author_name}` : ""} · updated {date(post.updated_at)}</p>
      {post.cover_image_url && <img src={post.cover_image_url} alt={post.cover_image_alt ?? ""} className="mt-6 w-full rounded-2xl" />}
      <Markdown source={post.body_md} className="prose-piq mt-6" />
      {related.length > 0 && <Card className="card-pad mt-10"><h2 className="font-bold">Related</h2><ul className="mt-2 space-y-1">{related.map((r) => <li key={r.slug}><Link className="link" to={`/blog/${r.slug}`}>{r.title}</Link></li>)}</ul></Card>}
    </article>
  );
}

export function ContactPage() {
  const toast = useToast();
  const err = useErrorToast();
  const cfg = useQuery(Q.config());
  const contact = cfg.data?.settings?.contact ?? {};
  const params = new URLSearchParams(typeof location !== "undefined" ? location.search : "");
  const [f, setF] = useState({ name: "", email: "", phone: "", lead_type: params.get("type") ?? "student", message: "", consent_contact: false, consent_marketing: false, website: "" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const m = useMutation({
    mutationFn: () => api("/public/contact", { body: { ...f, email: f.email || null, phone: f.phone || null, utm: Object.fromEntries(params) } }),
    onSuccess: () => { toast("success", "Thanks — we'll get back to you soon."); setF((s) => ({ ...s, message: "" })); },
    onError: (e) => setErrors(err(e)),
  });
  return (
    <Shell title="Contact Us" path="/contact" description="Contact the PraveshIQ team for student support, parent queries, institutional plans or mentor applications.">
      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <Card className="card-pad">
          <form className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); setErrors({}); m.mutate(); }} noValidate>
            <Input label="Your name" required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} error={errors.name} />
            <Select label="I am a" value={f.lead_type} onChange={(e) => setF({ ...f, lead_type: e.target.value })} options={[{ value: "student", label: "Student" }, { value: "parent", label: "Parent / guardian" }, { value: "institution", label: "Institution / coaching" }, { value: "mentor", label: "Mentor applicant" }, { value: "other", label: "Other" }]} />
            <Input label="Email" type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} error={errors.email} />
            <Input label="Phone" type="tel" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} error={errors.phone} />
            <Textarea label="How can we help?" required className="sm:col-span-2" value={f.message} onChange={(e) => setF({ ...f, message: e.target.value })} error={errors.message} />
            <input type="text" name="website" tabIndex={-1} autoComplete="off" className="hidden" value={f.website} onChange={(e) => setF({ ...f, website: e.target.value })} aria-hidden />
            <div className="space-y-2 sm:col-span-2"><Checkbox label="You may contact me about this enquiry (required)" checked={f.consent_contact} onChange={(v) => setF({ ...f, consent_contact: v })} />
              <Checkbox label="Send me occasional admission updates (optional)" checked={f.consent_marketing} onChange={(v) => setF({ ...f, consent_marketing: v })} /></div>
            <Button type="submit" loading={m.isPending} icon={<Mail className="h-4 w-4" />} className="sm:col-span-2 sm:w-fit">Send message</Button>
          </form>
        </Card>
        <Card className="card-pad space-y-3 text-sm">
          <h2 className="font-bold">Other ways to reach us</h2>
          {contact.email ? <p>Email: <a className="link" href={`mailto:${contact.email}`}>{contact.email}</a></p> : <p className="text-ink-500">Signed-in users get the fastest response through Help & Support.</p>}
          {contact.phone && <p>Phone: {contact.phone}</p>}{contact.address && <p>{contact.address}</p>}
          {contact.grievance_officer && <p>Grievance officer (DPDP): {contact.grievance_officer}</p>}
          <ButtonLink to="/app/support" variant="secondary">Open a support ticket</ButtonLink>
        </Card>
      </div>
    </Shell>
  );
}

export function DataSourcesPage() {
  const q = useQuery(Q.dataStatus());
  return (
    <Shell title="Data Sources & Coverage" path="/data-sources" description="Which official sources PraveshIQ uses, which years, states and datasets are covered, and exactly what is still missing or unverified.">
      {q.isLoading ? <PageLoader /> : q.error ? <ErrorState error={q.error} /> : (
        <div className="space-y-6">
          <Alert tone="info">{q.data!.note} Records appear publicly only after verification against the official document they came from.</Alert>
          <div className="grid gap-4 sm:grid-cols-4">
            <Card className="card-pad"><p className="text-sm text-ink-500">Published colleges</p><p className="text-2xl font-extrabold">{num(q.data!.colleges.published)}</p></Card>
            <Card className="card-pad"><p className="text-sm text-ink-500">Colleges with cutoffs</p><p className="text-2xl font-extrabold">{num(q.data!.colleges.with_cutoffs)}</p></Card>
            <Card className="card-pad"><p className="text-sm text-ink-500">Unverified (held back)</p><p className="text-2xl font-extrabold">{num(q.data!.unverified)}</p></Card>
            <Card className="card-pad"><p className="text-sm text-ink-500">Conflicts under review</p><p className="text-2xl font-extrabold">{num(q.data!.conflicts)}</p></Card>
          </div>
          <Card>
            <CardHeader title="Coverage by dataset and year" subtitle={`Window ${q.data!.window[0]}–${q.data!.window[1]}`} icon={<Database className="h-4 w-4" />} />
            <div className="divide-y divide-ink-100">
              {Object.entries(q.data!.datasets).map(([k, v]) => (
                <div key={k} className="grid gap-2 p-4 md:grid-cols-[180px_1fr]">
                  <p className="font-semibold capitalize">{k.replace("_", " ")}</p>
                  <div className="flex flex-wrap gap-1.5">
                    {Array.from({ length: q.data!.window[1] - q.data!.window[0] + 1 }, (_, i) => q.data!.window[0] + i).map((y) => {
                      const row = v.years.find((r) => r.year === y);
                      return <span key={y} title={row ? `${row.records} records, ${row.published} published` : "missing"} className={`rounded-lg px-2 py-1 text-xs font-semibold ${row?.published ? "bg-emerald-50 text-emerald-700" : row ? "bg-amber-50 text-amber-700" : "bg-ink-100 text-ink-400 line-through"}`}>{y}</span>;
                    })}
                  </div>
                </div>
              ))}
            </div>
            <p className="px-4 pb-4 text-xs text-ink-500">Green: published · Amber: imported, awaiting verification · Struck-through: not yet collected.</p>
          </Card>
          <Card className="card-pad"><h2 className="font-bold">States without published colleges yet</h2><p className="mt-2 text-sm text-ink-600">{q.data!.states_without_colleges.join(", ") || "None"}</p></Card>
          <Card className="card-pad"><h2 className="font-bold">Official sources we use</h2>
            <ul className="mt-2 grid gap-1 text-sm sm:grid-cols-2">{[["NTA – NEET (UG)", "https://neet.nta.nic.in"], ["Medical Counselling Committee", "https://mcc.nic.in"], ["National Medical Commission", "https://www.nmc.org.in"], ["NBEMS", "https://natboard.edu.in"], ["AIIMS examinations", "https://www.aiimsexams.ac.in"], ["AACCC (AYUSH)", "https://aaccc.gov.in"], ["JoSAA", "https://josaa.nic.in"], ["State counselling authorities and official college websites", ""]].map(([n, u]) => (
              <li key={n}>{u ? <a href={u} target="_blank" rel="noopener nofollow noreferrer" className="link">{n}</a> : n}</li>))}</ul>
            <p className="mt-3 text-xs text-ink-500">Last successful import: {dateTime(q.data!.last_successful_import)}</p></Card>
        </div>
      )}
    </Shell>
  );
}

export function MentorsPage() {
  const [s, set] = useUrlState({ page: "1", page_size: "12", specialization: "", language: "" });
  const q = useQuery(Q.mentors(s));
  return (
    <Shell title="Human Admission Mentors" crumbs="Mentors" path="/mentors" description="Book a session with verified admission and counselling mentors. See qualifications, specialisations, languages, ratings and prices before you book.">
      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <Input aria-label="Specialisation" placeholder="Specialisation (e.g. NEET UG)" value={s.specialization} onChange={(e) => set({ specialization: e.target.value })} />
        <Select aria-label="Language" value={s.language} onChange={(e) => set({ language: e.target.value })} placeholder="Any language" options={["English", "Hindi", "Marathi", "Tamil", "Telugu", "Bengali", "Kannada"].map((l) => ({ value: l, label: l }))} />
      </div>
      {q.error && <ErrorState error={q.error} />}
      <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
        {q.data?.items.map((m) => (
          <Link key={m.user_id} to={`/mentors/${m.user_id}`} className="card card-pad transition hover:shadow-lift">
            <div className="flex items-center gap-3"><div className="grid h-12 w-12 place-items-center rounded-full bg-royal-100 text-lg font-bold text-royal-700">{m.name[0]}</div>
              <div><p className="font-bold">{m.name}</p><p className="text-sm text-ink-500">{m.headline}</p></div></div>
            <div className="mt-3 flex flex-wrap gap-1.5">{m.specializations.slice(0, 4).map((x) => <Badge key={x} tone="royal">{x}</Badge>)}</div>
            <div className="mt-4 flex items-center justify-between text-sm"><span>{m.rating_count ? <span className="inline-flex items-center gap-1"><Star className="h-4 w-4 fill-saffron-500 text-saffron-500" />{m.rating_avg.toFixed(1)} ({m.rating_count})</span> : <span className="text-ink-400">New mentor</span>}</span>
              <b>{m.session_price_paise ? `${inr(m.session_price_paise)} / ${m.session_minutes} min` : "Free"}</b></div>
          </Link>
        ))}
      </div>
      {q.data && !q.data.items.length && <Card><EmptyState icon={<UserRound className="h-6 w-6" />} title="No verified mentors listed yet" body="Mentors appear after our team verifies their qualifications." /></Card>}
      {q.data && <Card className="mt-4"><Pagination page={q.data.page} pages={q.data.pages} total={q.data.total} pageSize={q.data.page_size} onPage={(p) => set({ page: String(p) }, false)} /></Card>}
    </Shell>
  );
}

export function MentorDetailPage() {
  const { id = "" } = useParams();
  const { user } = useAuth();
  const nav = useNavigate();
  const toast = useToast();
  const err = useErrorToast();
  const q = useQuery({ queryKey: ["mentor", id], queryFn: () => api<{ mentor: import("@/lib/queries").MentorCard; open_slots: { id: number; starts_at: string; ends_at: string }[] }>(`/public/mentors/${id}`) });
  const [topic, setTopic] = useState("");
  const book = useMutation({
    mutationFn: (slot_id: number) => api<{ id: number; status: string }>("/me/bookings", { body: { slot_id, topic } }),
    onSuccess: (b) => { if (b.status === "confirmed") { toast("success", "Session booked"); nav("/app/appointments"); } else nav(`/app/checkout?booking=${b.id}`); },
    onError: (e) => err(e),
  });
  if (q.isLoading) return <PageLoader />;
  if (q.error) return <div className="container-x py-10"><ErrorState error={q.error} /></div>;
  const { mentor: m, open_slots } = q.data!;
  return (
    <Shell title={`${m.name} – Admission Mentor`} crumbs={m.name} path={`/mentors/${id}`} description={`${m.headline}. ${m.experience_years} years' experience. Book a ${m.session_minutes}-minute session.`}>
      <div className="grid gap-6 lg:grid-cols-[1.3fr_1fr]">
        <Card className="card-pad">
          <p className="text-lg font-semibold">{m.headline}</p>
          <div className="mt-2 flex flex-wrap gap-1.5">{m.specializations.map((x) => <Badge key={x} tone="royal">{x}</Badge>)}{m.languages.map((x) => <Badge key={x}>{x}</Badge>)}</div>
          {m.bio && <p className="mt-4 whitespace-pre-line text-ink-700">{m.bio}</p>}
          {m.qualifications && <><h2 className="mt-6 font-bold">Qualifications</h2><p className="mt-1 whitespace-pre-line text-sm text-ink-600">{m.qualifications}</p></>}
          <p className="mt-4 text-sm text-ink-500">{m.experience_years} years' experience · {m.rating_count ? `${m.rating_avg.toFixed(1)}★ from ${m.rating_count} sessions` : "No ratings yet"}</p>
        </Card>
        <Card className="card-pad">
          <h2 className="font-bold">Book a session</h2><p className="text-sm text-ink-500">{m.session_minutes} minutes · {m.session_price_paise ? `${inr(m.session_price_paise)} + GST` : "Free"}</p>
          <Input className="mt-4" label="What do you want to discuss?" value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="e.g. MCC round 2 choices" />
          <div className="mt-4 grid max-h-80 gap-2 overflow-y-auto">{open_slots.map((s) => (
            <Button key={s.id} variant="secondary" loading={book.isPending && book.variables === s.id} onClick={() => (user ? book.mutate(s.id) : nav(`/login?next=/mentors/${id}`))}>{dateTime(s.starts_at)}</Button>
          ))}{!open_slots.length && <p className="text-sm text-ink-500">No open slots right now. Check back soon.</p>}</div>
        </Card>
      </div>
    </Shell>
  );
}

const LEGAL: Record<string, { title: string; description: string; body: string }> = {
  privacy: { title: "Privacy Policy", description: "How PraveshIQ collects, uses, protects, retains and deletes personal data, and how to exercise your rights under India's DPDP framework.", body: `
## What we collect
- **Account data**: name, email and/or mobile number, password hash, sign-in sessions.
- **Admission profile** (you choose what to add): exam, marks, rank, category, domicile, preferences, budget.
- **Documents** you upload for checking. Extracted text is encrypted at rest.
- **Payments**: order and invoice records. Card/UPI details are handled by our payment gateway — we never store them.
- **Usage analytics**: only if you allow it in the cookie banner.

## Why we use it (purpose limitation)
To provide rank estimates, admission analysis, document checks, counselling tracking, reminders, mentor sessions, billing and support. We do not sell personal data. Admission recommendations are never influenced by payments from colleges.

## Consent and your choices
You can grant or withdraw optional consents (marketing, WhatsApp, AI memory, analytics) at any time in Settings → Privacy. Parents and guardians can see your progress only after you approve them, and only the areas you select.

## Your rights
From Settings → Privacy you can download a copy of your data, ask us to correct it, ask us to erase it, or raise a grievance. We respond within the period required by applicable law. Tax invoices are retained as required by law after erasure.

## Security
Encryption in transit (TLS), encryption of sensitive fields at rest, role-based access with audit logs, multi-factor authentication for staff, malware-aware upload checks and regular backups.

## Retention
Account data is kept while your account is active. Documents can be deleted by you at any time. Logs are retained for security and audit for a limited period.

## Contact
Use the Contact page or Help & Support. Our grievance officer's details are listed on the Contact page.`},
  terms: { title: "Terms of Use", description: "Terms governing the use of the PraveshIQ admission intelligence platform.", body: `
## The service
PraveshIQ provides information, statistical estimates and planning tools for admissions. We are **not** an official examination or counselling authority and we do not guarantee admission, ranks or seat allotment.

## Your responsibilities
- Provide accurate information and keep your account secure.
- Verify every decision against the official notices of the relevant authority.
- Fill and lock choices yourself on the official counselling portal — PraveshIQ never submits on your behalf.

## Estimates and data
Rank ranges and admission classifications are estimates based on published historical data and can differ from actual outcomes. We label sources and years; official publications always prevail.

## Payments and plans
Plan features, prices and taxes are shown before purchase. Refunds follow our Refund Policy.

## Acceptable use
No scraping, abuse, attempts to access other users' data, or uploading unlawful or forged documents. We may suspend accounts that violate these terms.

## Liability
To the extent permitted by law, PraveshIQ is not liable for admission outcomes or for decisions made without checking official sources.`},
  "refund-policy": { title: "Refund Policy", description: "When and how refunds are issued for PraveshIQ plans, one-time services and mentor sessions.", body: `
## Subscriptions and one-time services
You can request a refund from Payments & Plans within the refund window shown at checkout (default 7 days from purchase). Our finance team reviews each request. Approved refunds return to the original payment method; a GST credit note is issued.

## Mentor sessions
Paid sessions can be cancelled up to 24 hours before the start time for a full refund. Missed sessions are not refundable unless the mentor did not attend.

## Cancelling auto-renewal
Cancelling a subscription stops future renewal; access continues until the end of the current period.

## Processing time
Refunds are typically processed by the gateway within 5–7 working days after approval.`},
};

export function LegalPage({ doc }: { doc: keyof typeof LEGAL }) {
  const d = LEGAL[doc];
  return (
    <Shell title={d.title} path={`/${doc}`} description={d.description}>
      <Card className="card-pad max-w-3xl"><Markdown source={d.body} /><p className="mt-6 text-xs text-ink-400">Policy version 2026-11. Have these policies reviewed by qualified counsel before production launch.</p></Card>
    </Shell>
  );
}

export function NotFoundPage() {
  return (
    <div className="container-x grid min-h-[60vh] place-items-center py-16 text-center">
      <Seo title="Page not found" path="/404" description="The page you were looking for does not exist." noindex />
      <div><p className="font-display text-7xl font-extrabold text-royal-600">404</p><h1 className="mt-2 text-2xl font-bold">This page doesn't exist</h1>
        <p className="mt-2 text-ink-500">It may have moved. Try the college finder or go home.</p>
        <div className="mt-6 flex justify-center gap-2"><ButtonLink to="/">Home</ButtonLink><ButtonLink to="/colleges" variant="secondary">Find colleges</ButtonLink></div></div>
    </div>
  );
}
