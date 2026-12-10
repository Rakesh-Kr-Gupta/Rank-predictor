export const inr = (paise: number | null | undefined, opts: { decimals?: boolean } = {}) =>
  paise == null ? "—" : `₹${(paise / 100).toLocaleString("en-IN", { minimumFractionDigits: opts.decimals ? 2 : 0, maximumFractionDigits: opts.decimals ? 2 : 0 })}`;
export const rupees = (v: number | null | undefined) => (v == null ? "—" : `₹${v.toLocaleString("en-IN")}`);
export const num = (v: number | null | undefined) => (v == null ? "—" : v.toLocaleString("en-IN"));
export const pct = (v: number | null | undefined, d = 1) => (v == null ? "—" : `${(v * 100).toFixed(d)}%`);
export const date = (s: string | null | undefined) => (s ? new Date(s).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "—");
export const dateTime = (s: string | null | undefined) =>
  s ? new Date(s).toLocaleString("en-IN", { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" }) : "—";
export const humanize = (s: string | null | undefined) => (s ? s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()) : "—");
export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

export const INSTITUTION_TYPES: Record<string, string> = {
  government: "Government", private: "Private", deemed: "Deemed University", central: "Central", aiims: "AIIMS", jipmer: "JIPMER", esic: "ESIC", afmc: "AFMC",
  unverified: "Type not yet verified",
};

/** State reservation lists (e.g. BR_EBC, HR_BCA) are prefixed with the state code; central categories are not. */
export const isStateCategory = (code: string) => /^[A-Z]{2}_/.test(code) && !/^(SC|ST)_/.test(code);
export function stateCategories<T extends { code: string; is_pwd: boolean }>(cats: T[] | undefined, state: string | null | undefined): T[] {
  return state ? (cats ?? []).filter((c) => !c.is_pwd && c.code.startsWith(`${state}_`)) : [];
}
export const CLASS_STYLE: Record<string, string> = {
  strong_match: "bg-emerald-50 text-emerald-700 ring-emerald-500/20",
  competitive: "bg-royal-50 text-royal-700 ring-royal-500/20",
  aspirational: "bg-saffron-50 text-saffron-700 ring-saffron-500/30",
  eligibility_concern: "bg-amber-50 text-amber-700 ring-amber-500/30",
  not_eligible: "bg-rose-50 text-rose-600 ring-rose-500/20",
  insufficient_data: "bg-ink-100 text-ink-500 ring-ink-300/40",
  unlikely: "bg-ink-100 text-ink-500 ring-ink-300/40",
};

/** Post-login redirect target: same-site relative paths only (blocks //evil.com, \\evil.com, control chars). */
export function safeNext(next: string | null): string | null {
  return next && next.startsWith("/") && !next.startsWith("//") && !next.includes("\\") && !/[\u0000-\u001f]/.test(next) ? next : null;
}
