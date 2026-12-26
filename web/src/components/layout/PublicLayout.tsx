import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { ChevronDown, Menu, X } from "lucide-react";
import { useAuth, homeFor } from "@/lib/auth";
import { cx } from "@/lib/format";
import { Logo } from "./Logo";
import { CookieConsent } from "./CookieConsent";
import { AiChatWidget } from "@/components/AiChatWidget";

const TOOLS = [
  { to: "/rank-predictor", label: "NEET Rank Predictor", desc: "Statistical AIR range from past results" },
  { to: "/admission-analysis", label: "Admission Analysis", desc: "Colleges vs. your rank, quota & budget" },
  { to: "/colleges", label: "College Finder", desc: "Search verified college profiles" },
  { to: "/compare", label: "Compare Colleges", desc: "Fees, cutoffs, bonds side by side" },
  { to: "/cutoffs", label: "Cutoff Explorer", desc: "Round, quota & category-wise cutoffs" },
  { to: "/seat-matrix", label: "Seat Matrix", desc: "Versioned official seat positions" },
];
const SERVICES = [
  { to: "/ai-mentor", label: "AI Mentor", desc: "Evidence-backed answers in Hindi & English" },
  { to: "/counselling", label: "Counselling Tracker", desc: "Rounds, deadlines, allotment" },
  { to: "/document-assistance", label: "Document Assistance", desc: "OCR checks + human review" },
  { to: "/preparation", label: "Exam Preparation", desc: "Mock tests & weak-topic analysis" },
  { to: "/mentors", label: "Human Mentors", desc: "Book verified counselling experts" },
];

function Dropdown({ label, items }: { label: string; items: typeof TOOLS }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="relative" onMouseLeave={() => setOpen(false)}>
      <button className="flex items-center gap-1 rounded-lg px-3 py-2 text-sm font-semibold text-ink-700 hover:text-ink-950" aria-expanded={open}
        onClick={() => setOpen((o) => !o)} onMouseEnter={() => setOpen(true)}>
        {label}<ChevronDown className="h-4 w-4" />
      </button>
      {open && (
        <div className="absolute left-0 top-full z-40 w-[440px] pt-2">
          <div className="card grid grid-cols-2 gap-1 p-2">
            {items.map((i) => (
              <Link key={i.to} to={i.to} onClick={() => setOpen(false)} className="rounded-xl p-3 hover:bg-royal-50">
                <p className="text-sm font-semibold text-ink-900">{i.label}</p><p className="text-xs text-ink-500">{i.desc}</p>
              </Link>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export function PublicLayout() {
  const { user } = useAuth();
  const [mobile, setMobile] = useState(false);
  const loc = useLocation();
  useEffect(() => { setMobile(false); }, [loc.pathname]);
  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-white focus:px-4 focus:py-2">Skip to content</a>
      <header className="sticky top-0 z-30 border-b border-ink-200/60 bg-white/85 backdrop-blur print:hidden">
        <div className="container-x flex h-16 items-center justify-between gap-4">
          <Logo />
          <nav aria-label="Main" className="hidden items-center gap-1 lg:flex">
            <Dropdown label="Tools" items={TOOLS} />
            <Dropdown label="Services" items={SERVICES} />
            {[["/pricing", "Pricing"], ["/blog", "Guides"], ["/about", "About"]].map(([to, l]) => (
              <NavLink key={to} to={to} className={({ isActive }) => cx("rounded-lg px-3 py-2 text-sm font-semibold", isActive ? "text-royal-700" : "text-ink-700 hover:text-ink-950")}>{l}</NavLink>
            ))}
          </nav>
          <div className="hidden items-center gap-2 lg:flex">
            {user ? <Link to={homeFor(user)} className="rounded-xl bg-ink-900 px-4 py-2 text-sm font-semibold text-white hover:bg-ink-800">Open dashboard</Link> : (
              <>
                <Link to="/login" className="rounded-xl px-4 py-2 text-sm font-semibold text-ink-700 hover:bg-ink-100">Sign in</Link>
                <Link to="/register" className="rounded-xl bg-royal-600 px-4 py-2 text-sm font-semibold text-white shadow-glow hover:bg-royal-700">Get started free</Link>
              </>
            )}
          </div>
          <button className="rounded-lg p-2 lg:hidden" onClick={() => setMobile((m) => !m)} aria-label="Menu" aria-expanded={mobile}>{mobile ? <X /> : <Menu />}</button>
        </div>
        {mobile && (
          <nav aria-label="Mobile" className="border-t border-ink-100 bg-white lg:hidden">
            <div className="container-x grid max-h-[75vh] gap-1 overflow-y-auto py-3">
              {[...TOOLS, ...SERVICES, { to: "/pricing", label: "Pricing", desc: "" }, { to: "/blog", label: "Guides", desc: "" }, { to: "/about", label: "About", desc: "" }, { to: "/contact", label: "Contact", desc: "" }].map((i) => (
                <Link key={i.to} to={i.to} className="rounded-xl px-3 py-2.5 text-[15px] font-medium hover:bg-ink-50">{i.label}</Link>
              ))}
              <div className="mt-2 grid grid-cols-2 gap-2">
                {user ? <Link to={homeFor(user)} className="col-span-2 rounded-xl bg-ink-900 py-3 text-center font-semibold text-white">Open dashboard</Link> : (
                  <><Link to="/login" className="rounded-xl border border-ink-200 py-3 text-center font-semibold">Sign in</Link>
                    <Link to="/register" className="rounded-xl bg-royal-600 py-3 text-center font-semibold text-white">Get started</Link></>
                )}
              </div>
            </div>
          </nav>
        )}
      </header>
      <main id="main" className="flex-1"><Outlet /></main>
      <Footer />
      <CookieConsent />
      <AiChatWidget />
    </div>
  );
}

function Footer() {
  const cols: [string, [string, string][]][] = [
    ["Tools", [["/rank-predictor", "NEET rank predictor"], ["/admission-analysis", "Admission analysis"], ["/colleges", "College finder"], ["/cutoffs", "Cutoff explorer"], ["/seat-matrix", "Seat matrix"], ["/compare", "Compare colleges"]]],
    ["Services", [["/ai-mentor", "AI mentor"], ["/counselling", "Counselling tracker"], ["/document-assistance", "Document assistance"], ["/preparation", "Exam preparation"], ["/mentors", "Human mentors"], ["/pricing", "Plans & pricing"]]],
    ["Company", [["/about", "About us"], ["/how-it-works", "How it works"], ["/data-sources", "Data sources & coverage"], ["/blog", "Guides & news"], ["/resources", "Resources"], ["/faq", "FAQs"], ["/contact", "Contact"]]],
    ["Legal", [["/privacy", "Privacy policy"], ["/terms", "Terms of use"], ["/refund-policy", "Refund policy"]]],
  ];
  return (
    <footer className="mt-16 border-t border-ink-200/70 bg-white print:hidden">
      <div className="container-x grid gap-10 py-12 md:grid-cols-6">
        <div className="md:col-span-2">
          <Logo />
          <p className="mt-3 max-w-sm text-sm text-ink-500">Evidence-based admission intelligence. Every figure links to its official source; estimates are always labelled as estimates.</p>
          <p className="mt-3 text-xs text-ink-400">PraveshIQ is an independent guidance platform and is not affiliated with NTA, MCC, NMC or any counselling authority.</p>
        </div>
        {cols.map(([h, links]) => (
          <div key={h}>
            <h2 className="text-sm font-bold text-ink-900">{h}</h2>
            <ul className="mt-3 space-y-2">{links.map(([to, l]) => <li key={to}><Link to={to} className="text-sm text-ink-500 hover:text-ink-900">{l}</Link></li>)}</ul>
          </div>
        ))}
      </div>
      <div className="border-t border-ink-100 py-4 text-center text-xs text-ink-400">© {new Date().getFullYear()} PraveshIQ. All rights reserved.</div>
    </footer>
  );
}
