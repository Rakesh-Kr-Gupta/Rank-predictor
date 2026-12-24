import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { AlertTriangle, CheckCircle2, Info, Loader2, X, XCircle } from "lucide-react";
import { ApiError } from "@/lib/api";
import { cx } from "@/lib/format";
import { Button } from "./core";

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={cx("h-5 w-5 animate-spin text-royal-600", className)} aria-label="Loading" />;
}
export function PageLoader() {
  return <div className="grid min-h-[40vh] place-items-center" role="status"><Spinner className="h-7 w-7" /></div>;
}
export function Skeleton({ className }: { className?: string }) {
  return <div className={cx("animate-pulse rounded-xl bg-ink-200/60", className)} aria-hidden />;
}
export function SkeletonRows({ rows = 5 }: { rows?: number }) {
  return <div className="space-y-3 p-4" role="status" aria-label="Loading">{Array.from({ length: rows }).map((_, i) => <Skeleton key={i} className="h-10" />)}</div>;
}

export function EmptyState({ icon, title, body, action }: { icon?: ReactNode; title: string; body?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center px-6 py-12 text-center">
      <div className="mb-3 grid h-12 w-12 place-items-center rounded-2xl bg-royal-50 text-royal-600">{icon ?? <Info className="h-6 w-6" />}</div>
      <h3 className="text-base font-bold">{title}</h3>
      {body && <p className="mt-1 max-w-md text-sm text-ink-500">{body}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const e = error as ApiError;
  const upgrade = e?.status === 402;
  return (
    <div role="alert" className={cx("m-4 flex flex-col items-start gap-3 rounded-2xl border p-4 sm:flex-row sm:items-center", upgrade ? "border-saffron-300 bg-saffron-50" : "border-rose-200 bg-rose-50")}>
      <AlertTriangle className={cx("h-5 w-5 shrink-0", upgrade ? "text-saffron-700" : "text-rose-600")} />
      <p className="flex-1 text-sm text-ink-800">{e?.message ?? "Something went wrong."}</p>
      {upgrade ? <a href="/pricing" className="text-sm font-semibold text-saffron-700 underline">See plans</a> : onRetry && <Button size="sm" variant="secondary" onClick={onRetry}>Try again</Button>}
    </div>
  );
}

export function Alert({ tone = "info", title, children }: { tone?: "info" | "warn" | "success" | "error"; title?: string; children?: ReactNode }) {
  const map = { info: ["bg-royal-50 border-royal-200 text-royal-900", Info], warn: ["bg-amber-50 border-amber-500/30 text-amber-700", AlertTriangle],
    success: ["bg-emerald-50 border-emerald-500/30 text-emerald-700", CheckCircle2], error: ["bg-rose-50 border-rose-200 text-rose-600", XCircle] } as const;
  const [cls, Icon] = map[tone];
  return (
    <div className={cx("flex gap-3 rounded-2xl border p-4 text-sm", cls)} role={tone === "error" ? "alert" : "note"}>
      <Icon className="mt-0.5 h-5 w-5 shrink-0" />
      <div className="text-ink-800">{title && <p className="font-semibold">{title}</p>}{children}</div>
    </div>
  );
}

// ---------------------------------------------------------------- modal ----
export function Modal({ open, onClose, title, children, footer, size = "md" }: { open: boolean; onClose: () => void; title: string; children: ReactNode; footer?: ReactNode; size?: "md" | "lg" | "xl" }) {
  const ref = useRef<HTMLDivElement>(null);
  // Callers pass a new onClose on every render; keep it in a ref so that typing in the
  // modal does not re-run the effect (which would move focus back to the first field).
  const closeRef = useRef(onClose);
  closeRef.current = onClose;
  useEffect(() => {
    if (!open) return;
    const prev = document.activeElement as HTMLElement | null;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") closeRef.current(); };
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    setTimeout(() => ref.current?.querySelector<HTMLElement>("input,select,textarea,button")?.focus(), 30);
    return () => { document.removeEventListener("keydown", onKey); document.body.style.overflow = ""; prev?.focus?.(); };
  }, [open]);
  if (!open) return null;
  const w = { md: "max-w-lg", lg: "max-w-2xl", xl: "max-w-4xl" }[size];
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-ink-950/50 p-0 backdrop-blur-sm sm:items-center sm:p-4" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={ref} role="dialog" aria-modal="true" aria-label={title} className={cx("flex max-h-[92vh] w-full flex-col rounded-t-3xl bg-white shadow-2xl sm:rounded-3xl animate-fade-up", w)}>
        <div className="flex items-center justify-between border-b border-ink-100 px-5 py-4"><h2 className="text-lg font-bold">{title}</h2>
          <button onClick={onClose} className="rounded-lg p-1.5 text-ink-500 hover:bg-ink-100" aria-label="Close"><X className="h-5 w-5" /></button></div>
        <div className="overflow-y-auto px-5 py-4">{children}</div>
        {footer && <div className="flex flex-wrap justify-end gap-2 border-t border-ink-100 px-5 py-3">{footer}</div>}
      </div>
    </div>
  );
}

type ConfirmOpts = { title: string; body?: ReactNode; confirmLabel?: string; danger?: boolean };
const ConfirmCtx = createContext<(o: ConfirmOpts) => Promise<boolean>>(async () => false);
type Toast = { id: number; tone: "success" | "error" | "info"; text: string };
const ToastCtx = createContext<(tone: Toast["tone"], text: string) => void>(() => {});

export function FeedbackProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [confirm, setConfirm] = useState<(ConfirmOpts & { resolve: (v: boolean) => void }) | null>(null);
  const push = useCallback((tone: Toast["tone"], text: string) => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t.slice(-3), { id, tone, text }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4500);
  }, []);
  const ask = useCallback((o: ConfirmOpts) => new Promise<boolean>((resolve) => setConfirm({ ...o, resolve })), []);
  const close = (v: boolean) => { confirm?.resolve(v); setConfirm(null); };
  return (
    <ToastCtx.Provider value={push}>
      <ConfirmCtx.Provider value={ask}>
        {children}
        <div aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-4 z-[60] flex flex-col items-center gap-2 px-4 sm:items-end sm:pr-6">
          {toasts.map((t) => (
            <div key={t.id} className={cx("pointer-events-auto flex max-w-md items-start gap-2 rounded-2xl px-4 py-3 text-sm font-medium text-white shadow-lift animate-fade-up",
              t.tone === "success" ? "bg-emerald-600" : t.tone === "error" ? "bg-rose-600" : "bg-ink-900")}>
              {t.tone === "success" ? <CheckCircle2 className="h-5 w-5 shrink-0" /> : t.tone === "error" ? <XCircle className="h-5 w-5 shrink-0" /> : <Info className="h-5 w-5 shrink-0" />}
              <span>{t.text}</span>
            </div>
          ))}
        </div>
        <Modal open={!!confirm} onClose={() => close(false)} title={confirm?.title ?? ""}
          footer={<><Button variant="secondary" onClick={() => close(false)}>Cancel</Button><Button variant={confirm?.danger ? "danger" : "primary"} onClick={() => close(true)}>{confirm?.confirmLabel ?? "Confirm"}</Button></>}>
          <div className="text-sm text-ink-700">{confirm?.body}</div>
        </Modal>
      </ConfirmCtx.Provider>
    </ToastCtx.Provider>
  );
}
export const useToast = () => useContext(ToastCtx);
export const useConfirm = () => useContext(ConfirmCtx);

/** Show a toast for an API error and return its field errors for inline display. */
export function useErrorToast() {
  const toast = useToast();
  return (e: unknown, fallback = "Something went wrong.") => {
    const err = e as ApiError;
    toast("error", err?.message || fallback);
    return err instanceof ApiError ? err.fieldErrors() : {};
  };
}
