import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight } from "lucide-react";
import { cx } from "@/lib/format";
import { EmptyState, ErrorState, SkeletonRows } from "./feedback";

/**
 * URL-backed filter/pagination state: survives refresh, back button and sharing.
 * Every filter change is one history entry, so Back undoes one change. Typing into a text box
 * (`{ typing: true }`) keeps updating the same entry instead of adding one per keystroke, so Back
 * leaves the search in one step rather than deleting it letter by letter.
 */
export function useUrlState<T extends Record<string, string>>(defaults: T) {
  const [sp, setSp] = useSearchParams();
  const typedKey = useRef<string | null>(null);
  const ownUrl = useRef<string | null>(null);
  const state = useMemo(() => {
    const o: Record<string, string> = { ...defaults };
    for (const k of Object.keys(defaults)) { const v = sp.get(k); if (v !== null) o[k] = v; }
    return o as T;
  }, [sp, defaults]);
  const set = useCallback((patch: Partial<T>, resetPage = true, opts: { typing?: boolean } = {}) => {
    const next = new URLSearchParams(sp);
    for (const [k, v] of Object.entries(patch)) { if (v === "" || v === undefined || v === defaults[k]) next.delete(k); else next.set(k, String(v)); }
    if (resetPage && !("page" in patch)) next.delete("page");
    if (next.toString() === sp.toString()) return;
    const key = Object.keys(patch).join(",");
    const replace = !!opts.typing && typedKey.current === key;
    typedKey.current = opts.typing ? key : null;
    ownUrl.current = next.toString();
    setSp(next, { replace });
  }, [sp, setSp, defaults]);
  // a Back/Forward step (any URL change not made by `set`) ends the current typing run
  useEffect(() => { if (sp.toString() !== ownUrl.current) typedKey.current = null; }, [sp]);
  return [state, set] as const;
}

/** The value, once it has stopped changing for `ms` milliseconds (for search-as-you-type queries). */
export function useDebounced<V>(value: V, ms = 300): V {
  const [v, setV] = useState(value);
  useEffect(() => { const t = setTimeout(() => setV(value), ms); return () => clearTimeout(t); }, [value, ms]);
  return v;
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Row = any;
export type Column<T = Row> = { key: string; header: ReactNode; render?: (row: T) => ReactNode; sortable?: boolean; className?: string; hideOnMobile?: boolean };

export function DataTable<T = Row>({ columns, rows, loading, error, onRetry, sort, onSort, rowKey, empty, onRowClick, selectable, selected, onSelect }: {
  columns: Column<Row>[]; rows: T[] | undefined; loading?: boolean; error?: unknown; onRetry?: () => void; sort?: string; onSort?: (s: string) => void;
  rowKey: (r: T) => string | number; empty?: ReactNode; onRowClick?: (r: T) => void; selectable?: boolean; selected?: Set<string | number>; onSelect?: (s: Set<string | number>) => void;
}) {
  if (error) return <ErrorState error={error} onRetry={onRetry} />;
  if (loading && !rows) return <SkeletonRows />;
  if (!rows?.length) return <>{empty ?? <EmptyState title="Nothing here yet" body="No records match the current filters." />}</>;
  const allSel = selectable && rows.every((r) => selected?.has(rowKey(r)));
  return (
    <div className="scrollbar-thin overflow-x-auto">
      <table className="w-full min-w-[640px] text-left text-sm">
        <thead className="bg-ink-50/80 text-xs uppercase tracking-wide text-ink-500">
          <tr>
            {selectable && <th className="w-10 px-4 py-3"><input type="checkbox" aria-label="Select all" checked={!!allSel}
              onChange={(e) => onSelect?.(new Set(e.target.checked ? rows.map(rowKey) : []))} /></th>}
            {columns.map((c) => {
              const active = sort?.replace("-", "") === c.key;
              return (
                <th key={c.key} scope="col" className={cx("px-4 py-3 font-semibold", c.hideOnMobile && "hidden md:table-cell", c.className)}
                  aria-sort={active ? (sort?.startsWith("-") ? "descending" : "ascending") : undefined}>
                  {c.sortable && onSort ? (
                    <button className="inline-flex items-center gap-1 hover:text-ink-900" onClick={() => onSort(active && !sort?.startsWith("-") ? `-${c.key}` : c.key)}>
                      {c.header}{active && (sort?.startsWith("-") ? <ArrowDown className="h-3 w-3" /> : <ArrowUp className="h-3 w-3" />)}
                    </button>
                  ) : c.header}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody className={cx("divide-y divide-ink-100", loading && "opacity-60")}>
          {rows.map((r) => {
            const k = rowKey(r);
            return (
              <tr key={k} className={cx("transition hover:bg-royal-50/40", onRowClick && "cursor-pointer")} onClick={() => onRowClick?.(r)}>
                {selectable && <td className="px-4 py-3" onClick={(e) => e.stopPropagation()}><input type="checkbox" aria-label="Select row" checked={!!selected?.has(k)}
                  onChange={(e) => { const s = new Set(selected); if (e.target.checked) s.add(k); else s.delete(k); onSelect?.(s); }} /></td>}
                {columns.map((c) => <td key={c.key} className={cx("px-4 py-3 align-top", c.hideOnMobile && "hidden md:table-cell", c.className)}>{c.render ? c.render(r) : String((r as Record<string, unknown>)[c.key] ?? "—")}</td>)}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function Pagination({ page, pages, total, pageSize, onPage, onPageSize }: { page: number; pages: number; total: number; pageSize: number; onPage: (p: number) => void; onPageSize?: (n: number) => void }) {
  if (!total) return null;
  const from = (page - 1) * pageSize + 1;
  const to = Math.min(total, page * pageSize);
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-ink-100 px-4 py-3 text-sm text-ink-600">
      <span>Showing <b>{from.toLocaleString("en-IN")}–{to.toLocaleString("en-IN")}</b> of <b>{total.toLocaleString("en-IN")}</b></span>
      <div className="flex items-center gap-2">
        {onPageSize && (
          <label className="flex items-center gap-2"><span className="sr-only sm:not-sr-only">Rows</span>
            <select className="rounded-lg border border-ink-200 bg-white px-2 py-1" value={pageSize} onChange={(e) => onPageSize(Number(e.target.value))}>
              {[10, 20, 50, 100].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
        )}
        <button className="rounded-lg border border-ink-200 bg-white p-1.5 disabled:opacity-40" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label="Previous page"><ChevronLeft className="h-4 w-4" /></button>
        <span className="tabular-nums">{page} / {Math.max(1, pages)}</span>
        <button className="rounded-lg border border-ink-200 bg-white p-1.5 disabled:opacity-40" disabled={page >= pages} onClick={() => onPage(page + 1)} aria-label="Next page"><ChevronRight className="h-4 w-4" /></button>
      </div>
    </div>
  );
}
