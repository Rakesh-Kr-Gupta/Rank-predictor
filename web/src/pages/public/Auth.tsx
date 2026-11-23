import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { KeyRound, Smartphone } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { homeFor, useAuth, type Me } from "@/lib/auth";
import { Seo } from "@/lib/seo";
import { Button, Checkbox, Input, Select, Tabs } from "@/components/ui/core";
import { Alert, useErrorToast, useToast } from "@/components/ui/feedback";
import { Logo } from "@/components/layout/Logo";

function AuthCard({ title, subtitle, children, path }: { title: string; subtitle: string; children: ReactNode; path: string }) {
  return (
    <div className="grid min-h-[80vh] place-items-center px-4 py-10">
      <Seo title={title} path={path} description={subtitle} noindex />
      <div className="w-full max-w-md">
        <div className="mb-6 flex justify-center"><Logo /></div>
        <div className="card card-pad shadow-lift"><h1 className="text-2xl font-extrabold">{title}</h1><p className="mt-1 text-sm text-ink-500">{subtitle}</p><div className="mt-6">{children}</div></div>
      </div>
    </div>
  );
}

function safeNext(next: string | null): string | null {
  return next && next.startsWith("/") && !next.startsWith("//") && !next.includes("\\") && !/[\u0000-\u001f]/.test(next) ? next : null;
}

export function LoginPage() {
  const { loginPassword, loginOtp, completeMfa } = useAuth();
  const nav = useNavigate();
  const [sp] = useSearchParams();
  const next = safeNext(sp.get("next"));
  const [mode, setMode] = useState<"password" | "otp">("password");
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [otpSent, setOtpSent] = useState<{ dev_otp?: string; dev_note?: string } | null>(null);
  const [mfa, setMfa] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  const done = (u?: Me) => nav(next ?? homeFor(u ?? null), { replace: true });
  const run = async (fn: () => Promise<void>) => {
    setBusy(true); setError(undefined);
    try { await fn(); } catch (e) { setError((e as ApiError).message); } finally { setBusy(false); }
  };
  const submitPassword = (e: FormEvent) => { e.preventDefault(); run(async () => { const r = await loginPassword(identifier, password); if (r.mfa_required) setMfa(r.mfa_token!); else done(r.user); }); };
  const sendOtp = () => run(async () => { setOtpSent(await api("/auth/otp/send", { body: { target: identifier, purpose: "login" } })); });
  const submitOtp = (e: FormEvent) => { e.preventDefault(); run(async () => { const r = await loginOtp(identifier, otp); if (r.mfa_required) setMfa(r.mfa_token!); else done(r.user); }); };
  const submitMfa = (e: FormEvent) => { e.preventDefault(); run(async () => { await completeMfa(mfa!, code); done(); }); };

  if (mfa) return (
    <AuthCard title="Two-factor verification" subtitle="Enter the 6-digit code from your authenticator app." path="/login">
      <form onSubmit={submitMfa} className="space-y-4">
        <Input label="Authenticator code" inputMode="numeric" autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} required error={error} />
        <Button type="submit" className="w-full" loading={busy}>Verify</Button>
      </form>
    </AuthCard>
  );

  return (
    <AuthCard title="Welcome back" subtitle="Sign in to your PraveshIQ account." path="/login">
      <Tabs value={mode} onChange={(m) => { setMode(m); setError(undefined); }} tabs={[{ value: "password", label: <span className="inline-flex items-center gap-1.5"><KeyRound className="h-4 w-4" />Password</span> }, { value: "otp", label: <span className="inline-flex items-center gap-1.5"><Smartphone className="h-4 w-4" />One-time code</span> }]} />
      {mode === "password" ? (
        <form onSubmit={submitPassword} className="mt-5 space-y-4">
          <Input label="Email or mobile number" autoComplete="username" value={identifier} onChange={(e) => setIdentifier(e.target.value)} required />
          <Input label="Password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          {error && <Alert tone="error">{error}</Alert>}
          <Button type="submit" className="w-full" loading={busy}>Sign in</Button>
          <div className="flex justify-between text-sm"><Link to="/forgot-password" className="link">Forgot password?</Link><Link to={`/register${next ? `?next=${encodeURIComponent(next)}` : ""}`} className="link">Create account</Link></div>
        </form>
      ) : (
        <form onSubmit={submitOtp} className="mt-5 space-y-4">
          <Input label="Email or mobile number" value={identifier} onChange={(e) => setIdentifier(e.target.value)} required />
          {otpSent && <Input label="6-digit code" inputMode="numeric" autoComplete="one-time-code" value={otp} onChange={(e) => setOtp(e.target.value)} required />}
          {otpSent?.dev_otp && <Alert tone="warn" title="Development mode">{otpSent.dev_note} Code: <b>{otpSent.dev_otp}</b></Alert>}
          {error && <Alert tone="error">{error}</Alert>}
          {otpSent ? <Button type="submit" className="w-full" loading={busy}>Verify & sign in</Button> : <Button type="button" className="w-full" loading={busy} onClick={sendOtp} disabled={identifier.length < 5}>Send code</Button>}
          {otpSent && <button type="button" className="link text-sm" onClick={sendOtp}>Resend code</button>}
        </form>
      )}
    </AuthCard>
  );
}

export function RegisterPage() {
  const { register } = useAuth();
  const nav = useNavigate();
  const [sp] = useSearchParams();
  const next = safeNext(sp.get("next"));
  const err = useErrorToast();
  const [f, setF] = useState({ full_name: "", email: "", phone: "", password: "", role: sp.get("role") ?? "student", referral_code: sp.get("ref") ?? "",
    accept_terms: false, accept_privacy: false, marketing_opt_in: false, whatsapp_opt_in: false });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const local: Record<string, string> = {};
    if (f.full_name.trim().length < 2) local.full_name = "Enter your full name.";
    if (!f.email && !f.phone) local.email = "Enter an email or a mobile number.";
    if (f.password.length < 10) local.password = "Use at least 10 characters with letters and numbers.";
    if (!f.accept_terms || !f.accept_privacy) local.consent = "Please accept the Terms and Privacy Policy.";
    setErrors(local);
    if (Object.keys(local).length) return;
    setBusy(true);
    try {
      await register({ ...f, email: f.email || null, phone: f.phone || null, referral_code: f.referral_code || null });
      nav(next ?? (f.role === "parent" ? "/parent" : f.role === "mentor" ? "/mentor" : "/app/profile?welcome=1"), { replace: true });
    } catch (ex) { setErrors(err(ex)); } finally { setBusy(false); }
  };
  return (
    <AuthCard title="Create your free account" subtitle="Rank estimates, college search and the counselling tracker are free." path="/register">
      <form onSubmit={submit} className="space-y-4" noValidate>
        <Select label="I am a" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })} options={[{ value: "student", label: "Student" }, { value: "parent", label: "Parent / guardian" }, { value: "mentor", label: "Mentor (apply)" }]} />
        <Input label="Full name" autoComplete="name" value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} error={errors.full_name} required />
        <Input label="Email" type="email" autoComplete="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} error={errors.email} />
        <Input label="Mobile number" type="tel" autoComplete="tel" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} error={errors.phone} hint="Email or mobile is enough; you can add the other later." />
        <Input label="Password" type="password" autoComplete="new-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} error={errors.password} required />
        {f.referral_code && <Input label="Referral code" value={f.referral_code} onChange={(e) => setF({ ...f, referral_code: e.target.value })} />}
        <div className="space-y-2 rounded-xl bg-ink-50 p-3">
          <Checkbox checked={f.accept_terms} onChange={(v) => setF({ ...f, accept_terms: v })} label={<>I agree to the <Link to="/terms" className="link" target="_blank">Terms of Use</Link></>} />
          <Checkbox checked={f.accept_privacy} onChange={(v) => setF({ ...f, accept_privacy: v })} label={<>I have read the <Link to="/privacy" className="link" target="_blank">Privacy Policy</Link></>} />
          <Checkbox checked={f.marketing_opt_in} onChange={(v) => setF({ ...f, marketing_opt_in: v })} label="Send me admission updates (optional)" />
          <Checkbox checked={f.whatsapp_opt_in} onChange={(v) => setF({ ...f, whatsapp_opt_in: v })} label="Allow WhatsApp reminders (optional)" />
          {errors.consent && <p className="text-sm text-rose-600" role="alert">{errors.consent}</p>}
          <p className="text-xs text-ink-500">If you are under 18, please register with your parent or guardian's knowledge.</p>
        </div>
        <Button type="submit" className="w-full" loading={busy}>Create account</Button>
        <p className="text-center text-sm">Already have an account? <Link to="/login" className="link">Sign in</Link></p>
      </form>
    </AuthCard>
  );
}

export function ForgotPasswordPage() {
  const nav = useNavigate();
  const toast = useToast();
  const [target, setTarget] = useState("");
  const [sent, setSent] = useState<{ dev_otp?: string; dev_note?: string } | null>(null);
  const [code, setCode] = useState("");
  const [pw, setPw] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const act = async (fn: () => Promise<void>) => { setBusy(true); setError(undefined); try { await fn(); } catch (e) { setError((e as ApiError).message); } finally { setBusy(false); } };
  return (
    <AuthCard title="Reset your password" subtitle="We'll send a one-time code to your email or mobile." path="/forgot-password">
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); act(async () => {
        if (!sent) { setSent(await api("/auth/otp/send", { body: { target, purpose: "reset" } })); return; }
        await api("/auth/password/reset", { body: { target, code, new_password: pw } });
        toast("success", "Password updated. Please sign in.");
        nav("/login");
      }); }}>
        <Input label="Email or mobile number" value={target} onChange={(e) => setTarget(e.target.value)} required disabled={!!sent} />
        {sent && <><Input label="Code" inputMode="numeric" value={code} onChange={(e) => setCode(e.target.value)} required />
          <Input label="New password" type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} required hint="At least 10 characters, letters and numbers." /></>}
        {sent && <p className="text-xs text-ink-500">If an account exists for these details, a code has been sent.</p>}
        {sent?.dev_otp && <Alert tone="warn" title="Development mode">{sent.dev_note} Code: <b>{sent.dev_otp}</b></Alert>}
        {error && <Alert tone="error">{error}</Alert>}
        <Button type="submit" className="w-full" loading={busy}>{sent ? "Update password" : "Send code"}</Button>
      </form>
    </AuthCard>
  );
}
