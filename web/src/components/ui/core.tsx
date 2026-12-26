import { forwardRef, useId, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";
import { Link } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { cx } from "@/lib/format";

type Variant = "primary" | "secondary" | "ghost" | "danger" | "gold" | "outline";
const VARIANTS: Record<Variant, string> = {
  primary: "bg-gradient-to-b from-royal-500 to-royal-700 text-white shadow-[inset_0_1px_0_rgba(255,255,255,.25),0_10px_22px_-10px_rgba(55,66,207,.85)] hover:brightness-110 hover:-translate-y-px active:translate-y-px",
  secondary: "bg-white text-ink-900 border border-ink-200 shadow-sm hover:border-ink-300 hover:bg-ink-50",
  outline: "border border-royal-200 bg-royal-50/50 text-royal-700 hover:bg-royal-50",
  ghost: "text-ink-700 hover:bg-ink-100",
  danger: "bg-rose-600 text-white hover:bg-rose-500",
  gold: "bg-gradient-to-b from-saffron-300 to-saffron-500 text-ink-950 shadow-[0_8px_20px_-8px_rgba(242,161,42,.8)] hover:brightness-105",
};
const SIZES = { sm: "h-9 px-3 text-sm", md: "h-11 px-5 text-[15px]", lg: "h-12 px-6 text-base" };

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: keyof typeof SIZES; loading?: boolean; icon?: ReactNode };

export const Button = forwardRef<HTMLButtonElement, BtnProps>(function Button({ variant = "primary", size = "md", loading, icon, className, children, disabled, ...rest }, ref) {
  return (
    <button ref={ref} disabled={disabled || loading} aria-busy={loading || undefined}
      className={cx("inline-flex select-none items-center justify-center gap-2 rounded-xl font-semibold transition disabled:cursor-not-allowed disabled:opacity-55", VARIANTS[variant], SIZES[size], className)} {...rest}>
      {loading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  );
});

export function ButtonLink({ to, variant = "primary", size = "md", className, children, icon }: { to: string; variant?: Variant; size?: keyof typeof SIZES; className?: string; children: ReactNode; icon?: ReactNode }) {
  return (
    <Link to={to} className={cx("inline-flex items-center justify-center gap-2 rounded-xl font-semibold transition", VARIANTS[variant], SIZES[size], className)}>
      {icon}{children}
    </Link>
  );
}

type FieldProps = { label?: string; error?: string; hint?: string; required?: boolean; children: (id: string) => ReactNode; className?: string };
export function Field({ label, error, hint, required, children, className }: FieldProps) {
  const id = useId();
  return (
    <div className={className}>
      {label && <label htmlFor={id} className="label">{label}{required && <span className="text-rose-500"> *</span>}</label>}
      {children(id)}
      {error ? <p role="alert" className="mt-1.5 text-sm text-rose-600">{error}</p> : hint ? <p className="mt-1.5 text-xs text-ink-500">{hint}</p> : null}
    </div>
  );
}

type InputProps = InputHTMLAttributes<HTMLInputElement> & { label?: string; error?: string; hint?: string };
export const Input = forwardRef<HTMLInputElement, InputProps>(function Input({ label, error, hint, className, required, ...rest }, ref) {
  return (
    <Field label={label} error={error} hint={hint} required={required} className={className}>
      {(id) => <input ref={ref} id={id} required={required} aria-invalid={!!error} className={cx("input", error && "input-error")} {...rest} />}
    </Field>
  );
});

type SelectProps = SelectHTMLAttributes<HTMLSelectElement> & { label?: string; error?: string; hint?: string; options: { value: string; label: string }[]; placeholder?: string };
export function Select({ label, error, hint, options, placeholder, className, required, ...rest }: SelectProps) {
  return (
    <Field label={label} error={error} hint={hint} required={required} className={className}>
      {(id) => (
        <select id={id} required={required} aria-invalid={!!error} className={cx("input pr-9", error && "input-error")} {...rest}>
          {placeholder !== undefined && <option value="">{placeholder}</option>}
          {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
      )}
    </Field>
  );
}

type AreaProps = TextareaHTMLAttributes<HTMLTextAreaElement> & { label?: string; error?: string; hint?: string };
export function Textarea({ label, error, hint, className, required, ...rest }: AreaProps) {
  return (
    <Field label={label} error={error} hint={hint} required={required} className={className}>
      {(id) => <textarea id={id} required={required} aria-invalid={!!error} className={cx("input min-h-[110px]", error && "input-error")} {...rest} />}
    </Field>
  );
}

export function Checkbox({ label, checked, onChange, description, name }: { label: ReactNode; checked: boolean; onChange: (v: boolean) => void; description?: string; name?: string }) {
  const id = useId();
  return (
    <div className="flex items-start gap-3">
      <input id={id} name={name} type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)}
        className="mt-0.5 h-5 w-5 rounded-md border-ink-300 text-royal-600 accent-royal-600 focus:ring-royal-500" />
      <label htmlFor={id} className="text-sm text-ink-700">{label}{description && <span className="block text-xs text-ink-500">{description}</span>}</label>
    </div>
  );
}

export function Card({ className, children, as: As = "div" }: { className?: string; children: ReactNode; as?: "div" | "section" | "article" }) {
  return <As className={cx("card", className)}>{children}</As>;
}

export function CardHeader({ title, subtitle, action, icon }: { title: ReactNode; subtitle?: ReactNode; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 border-b border-ink-100 px-5 py-4 sm:px-6">
      <div className="flex items-start gap-3">
        {icon && <div className="mt-0.5 grid h-9 w-9 place-items-center rounded-xl bg-royal-50 text-royal-600">{icon}</div>}
        <div><h3 className="text-base font-bold">{title}</h3>{subtitle && <p className="text-sm text-ink-500">{subtitle}</p>}</div>
      </div>
      {action}
    </div>
  );
}

export function Badge({ children, tone = "neutral", className }: { children: ReactNode; tone?: "neutral" | "royal" | "green" | "gold" | "red" | "amber"; className?: string }) {
  const tones = { neutral: "bg-ink-100 text-ink-700 ring-ink-300/40", royal: "bg-royal-50 text-royal-700 ring-royal-500/20", green: "bg-emerald-50 text-emerald-700 ring-emerald-500/20",
    gold: "bg-saffron-50 text-saffron-700 ring-saffron-500/30", red: "bg-rose-50 text-rose-600 ring-rose-500/20", amber: "bg-amber-50 text-amber-700 ring-amber-500/30" };
  return <span className={cx("inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset", tones[tone], className)}>{children}</span>;
}

export function StatusBadge({ status }: { status: string | null | undefined }) {
  const s = status ?? "";
  const tone = /verified|published|paid|active|completed|approved|healthy|delivered|sent|confirmed|succeeded|ok|pass/.test(s) ? "green"
    : /reject|fail|dead|refunded|cancel|conflict|suspended|error|blocked/.test(s) ? "red"
      : /pending|review|processing|draft|queued|correction|unverified|warn|requested|in_progress|open|importing/.test(s) ? "amber" : "neutral";
  return <Badge tone={tone as never}>{s.replace(/_/g, " ") || "—"}</Badge>;
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { value: T; label: ReactNode }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div role="tablist" className="scrollbar-thin -mx-1 flex gap-1 overflow-x-auto px-1">
      {tabs.map((t) => (
        <button key={t.value} role="tab" aria-selected={value === t.value} onClick={() => onChange(t.value)}
          className={cx("whitespace-nowrap rounded-xl px-4 py-2 text-sm font-semibold transition", value === t.value ? "bg-ink-900 text-white shadow" : "text-ink-600 hover:bg-ink-100")}>
          {t.label}
        </button>
      ))}
    </div>
  );
}

export function Stat({ label, value, hint, icon, tone = "royal" }: { label: string; value: ReactNode; hint?: ReactNode; icon?: ReactNode; tone?: "royal" | "gold" | "green" | "red" }) {
  const t = { royal: "bg-royal-50 text-royal-600", gold: "bg-saffron-50 text-saffron-600", green: "bg-emerald-50 text-emerald-600", red: "bg-rose-50 text-rose-600" }[tone];
  return (
    <div className="card card-pad">
      <div className="flex items-center justify-between"><p className="text-sm font-medium text-ink-500">{label}</p>{icon && <span className={cx("grid h-9 w-9 place-items-center rounded-xl", t)}>{icon}</span>}</div>
      <p className="mt-2 font-display text-2xl font-extrabold text-ink-950">{value}</p>
      {hint && <p className="mt-1 text-xs text-ink-500">{hint}</p>}
    </div>
  );
}

export function PageHeader({ title, subtitle, actions, crumbs }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode; crumbs?: { label: string; to?: string }[] }) {
  return (
    <div className="mb-6">
      {crumbs && (
        <nav aria-label="Breadcrumb" className="mb-2 text-sm text-ink-500">
          <ol className="flex flex-wrap items-center gap-1.5">
            {crumbs.map((c, i) => (
              <li key={i} className="flex items-center gap-1.5">
                {c.to ? <Link to={c.to} className="hover:text-ink-900">{c.label}</Link> : <span aria-current="page" className="text-ink-700">{c.label}</span>}
                {i < crumbs.length - 1 && <span aria-hidden>/</span>}
              </li>
            ))}
          </ol>
        </nav>
      )}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div><h1 className="text-2xl font-extrabold sm:text-3xl">{title}</h1>{subtitle && <p className="mt-1 max-w-3xl text-ink-500">{subtitle}</p>}</div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </div>
    </div>
  );
}

export function SourceNote({ source, verification }: { source?: { title?: string; url?: string | null; publication_date?: string | null; data_year?: number | null } | null; verification?: string }) {
  if (!source) return <span className="text-xs text-ink-400">Source: not linked</span>;
  return (
    <span className="text-xs text-ink-500">
      Source: {source.url ? <a href={source.url} target="_blank" rel="noopener noreferrer nofollow" className="link">{source.title || "official document"}</a> : source.title}
      {source.data_year ? ` · ${source.data_year}` : ""}{source.publication_date ? ` · published ${source.publication_date}` : ""}
      {verification ? ` · ${verification}` : ""}
    </span>
  );
}
