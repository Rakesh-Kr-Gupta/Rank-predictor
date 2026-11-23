import { useEffect, useState, type ComponentType } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Bell, LogOut, Menu, X } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { cx } from "@/lib/format";
import { Logo } from "./Logo";

export type NavItem = { to: string; label: string; icon: ComponentType<{ className?: string }>; perm?: string; end?: boolean };
export type NavSection = { title?: string; items: NavItem[] };

export function AppShell({ sections, portal }: { sections: NavSection[]; portal: string }) {
  const { user, logout, can } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const [open, setOpen] = useState(false);
  useEffect(() => { setOpen(false); }, [loc.pathname]);
  const unread = useQuery({ queryKey: ["unread"], queryFn: () => api<{ total: number }>("/me/notifications", { query: { unread: true, page_size: 1 } }), refetchInterval: 60_000, enabled: !!user });
  const SideNav = (
    <nav aria-label={`${portal} navigation`} className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
      {sections.map((s, i) => {
        const items = s.items.filter((it) => !it.perm || can(it.perm));
        if (!items.length) return null;
        return (
          <div key={i}>
            {s.title && <p className="px-3 pb-1.5 text-[11px] font-bold uppercase tracking-wider text-ink-400">{s.title}</p>}
            <ul className="space-y-0.5">
              {items.map((it) => (
                <li key={it.to}>
                  <NavLink to={it.to} end={it.end} className={({ isActive }) => cx("flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition",
                    isActive ? "bg-royal-600 text-white shadow-glow" : "text-ink-600 hover:bg-ink-100 hover:text-ink-900")}>
                    <it.icon className="h-[18px] w-[18px] shrink-0" />{it.label}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </nav>
  );
  return (
    <div className="min-h-screen bg-ink-50 lg:grid lg:grid-cols-[272px_1fr]">
      <aside className="sticky top-0 hidden h-screen flex-col border-r border-ink-200/70 bg-white lg:flex">
        <div className="flex h-16 items-center border-b border-ink-100 px-5"><Logo to="/" /></div>
        <p className="px-6 pt-3 text-xs font-semibold text-royal-600">{portal}</p>
        {SideNav}
        <UserBox onLogout={async () => { await logout(); nav("/login"); }} />
      </aside>
      {open && (
        <div className="fixed inset-0 z-40 bg-ink-950/40 lg:hidden" onClick={() => setOpen(false)}>
          <aside className="flex h-full w-[86%] max-w-xs flex-col bg-white" onClick={(e) => e.stopPropagation()}>
            <div className="flex h-16 items-center justify-between border-b border-ink-100 px-4"><Logo to="/" /><button onClick={() => setOpen(false)} aria-label="Close menu"><X /></button></div>
            {SideNav}
            <UserBox onLogout={async () => { await logout(); nav("/login"); }} />
          </aside>
        </div>
      )}
      <div className="min-w-0">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-ink-200/70 bg-white/85 px-4 backdrop-blur sm:px-6">
          <button className="rounded-lg p-2 lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu"><Menu /></button>
          <span className="truncate text-sm text-ink-500">Welcome, <b className="text-ink-900">{user?.full_name}</b></span>
          <div className="flex items-center gap-2">
            <Link to="/app/notifications" className="relative rounded-xl p-2 hover:bg-ink-100" aria-label={`Notifications${unread.data?.total ? ` (${unread.data.total} unread)` : ""}`}>
              <Bell className="h-5 w-5" />
              {!!unread.data?.total && <span className="absolute -right-0.5 -top-0.5 grid h-5 min-w-5 place-items-center rounded-full bg-rose-500 px-1 text-[10px] font-bold text-white">{unread.data.total > 99 ? "99+" : unread.data.total}</span>}
            </Link>
          </div>
        </header>
        <main id="main" className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-6 lg:px-8"><Outlet /></main>
      </div>
    </div>
  );
}

function UserBox({ onLogout }: { onLogout: () => void }) {
  const { user } = useAuth();
  return (
    <div className="border-t border-ink-100 p-3">
      <div className="flex items-center gap-3 rounded-xl p-2">
        <div className="grid h-9 w-9 place-items-center rounded-full bg-royal-100 font-bold text-royal-700">{user?.full_name?.[0] ?? "?"}</div>
        <div className="min-w-0 flex-1"><p className="truncate text-sm font-semibold">{user?.full_name}</p><p className="truncate text-xs text-ink-500">{user?.role_name}</p></div>
        <button onClick={onLogout} className="rounded-lg p-2 text-ink-500 hover:bg-ink-100 hover:text-rose-600" aria-label="Sign out"><LogOut className="h-4 w-4" /></button>
      </div>
    </div>
  );
}
