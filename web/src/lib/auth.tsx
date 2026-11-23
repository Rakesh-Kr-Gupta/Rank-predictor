import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { api, hasRefreshToken, setTokens } from "./api";
import { PageLoader } from "@/components/ui/feedback";

export type Me = {
  id: number; full_name: string; email: string | null; phone: string | null; role_key: string; role_name: string; is_staff: boolean;
  permissions: string[]; mfa_enabled: boolean; email_verified: boolean; phone_verified: boolean; referral_code: string | null;
  preferred_language: string; entitlements: Record<string, number | boolean | string[]> & { tier: number; plan_codes: string[] };
};

type TokenResp = { access_token?: string; refresh_token?: string; mfa_required?: boolean; mfa_token?: string; user?: Me };

type Ctx = {
  user: Me | null; loading: boolean;
  can: (perm: string) => boolean;
  loginPassword: (identifier: string, password: string) => Promise<TokenResp>;
  completeMfa: (mfaToken: string, code: string) => Promise<void>;
  loginOtp: (target: string, code: string) => Promise<TokenResp>;
  register: (body: Record<string, unknown>) => Promise<void>;
  logout: () => Promise<void>;
  reload: () => Promise<void>;
};

const AuthCtx = createContext<Ctx | null>(null);

export function homeFor(u: Me | null): string {
  if (!u) return "/login";
  const p = u.permissions;
  if (p.includes("*") || p.includes("portal:admin")) return "/admin";
  if (p.includes("portal:counsellor")) return "/counsellor";
  if (p.includes("portal:mentor")) return "/mentor";
  if (p.includes("portal:parent")) return "/parent";
  return "/app";
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);

  const reload = useCallback(async () => {
    try { setUser(await api<Me>("/auth/me")); } catch { setUser(null); }
  }, []);

  useEffect(() => {
    (async () => {
      if (hasRefreshToken()) await reload();
      setLoading(false);
    })();
  }, [reload]);

  const accept = useCallback(async (r: TokenResp) => {
    if (r.access_token && r.refresh_token) {
      setTokens({ access_token: r.access_token, refresh_token: r.refresh_token });
      if (r.user) setUser(r.user); else await reload();
    }
    return r;
  }, [reload]);

  const value = useMemo<Ctx>(() => ({
    user, loading,
    can: (perm) => !!user && (user.permissions.includes("*") || user.permissions.includes(perm)),
    loginPassword: async (identifier, password) => accept(await api<TokenResp>("/auth/login", { body: { identifier, password, device: navigator.userAgent.slice(0, 180) } })),
    completeMfa: async (mfa_token, code) => { await accept(await api<TokenResp>("/auth/mfa/verify", { body: { mfa_token, code } })); },
    loginOtp: async (target, code) => accept(await api<TokenResp>("/auth/otp/login", { body: { target, code } })),
    register: async (body) => { await accept(await api<TokenResp>("/auth/register", { body })); },
    logout: async () => {
      try {
        const rt = localStorage.getItem("piq.refresh");
        if (rt) await api("/auth/logout", { body: { refresh_token: rt } });
      } catch { /* ignore */ }
      setTokens(null);
      setUser(null);
    },
    reload,
  }), [user, loading, accept, reload]);

  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}

export function useAuth(): Ctx {
  const c = useContext(AuthCtx);
  if (!c) throw new Error("useAuth outside AuthProvider");
  return c;
}

export function RequireAuth({ perm, children }: { perm?: string; children: ReactNode }) {
  const { user, loading, can } = useAuth();
  const loc = useLocation();
  if (loading) return <PageLoader />;
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(loc.pathname + loc.search)}`} replace />;
  if (perm && !can(perm)) return <Navigate to={homeFor(user)} replace />;
  return <>{children}</>;
}
