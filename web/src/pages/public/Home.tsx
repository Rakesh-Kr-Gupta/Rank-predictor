import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, BadgeCheck, Bot, Calculator, ClipboardCheck, FileSearch, GitCompare, Layers, ListOrdered, Scale, ShieldCheck, Sparkles, Table2, UserRound } from "lucide-react";
import { Q } from "@/lib/queries";
import { ORG_LD, Seo, SITE_URL } from "@/lib/seo";
import { inr, num } from "@/lib/format";
import { ButtonLink, Card } from "@/components/ui/core";

const FEATURES = [
  { icon: Calculator, title: "Rank predictor with ranges", body: "Multi-year marks-vs-rank model normalised for candidate count, with confidence and measured error — never a fake exact rank.", to: "/rank-predictor" },
  { icon: Scale, title: "Admission analysis", body: "Every college classified against published closing ranks by quota, category and round, with the reason shown.", to: "/admission-analysis" },
  { icon: Table2, title: "Round-wise cutoffs", body: "Year, round, quota and category are never mixed. Each record links to the official allotment document.", to: "/cutoffs" },
  { icon: Layers, title: "Versioned seat matrix", body: "See which official version you are viewing, its effective date, and exactly what changed between versions.", to: "/seat-matrix" },
  { icon: ListOrdered, title: "Smart choice filling", body: "Seven strategies, rule validation and scenario simulation. You stay in control of the official submission.", to: "/counselling" },
  { icon: FileSearch, title: "Document intelligence", body: "OCR, name/DOB/marks cross-checks and expiry checks, then a human reviewer — never auto-‘verified’.", to: "/document-assistance" },
  { icon: Bot, title: "AI mentor that cites sources", body: "Answers in English, Hindi or Hinglish using our verified database, stating year, source and uncertainty.", to: "/ai-mentor" },
  { icon: UserRound, title: "Human mentors", body: "Book verified counselling experts. AI flags issues; accountable humans review the high-stakes decisions.", to: "/mentors" },
];

export function HomePage() {
  const nav = useNavigate();
  const [marks, setMarks] = useState("");
  const status = useQuery(Q.dataStatus());
  const plans = useQuery(Q.plans());
  const cheapest = plans.data?.filter((p) => p.kind === "subscription" && p.price_paise > 0).sort((a, b) => a.price_paise - b.price_paise)[0];
  const cutoffYears = status.data?.datasets.cutoffs.years.map((y) => y.year) ?? [];
  return (
    <>
      <Seo title="PraveshIQ – NEET Rank Predictor, College Cutoffs & AI Admission Mentor" path="/"
        description="Plan your NEET UG/PG, BDS, AYUSH and nursing admission with evidence: rank ranges, round-wise cutoffs, versioned seat matrix, choice-filling simulator and an AI mentor that cites official sources."
        jsonLd={[ORG_LD, { "@context": "https://schema.org", "@type": "WebSite", name: "PraveshIQ", url: SITE_URL,
          potentialAction: { "@type": "SearchAction", target: `${SITE_URL}/colleges?q={search_term_string}`, "query-input": "required name=search_term_string" } }]} />
      <section className="hero-bg relative overflow-hidden text-white">
        <div className="container-x grid items-center gap-12 py-16 lg:grid-cols-2 lg:py-24">
          <div className="animate-fade-up">
            <p className="glass inline-flex items-center gap-2 rounded-full px-3 py-1 text-xs font-semibold text-royal-100"><Sparkles className="h-3.5 w-3.5 text-saffron-300" />Admission intelligence, not guesswork</p>
            <h1 className="mt-5 text-4xl font-extrabold leading-[1.08] text-white sm:text-5xl lg:text-6xl">From NEET score to college seat — <span className="bg-gradient-to-r from-saffron-300 to-saffron-500 bg-clip-text text-transparent">with evidence at every step.</span></h1>
            <p className="mt-5 max-w-xl text-lg text-royal-100">Rank ranges, round-wise cutoffs, seat matrices, eligibility checks, choice-list planning and document checks — every number traced to its official source.</p>
            <form className="mt-8 flex max-w-md flex-col gap-2 sm:flex-row" onSubmit={(e) => { e.preventDefault(); nav(`/rank-predictor${marks ? `?marks=${encodeURIComponent(marks)}` : ""}`); }}>
              <label htmlFor="hero-marks" className="sr-only">Your NEET marks</label>
              <input id="hero-marks" type="number" inputMode="numeric" min={-180} max={720} value={marks} onChange={(e) => setMarks(e.target.value)} placeholder="Your NEET marks (out of 720)"
                className="h-12 flex-1 rounded-xl border border-white/15 bg-white/10 px-4 text-white placeholder:text-royal-200 focus:border-saffron-300 focus:outline-none" />
              <button className="btn-3d h-12 rounded-xl bg-gradient-to-b from-saffron-300 to-saffron-500 px-5 font-bold text-ink-950 hover:brightness-105">Estimate rank</button>
            </form>
            <div className="mt-6 flex flex-wrap gap-x-6 gap-y-2 text-sm text-royal-100">
              <span className="inline-flex items-center gap-1.5"><BadgeCheck className="h-4 w-4 text-emerald-500" />Source-linked data</span>
              <span className="inline-flex items-center gap-1.5"><ShieldCheck className="h-4 w-4 text-emerald-500" />DPDP-aligned privacy</span>
              <span className="inline-flex items-center gap-1.5"><ClipboardCheck className="h-4 w-4 text-emerald-500" />No admission guarantees — honest ranges</span>
            </div>
          </div>
          <div className="hero-scene relative hidden h-[440px] lg:block" aria-hidden
            onPointerMove={(e) => { const r = e.currentTarget.getBoundingClientRect(); const x = (e.clientX - r.left) / r.width - 0.5; const y = (e.clientY - r.top) / r.height - 0.5;
              e.currentTarget.style.setProperty("--ry", `${-14 + x * 16}deg`); e.currentTarget.style.setProperty("--rx", `${8 - y * 12}deg`); }}
            onPointerLeave={(e) => { e.currentTarget.style.removeProperty("--ry"); e.currentTarget.style.removeProperty("--rx"); }}>
            <div className="hero-grid" />
            <span className="orb left-[2%] top-[6%] h-20 w-20" />
            <span className="orb orb-gold right-[4%] top-[58%] h-14 w-14" />
            <span className="orb right-[30%] top-[-4%] h-9 w-9 opacity-70" />
            <div className="hero-stack absolute inset-x-6 top-10">
              <div className="hero-layer absolute inset-x-10 -top-6 h-48 rounded-3xl border border-white/10 bg-white/5 backdrop-blur" style={{ transform: "translateZ(-90px)" }} />
              <div className="hero-layer absolute inset-x-4 top-0 h-56 rounded-3xl border border-white/15 bg-white/10 backdrop-blur" style={{ transform: "translateZ(-45px)" }} />
              <div className="hero-layer glass relative rounded-3xl p-5 shadow-2xl" style={{ transform: "translateZ(0)" }}>
                <div className="rounded-2xl bg-white p-5 text-ink-900">
                  <p className="text-xs font-semibold text-ink-500">Estimated AIR range · illustration</p>
                  <p className="mt-1 font-display text-3xl font-extrabold">Range, not a guess</p>
                  <div className="relative mt-5 h-3 rounded-full bg-ink-100"><div className="absolute inset-y-0 left-[28%] right-[38%] rounded-full bg-gradient-to-r from-royal-300 to-royal-600" /><div className="absolute -top-1.5 left-[45%] h-6 w-1.5 rounded-full bg-saffron-500 shadow" /></div>
                  <div className="mt-5 grid grid-cols-3 gap-2 text-center text-xs">
                    {["Strong match", "Competitive", "Aspirational"].map((t, i) => <div key={t} className={["rounded-xl bg-emerald-50 p-2 text-emerald-700", "rounded-xl bg-royal-50 p-2 text-royal-700", "rounded-xl bg-saffron-50 p-2 text-saffron-700"][i]}>{t}</div>)}
                  </div>
                  <p className="mt-4 text-[11px] text-ink-500">Every classification shows the closing ranks and source document behind it.</p>
                </div>
              </div>
              <div className="hero-layer glass absolute -right-4 -bottom-16 w-52 rounded-2xl p-3 text-white shadow-2xl" style={{ transform: "translateZ(70px)" }}>
                <p className="text-[11px] font-semibold uppercase tracking-wider text-royal-200">Round-wise closing</p>
                <div className="mt-2 flex h-16 items-end gap-1.5">{[38, 54, 70, 88].map((h, i) => <span key={i} className="flex-1 rounded-t-md bg-gradient-to-t from-royal-500 to-saffron-300" style={{ height: `${h}%` }} />)}</div>
                <p className="mt-1.5 flex justify-between text-[10px] text-royal-200"><span>R1</span><span>R2</span><span>R3</span><span>Stray</span></p>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="container-x -mt-8 relative z-10">
        <Card className="glass-card gradient-border grid gap-6 p-6 sm:grid-cols-2 lg:grid-cols-4">
          {[["Verified colleges published", num(status.data?.colleges.published)], ["Cutoff years available", cutoffYears.length ? `${Math.min(...cutoffYears)}–${Math.max(...cutoffYears)}` : "Coming as data is verified"],
            ["Unverified records held back", num(status.data?.unverified)], ["Last data update", status.data?.last_successful_import ? new Date(status.data.last_successful_import).toLocaleDateString("en-IN") : "—"]].map(([l, v]) => (
            <div key={l}><p className="font-display text-2xl font-extrabold text-ink-950">{v}</p><p className="text-sm text-ink-500">{l}</p></div>
          ))}
          <p className="text-xs text-ink-400 sm:col-span-2 lg:col-span-4">Live figures from our database. <Link to="/data-sources" className="link">See exactly which years and states are covered — and which are missing</Link>.</p>
        </Card>
      </section>

      <section className="container-x py-20">
        <div className="max-w-2xl"><h2 className="h-section">One platform for the whole admission journey</h2><p className="mt-3 text-ink-500">Built around NEET UG first, with the same engine powering NEET PG, INI-CET, BDS, AYUSH, nursing and engineering counselling.</p></div>
        <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map((f) => (
            <Link key={f.title} to={f.to} className="card card-pad tilt-card group">
              <span className="icon-3d"><f.icon className="h-5 w-5" /></span>
              <h3 className="mt-4 text-base font-bold">{f.title}</h3><p className="mt-1.5 text-sm text-ink-500">{f.body}</p>
              <span className="mt-3 inline-flex items-center gap-1 text-sm font-semibold text-royal-600">Explore <ArrowRight className="h-4 w-4 transition group-hover:translate-x-0.5" /></span>
            </Link>
          ))}
        </div>
      </section>

      <section className="bg-white py-20">
        <div className="container-x grid gap-12 lg:grid-cols-2">
          <div>
            <h2 className="h-section">How PraveshIQ works</h2>
            <ol className="mt-8 space-y-6">
              {[["Tell us about you", "Marks or AIR, category, domicile, budget and preferences — only what's needed."],
                ["See where you stand", "Rank range and college-by-college comparison with published closing ranks."],
                ["Plan your choices", "Generate strategies, simulate scenarios, validate against rules and export your list."],
                ["Prepare and track", "Check documents, follow verified deadlines and track every counselling round to joining."]].map(([t, b], i) => (
                <li key={t} className="flex gap-4"><span className="icon-3d h-9 w-9 shrink-0 rounded-full font-bold">{i + 1}</span><div><h3 className="font-bold">{t}</h3><p className="text-sm text-ink-500">{b}</p></div></li>
              ))}
            </ol>
            <ButtonLink to="/how-it-works" variant="secondary" className="mt-8">Read the full method</ButtonLink>
          </div>
          <Card className="card-pad bg-gradient-to-br from-ink-950 to-royal-900 text-white">
            <h3 className="text-xl font-bold text-white">Our promises</h3>
            <ul className="mt-5 space-y-4 text-royal-100">
              {["We never invent ranks, cutoffs, fees or deadlines. Missing data is shown as missing.", "Estimates are always labelled as estimates, with assumptions and confidence.",
                "Paid placements can't change recommendations. Sponsored listings are labelled.", "We never submit or lock your choices on official portals.", "Your documents are visible only to you and the reviewers you need."].map((t) => (
                <li key={t} className="flex gap-3"><BadgeCheck className="mt-0.5 h-5 w-5 shrink-0 text-saffron-300" />{t}</li>
              ))}
            </ul>
          </Card>
        </div>
      </section>

      <section className="container-x py-20 text-center">
        <h2 className="h-section">Start free. Upgrade when counselling begins.</h2>
        <p className="mx-auto mt-3 max-w-xl text-ink-500">Rank estimates, college search and the counselling tracker are free.{cheapest ? ` Paid plans start at ${inr(cheapest.price_paise)} + GST.` : ""}</p>
        <div className="mt-8 flex flex-wrap justify-center gap-3"><ButtonLink to="/register" size="lg" icon={<Sparkles className="h-5 w-5" />}>Create free account</ButtonLink><ButtonLink to="/pricing" size="lg" variant="secondary" icon={<GitCompare className="h-5 w-5" />}>Compare plans</ButtonLink></div>
      </section>
    </>
  );
}
