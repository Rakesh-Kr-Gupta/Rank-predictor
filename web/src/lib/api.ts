/** API client: JSON + multipart, bearer auth with single-flight refresh, uniform ApiError. */
export function apiBase(): string {
  return (typeof window === "undefined" ? (globalThis as { __API_BASE__?: string }).__API_BASE__ : undefined) ??
    (import.meta.env.VITE_API_URL as string | undefined) ?? "/api/v1";
}

export class ApiError extends Error {
  status: number;
  code: string;
  details?: unknown;
  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
  fieldErrors(): Record<string, string> {
    const out: Record<string, string> = {};
    if (Array.isArray(this.details)) for (const d of this.details as { field?: string; message: string }[]) if (d.field) out[d.field] = d.message;
    return out;
  }
}

const REFRESH_KEY = "piq.refresh";
let accessToken: string | null = null;
let refreshing: Promise<boolean> | null = null;
const listeners = new Set<() => void>();

const storage = {
  get(): string | null {
    try { return typeof localStorage !== "undefined" ? localStorage.getItem(REFRESH_KEY) : null; } catch { return null; }
  },
  set(v: string | null) {
    try { if (v) localStorage.setItem(REFRESH_KEY, v); else localStorage.removeItem(REFRESH_KEY); } catch { /* storage unavailable */ }
  },
};

export function setTokens(t: { access_token: string; refresh_token: string } | null) {
  accessToken = t?.access_token ?? null;
  storage.set(t?.refresh_token ?? null);
  listeners.forEach((l) => l());
}
export const hasRefreshToken = () => !!storage.get();
export const getAccessToken = () => accessToken;
export const onAuthChange = (fn: () => void) => { listeners.add(fn); return () => listeners.delete(fn); };

async function refresh(): Promise<boolean> {
  const rt = storage.get();
  if (!rt) return false;
  if (!refreshing) {
    refreshing = (async () => {
      try {
        const r = await fetch(`${apiBase()}/auth/refresh`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: rt, device: "web" }) });
        if (!r.ok) { setTokens(null); return false; }
        setTokens(await r.json());
        return true;
      } catch { return false; } finally { setTimeout(() => (refreshing = null), 0); }
    })();
  }
  return refreshing;
}

type Opts = { method?: string; body?: unknown; query?: Record<string, unknown>; form?: FormData; raw?: boolean; signal?: AbortSignal; headers?: Record<string, string> };

export function qs(query?: Record<string, unknown>): string {
  if (!query) return "";
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v === undefined || v === null || v === "" || (Array.isArray(v) && !v.length)) continue;
    p.set(k, Array.isArray(v) ? v.join(",") : String(v));
  }
  const s = p.toString();
  return s ? `?${s}` : "";
}

export async function api<T = unknown>(path: string, opts: Opts = {}, retry = true): Promise<T> {
  if (!accessToken && hasRefreshToken() && retry && (!path.startsWith("/auth/") || path === "/auth/me" || path.startsWith("/auth/sessions"))) await refresh();
  const headers: Record<string, string> = { ...(opts.headers ?? {}) };
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(opts.body); }
  let res: Response;
  try {
    res = await fetch(`${apiBase()}${path}${qs(opts.query)}`, { method: opts.method ?? (body ? "POST" : "GET"), headers, body, signal: opts.signal });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "network_error", "Can't reach the server. Check your connection and try again.");
  }
  if (res.status === 401 && retry && hasRefreshToken() && !path.startsWith("/auth/login")) {
    if (await refresh()) return api<T>(path, opts, false);
  }
  if (opts.raw) {
    if (!res.ok) throw new ApiError(res.status, "http_error", `Request failed (${res.status})`);
    return res as unknown as T;
  }
  const text = await res.text();
  const data = text ? safeJson(text) : null;
  if (!res.ok) {
    const e = (data as { error?: { code: string; message: string; details?: unknown } })?.error;
    throw new ApiError(res.status, e?.code ?? "http_error", e?.message ?? `Request failed (${res.status})`, e?.details);
  }
  return data as T;
}

function safeJson(t: string): unknown { try { return JSON.parse(t); } catch { return t; } }

/** Download a protected file (invoice, export, document) via the authenticated client. */
export async function download(path: string, filename: string) {
  const res = await api<Response>(path, { raw: true });
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export async function openProtected(path: string) {
  const res = await api<Response>(path, { raw: true });
  const blob = await res.blob();
  window.open(URL.createObjectURL(blob), "_blank", "noopener");
}

export type Page<T> = { items: T[]; total: number; page: number; page_size: number; pages: number };
