import { Link } from "react-router-dom";
import { cx } from "@/lib/format";

export function LogoMark({ className = "h-9 w-9" }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" className={className} aria-hidden>
      <defs>
        <linearGradient id="lm-g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#4A57E8" /><stop offset="1" stopColor="#1F2566" /></linearGradient>
        <linearGradient id="lm-s" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stopColor="#F2A12A" /><stop offset="1" stopColor="#F9C46B" /></linearGradient>
      </defs>
      <rect width="64" height="64" rx="16" fill="url(#lm-g)" />
      <path d="M20 50V24a12 12 0 0 1 24 0v26" fill="none" stroke="#fff" strokeOpacity=".9" strokeWidth="5" strokeLinecap="round" />
      <path d="M32 44V27m-7 7 7-7 7 7" fill="none" stroke="url(#lm-s)" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Logo({ dark, to = "/" }: { dark?: boolean; to?: string }) {
  return (
    <Link to={to} className="flex items-center gap-2.5" aria-label="PraveshIQ home">
      <LogoMark />
      <span className={cx("font-display text-xl font-extrabold tracking-tight", dark ? "text-white" : "text-ink-950")}>Pravesh<span className={dark ? "text-saffron-300" : "text-royal-600"}>IQ</span></span>
    </Link>
  );
}
