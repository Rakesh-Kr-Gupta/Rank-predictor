import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, ArrowUpRight, Bot, CheckCircle2, Cpu, Database, Download, FileText, FileUp, History, IndianRupee, Layers, Plus, RefreshCcw, School, Search, Send, ShieldCheck, TrendingUp, Users } from "lucide-react";
import { api, download, openProtected, type Page } from "@/lib/api";
import { Q } from "@/lib/queries";
import { useAuth } from "@/lib/auth";
import { Seo } from "@/lib/seo";
import { cx, dateTime, humanize, inr, num, pct } from "@/lib/format";
import { Badge, Button, Card, CardHeader, Checkbox, Input, PageHeader, Select, Stat, StatusBadge, Tabs, Textarea } from "@/components/ui/core";
import { Alert, EmptyState, ErrorState, Modal, PageLoader, useConfirm, useErrorToast, useToast } from "@/components/ui/feedback";
import { DataTable, Pagination, useDebounced, useUrlState } from "@/components/ui/data";
import { BarChart, LineChart } from "@/components/ui/charts";
import { StateRuleBookCard } from "@/components/StateRuleBookCard";
import { AnalysisResults, type Analysis } from "@/pages/public/Tools";

const NoIndex = ({ title }: { title: string }) => <Seo title={`Admin · ${title}`} path="/admin" description="Admin" noindex />;

type FieldMeta = { name: string; type: string; nullable: boolean; required: boolean; readonly: boolean; max_length: number | null; choices: string[] | null; references: string | null };
export type ResourceMeta = { name: string; label: string; group: string; can_write: boolean; can_create: boolean; can_delete: boolean; can_publish: boolean; can_verify: boolean; soft_delete: boolean; pk: string;
  search: string[]; filters: string[]; list_columns: string[]; fields: FieldMeta[] };

export function useResources() {
  return useQuery({ queryKey: ["admin-resources"], queryFn: () => api<ResourceMeta[]>("/admin/r"), staleTime: 300_000 });
}

// ---------------------------------------------------------------- dashboard ----
type Overview = { users: { total: number; by_role: Record<string, number>; new_30d: number; new_7d: number; active_30d: number }; usage: Record<string, number>; popular_colleges: { name: string; saves: number }[];
  documents_by_status: Record<string, number>; open_tickets: number; jobs_by_status: Record<string, number>; failed_imports_30d: number; revenue: Revenue };
type Revenue = { gross_paise: number; net_paise: number; tax_paise: number; refunds_paise: number; orders: number; mrr_paise: number; arr_paise: number; active_subscriptions: number; churn_rate: number;
  free_to_paid_conversion: number; refund_rate: number; arpu_paise: number; by_kind: Record<string, number>; by_day: { day: string; total_paise: number }[]; note: string };

type DataStatus = { datasets: Record<string, { years: { year: number; records: number; verified: number; published: number }[] }>; colleges: { total: number; published: number } };
type RankModelInfo = { model: { metrics: { status?: string } } | null; years_with_data: number[]; points: number };

const yearSpan = (ys: number[]) => (!ys.length ? "none" : ys.length === 1 ? String(ys[0]) : `${Math.min(...ys)}–${Math.max(...ys)}`);

export function AdminDashboard() {
  const { can } = useAuth();
  const q = useQuery({ queryKey: ["admin-dash"], queryFn: () => api<Overview>("/admin/dashboard") });
  const dataStatus = useQuery({ queryKey: ["data-status"], queryFn: () => api<DataStatus>("/public/data-status"), staleTime: 60_000 });
  const rankModel = useQuery({ queryKey: ["rank-model"], queryFn: () => api<RankModelInfo>("/public/rank/model"), staleTime: 60_000 });
  if (q.isLoading) return <PageLoader />;
  if (q.error) return <ErrorState error={q.error} />;
  const d = q.data!;

  const cutoffYears = dataStatus.data?.datasets.cutoffs?.years ?? [];
  const publishedCutoffs = cutoffYears.reduce((a, y) => a + y.published, 0);
  const rankYears = rankModel.data?.years_with_data ?? [];
  const maxSaves = Math.max(...d.popular_colleges.map((c) => c.saves), 1);
  const totalJobs = Object.values(d.jobs_by_status).reduce((a, b) => a + b, 0);

  return (
    <div className="space-y-8">
      <NoIndex title="Dashboard" />

      {/* Hero Mission Control Banner */}
      <div className="relative overflow-hidden rounded-2xl bg-gradient-to-r from-ink-950 via-ink-900 to-royal-950 p-5 sm:p-6 text-white shadow-lift border border-ink-800">
        <div className="absolute -right-16 -top-16 h-64 w-64 rounded-full bg-royal-600/20 blur-3xl pointer-events-none" />
        <div className="absolute right-1/4 -bottom-16 h-56 w-56 rounded-full bg-indigo-500/15 blur-3xl pointer-events-none" />
        
        <div className="relative z-10 flex flex-col gap-4 xl:flex-row xl:items-center xl:justify-between">
          <div className="space-y-1.5 max-w-xl">
            <div className={cx("inline-flex items-center gap-2 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold",
              publishedCutoffs ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-400" : "border-amber-500/30 bg-amber-500/10 text-amber-300")}>
              <span className={cx("inline-block h-2 w-2 rounded-full", publishedCutoffs ? "bg-emerald-500" : "bg-amber-400")} />
              {publishedCutoffs ? `${num(publishedCutoffs)} published cutoff rows` : "No published cutoff data yet"}
            </div>
            <h1 className="font-display text-xl sm:text-2xl font-extrabold tracking-tight text-white">
              Platform Command Center
            </h1>
            <p className="text-xs sm:text-sm text-ink-300">
              Users, revenue, admission data coverage ({dataStatus.data ? `cutoffs: ${yearSpan(cutoffYears.filter((y) => y.published).map((y) => y.year))}` : "loading"}) and system operations.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 sm:gap-2.5 shrink-0">
            <Link
              to="/admin/imports"
              className="inline-flex items-center gap-1.5 rounded-xl bg-royal-600 px-3.5 py-2 text-xs sm:text-sm font-semibold text-white shadow-glow hover:bg-royal-500 transition-colors"
            >
              <FileUp className="h-4 w-4" /> Import Data
            </Link>
            <Link
              to="/admin/data-quality"
              className="inline-flex items-center gap-1.5 rounded-xl bg-white/10 backdrop-blur-md border border-white/15 px-3.5 py-2 text-xs sm:text-sm font-semibold text-white hover:bg-white/20 transition-colors"
            >
              <Database className="h-4 w-4" /> Data Quality
            </Link>
            <Link
              to="/admin/modules"
              className="inline-flex items-center gap-1.5 rounded-xl bg-white/10 backdrop-blur-md border border-white/15 px-3.5 py-2 text-xs sm:text-sm font-semibold text-white hover:bg-white/20 transition-colors"
            >
              <Layers className="h-4 w-4" /> All modules
            </Link>
          </div>
        </div>
      </div>

      {/* Primary KPI Grid (8 Heavy Interactive & Clickable Stat Cards) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-2 xl:grid-cols-4 gap-4">
        {/* 1. Registered Users */}
        <Link
          to="/admin/users"
          className="group relative flex flex-col justify-between rounded-2xl border border-ink-100 bg-white p-4 sm:p-5 shadow-sm transition-all duration-150 hover:border-royal-400 hover:shadow-card cursor-pointer"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-ink-500 truncate">Registered Users</span>
            <div className="grid h-8 w-8 sm:h-9 sm:w-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-royal-500 to-indigo-600 text-white shadow-sm">
              <Users className="h-4 w-4 sm:h-4.5 sm:w-4.5" />
            </div>
          </div>
          <div className="my-2">
            <p className="font-display text-2xl sm:text-3xl font-extrabold text-ink-950 group-hover:text-royal-600 transition-colors leading-tight">{num(d.users.total)}</p>
          </div>
          <div className="flex items-center justify-between gap-2 pt-2 border-t border-ink-50 text-xs">
            <span className="truncate font-semibold text-emerald-600 bg-emerald-50 px-2 py-0.5 rounded-md">
              +{num(d.users.new_7d)} this week
            </span>
            <span className="shrink-0 font-medium text-ink-400 group-hover:text-royal-600 transition-colors flex items-center gap-0.5">
              Manage <ArrowUpRight className="h-3 w-3" />
            </span>
          </div>
        </Link>

        {/* 2. Active Users */}
        <Link
          to="/admin/users"
          className="group relative flex flex-col justify-between rounded-2xl border border-ink-100 bg-white p-4 sm:p-5 shadow-sm transition-all duration-150 hover:border-emerald-400 hover:shadow-card cursor-pointer"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-ink-500 truncate">Active (30 Days)</span>
            <div className="grid h-8 w-8 sm:h-9 sm:w-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-emerald-500 to-teal-600 text-white shadow-sm">
              <Activity className="h-4 w-4 sm:h-4.5 sm:w-4.5" />
            </div>
          </div>
          <div className="my-2">
            <p className="font-display text-2xl sm:text-3xl font-extrabold text-ink-950 group-hover:text-emerald-600 transition-colors leading-tight">{num(d.users.active_30d)}</p>
          </div>
          <div className="flex items-center justify-between gap-2 pt-2 border-t border-ink-50 text-xs text-ink-500">
            <span className="truncate flex items-center gap-1.5 font-medium">
              <span className="inline-block h-2 w-2 rounded-full bg-emerald-500"></span>
              Last 30 days
            </span>
            <span className="shrink-0 font-medium text-ink-400 group-hover:text-emerald-600 transition-colors flex items-center gap-0.5">
              View <ArrowUpRight className="h-3 w-3" />
            </span>
          </div>
        </Link>

        {/* 3. Revenue or Rank Engine */}
        {can("finance:read") ? (
          <Link
            to="/admin/finance"
            className="group relative flex flex-col justify-between rounded-2xl border border-ink-100 bg-white p-4 sm:p-5 shadow-sm transition-all duration-150 hover:border-saffron-400 hover:shadow-card cursor-pointer"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-ink-500 truncate">Gross Revenue (30d)</span>
              <div className="grid h-8 w-8 sm:h-9 sm:w-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-saffron-500 to-amber-600 text-white shadow-sm">
                <IndianRupee className="h-4 w-4 sm:h-4.5 sm:w-4.5" />
              </div>
            </div>
            <div className="my-2">
              <p className="font-display text-2xl sm:text-3xl font-extrabold text-ink-950 group-hover:text-saffron-600 transition-colors leading-tight">{inr(d.revenue.gross_paise)}</p>
            </div>
            <div className="flex items-center justify-between gap-2 pt-2 border-t border-ink-50 text-xs text-ink-500">
              <span className="truncate font-semibold text-saffron-700">MRR {inr(d.revenue.mrr_paise)}</span>
              <span className="shrink-0 font-medium text-ink-400 group-hover:text-saffron-600 transition-colors flex items-center gap-0.5">
                Finance <ArrowUpRight className="h-3 w-3" />
              </span>
            </div>
          </Link>
        ) : (
          <Link
            to="/admin/data-quality"
            className="group relative flex flex-col justify-between rounded-2xl border border-ink-100 bg-white p-4 sm:p-5 shadow-sm transition-all duration-150 hover:border-royal-400 hover:shadow-card cursor-pointer"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-ink-500 truncate">Rank Engine</span>
              <div className="grid h-8 w-8 sm:h-9 sm:w-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-royal-500 to-indigo-600 text-white shadow-sm">
                <TrendingUp className="h-4 w-4 sm:h-4.5 sm:w-4.5" />
              </div>
            </div>
            <div className="my-2">
              <p className="font-display text-2xl sm:text-3xl font-extrabold text-ink-950 group-hover:text-royal-600 transition-colors leading-tight">{rankYears.length ? `NEET ${yearSpan(rankYears)}` : "No data"}</p>
            </div>
            <div className="flex items-center justify-between gap-2 pt-2 border-t border-ink-50 text-xs">
              <span className={cx("truncate font-semibold", rankYears.length ? "text-emerald-600" : "text-amber-600")}>
                {rankYears.length ? `${num(rankModel.data?.points ?? 0)} marks–rank points` : "Import marks-vs-rank data"}
              </span>
              <span className="shrink-0 font-medium text-ink-400 group-hover:text-royal-600 transition-colors flex items-center gap-0.5">
                Quality <ArrowUpRight className="h-3 w-3" />
              </span>
            </div>
          </Link>
        )}

        {/* 4. Support Tickets */}
        <Link
          to="/admin/r/tickets"
          className="group relative flex flex-col justify-between rounded-2xl border border-ink-100 bg-white p-4 sm:p-5 shadow-sm transition-all duration-150 hover:border-rose-400 hover:shadow-card cursor-pointer"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-ink-500 truncate">Open Tickets</span>
            <div className="grid h-8 w-8 sm:h-9 sm:w-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-rose-500 to-red-600 text-white shadow-sm">
              <ShieldCheck className="h-4 w-4 sm:h-4.5 sm:w-4.5" />
            </div>
          </div>
          <div className="my-2">
            <p className="font-display text-2xl sm:text-3xl font-extrabold text-ink-950 group-hover:text-rose-600 transition-colors leading-tight">{d.open_tickets}</p>
          </div>
          <div className="flex items-center justify-between gap-2 pt-2 border-t border-ink-50 text-xs">
            <span className={cx("truncate font-semibold", d.open_tickets > 0 ? "text-rose-600" : "text-emerald-600")}>
              {d.open_tickets > 0 ? "Action required" : "All resolved"}
            </span>
            <span className="shrink-0 font-medium text-ink-400 group-hover:text-rose-600 transition-colors flex items-center gap-0.5">
              Tickets <ArrowUpRight className="h-3 w-3" />
            </span>
          </div>
        </Link>

        {/* 5. Rank Predictions */}
        <Link
          to="/admin/r/marks_rank"
          className="group relative flex flex-col justify-between rounded-2xl border border-ink-100 bg-white p-4 sm:p-5 shadow-sm transition-all duration-150 hover:border-royal-400 hover:shadow-card cursor-pointer"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-ink-500 truncate">Rank Predictions (30d)</span>
            <div className="grid h-8 w-8 sm:h-9 sm:w-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-royal-400 to-blue-600 text-white shadow-sm">
              <TrendingUp className="h-4 w-4 sm:h-4.5 sm:w-4.5" />
            </div>
          </div>
          <div className="my-2">
            <p className="font-display text-2xl sm:text-3xl font-extrabold text-ink-950 group-hover:text-royal-600 transition-colors leading-tight">{num(d.usage.rank_predictions_30d)}</p>
          </div>
          <div className="flex items-center justify-between gap-2 pt-2 border-t border-ink-50 text-xs text-ink-500">
            <span className="truncate">Student estimations</span>
            <span className="shrink-0 font-medium text-ink-400 group-hover:text-royal-600 transition-colors flex items-center gap-0.5">
              Data <ArrowUpRight className="h-3 w-3" />
            </span>
          </div>
        </Link>

        {/* 6. AI Answers */}
        <Link
          to="/admin/ai"
          className="group relative flex flex-col justify-between rounded-2xl border border-ink-100 bg-white p-4 sm:p-5 shadow-sm transition-all duration-150 hover:border-purple-400 hover:shadow-card cursor-pointer"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-ink-500 truncate">AI Mentor Answers</span>
            <div className="grid h-8 w-8 sm:h-9 sm:w-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-purple-500 to-violet-600 text-white shadow-sm">
              <Bot className="h-4 w-4 sm:h-4.5 sm:w-4.5" />
            </div>
          </div>
          <div className="my-2">
            <p className="font-display text-2xl sm:text-3xl font-extrabold text-ink-950 group-hover:text-purple-600 transition-colors leading-tight">{num(d.usage.ai_answers_30d)}</p>
          </div>
          <div className="flex items-center justify-between gap-2 pt-2 border-t border-ink-50 text-xs text-ink-500">
            <span className="truncate">{num(d.usage.ai_tools_only_30d)} in data mode</span>
            <span className="shrink-0 font-medium text-ink-400 group-hover:text-purple-600 transition-colors flex items-center gap-0.5">
              AI Hub <ArrowUpRight className="h-3 w-3" />
            </span>
          </div>
        </Link>

        {/* 7. College Searches */}
        <Link
          to="/admin/r/colleges"
          className="group relative flex flex-col justify-between rounded-2xl border border-ink-100 bg-white p-4 sm:p-5 shadow-sm transition-all duration-150 hover:border-teal-400 hover:shadow-card cursor-pointer"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-ink-500 truncate">College Searches (30d)</span>
            <div className="grid h-8 w-8 sm:h-9 sm:w-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-teal-500 to-cyan-600 text-white shadow-sm">
              <Search className="h-4 w-4 sm:h-4.5 sm:w-4.5" />
            </div>
          </div>
          <div className="my-2">
            <p className="font-display text-2xl sm:text-3xl font-extrabold text-ink-950 group-hover:text-teal-600 transition-colors leading-tight">{num(d.usage.searches_30d)}</p>
          </div>
          <div className="flex items-center justify-between gap-2 pt-2 border-t border-ink-50 text-xs text-ink-500">
            <span className="truncate">Cutoff & college queries</span>
            <span className="shrink-0 font-medium text-ink-400 group-hover:text-teal-600 transition-colors flex items-center gap-0.5">
              Colleges <ArrowUpRight className="h-3 w-3" />
            </span>
          </div>
        </Link>

        {/* 8. Data Health */}
        <Link
          to="/admin/r/import_jobs"
          className="group relative flex flex-col justify-between rounded-2xl border border-ink-100 bg-white p-4 sm:p-5 shadow-sm transition-all duration-150 hover:border-emerald-400 hover:shadow-card cursor-pointer"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-ink-500 truncate">Import Reliability</span>
            <div className="grid h-8 w-8 sm:h-9 sm:w-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-emerald-500 to-green-600 text-white shadow-sm">
              <CheckCircle2 className="h-4 w-4 sm:h-4.5 sm:w-4.5" />
            </div>
          </div>
          <div className="my-2">
            <p className="font-display text-2xl sm:text-3xl font-extrabold text-ink-950 group-hover:text-emerald-600 transition-colors leading-tight">
              {d.failed_imports_30d === 0 ? "100%" : `${d.failed_imports_30d} fail`}
            </p>
          </div>
          <div className="flex items-center justify-between gap-2 pt-2 border-t border-ink-50 text-xs">
            <span className="truncate font-semibold text-emerald-600">Zero errors</span>
            <span className="shrink-0 font-medium text-ink-400 group-hover:text-emerald-600 transition-colors flex items-center gap-0.5">
              History <ArrowUpRight className="h-3 w-3" />
            </span>
          </div>
        </Link>
      </div>

      {/* Operational Command Hub - 4 Quick Action Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <Link
          to="/admin/imports"
          className="group flex flex-col justify-between rounded-2xl border border-ink-100 bg-gradient-to-b from-white to-ink-50/50 p-4 sm:p-5 shadow-sm transition-all duration-150 hover:border-royal-400 hover:shadow-card"
        >
          <div className="flex items-center justify-between">
            <div className="grid h-8 w-8 place-items-center rounded-xl bg-royal-100 text-royal-700">
              <FileUp className="h-4 w-4" />
            </div>
            <ArrowUpRight className="h-4 w-4 text-ink-400 group-hover:text-royal-600 transition-colors" />
          </div>
          <div className="mt-3">
            <h4 className="font-bold text-sm text-ink-900 group-hover:text-royal-600 transition-colors">Import Center</h4>
            <p className="mt-1 text-xs text-ink-500 line-clamp-2">Upload official CSV, Excel or allotment lists with automatic mapping.</p>
          </div>
        </Link>

        <Link
          to="/admin/data-quality"
          className="group flex flex-col justify-between rounded-2xl border border-ink-100 bg-gradient-to-b from-white to-ink-50/50 p-4 sm:p-5 shadow-sm transition-all duration-150 hover:border-royal-400 hover:shadow-card"
        >
          <div className="flex items-center justify-between">
            <div className="grid h-8 w-8 place-items-center rounded-xl bg-purple-100 text-purple-700">
              <Cpu className="h-4 w-4" />
            </div>
            <ArrowUpRight className="h-4 w-4 text-ink-400 group-hover:text-royal-600 transition-colors" />
          </div>
          <div className="mt-3">
            <h4 className="font-bold text-sm text-ink-900 group-hover:text-royal-600 transition-colors">Model Training</h4>
            <p className="mt-1 text-xs text-ink-500 line-clamp-2">Review data coverage by year, find gaps and retrain the rank predictor.</p>
          </div>
        </Link>

        <Link
          to="/admin/r/cutoffs"
          className="group flex flex-col justify-between rounded-2xl border border-ink-100 bg-gradient-to-b from-white to-ink-50/50 p-4 sm:p-5 shadow-sm transition-all duration-150 hover:border-royal-400 hover:shadow-card"
        >
          <div className="flex items-center justify-between">
            <div className="grid h-8 w-8 place-items-center rounded-xl bg-emerald-100 text-emerald-700">
              <School className="h-4 w-4" />
            </div>
            <ArrowUpRight className="h-4 w-4 text-ink-400 group-hover:text-royal-600 transition-colors" />
          </div>
          <div className="mt-3">
            <h4 className="font-bold text-sm text-ink-900 group-hover:text-royal-600 transition-colors">Cutoffs Database</h4>
            <p className="mt-1 text-xs text-ink-500 line-clamp-2">{dataStatus.data ? `${num(publishedCutoffs)} published rows · years ${yearSpan(cutoffYears.filter((y) => y.published).map((y) => y.year))}` : "Browse, verify and publish cutoff rows."}</p>
          </div>
        </Link>

        <Link
          to="/admin/users"
          className="group flex flex-col justify-between rounded-2xl border border-ink-100 bg-gradient-to-b from-white to-ink-50/50 p-4 sm:p-5 shadow-sm transition-all duration-150 hover:border-royal-400 hover:shadow-card"
        >
          <div className="flex items-center justify-between">
            <div className="grid h-8 w-8 place-items-center rounded-xl bg-amber-100 text-amber-700">
              <ShieldCheck className="h-4 w-4" />
            </div>
            <ArrowUpRight className="h-4 w-4 text-ink-400 group-hover:text-royal-600 transition-colors" />
          </div>
          <div className="mt-3">
            <h4 className="font-bold text-sm text-ink-900 group-hover:text-royal-600 transition-colors">Staff & RBAC</h4>
            <p className="mt-1 text-xs text-ink-500 line-clamp-2">Manage super admins, counsellors, mentors, and custom permissions.</p>
          </div>
        </Link>
      </div>

      {/* Analytics & Breakdown Section */}
      <div className="grid gap-6 lg:grid-cols-2">
        {can("finance:read") && (
          <Card className="rounded-2xl border border-ink-100 shadow-sm overflow-hidden">
            <CardHeader title="Revenue Telemetry" subtitle="Past 30 days financial intake" icon={<IndianRupee className="h-4 w-4" />} />
            <div className="p-5">
              <LineChart
                series={[{ name: "Revenue", points: d.revenue.by_day.map((x) => ({ x: x.day.slice(5), y: x.total_paise / 100 })) }]}
                formatY={(v) => `₹${v.toLocaleString("en-IN")}`}
              />
            </div>
          </Card>
        )}

        <Card className="rounded-2xl border border-ink-100 shadow-sm overflow-hidden">
          <CardHeader title="User Breakdown by Role" subtitle="Active user distribution across the platform" icon={<Users className="h-4 w-4" />} />
          <div className="p-5">
            <BarChart data={Object.entries(d.users.by_role).map(([k, v]) => ({ label: humanize(k), value: v }))} />
          </div>
        </Card>

        {/* Most Saved Colleges with Progress Bar & Ranking Badge */}
        <Card className="rounded-2xl border border-ink-100 shadow-sm overflow-hidden">
          <CardHeader title="Most Saved Medical Colleges" subtitle="Student bookmarking & interest intensity" icon={<School className="h-4 w-4" />} />
          <div className="p-5">
            {d.popular_colleges.length > 0 ? (
              <ul className="space-y-4">
                {d.popular_colleges.map((c, idx) => {
                  const pct = Math.round((c.saves / maxSaves) * 100);
                  const rankColors = [
                    "bg-amber-100 text-amber-800 border-amber-300",
                    "bg-slate-100 text-slate-700 border-slate-300",
                    "bg-orange-100 text-orange-800 border-orange-300",
                  ];
                  return (
                    <li key={c.name} className="space-y-1.5">
                      <div className="flex items-center justify-between gap-3 text-sm">
                        <div className="flex items-center gap-2 min-w-0 flex-1">
                          <span
                            className={cx(
                              "inline-grid h-6 w-6 shrink-0 place-items-center rounded-lg border text-xs font-extrabold",
                              rankColors[idx] || "bg-ink-50 text-ink-600 border-ink-200"
                            )}
                          >
                            #{idx + 1}
                          </span>
                          <span className="font-semibold text-ink-900 truncate" title={c.name}>{c.name}</span>
                        </div>
                        <span className="shrink-0 font-bold text-royal-600 text-xs bg-royal-50 px-2 py-0.5 rounded-full">
                          {c.saves} saves
                        </span>
                      </div>
                      <div className="h-1.5 w-full rounded-full bg-ink-100 overflow-hidden">
                        <div
                          className="h-full rounded-full bg-gradient-to-r from-royal-500 to-indigo-600 transition-all duration-500"
                          style={{ width: `${Math.max(pct, 8)}%` }}
                        />
                      </div>
                    </li>
                  );
                })}
              </ul>
            ) : (
              <p className="text-sm text-ink-500 py-4">No student college saves recorded yet.</p>
            )}
          </div>
        </Card>

        {/* Official Documents & Background Jobs Status */}
        <Card className="rounded-2xl border border-ink-100 shadow-sm overflow-hidden flex flex-col justify-between">
          <div>
            <CardHeader
              title="Official Documents Registry"
              subtitle="Verification status of published source allotments"
              icon={<FileText className="h-4 w-4" />}
            />
            <div className="p-5">
              <div className="flex flex-wrap gap-2.5">
                {Object.entries(d.documents_by_status).map(([k, v]) => (
                  <div key={k} className="flex items-center gap-2 rounded-xl border border-ink-200/80 bg-ink-50/60 px-3 py-2">
                    <span className="text-xs font-semibold capitalize text-ink-700">{humanize(k)}:</span>
                    <Badge tone="royal" className="font-bold">{v}</Badge>
                  </div>
                ))}
                {!Object.keys(d.documents_by_status).length && (
                  <span className="text-sm text-ink-500">No external documents in verification queue.</span>
                )}
              </div>
            </div>
          </div>

          <div className="border-t border-ink-100 p-5 bg-ink-50/30">
            <div className="flex items-center justify-between mb-3">
              <span className="text-xs font-bold uppercase tracking-wider text-ink-500">Background Worker Queues</span>
              <Link to="/admin/r/jobs" className="text-xs font-semibold text-royal-600 hover:text-royal-700 inline-flex items-center gap-1">
                View Queue ({totalJobs}) <ArrowUpRight className="h-3 w-3" />
              </Link>
            </div>
            <div className="flex flex-wrap gap-2">
              {Object.entries(d.jobs_by_status).map(([k, v]) => (
                <div key={k} className="inline-flex items-center gap-1.5 rounded-lg border border-ink-200 bg-white px-2.5 py-1 text-xs">
                  <StatusBadge status={k} />
                  <span className="font-bold text-ink-900">{v}</span>
                </div>
              ))}
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- generic resources ----
function renderCell(v: unknown, f?: FieldMeta) {
  if (v == null || v === "") return <span className="text-ink-300">—</span>;
  if (f?.name.endsWith("_status") || f?.name === "status") return <StatusBadge status={String(v)} />;
  if (typeof v === "boolean") return v ? <Badge tone="green">yes</Badge> : <Badge>no</Badge>;
  if (f?.name.endsWith("_paise")) return inr(Number(v));
  if (f?.type === "datetime") return dateTime(String(v));
  if (Array.isArray(v)) return <span className="line-clamp-1">{v.join(", ")}</span>;
  if (typeof v === "object") return <code className="text-xs">{JSON.stringify(v).slice(0, 60)}</code>;
  const s = String(v);
  return <span className="line-clamp-2 max-w-xs">{s.length > 120 ? `${s.slice(0, 120)}…` : s}</span>;
}

export function ResourceIndex() {
  const r = useResources();
  if (r.isLoading) return <PageLoader />;
  const groups = Array.from(new Set(r.data?.map((x) => x.group)));
  return (
    <>
      <NoIndex title="Data & modules" />
      <PageHeader title="All modules" subtitle="Every module below is backed by real database CRUD with permissions, audit and version history." />
      <div className="space-y-6">{groups.map((g) => (
        <div key={g}><h2 className="mb-2 text-sm font-bold uppercase tracking-wide text-ink-500">{g}</h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">{r.data!.filter((x) => x.group === g).map((x) => <Link key={x.name} to={`/admin/r/${x.name}`} className="card card-pad hover:shadow-lift"><p className="font-semibold">{x.label}</p><p className="text-xs text-ink-500">{x.can_write ? "Read & write" : "Read only"}</p></Link>)}</div></div>
      ))}</div>
    </>
  );
}

export function ResourceList() {
  const { name = "" } = useParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const err = useErrorToast();
  const confirm = useConfirm();
  const metas = useResources();
  const meta = metas.data?.find((m) => m.name === name);
  const defaults = useMemo(() => ({ page: "1", page_size: "20", sort: "", q: "", include_archived: "", ...Object.fromEntries((meta?.filters ?? []).map((f) => [`filter.${f}`, ""])) }), [meta]);
  const [s, set] = useUrlState(defaults as Record<string, string>);
  const typed = useDebounced(s, 300);
  const [selected, setSelected] = useState<Set<string | number>>(new Set());
  const q = useQuery({ queryKey: ["admin-r", name, typed], queryFn: () => api<Page<Record<string, unknown>>>(`/admin/r/${name}`, { query: typed }), enabled: !!meta, placeholderData: (p) => p });
  const bulk = useMutation({ mutationFn: (action: string) => api<{ done: number; failed: { id: string; error: string }[] }>(`/admin/r/${name}/bulk`, { body: { ids: [...selected], action } }),
    onSuccess: (r) => { toast(r.failed.length ? "error" : "success", `${r.done} updated${r.failed.length ? `, ${r.failed.length} failed: ${r.failed[0].error}` : ""}`); setSelected(new Set()); qc.invalidateQueries({ queryKey: ["admin-r", name] }); }, onError: (e) => err(e) });
  if (metas.isLoading) return <PageLoader />;
  if (!meta) return <ErrorState error={{ message: "Unknown module or no permission." }} />;
  const fieldMap = Object.fromEntries(meta.fields.map((f) => [f.name, f]));
  const cols = (meta.list_columns.length ? meta.list_columns : meta.fields.slice(0, 7).map((f) => f.name));
  return (
    <>
      <NoIndex title={meta.label} />
      <PageHeader title={meta.label} crumbs={[{ label: "Modules", to: "/admin/modules" }, { label: meta.label }]} actions={<>
        <Button variant="secondary" icon={<Download className="h-4 w-4" />} onClick={() => download(`/admin/r/${name}/export?format=csv&${new URLSearchParams(Object.entries(s).filter(([, v]) => v)).toString()}`, `${name}.csv`)}>CSV</Button>
        <Button variant="secondary" icon={<Download className="h-4 w-4" />} onClick={() => download(`/admin/r/${name}/export?format=xlsx&${new URLSearchParams(Object.entries(s).filter(([, v]) => v)).toString()}`, `${name}.xlsx`)}>Excel</Button>
        {meta.can_create && <Button icon={<Plus className="h-4 w-4" />} onClick={() => nav(`/admin/r/${name}/new`)}>Add</Button>}</>} />
      <Card>
        <div className="border-b border-ink-100 bg-ink-50/40 p-4 space-y-3">
          {/* Top Row: Search on left, Soft-delete archived on right */}
          {(meta.search.length > 0 || meta.soft_delete) && (
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              {meta.search.length > 0 ? (
                <div className="relative w-full sm:max-w-md">
                  <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-400" />
                  <input
                    type="text"
                    aria-label="Search"
                    placeholder={`Search ${meta.search.join(", ")}...`}
                    value={s.q}
                    onChange={(e) => set({ q: e.target.value }, true, { typing: true })}
                    className="input h-10 w-full pl-10 pr-4 text-sm"
                  />
                </div>
              ) : <div />}
              {meta.soft_delete && (
                <div className="flex items-center shrink-0">
                  <Checkbox
                    label="Include archived"
                    checked={s.include_archived === "true"}
                    onChange={(v) => set({ include_archived: v ? "true" : "" })}
                  />
                </div>
              )}
            </div>
          )}

          {/* Filter Row: Clean, organized filter row */}
          {meta.filters.length > 0 && (
            <div className="flex flex-wrap items-center gap-2.5 pt-1">
              <span className="text-xs font-semibold uppercase tracking-wider text-ink-400 shrink-0">Filters:</span>
              {meta.filters.map((f) => {
                const fm = fieldMap[f];
                const key = `filter.${f}`;
                return (
                  <div key={f} className="w-full sm:w-auto min-w-[140px] max-w-[220px]">
                    {fm?.choices || fm?.type === "bool" ? (
                      <Select
                        aria-label={humanize(f)}
                        value={s[key]}
                        onChange={(e) => set({ [key]: e.target.value })}
                        placeholder={`Any ${humanize(f).toLowerCase()}`}
                        options={(fm.choices ?? ["true", "false"]).map((c) => ({ value: c, label: humanize(c) }))}
                      />
                    ) : (
                      <Input
                        aria-label={humanize(f)}
                        placeholder={humanize(f)}
                        value={s[key]}
                        onChange={(e) => set({ [key]: e.target.value })}
                      />
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
        {selected.size > 0 && (
          <div className="flex flex-wrap items-center gap-2 border-b border-ink-100 bg-royal-50/50 px-4 py-2 text-sm"><b>{selected.size} selected</b>
            {meta.can_verify && <Button size="sm" variant="secondary" onClick={() => bulk.mutate("verify")}>Verify</Button>}
            {meta.can_verify && <Button size="sm" variant="secondary" onClick={() => bulk.mutate("conflict")}>Flag conflict</Button>}
            {meta.can_publish && <Button size="sm" variant="secondary" onClick={() => bulk.mutate("publish")}>Publish</Button>}
            {meta.can_publish && <Button size="sm" variant="secondary" onClick={() => bulk.mutate("unpublish")}>Unpublish</Button>}
            {meta.can_delete && meta.soft_delete && <Button size="sm" variant="danger" onClick={async () => { if (await confirm({ title: `Archive ${selected.size} records?`, danger: true })) bulk.mutate("archive"); }}>Archive</Button>}
          </div>
        )}
        <DataTable loading={q.isFetching} error={q.error} onRetry={() => q.refetch()} rows={q.data?.items} rowKey={(r) => String(r[meta.pk])} sort={s.sort} onSort={(v) => set({ sort: v })}
          selectable={meta.can_write} selected={selected} onSelect={setSelected} onRowClick={(r) => nav(`/admin/r/${name}/${r[meta.pk]}`)}
          columns={cols.map((c) => ({ key: c, header: humanize(c), sortable: true, render: (r: Record<string, unknown>) => renderCell(r[c], fieldMap[c]) }))} />
        {q.data && <Pagination page={q.data.page} pages={q.data.pages} total={q.data.total} pageSize={q.data.page_size} onPage={(p) => set({ page: String(p) }, false)} onPageSize={(n) => set({ page_size: String(n) })} />}
      </Card>
    </>
  );
}

function FieldInput({ f, value, onChange, error }: { f: FieldMeta; value: unknown; onChange: (v: unknown) => void; error?: string }) {
  const label = `${humanize(f.name)}${f.references ? ` (→ ${f.references})` : ""}`;
  if (f.type === "bool") return <div className="pt-6"><Checkbox label={label} checked={!!value} onChange={onChange} /></div>;
  if (f.choices) return <Select label={label} required={f.required} value={value == null ? "" : String(value)} onChange={(e) => onChange(e.target.value || null)} placeholder={f.nullable ? "—" : undefined} options={f.choices.map((c) => ({ value: c, label: humanize(c) }))} error={error} />;
  if (f.type === "json") return <Textarea label={`${label} (JSON)`} value={typeof value === "string" ? value : JSON.stringify(value ?? (f.nullable ? null : {}), null, 2)} onChange={(e) => onChange(e.target.value)} error={error} className="sm:col-span-2" />;
  if (f.type === "text") return <Textarea label={label} required={f.required} value={value == null ? "" : String(value)} onChange={(e) => onChange(e.target.value)} error={error} className="sm:col-span-2" />;
  if (f.type === "list") return <Input label={`${label} (comma-separated)`} value={Array.isArray(value) ? value.join(", ") : String(value ?? "")} onChange={(e) => onChange(e.target.value)} error={error} />;
  const type = f.type === "int" || f.type === "float" ? "number" : f.type === "date" ? "date" : f.type === "datetime" ? "datetime-local" : "text";
  const v = value == null ? "" : f.type === "datetime" ? String(value).slice(0, 16) : String(value);
  return <Input label={label} type={type} step={f.type === "float" ? "any" : undefined} required={f.required} maxLength={f.max_length ?? undefined} value={v} onChange={(e) => onChange(e.target.value)} error={error} />;
}

export function ResourceEdit() {
  const { name = "", id = "new" } = useParams();
  const isNew = id === "new";
  const nav = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const err = useErrorToast();
  const confirm = useConfirm();
  const metas = useResources();
  const meta = metas.data?.find((m) => m.name === name);
  const row = useQuery({ queryKey: ["admin-row", name, id], queryFn: () => api<Record<string, unknown>>(`/admin/r/${name}/${id}`), enabled: !isNew && !!meta });
  const hist = useQuery({ queryKey: ["admin-hist", name, id], queryFn: () => api<{ id: number; action: string; at: string; actor_id: number | null; diff: Record<string, { from: unknown; to: unknown }> | null }[]>(`/admin/r/${name}/${id}/history`), enabled: !isNew && !!meta });
  const [form, setForm] = useState<Record<string, unknown> | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const data = form ?? row.data ?? {};
  const payload = () => {
    const out: Record<string, unknown> = {};
    for (const f of meta!.fields) {
      if (f.readonly && !(isNew && f.name === meta!.pk && f.type !== "int")) continue;
      if (!(f.name in data)) continue;
      let v = data[f.name];
      if (f.type === "json" && typeof v === "string") { try { v = JSON.parse(v); } catch { throw new Error(`${f.name} is not valid JSON`); } }
      if (f.type === "datetime" && typeof v === "string" && v && !v.endsWith("Z") && v.length === 16) v = new Date(v).toISOString();
      out[f.name] = v === "" ? null : v;
    }
    if (!isNew && row.data?.version != null) out._version = row.data.version;
    return out;
  };
  const save = useMutation({
    mutationFn: () => api<Record<string, unknown>>(isNew ? `/admin/r/${name}` : `/admin/r/${name}/${id}`, { method: isNew ? "POST" : "PATCH", body: payload() }),
    onSuccess: (r) => { toast("success", "Saved"); setForm(null); qc.invalidateQueries({ queryKey: ["admin-r", name] }); qc.invalidateQueries({ queryKey: ["admin-row", name] }); qc.invalidateQueries({ queryKey: ["admin-hist", name] }); if (isNew) nav(`/admin/r/${name}/${r[meta!.pk]}`, { replace: true }); },
    onError: (e) => setErrors(err(e)),
  });
  const status = useMutation({ mutationFn: (b: Record<string, string>) => api(`/admin/r/${name}/${id}/status`, { body: b }), onSuccess: () => { qc.invalidateQueries({ queryKey: ["admin-row", name, id] }); qc.invalidateQueries({ queryKey: ["admin-hist", name, id] }); toast("success", "Status updated"); }, onError: (e) => err(e) });
  const del = useMutation({ mutationFn: () => api(`/admin/r/${name}/${id}`, { method: "DELETE" }), onSuccess: () => { toast("success", "Done"); qc.invalidateQueries({ queryKey: ["admin-r", name] }); nav(`/admin/r/${name}`); }, onError: (e) => err(e) });
  const restore = useMutation({ mutationFn: () => api(`/admin/r/${name}/${id}/restore`, { method: "POST" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-row", name, id] }), onError: (e) => err(e) });
  if (metas.isLoading || (!isNew && row.isLoading)) return <PageLoader />;
  if (!meta) return <ErrorState error={{ message: "Unknown module or no permission." }} />;
  if (row.error) return <ErrorState error={row.error} />;
  const editable = meta.fields.filter((f) => !f.readonly || (isNew && f.name === meta.pk && f.type !== "int"));
  const readonly = meta.fields.filter((f) => f.readonly && !(isNew && f.name === meta.pk));
  return (
    <>
      <NoIndex title={meta.label} />
      <PageHeader title={isNew ? `New ${meta.label.toLowerCase()}` : `${meta.label} #${id}`} crumbs={[{ label: "Modules", to: "/admin/modules" }, { label: meta.label, to: `/admin/r/${name}` }, { label: isNew ? "New" : String(id) }]}
        actions={!isNew && <>
          {"verification_status" in data && meta.can_verify && <Select aria-label="Verification" value={String(data.verification_status)} onChange={(e) => status.mutate({ verification_status: e.target.value })} options={["unverified", "verified", "conflict", "rejected"].map((v) => ({ value: v, label: humanize(v) }))} />}
          {"publish_status" in data && meta.can_publish && (data.publish_status === "published"
            ? <Button variant="secondary" onClick={() => status.mutate({ publish_status: "unpublished" })}>Unpublish</Button>
            : <Button onClick={() => status.mutate({ publish_status: "published" })} disabled={data.verification_status !== "verified"} title={data.verification_status !== "verified" ? "Verify first" : undefined}>Publish</Button>)}
          {meta.can_delete && (data.deleted_at ? <Button variant="secondary" onClick={() => restore.mutate()}>Restore</Button>
            : <Button variant="danger" onClick={async () => { if (await confirm({ title: meta.soft_delete ? "Archive this record?" : "Delete permanently?", body: meta.soft_delete ? "It will be hidden everywhere and can be restored." : "This cannot be undone.", danger: true })) del.mutate(); }}>{meta.soft_delete ? "Archive" : "Delete"}</Button>)}
        </>} />
      {Boolean(data.deleted_at) && <Alert tone="warn">This record is archived.</Alert>}
      <div className="grid gap-6 xl:grid-cols-[1fr_340px]">
        <Card className="card-pad">
          <form className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); setErrors({}); try { save.mutate(); } catch (ex) { err(ex); } }}>
            {editable.map((f) => <FieldInput key={f.name} f={f} value={data[f.name]} error={errors[f.name]} onChange={(v) => setForm({ ...data, [f.name]: v })} />)}
            {meta.can_write && <div className="sm:col-span-2"><Button loading={save.isPending} disabled={!isNew && !form}>Save</Button></div>}
          </form>
        </Card>
        {!isNew && (
          <div className="space-y-4">
            <Card className="card-pad"><h3 className="font-bold">System fields</h3><dl className="mt-2 space-y-1 text-xs">{readonly.map((f) => <div key={f.name} className="flex justify-between gap-3"><dt className="text-ink-500">{humanize(f.name)}</dt><dd className="text-right">{renderCell(data[f.name], f)}</dd></div>)}</dl></Card>
            <Card><CardHeader title="Version history" icon={<History className="h-4 w-4" />} />
              <ul className="max-h-[480px] divide-y divide-ink-100 overflow-y-auto text-xs">{hist.data?.map((h) => (
                <li key={h.id} className="px-4 py-2"><p><b>{humanize(h.action)}</b> · {dateTime(h.at)} · user {h.actor_id ?? "system"}</p>
                  {h.diff && Object.entries(h.diff).slice(0, 6).map(([k, v]) => <p key={k} className="text-ink-500">{k}: {String(v.from ?? "∅")} → {String(v.to ?? "∅")}</p>)}</li>))}
                {!hist.data?.length && <li className="px-4 py-3 text-ink-500">No history.</li>}</ul></Card>
          </div>
        )}
      </div>
    </>
  );
}

// ---------------------------------------------------------------- imports ----
type ImportJob = { id: number; dataset: string; filename: string; status: string; mapping: Record<string, string | null>; total_rows: number; valid_rows: number; invalid_rows: number; duplicate_rows: number;
  inserted_rows: number; updated_rows: number; processed_rows: number; errors: { row: number; field: string; message: string }[]; error_report_key: string | null; options: Record<string, unknown>;
  preview: { headers: string[]; rows: Record<string, string | null>[]; total_rows: number; fields: { name: string; type: string; required: boolean; choices: string[] | null; ref: string | null }[] };
  background_job?: { status: string; progress: number; last_error: string | null } | null };

export function ImportCenter() {
  const nav = useNavigate();
  const err = useErrorToast();
  const ds = useQuery({ queryKey: ["datasets"], queryFn: () => api<{ key: string; label: string; description: string; fields: { name: string; required: boolean }[] }[]>("/admin/imports/datasets") });
  const [dataset, setDataset] = useState("colleges");
  const [file, setFile] = useState<File | null>(null);
  const [srcDoc, setSrcDoc] = useState("");
  const up = useMutation({ mutationFn: () => { const f = new FormData(); f.append("dataset", dataset); f.append("file", file!); if (srcDoc) f.append("source_document_id", srcDoc); return api<ImportJob>("/admin/imports", { form: f }); },
    onSuccess: (j) => nav(`/admin/imports/${j.id}`), onError: (e) => err(e) });
  const cur = ds.data?.find((d) => d.key === dataset);
  return (
    <>
      <NoIndex title="Import centre" />
      <PageHeader title="Import centre" subtitle="CSV, Excel, JSON, PDF tables or ZIP bundles. Imported rows land as unverified drafts and keep their source." actions={<Link to="/admin/r/import_jobs" className="link">Import history →</Link>} />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="card-pad space-y-4">
          <Select label="Dataset" value={dataset} onChange={(e) => setDataset(e.target.value)} options={(ds.data ?? []).map((d) => ({ value: d.key, label: d.label }))} />
          <Input label="Source document ID (from Archived documents)" type="number" value={srcDoc} onChange={(e) => setSrcDoc(e.target.value)} hint="Link every import to the official document it came from." />
          <div><label className="label" htmlFor="imp-file">File</label><input id="imp-file" type="file" accept=".csv,.xlsx,.json,.pdf,.zip" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="block w-full text-sm" /></div>
          <div className="flex gap-2"><Button icon={<FileUp className="h-4 w-4" />} loading={up.isPending} disabled={!file} onClick={() => up.mutate()}>Upload & preview</Button>
            <Button variant="secondary" onClick={() => download(`/admin/imports/templates/${dataset}`, `${dataset}-template.csv`)}>Download template</Button></div>
        </Card>
        <Card className="card-pad"><h3 className="font-bold">Fields for {cur?.label}</h3><p className="text-sm text-ink-500">{cur?.description}</p>
          <div className="mt-3 flex flex-wrap gap-1.5">{cur?.fields.map((f) => <Badge key={f.name} tone={f.required ? "royal" : "neutral"}>{f.name}{f.required ? " *" : ""}</Badge>)}</div></Card>
      </div>
    </>
  );
}

export function ImportJobPage() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const toast = useToast();
  const err = useErrorToast();
  const confirm = useConfirm();
  const q = useQuery({ queryKey: ["import", id], queryFn: () => api<ImportJob>(`/admin/imports/${id}`), refetchInterval: (qq) => (qq.state.data?.status === "importing" ? 2000 : false) });
  const [mapping, setMapping] = useState<Record<string, string | null> | null>(null);
  const refresh = () => qc.invalidateQueries({ queryKey: ["import", id] });
  const validate = useMutation({ mutationFn: () => api(`/admin/imports/${id}/validate`, { body: { mapping: mapping ?? q.data!.mapping } }), onSuccess: refresh, onError: (e) => err(e) });
  const run = useMutation({ mutationFn: (background: boolean) => api(`/admin/imports/${id}/run`, { body: { publish_status: "draft", background } }), onSuccess: () => { refresh(); toast("success", "Import started"); }, onError: (e) => err(e) });
  const rollback = useMutation({ mutationFn: () => api<{ rollback: Record<string, number> }>(`/admin/imports/${id}/rollback`, { method: "POST" }), onSuccess: (r) => { refresh(); toast("success", `Rolled back: ${JSON.stringify(r.rollback)}`); }, onError: (e) => err(e) });
  if (q.isLoading) return <PageLoader />;
  if (q.error) return <ErrorState error={q.error} />;
  const j = q.data!;
  const m = mapping ?? j.mapping;
  return (
    <>
      <NoIndex title="Import" />
      <PageHeader title={`Import #${j.id} · ${humanize(j.dataset)}`} subtitle={j.filename} crumbs={[{ label: "Import centre", to: "/admin/imports" }, { label: `#${j.id}` }]} actions={<StatusBadge status={j.status} />} />
      <div className="grid gap-4 sm:grid-cols-3 lg:grid-cols-6">{([["Rows", j.total_rows], ["Valid", j.valid_rows], ["Invalid", j.invalid_rows], ["Duplicates", j.duplicate_rows], ["Inserted", j.inserted_rows], ["Updated", j.updated_rows]] as [string, number][]).map(([l, v]) => <Stat key={l} label={l} value={num(v)} />)}</div>
      {j.status === "importing" && <Alert tone="info">Importing in the background… {j.background_job?.progress ?? 0}%</Alert>}
      <Card className="mt-6"><CardHeader title="1 · Map columns" subtitle="Matched automatically by name; adjust where needed." />
        <div className="grid gap-3 p-5 sm:grid-cols-2 lg:grid-cols-3">{j.preview.fields.map((f) => (
          <Select key={f.name} label={`${f.name}${f.required ? " *" : ""}${f.ref ? ` (${f.ref})` : ""}`} value={m[f.name] ?? ""} disabled={!["uploaded", "validated", "failed"].includes(j.status)}
            onChange={(e) => setMapping({ ...m, [f.name]: e.target.value || null })} placeholder="— not mapped —" options={j.preview.headers.map((h) => ({ value: h, label: h }))} />))}</div>
        <div className="px-5 pb-5"><Button loading={validate.isPending} disabled={!["uploaded", "validated", "failed"].includes(j.status)} onClick={() => validate.mutate()}>2 · Validate</Button></div></Card>
      <Card className="mt-6"><CardHeader title="Preview (first 20 rows)" />
        <div className="scrollbar-thin overflow-x-auto"><table className="w-full text-xs"><thead className="bg-ink-50"><tr>{j.preview.headers.map((h) => <th key={h} className="px-3 py-2 text-left">{h}</th>)}</tr></thead>
          <tbody className="divide-y divide-ink-100">{j.preview.rows.map((r, i) => <tr key={i}>{j.preview.headers.map((h) => <td key={h} className="whitespace-nowrap px-3 py-1.5">{r[h] ?? ""}</td>)}</tr>)}</tbody></table></div></Card>
      {!!j.errors.length && (
        <Card className="mt-6"><CardHeader title={`Validation errors (${j.invalid_rows + j.duplicate_rows} rows)`} action={j.error_report_key && <Button size="sm" variant="secondary" onClick={() => download(`/admin/imports/${id}/errors.csv`, `import-${id}-errors.csv`)}>Download error report</Button>} />
          <ul className="max-h-64 divide-y divide-ink-100 overflow-y-auto text-sm">{j.errors.slice(0, 200).map((e, i) => <li key={i} className="px-5 py-1.5">Row {e.row}: {e.message}</li>)}</ul></Card>
      )}
      <Card className="card-pad mt-6 flex flex-wrap items-center gap-3">
        <Button loading={run.isPending} disabled={j.status !== "validated" || !j.valid_rows} onClick={() => run.mutate(j.total_rows > 2000)}>3 · Import {num(j.valid_rows)} valid rows</Button>
        <span className="text-sm text-ink-500">{String(j.options?.existing_matches ?? 0)} rows match existing records and will be updated (versioned).</span>
        {j.status === "completed" && <Button variant="danger" loading={rollback.isPending} onClick={async () => { if (await confirm({ title: "Roll back this import?", body: "Inserted rows are removed and updated rows restored to their previous values.", danger: true })) rollback.mutate(); }}>Roll back</Button>}
        {j.status === "completed" && <Link className="link" to={`/admin/r/${j.dataset === "marks_rank" ? "marks_rank" : j.dataset}?filter.verification_status=unverified`}>4 · Verify & publish imported records →</Link>}
      </Card>
    </>
  );
}

// ---------------------------------------------------------------- data completeness & sources ----
export function DataQualityPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const err = useErrorToast();
  const q = useQuery({ queryKey: ["completeness"], queryFn: () => api<import("@/lib/queries").DataStatus>("/admin/reports/data-completeness") });
  const sources = useQuery({ queryKey: ["sources"], queryFn: () => api<Page<{ id: number; name: string; url: string; status: string; last_checked_at: string | null; last_error: string | null; monitor_enabled: boolean }>>("/admin/r/data_sources", { query: { page_size: 50 } }) });
  const check = useMutation({ mutationFn: (id: number) => api<{ status: string; changed?: boolean; discovered_documents?: string[]; reason?: string }>(`/admin/sources/${id}/check`, { method: "POST" }),
    onSuccess: (r) => { toast(r.status === "ok" ? "success" : "error", r.status === "ok" ? `Fetched${r.changed ? " — new version archived" : " — unchanged"}${r.discovered_documents ? `, ${r.discovered_documents.length} document links found` : ""}` : `${r.status}: ${r.reason}`); qc.invalidateQueries({ queryKey: ["sources"] }); }, onError: (e) => err(e) });
  const [url, setUrl] = useState("");
  const arch = useMutation({ mutationFn: () => api("/admin/sources/archive", { body: { url } }), onSuccess: () => { toast("success", "Archived"); setUrl(""); }, onError: (e) => err(e) });
  const train = useMutation({ mutationFn: () => api<{ metrics: Record<string, unknown> }>("/admin/data/rank-model/train", { body: { exam_code: "NEET_UG" } }), onSuccess: (r) => toast("success", `Model trained: MAPE ${pct(Number(r.metrics.mape ?? 0))}`), onError: (e) => err(e) });
  if (q.isLoading) return <PageLoader />;
  const d = q.data!;
  return (
    <>
      <NoIndex title="Data quality" />
      <PageHeader title="Data completeness & sources" subtitle={d?.note} actions={<Button variant="secondary" loading={train.isPending} onClick={() => train.mutate()}>Retrain rank model</Button>} />
      <div className="grid gap-4 sm:grid-cols-4"><Stat label="Colleges (total)" value={num(d.colleges.total)} hint={`${num(d.colleges.published)} published`} icon={<Database className="h-4 w-4" />} /><Stat label="Without cutoffs" value={num(d.colleges.without_cutoffs)} tone="gold" /><Stat label="Unverified records" value={num(d.unverified)} tone="red" /><Stat label="Conflicts" value={num(d.conflicts)} tone="red" /></div>
      <Card className="mt-6"><CardHeader title="Missing years (last 15)" />
        <ul className="divide-y divide-ink-100 text-sm">{Object.entries(d.datasets).map(([k, v]) => <li key={k} className="px-5 py-2.5"><b className="capitalize">{k.replace("_", " ")}</b>: {v.missing_years_last_15.length ? v.missing_years_last_15.join(", ") : <Badge tone="green">complete</Badge>}</li>)}</ul></Card>
      <Card className="mt-6"><CardHeader title="Verification status by dataset" /><div className="grid gap-3 p-5 sm:grid-cols-2 lg:grid-cols-5">{Object.entries(d.verification).map(([k, v]) => <div key={k}><p className="text-sm font-semibold capitalize">{k.replace("_", " ")}</p>{Object.entries(v).map(([s, n]) => <p key={s} className="text-xs"><StatusBadge status={s} /> {n}</p>)}</div>)}</div></Card>
      <Card className="mt-6"><CardHeader title="Official source registry" action={<Link className="link text-sm" to="/admin/r/data_sources/new">Add source</Link>} />
        <DataTable loading={sources.isLoading} rows={sources.data?.items as never[]} rowKey={(r: { id: number }) => r.id} columns={[
          { key: "name", header: "Source", render: (r: { id: number; name: string; url: string }) => <div><Link className="font-semibold" to={`/admin/r/data_sources/${r.id}`}>{r.name}</Link><p className="text-xs text-ink-500">{r.url}</p></div> },
          { key: "status", header: "Status", render: (r: { status: string; last_error: string | null }) => <div><StatusBadge status={r.status} />{r.last_error && <p className="max-w-xs text-xs text-rose-600">{r.last_error}</p>}</div> },
          { key: "last_checked_at", header: "Last checked", render: (r: { last_checked_at: string | null }) => dateTime(r.last_checked_at) },
          { key: "x", header: "", render: (r: { id: number }) => <Button size="sm" variant="secondary" icon={<RefreshCcw className="h-4 w-4" />} loading={check.isPending && check.variables === r.id} onClick={() => check.mutate(r.id)}>Check now</Button> }]} />
        <form className="flex flex-wrap items-end gap-2 border-t border-ink-100 p-5" onSubmit={(e) => { e.preventDefault(); arch.mutate(); }}><Input label="Archive an official document URL" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://…/seat-matrix.pdf" className="flex-1" /><Button loading={arch.isPending}>Archive</Button></form>
      </Card>
    </>
  );
}

// ---------------------------------------------------------------- users & roles ----
export function UsersPage() {
  const nav = useNavigate();
  const toast = useToast();
  const err = useErrorToast();
  const qc = useQueryClient();
  const [s, set] = useUrlState({ page: "1", page_size: "20", q: "", role: "", status: "" });
  const typed = useDebounced(s, 300);
  const roles = useQuery({ queryKey: ["roles"], queryFn: () => api<{ roles: { key: string; name: string }[] }>("/admin/roles"), retry: false });
  const q = useQuery({ queryKey: ["users", typed], queryFn: () => api<Page<{ id: number; full_name: string; email: string | null; phone: string | null; role_key: string; status: string; created_at: string; last_login_at: string | null }>>("/admin/users", { query: typed }), placeholderData: (p) => p });
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ full_name: "", email: "", phone: "", role_key: "data_admin", password: "" });
  const [fe, setFe] = useState<Record<string, string>>({});
  const create = useMutation({ mutationFn: () => { setFe({}); return api("/admin/users", { body: { ...f, phone: f.phone || null } }); }, onSuccess: () => { setOpen(false); toast("success", "Staff account created"); qc.invalidateQueries({ queryKey: ["users"] }); }, onError: (e) => setFe(err(e)) });
  return (
    <>
      <NoIndex title="Users" />
      <PageHeader title="Users" actions={<Button icon={<Plus className="h-4 w-4" />} onClick={() => setOpen(true)}>Add staff</Button>} />
      <Card>
        <div className="flex flex-wrap items-center gap-3 border-b border-ink-100 bg-ink-50/40 p-4">
          <div className="min-w-[220px] flex-1">
            <Input aria-label="Search" placeholder="Name, email or phone" value={s.q} onChange={(e) => set({ q: e.target.value }, true, { typing: true })} />
          </div>
          <div className="w-full sm:w-auto min-w-[150px]">
            <Select aria-label="Role" value={s.role} onChange={(e) => set({ role: e.target.value })} placeholder="All roles" options={(roles.data?.roles ?? []).map((r) => ({ value: r.key, label: r.name }))} />
          </div>
          <div className="w-full sm:w-auto min-w-[150px]">
            <Select aria-label="Status" value={s.status} onChange={(e) => set({ status: e.target.value })} placeholder="Any status" options={["active", "suspended"].map((x) => ({ value: x, label: humanize(x) }))} />
          </div>
        </div>
        <DataTable loading={q.isFetching} error={q.error} rows={q.data?.items as never[]} rowKey={(r: { id: number }) => r.id} onRowClick={(r: { id: number }) => nav(`/admin/users/${r.id}`)} columns={[
          { key: "full_name", header: "Name" }, { key: "email", header: "Email" }, { key: "phone", header: "Phone", hideOnMobile: true }, { key: "role_key", header: "Role", render: (r: { role_key: string }) => humanize(r.role_key) },
          { key: "status", header: "Status", render: (r: { status: string }) => <StatusBadge status={r.status} /> }, { key: "last_login_at", header: "Last login", render: (r: { last_login_at: string | null }) => dateTime(r.last_login_at), hideOnMobile: true }]} />
        {q.data && <Pagination page={q.data.page} pages={q.data.pages} total={q.data.total} pageSize={q.data.page_size} onPage={(p) => set({ page: String(p) }, false)} onPageSize={(n) => set({ page_size: String(n) })} />}
      </Card>
      <Modal open={open} onClose={() => setOpen(false)} title="Add staff account" footer={<Button loading={create.isPending} onClick={() => create.mutate()}>Create</Button>}>
        <div className="grid gap-3 sm:grid-cols-2"><Input label="Full name" error={fe.full_name} value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /><Input label="Email" type="email" error={fe.email} value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
          <Input label="Phone" error={fe.phone} value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} /><Select label="Role" error={fe.role_key} value={f.role_key} onChange={(e) => setF({ ...f, role_key: e.target.value })} options={(roles.data?.roles ?? []).map((r) => ({ value: r.key, label: r.name }))} />
          <Input label="Initial password" type="password" error={fe.password} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} hint="Ask them to change it and enable MFA." className="sm:col-span-2" /></div>
      </Modal>
    </>
  );
}

export function UserDetail() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const toast = useToast();
  const err = useErrorToast();
  const q = useQuery({ queryKey: ["user", id], queryFn: () => api<{ user: Record<string, unknown> & { full_name: string; role_key: string; status: string }; profile: Record<string, unknown> | null; subscriptions: Record<string, unknown>[]; orders: { id: number; public_id: string; total_paise: number; status: string }[]; sessions: number; tickets: { id: number; subject: string; status: string }[] }>(`/admin/users/${id}`) });
  const roles = useQuery({ queryKey: ["roles"], queryFn: () => api<{ roles: { key: string; name: string }[] }>("/admin/roles"), retry: false });
  const upd = useMutation({ mutationFn: (b: Record<string, unknown>) => api(`/admin/users/${id}`, { method: "PATCH", body: b }), onSuccess: () => { qc.invalidateQueries({ queryKey: ["user", id] }); toast("success", "Updated"); }, onError: (e) => err(e) });
  const revoke = useMutation({ mutationFn: () => api(`/admin/users/${id}/revoke-sessions`, { method: "POST" }), onSuccess: () => toast("success", "Sessions revoked") });
  if (q.isLoading) return <PageLoader />;
  if (q.error) return <ErrorState error={q.error} />;
  const u = q.data!.user;
  return (
    <>
      <PageHeader title={u.full_name} crumbs={[{ label: "Users", to: "/admin/users" }, { label: u.full_name }]} actions={<>
        {roles.data && <Select aria-label="Role" value={u.role_key} onChange={(e) => upd.mutate({ role_key: e.target.value })} options={roles.data.roles.map((r) => ({ value: r.key, label: r.name }))} />}
        <Button variant={u.status === "active" ? "danger" : "primary"} onClick={() => upd.mutate({ status: u.status === "active" ? "suspended" : "active" })}>{u.status === "active" ? "Suspend" : "Reactivate"}</Button>
        <Button variant="secondary" onClick={() => upd.mutate({ unlock: true })}>Unlock</Button><Button variant="secondary" onClick={() => revoke.mutate()}>Revoke sessions ({q.data!.sessions})</Button></>} />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="card-pad"><h3 className="font-bold">Account</h3><dl className="mt-2 space-y-1 text-sm">{Object.entries(u).map(([k, v]) => <div key={k} className="flex justify-between gap-3"><dt className="text-ink-500">{humanize(k)}</dt><dd className="text-right">{renderCell(v)}</dd></div>)}</dl></Card>
        {q.data!.profile && <Card className="card-pad"><h3 className="font-bold">Profile</h3><dl className="mt-2 space-y-1 text-sm">{Object.entries(q.data!.profile).map(([k, v]) => <div key={k} className="flex justify-between gap-3"><dt className="text-ink-500">{humanize(k)}</dt><dd className="text-right">{renderCell(v)}</dd></div>)}</dl></Card>}
        <Card><CardHeader title="Orders" /><ul className="divide-y divide-ink-100 text-sm">{q.data!.orders.map((o) => <li key={o.id} className="flex justify-between px-5 py-2"><Link className="link" to={`/admin/r/orders/${o.id}`}>{o.public_id}</Link><span>{inr(o.total_paise)} <StatusBadge status={o.status} /></span></li>)}</ul></Card>
        <Card><CardHeader title="Tickets" /><ul className="divide-y divide-ink-100 text-sm">{q.data!.tickets.map((t) => <li key={t.id} className="flex justify-between px-5 py-2"><Link className="link" to={`/admin/tickets/${t.id}`}>{t.subject}</Link><StatusBadge status={t.status} /></li>)}</ul></Card>
      </div>
    </>
  );
}

export function RolesPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const err = useErrorToast();
  const q = useQuery({ queryKey: ["roles"], queryFn: () => api<{ roles: { key: string; name: string; permissions: string[]; is_system: boolean }[]; permissions: Record<string, string> }>("/admin/roles") });
  const [edit, setEdit] = useState<{ key: string; name: string; permissions: string[]; isNew?: boolean } | null>(null);
  const save = useMutation({ mutationFn: () => edit!.isNew ? api("/admin/roles", { body: { key: edit!.key, name: edit!.name, permissions: edit!.permissions } }) : api(`/admin/roles/${edit!.key}`, { method: "PATCH", body: { name: edit!.name, permissions: edit!.permissions } }),
    onSuccess: () => { setEdit(null); qc.invalidateQueries({ queryKey: ["roles"] }); toast("success", "Role saved"); }, onError: (e) => err(e) });
  if (q.isLoading) return <PageLoader />;
  return (
    <>
      <NoIndex title="Roles" />
      <PageHeader title="Roles & permissions" actions={<Button icon={<Plus className="h-4 w-4" />} onClick={() => setEdit({ key: "", name: "", permissions: [], isNew: true })}>New role</Button>} />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{q.data!.roles.map((r) => (
        <Card key={r.key} className="card-pad"><div className="flex items-center justify-between"><p className="font-bold">{r.name}</p>{r.key !== "super_admin" && <Button size="sm" variant="ghost" onClick={() => setEdit({ ...r })}>Edit</Button>}</div>
          <p className="text-xs text-ink-500">{r.key}{r.is_system ? " · system" : ""}</p><div className="mt-2 flex flex-wrap gap-1">{r.permissions.map((p) => <Badge key={p}>{p}</Badge>)}</div></Card>))}</div>
      <Modal size="lg" open={!!edit} onClose={() => setEdit(null)} title={edit?.isNew ? "New role" : `Edit ${edit?.name}`} footer={<Button loading={save.isPending} onClick={() => save.mutate()}>Save</Button>}>
        {edit && <div className="space-y-3">{edit.isNew && <Input label="Key (lowercase_underscores)" value={edit.key} onChange={(e) => setEdit({ ...edit, key: e.target.value })} />}
          <Input label="Name" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} />
          <div className="grid gap-2 sm:grid-cols-2">{Object.entries(q.data!.permissions).map(([p, d]) => <Checkbox key={p} label={p} description={d} checked={edit.permissions.includes(p)} onChange={(v) => setEdit({ ...edit, permissions: v ? [...edit.permissions, p] : edit.permissions.filter((x) => x !== p) })} />)}</div></div>}
      </Modal>
    </>
  );
}

// ---------------------------------------------------------------- finance ----
export function FinancePage() {
  const qc = useQueryClient();
  const toast = useToast();
  const err = useErrorToast();
  const [days, setDays] = useState("30");
  const rev = useQuery({ queryKey: ["revenue", days], queryFn: () => api<Revenue>("/admin/reports/revenue", { query: { days } }) });
  const fy = (() => { const d = new Date(); const y = d.getMonth() >= 3 ? d.getFullYear() : d.getFullYear() - 1; return `${y}-${String(y + 1).slice(2)}`; })();
  const gst = useQuery({ queryKey: ["gst", fy], queryFn: () => api<{ documents: number; totals_paise: Record<string, number>; by_place_of_supply: Record<string, { taxable: number; tax: number }> }>("/admin/reports/gst", { query: { financial_year: fy } }) });
  const refunds = useQuery({ queryKey: ["admin-refunds"], queryFn: () => api<Page<{ id: number; order_id: number; amount_paise: number; reason: string; status: string; created_at: string }>>("/admin/r/refunds", { query: { "filter.status": "requested" } }) });
  const approve = useMutation({ mutationFn: (id: number) => api(`/admin/refunds/${id}/approve`, { method: "POST" }), onSuccess: () => { qc.invalidateQueries({ queryKey: ["admin-refunds"] }); toast("success", "Refund processed"); }, onError: (e) => err(e) });
  const reject = useMutation({ mutationFn: (id: number) => api(`/admin/refunds/${id}/reject`, { body: { note: prompt("Reason for rejection") ?? "" } }), onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-refunds"] }) });
  const payouts = useMutation({ mutationFn: () => api<{ payouts: unknown[] }>("/admin/payouts/generate", { method: "POST" }), onSuccess: (r) => toast("success", `${r.payouts.length} payout(s) created`), onError: (e) => err(e) });
  const r = rev.data;
  return (
    <>
      <NoIndex title="Finance" />
      <PageHeader title="Revenue & finance" subtitle="Computed from transactions." actions={<><Select aria-label="Period" value={days} onChange={(e) => setDays(e.target.value)} options={[["7", "7 days"], ["30", "30 days"], ["90", "90 days"], ["365", "12 months"]].map(([v, l]) => ({ value: v, label: l }))} />
        <Button variant="secondary" loading={payouts.isPending} onClick={() => payouts.mutate()}>Generate mentor payouts</Button></>} />
      {r && <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Gross" value={inr(r.gross_paise)} /><Stat label="Net (after GST & refunds)" value={inr(r.net_paise)} tone="green" /><Stat label="GST collected" value={inr(r.tax_paise)} /><Stat label="Refunds" value={inr(r.refunds_paise)} tone="red" hint={`Refund rate ${pct(r.refund_rate)}`} />
        <Stat label="MRR" value={inr(r.mrr_paise)} hint={`ARR ${inr(r.arr_paise)}`} tone="gold" /><Stat label="Active subscriptions" value={num(r.active_subscriptions)} hint={`Churn ${pct(r.churn_rate)}`} />
        <Stat label="ARPU" value={inr(r.arpu_paise)} /><Stat label="Free → paid" value={pct(r.free_to_paid_conversion)} /></div>}
      {r && <p className="mt-2 text-xs text-ink-500">{r.note}</p>}
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card><CardHeader title="Revenue by product" /><div className="p-5"><BarChart data={Object.entries(r?.by_kind ?? {}).map(([k, v]) => ({ label: humanize(k), value: v / 100 }))} format={(v) => `₹${v.toLocaleString("en-IN")}`} /></div></Card>
        <Card><CardHeader title={`GST summary FY ${fy}`} subtitle={`${gst.data?.documents ?? 0} invoices & credit notes`} />
          <dl className="space-y-1 p-5 text-sm">{Object.entries(gst.data?.totals_paise ?? {}).map(([k, v]) => <div key={k} className="flex justify-between"><dt className="uppercase text-ink-500">{k}</dt><dd>{inr(v, { decimals: true })}</dd></div>)}</dl></Card>
      </div>
      <Card className="mt-6"><CardHeader title="Refund requests awaiting approval" action={<Link to="/admin/r/refunds" className="link text-sm">All refunds</Link>} />
        <DataTable loading={refunds.isLoading} rows={refunds.data?.items as never[]} rowKey={(x: { id: number }) => x.id} empty={<EmptyState title="No pending refunds" />} columns={[
          { key: "created_at", header: "Requested", render: (x: { created_at: string }) => dateTime(x.created_at) }, { key: "order_id", header: "Order", render: (x: { order_id: number }) => <Link className="link" to={`/admin/r/orders/${x.order_id}`}>#{x.order_id}</Link> },
          { key: "amount_paise", header: "Amount", render: (x: { amount_paise: number }) => inr(x.amount_paise) }, { key: "reason", header: "Reason" },
          { key: "x", header: "", render: (x: { id: number }) => <div className="flex gap-1"><Button size="sm" loading={approve.isPending && approve.variables === x.id} onClick={() => approve.mutate(x.id)}>Approve</Button><Button size="sm" variant="ghost" onClick={() => reject.mutate(x.id)}>Reject</Button></div> }]} /></Card>
      <div className="mt-6 flex flex-wrap gap-2 text-sm">{["plans", "coupons", "orders", "payments", "invoices", "subscriptions", "commissions", "payouts", "referrals", "organizations"].map((x) => <Link key={x} to={`/admin/r/${x}`} className="rounded-xl border border-ink-200 bg-white px-3 py-1.5 hover:border-royal-300">{humanize(x)}</Link>)}</div>
    </>
  );
}

// ---------------------------------------------------------------- AI ----
export function AiAdminPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const err = useErrorToast();
  const [tab, setTab] = useState<"providers" | "quality" | "eval" | "knowledge">("providers");
  const prov = useQuery({ queryKey: ["ai-prov"], queryFn: () => api<{ providers: { id: number; name: string; kind: string; model: string; effort: string; priority: number; is_active: boolean; api_key_masked: string | null; last_error: string | null; last_success_at: string | null }[]; env_key_configured: boolean }>("/admin/ai/providers") });
  const quality = useQuery({ queryKey: ["ai-q"], queryFn: () => api<Record<string, number>>("/admin/reports/ai-quality"), enabled: tab === "quality" });
  const [np, setNp] = useState({ kind: "gemini", name: "gemini-primary", model: "gemini-3.5-flash-lite", effort: "medium", api_key: "", priority: "10", input_cost_per_mtok_usd: "0.15", output_cost_per_mtok_usd: "0.6" });
  const add = useMutation({ mutationFn: () => api("/admin/ai/providers", { body: { ...np, priority: Number(np.priority), input_cost_per_mtok_usd: Number(np.input_cost_per_mtok_usd), output_cost_per_mtok_usd: Number(np.output_cost_per_mtok_usd), api_key: np.api_key || null } }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["ai-prov"] }); setNp({ ...np, api_key: "" }); toast("success", "Provider added"); }, onError: (e) => err(e) });
  const test = useMutation({ mutationFn: (id: number) => api<{ ok: boolean; latency_ms?: number; error?: string }>(`/admin/ai/providers/${id}/test`, { method: "POST" }), onSuccess: (r) => { toast(r.ok ? "success" : "error", r.ok ? `OK in ${r.latency_ms} ms` : r.error ?? "Failed"); qc.invalidateQueries({ queryKey: ["ai-prov"] }); }, onError: (e) => err(e) });
  const toggle = useMutation({ mutationFn: (p: { id: number; is_active: boolean }) => api(`/admin/ai/providers/${p.id}`, { method: "PATCH", body: { is_active: !p.is_active } }), onSuccess: () => qc.invalidateQueries({ queryKey: ["ai-prov"] }) });
  const runEval = useMutation({ mutationFn: () => api<{ cases: number; passed: number; results: { id: number; passed: boolean; mode: string; tools: string[] }[] }>("/admin/ai/eval/run", { method: "POST" }), onError: (e) => err(e) });
  const [kq, setKq] = useState("");
  const ksearch = useMutation({ mutationFn: () => api<{ title: string; text: string; authoritative: boolean; score: number }[]>("/admin/knowledge/search", { query: { q: kq } }) });
  const [docId, setDocId] = useState("");
  const index = useMutation({ mutationFn: (authoritative: boolean) => api<{ chunks: number }>(`/admin/knowledge/index/${docId}`, { body: { authoritative } }), onSuccess: (r) => toast("success", `${r.chunks} chunks indexed`), onError: (e) => err(e) });
  return (
    <>
      <NoIndex title="AI" />
      <PageHeader title="AI management" subtitle="Providers (Google Gemini / Anthropic), fallbacks, quality, evaluation and knowledge base." />
      <Tabs value={tab} onChange={setTab} tabs={[{ value: "providers", label: "Providers" }, { value: "quality", label: "Quality & cost" }, { value: "eval", label: "Evaluation" }, { value: "knowledge", label: "Knowledge base" }]} />
      <div className="mt-6">
        {tab === "providers" && <>
          {!prov.data?.providers.length && !prov.data?.env_key_configured && <Alert tone="warn" title="No AI provider configured">The chatbot and mentor currently run in verified Rule Book mode. Add your Google Gemini API key (or Anthropic key) below so the AI can answer any question live (stored encrypted).</Alert>}
          <Card className="mt-4"><DataTable loading={prov.isLoading} rows={prov.data?.providers as never[]} rowKey={(r: { id: number }) => r.id} empty={<EmptyState title="No providers" body={prov.data?.env_key_configured ? "Using API key from environment." : undefined} />} columns={[
            { key: "name", header: "Name" }, { key: "kind", header: "Provider", render: (r: { kind?: string }) => humanize(r.kind ?? "anthropic") }, { key: "model", header: "Model" }, { key: "effort", header: "Effort" }, { key: "priority", header: "Priority" }, { key: "api_key_masked", header: "Key" },
            { key: "is_active", header: "Active", render: (r: { id: number; is_active: boolean }) => <Checkbox label="" checked={r.is_active} onChange={() => toggle.mutate(r)} /> },
            { key: "last_error", header: "Health", render: (r: { last_error: string | null; last_success_at: string | null }) => r.last_error ? <span className="text-xs text-rose-600">{r.last_error}</span> : <span className="text-xs">{r.last_success_at ? `OK ${dateTime(r.last_success_at)}` : "untested"}</span> },
            { key: "x", header: "", render: (r: { id: number }) => <Button size="sm" variant="secondary" loading={test.isPending && test.variables === r.id} onClick={() => test.mutate(r.id)}>Test</Button> }]} /></Card>
          <Card className="card-pad mt-4"><h3 className="font-bold">Add AI provider (Google Gemini or Anthropic)</h3><div className="mt-3 grid gap-3 sm:grid-cols-3 lg:grid-cols-4">
            <Select label="Provider type" value={np.kind} onChange={(e) => {
              const k = e.target.value;
              setNp({ ...np, kind: k, name: k === "gemini" ? "gemini-primary" : "claude-primary", model: k === "gemini" ? "gemini-3.5-flash-lite" : "claude-opus-5-5" });
            }} options={[{ value: "gemini", label: "Google Gemini" }, { value: "anthropic", label: "Anthropic Claude" }]} />
            <Input label="Name" value={np.name} onChange={(e) => setNp({ ...np, name: e.target.value })} /><Input label="Model" value={np.model} onChange={(e) => setNp({ ...np, model: e.target.value })} />
            <Select label="Effort" value={np.effort} onChange={(e) => setNp({ ...np, effort: e.target.value })} options={["low", "medium", "high"].map((x) => ({ value: x, label: x }))} /><Input label="Priority (lower first)" type="number" value={np.priority} onChange={(e) => setNp({ ...np, priority: e.target.value })} />
            <Input label="API key (Gemini / Anthropic)" type="password" autoComplete="off" value={np.api_key} onChange={(e) => setNp({ ...np, api_key: e.target.value })} className="sm:col-span-2" />
            <Input label="Input $/MTok" type="number" value={np.input_cost_per_mtok_usd} onChange={(e) => setNp({ ...np, input_cost_per_mtok_usd: e.target.value })} /><Input label="Output $/MTok" type="number" value={np.output_cost_per_mtok_usd} onChange={(e) => setNp({ ...np, output_cost_per_mtok_usd: e.target.value })} />
          </div><Button className="mt-4" loading={add.isPending} onClick={() => add.mutate()}>Add provider</Button></Card>
          <div className="mt-4 flex gap-2 text-sm"><Link to="/admin/r/prompt_versions" className="link">Prompt versions</Link> · <Link to="/admin/r/ai_tools" className="link">Tool registry & permissions</Link></div>
        </>}
        {tab === "quality" && (quality.isLoading ? <PageLoader /> : <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{Object.entries(quality.data ?? {}).map(([k, v]) => <Stat key={k} label={humanize(k)} value={k.includes("rate") ? pct(v) : k.includes("cost") ? `$${v}` : num(v)} />)}</div>)}
        {tab === "eval" && <Card className="card-pad"><p className="text-sm text-ink-500">Runs every case in <Link to="/admin/r/ai_eval_cases" className="link">AI evaluation cases</Link> through the live mentor and checks required/forbidden phrases and expected tools.</p>
          <Button className="mt-3" loading={runEval.isPending} onClick={() => runEval.mutate()}>Run evaluation</Button>
          {runEval.data && <><p className="mt-4 font-bold">{runEval.data.passed} / {runEval.data.cases} passed</p><ul className="mt-2 space-y-1 text-sm">{runEval.data.results.map((r) => <li key={r.id}><StatusBadge status={r.passed ? "pass" : "fail"} /> case #{r.id} · {r.mode} · {r.tools.join(", ")}</li>)}</ul></>}</Card>}
        {tab === "knowledge" && <div className="grid gap-6 lg:grid-cols-2">
          <Card className="card-pad"><h3 className="font-bold">Index an archived document</h3><p className="text-xs text-ink-500">Mark as authoritative only after a data admin has checked the document.</p>
            <Input className="mt-3" label="Source document ID" value={docId} onChange={(e) => setDocId(e.target.value)} /><div className="mt-3 flex gap-2"><Button variant="secondary" onClick={() => index.mutate(false)} loading={index.isPending}>Index (not authoritative)</Button><Button onClick={() => index.mutate(true)}>Index as authoritative</Button></div>
            <Link to="/admin/r/knowledge_chunks" className="link mt-3 block text-sm">Review chunks →</Link></Card>
          <Card className="card-pad"><h3 className="font-bold">Test retrieval</h3><form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); ksearch.mutate(); }}><Input aria-label="Query" value={kq} onChange={(e) => setKq(e.target.value)} className="flex-1" /><Button>Search</Button></form>
            <ul className="mt-3 space-y-2 text-sm">{ksearch.data?.map((r, i) => <li key={i} className="rounded-xl bg-ink-50 p-2"><b>{r.title}</b> {r.authoritative && <Badge tone="green">official</Badge>}<p className="line-clamp-3 text-ink-600">{r.text}</p></li>)}</ul></Card>
        </div>}
      </div>
    </>
  );
}

// ---------------------------------------------------------------- support / DPDP / system ----
export function AdminTicket() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const err = useErrorToast();
  const q = useQuery({ queryKey: ["aticket", id], queryFn: () => api<{ ticket: { subject: string; status: string; priority: string }; customer: { id: number; full_name: string; email: string | null }; messages: { id: number; body: string; author_name: string; is_internal: boolean; created_at: string }[] }>(`/admin/tickets/${id}`) });
  const [f, setF] = useState({ body: "", internal: false, status: "" });
  const reply = useMutation({ mutationFn: () => api(`/admin/tickets/${id}/reply`, { body: { ...f, status: f.status || undefined } }), onSuccess: () => { setF({ body: "", internal: false, status: "" }); qc.invalidateQueries({ queryKey: ["aticket", id] }); }, onError: (e) => err(e) });
  if (q.isLoading) return <PageLoader />;
  if (q.error) return <ErrorState error={q.error} />;
  const d = q.data!;
  return (
    <>
      <PageHeader title={d.ticket.subject} crumbs={[{ label: "Tickets", to: "/admin/r/tickets" }, { label: `#${id}` }]} subtitle={<>From <Link className="link" to={`/admin/users/${d.customer.id}`}>{d.customer.full_name}</Link> · {d.customer.email}</>} actions={<StatusBadge status={d.ticket.status} />} />
      <Card className="divide-y divide-ink-100">{d.messages.map((m) => <div key={m.id} className={cx("p-5", m.is_internal && "bg-amber-50")}><p className="text-xs text-ink-500">{m.author_name} · {dateTime(m.created_at)}{m.is_internal ? " · internal note" : ""}</p><p className="mt-1 whitespace-pre-wrap">{m.body}</p></div>)}</Card>
      <Card className="card-pad mt-4 space-y-3"><Textarea label="Reply" value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} />
        <div className="flex flex-wrap items-end gap-3"><Checkbox label="Internal note (not visible to customer)" checked={f.internal} onChange={(v) => setF({ ...f, internal: v })} />
          <Select aria-label="Set status" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })} placeholder="Keep status" options={["open", "pending", "resolved", "closed"].map((x) => ({ value: x, label: humanize(x) }))} />
          <Button icon={<Send className="h-4 w-4" />} loading={reply.isPending} disabled={!f.body.trim()} onClick={() => reply.mutate()}>Send</Button></div></Card>
    </>
  );
}

export function DpdpPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const err = useErrorToast();
  const confirm = useConfirm();
  const q = useQuery({ queryKey: ["dpdp"], queryFn: () => api<Page<{ id: number; user_id: number; request_type: string; status: string; details: string | null; created_at: string }>>("/admin/r/data_requests", { query: { page_size: 50 } }) });
  const act = useMutation({ mutationFn: (b: { id: number; action: string; resolution?: string }) => api(`/admin/data-requests/${b.id}/process`, { body: b }), onSuccess: () => { qc.invalidateQueries({ queryKey: ["dpdp"] }); toast("success", "Done"); }, onError: (e) => err(e) });
  return (
    <>
      <NoIndex title="Data requests" />
      <PageHeader title="Data-principal requests (DPDP)" subtitle="Access, correction, erasure and grievances. Every action is audit-logged." actions={<Link to="/admin/r/consents" className="link">Consent records →</Link>} />
      <Card><DataTable loading={q.isLoading} error={q.error} rows={q.data?.items as never[]} rowKey={(r: { id: number }) => r.id} empty={<EmptyState icon={<ShieldCheck className="h-6 w-6" />} title="No requests" />} columns={[
        { key: "created_at", header: "Received", render: (r: { created_at: string }) => dateTime(r.created_at) }, { key: "user_id", header: "User", render: (r: { user_id: number }) => <Link className="link" to={`/admin/users/${r.user_id}`}>#{r.user_id}</Link> },
        { key: "request_type", header: "Type", render: (r: { request_type: string }) => humanize(r.request_type) }, { key: "details", header: "Details" }, { key: "status", header: "Status", render: (r: { status: string }) => <StatusBadge status={r.status} /> },
        { key: "x", header: "", render: (r: { id: number; request_type: string; status: string }) => ["completed", "rejected"].includes(r.status) ? null : <div className="flex flex-wrap gap-1">
          {r.request_type === "export" && <Button size="sm" onClick={() => act.mutate({ id: r.id, action: "complete_export" })}>Generate export</Button>}
          {r.request_type === "erasure" && <Button size="sm" variant="danger" onClick={async () => { if (await confirm({ title: "Erase this user's personal data?", body: "Profile, documents, conversations and sessions are deleted; invoices are retained for tax law. Irreversible.", danger: true, confirmLabel: "Erase" })) act.mutate({ id: r.id, action: "erase" }); }}>Erase</Button>}
          {["correction", "grievance"].includes(r.request_type) && <Button size="sm" onClick={() => act.mutate({ id: r.id, action: "complete", resolution: prompt("Resolution note") ?? "" })}>Resolve</Button>}
          <Button size="sm" variant="ghost" onClick={() => act.mutate({ id: r.id, action: "reject", resolution: prompt("Reason") ?? "" })}>Reject</Button></div> }]} /></Card>
    </>
  );
}

export function SystemPage() {
  const toast = useToast();
  const err = useErrorToast();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["health"], queryFn: () => api<{ checks: Record<string, { ok: boolean; ms?: number; error?: string; size?: string; backend?: string }>; jobs: { by_status: Record<string, number>; queue_lag_seconds: number; stale_running: number };
    integrations: { key: string; name: string; purpose: string; status: string; env_vars: string[]; docs_url: string | null; last_error: string | null }[]; environment: string; config_problems: string[] }>("/admin/system/health"), refetchInterval: 30_000 });
  const test = useMutation({ mutationFn: (key: string) => api<{ ok: boolean; error: string | null }>(`/admin/integrations/${key}/test`, { method: "POST" }), onSuccess: (r) => { toast(r.ok ? "success" : "error", r.ok ? "Connection OK" : r.error ?? "Failed"); qc.invalidateQueries({ queryKey: ["health"] }); }, onError: (e) => err(e) });
  const run = useMutation({ mutationFn: (kind: string) => api("/admin/jobs/enqueue", { body: { kind } }), onSuccess: () => toast("success", "Queued"), onError: (e) => err(e) });
  const [b, setB] = useState({ title: "", body: "", role: "", channels: ["in_app"], marketing: false });
  const tn = useMutation({ mutationFn: (channel: string) => api<{ channel: string; status: string; error: string | null }>("/admin/notifications/test", { body: { channel } }),
    onSuccess: (r) => toast(r.status === "sent" || r.status === "delivered" ? "success" : "error", `${humanize(r.channel)}: ${r.status}${r.error ? ` — ${r.error}` : ""}`), onError: (e) => err(e) });
  const bc = useMutation({ mutationFn: () => api<{ recipients: number }>("/admin/notifications/broadcast", { body: { ...b, role: b.role || null } }), onSuccess: (r) => toast("success", `Sent to ${r.recipients} users`), onError: (e) => err(e) });
  if (q.isLoading) return <PageLoader />;
  if (q.error) return <ErrorState error={q.error} />;
  const d = q.data!;
  return (
    <>
      <NoIndex title="System" />
      <PageHeader title="System health & integrations" subtitle={`Environment: ${d.environment}`} />
      {!!d.config_problems.length && <Alert tone="error" title="Configuration problems">{d.config_problems.map((p) => <p key={p}>{p}</p>)}</Alert>}
      <div className="grid gap-4 sm:grid-cols-3">{Object.entries(d.checks).map(([k, v]) => <Stat key={k} label={humanize(k)} value={v.ok ? "Healthy" : "Down"} tone={v.ok ? "green" : "red"} hint={v.error ?? [v.ms != null ? `${v.ms} ms` : null, v.size, v.backend].filter(Boolean).join(" · ")} />)}</div>
      <Card className="mt-6"><CardHeader title="Background jobs" subtitle={`Queue lag ${d.jobs.queue_lag_seconds}s · stale workers ${d.jobs.stale_running}`} action={<Link to="/admin/r/jobs?filter.status=dead" className="link text-sm">Dead-letter queue</Link>} />
        <div className="flex flex-wrap gap-3 p-5">{Object.entries(d.jobs.by_status).map(([k, v]) => <span key={k}><StatusBadge status={k} /> {v}</span>)}</div>
        <div className="flex flex-wrap gap-2 px-5 pb-5">{["deadline_reminders", "expire_subscriptions", "publish_scheduled_posts", "train_rank_model"].map((k) => <Button key={k} size="sm" variant="secondary" onClick={() => run.mutate(k)}>Run {humanize(k)}</Button>)}</div></Card>
      <Card className="mt-6"><CardHeader title="Integrations" subtitle="Credentials come from environment variables / secret manager — never stored in the browser." />
        <DataTable rows={d.integrations as never[]} rowKey={(r: { key: string }) => r.key} columns={[
          { key: "name", header: "Integration", render: (r: { name: string; purpose: string }) => <div><b>{r.name}</b><p className="text-xs text-ink-500">{r.purpose}</p></div> },
          { key: "status", header: "Status", render: (r: { status: string; last_error: string | null }) => <div><StatusBadge status={r.status} />{r.last_error && <p className="text-xs text-rose-600">{r.last_error}</p>}</div> },
          { key: "env_vars", header: "Environment variables", render: (r: { env_vars: string[] }) => <code className="text-[11px]">{r.env_vars.join(", ")}</code> },
          { key: "x", header: "", render: (r: { key: string; docs_url: string | null }) => <div className="flex gap-2">{["razorpay", "smtp", "anthropic"].includes(r.key) && <Button size="sm" variant="secondary" onClick={() => test.mutate(r.key)}>Test</Button>}{r.docs_url && <a className="link text-sm" href={r.docs_url} target="_blank" rel="noopener noreferrer">Docs</a>}</div> }]} /></Card>
      <Card className="card-pad mt-6"><h3 className="font-bold">Broadcast notification</h3>
        <div className="mt-3 grid gap-3 sm:grid-cols-2"><Input label="Title" value={b.title} onChange={(e) => setB({ ...b, title: e.target.value })} /><Select label="Audience" value={b.role} onChange={(e) => setB({ ...b, role: e.target.value })} placeholder="Everyone" options={["student", "parent", "mentor", "counsellor"].map((x) => ({ value: x, label: humanize(x) }))} />
          <Textarea label="Message" className="sm:col-span-2" value={b.body} onChange={(e) => setB({ ...b, body: e.target.value })} />
          <div className="flex flex-wrap gap-3 sm:col-span-2">{["in_app", "email", "sms", "push", "whatsapp"].map((c) => <Checkbox key={c} label={humanize(c)} checked={b.channels.includes(c)} onChange={(v) => setB({ ...b, channels: v ? [...b.channels, c] : b.channels.filter((x) => x !== c) })} />)}
            <Checkbox label="Marketing (only opted-in users)" checked={b.marketing} onChange={(v) => setB({ ...b, marketing: v })} /></div></div>
        <Button className="mt-4" loading={bc.isPending} disabled={b.title.length < 3 || b.body.length < 3} onClick={() => bc.mutate()}>Send broadcast</Button></Card>
      <Card className="card-pad mt-6"><h3 className="font-bold">Send a test notification to yourself</h3>
        <p className="mt-1 text-sm text-ink-500">Delivers immediately on one channel and shows the real result (sent, skipped with the reason, or failed).</p>
        <div className="mt-3 flex flex-wrap gap-2">{["in_app", "email", "sms", "whatsapp", "push"].map((c) => <Button key={c} size="sm" variant="secondary" loading={tn.isPending && tn.variables === c} onClick={() => tn.mutate(c)}>{humanize(c)}</Button>)}</div></Card>
    </>
  );
}

export function StateRuleBooksAdminPage() {
  const ref = useQuery(Q.reference());
  const books = useQuery(Q.ruleBooks());
  const [stateCode, setStateCode] = useState("MP");
  const [domicile, setDomicile] = useState("KA");
  const [rank, setRank] = useState("8000");
  const [category, setCategory] = useState("GEN");
  const [round, setRound] = useState("");
  const [nri, setNri] = useState(false);

  const testMut = useMutation({
    mutationFn: () =>
      api<{ advisory: { state_code: string; mode: string; advisory: string; note: string }; analysis: Analysis }>(
        `/public/rule-books/${stateCode}/advisory`,
        {
          body: {
            rank: Math.max(1, Number(rank) || 1),
            domicile_state: domicile || undefined,
            category_code: category || "GEN",
            round: round || undefined,
            nri_eligible: nri,
            target_state: stateCode,
          },
        }
      ),
  });

  if (books.isLoading) return <PageLoader />;
  if (books.error) return <ErrorState error={books.error} />;
  const items = books.data?.items ?? [];
  const activeBook = items.find((b) => b.state_code === stateCode) ?? items[0];

  return (
    <div className="space-y-6">
      <NoIndex title="State rule books" />
      <PageHeader
        title="State rule books & tester"
        subtitle="1-page state counselling rules (15% AIQ vs 85% SQ, private/NRI, round access) and live reaction tester."
        actions={
          <div className="flex gap-2">
            <Link to="/admin/r/state_rule_books" className="btn btn-secondary btn-sm">Edit rule books</Link>
            <Link to="/admin/r/eligibility_rules" className="btn btn-secondary btn-sm">Eligibility rules</Link>
          </div>
        }
      />

      {items.length > 0 ? (
        <>
          <Card className="card-pad">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-[320px_1fr] items-end">
              <Select
                label={`Select State / UT Rule Book (${items.length} published)`}
                value={activeBook?.state_code ?? stateCode}
                onChange={(e) => setStateCode(e.target.value)}
                options={items.map((b) => ({
                  value: b.state_code,
                  label: `${b.state_name} (${b.state_code}) · ${b.state_policy.replace(/_/g, " ")}`,
                }))}
              />
              <div className="flex flex-wrap gap-1.5">
                {["MP", "RJ", "UP", "KA", "MH", "BR", "HR", "DL", "GJ", "TN", "WB"].filter((c) => items.some((b) => b.state_code === c)).map((c) => (
                  <Button
                    key={c}
                    size="sm"
                    variant={c === activeBook?.state_code ? "primary" : "secondary"}
                    onClick={() => setStateCode(c)}
                  >
                    {c}
                  </Button>
                ))}
              </div>
            </div>
          </Card>

          {activeBook && <StateRuleBookCard book={activeBook} />}

          <Card>
            <CardHeader
              title={`Rule Engine Tester — ${activeBook?.state_name ?? stateCode}`}
              subtitle="Test how different domicile states, ranks, rounds, and NRI status filter colleges in this state."
              icon={<ShieldCheck className="h-4 w-4 text-royal-600" />}
            />
            <div className="space-y-4 p-5">
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                <Select
                  label="Student Domicile State"
                  value={domicile}
                  onChange={(e) => setDomicile(e.target.value)}
                  placeholder="Not specified"
                  options={(ref.data?.states ?? []).map((s) => ({ value: s.code, label: `${s.name} (${s.code})` }))}
                />
                <Input label="Test AIR" type="number" value={rank} onChange={(e) => setRank(e.target.value)} />
                <Select
                  label="Category"
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  options={(ref.data?.categories ?? []).filter((c) => !c.is_pwd).map((c) => ({ value: c.code, label: c.code }))}
                />
                <Select
                  label="Round"
                  value={round}
                  onChange={(e) => setRound(e.target.value)}
                  placeholder="All rounds"
                  options={[{ value: "R1", label: "Round 1" }, { value: "R2", label: "Round 2" }, { value: "MOPUP", label: "Mop-Up / R3" }, { value: "STRAY", label: "Stray" }]}
                />
                <div className="flex items-end pb-2">
                  <Checkbox label="NRI sponsored" checked={nri} onChange={setNri} />
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button loading={testMut.isPending} onClick={() => testMut.mutate()}>
                  Run {stateCode} Rule Test
                </Button>
                <Button variant="secondary" size="sm" onClick={() => { setDomicile("KA"); setRank("8000"); setRound("R1"); setNri(false); }}>
                  Preset: KA AIR 8,000 (R1)
                </Button>
                <Button variant="secondary" size="sm" onClick={() => { setDomicile("RJ"); setRank("75000"); setRound("MOPUP"); setNri(false); }}>
                  Preset: RJ AIR 75,000 (Mop-Up)
                </Button>
                <Button variant="secondary" size="sm" onClick={() => { setDomicile("MP"); setRank("75000"); setRound("R1"); setNri(false); }}>
                  Preset: MP AIR 75,000 (R1)
                </Button>
              </div>
              {testMut.error && <ErrorState error={testMut.error} />}
              {testMut.data && (
                <div className="space-y-4 pt-2">
                  <Alert tone="info" title={testMut.data.advisory.note}>
                    <div className="whitespace-pre-line text-xs">{testMut.data.advisory.advisory}</div>
                  </Alert>
                  <AnalysisResults data={testMut.data.analysis} />
                </div>
              )}
            </div>
          </Card>
        </>
      ) : (
        <Card><EmptyState title="No state rule books published yet" body="Add and publish a rule book from Modules → State rule books." /></Card>
      )}
    </div>
  );
}

export const openFile = openProtected;
