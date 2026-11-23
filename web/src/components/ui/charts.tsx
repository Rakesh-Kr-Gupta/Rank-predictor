/** Lightweight, dependency-free SVG charts (fast, accessible, theme-consistent). */
import { useId } from "react";

const PALETTE = ["#3742CF", "#F2A12A", "#12A07A", "#DC3D52", "#6E7BF6", "#8F6400", "#5B648F"];

type Series = { name: string; points: { x: number | string; y: number | null }[] };

export function LineChart({ series, height = 220, invertY = false, yLabel, formatY = (v: number) => v.toLocaleString("en-IN") }: {
  series: Series[]; height?: number; invertY?: boolean; yLabel?: string; formatY?: (v: number) => string;
}) {
  const gid = useId().replace(/:/g, "");
  const xs = Array.from(new Set(series.flatMap((s) => s.points.map((p) => p.x)))).sort((a, b) => (a > b ? 1 : -1));
  const ys = series.flatMap((s) => s.points.map((p) => p.y).filter((y): y is number => y != null));
  if (!xs.length || !ys.length) return <p className="py-8 text-center text-sm text-ink-500">No data to chart.</p>;
  const W = 640, H = height, P = { l: 56, r: 16, t: 16, b: 32 };
  let min = Math.min(...ys), max = Math.max(...ys);
  if (min === max) { min = min * 0.9; max = max * 1.1 || 1; }
  const pad = (max - min) * 0.08; min -= pad; max += pad;
  const x = (v: number | string) => P.l + (xs.length === 1 ? (W - P.l - P.r) / 2 : (xs.indexOf(v) / (xs.length - 1)) * (W - P.l - P.r));
  const y = (v: number) => { const t = (v - min) / (max - min); return invertY ? P.t + t * (H - P.t - P.b) : H - P.b - t * (H - P.t - P.b); };
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((t) => min + t * (max - min));
  return (
    <figure>
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label={`Line chart${yLabel ? ` of ${yLabel}` : ""}`}>
        <defs><linearGradient id={gid} x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#3742CF" stopOpacity=".18" /><stop offset="1" stopColor="#3742CF" stopOpacity="0" /></linearGradient></defs>
        {ticks.map((t, i) => (<g key={i}><line x1={P.l} x2={W - P.r} y1={y(t)} y2={y(t)} stroke="#EEF0F7" /><text x={P.l - 8} y={y(t) + 4} textAnchor="end" fontSize="11" fill="#8189AE">{formatY(Math.round(t))}</text></g>))}
        {xs.map((v) => <text key={String(v)} x={x(v)} y={H - 10} textAnchor="middle" fontSize="11" fill="#8189AE">{String(v)}</text>)}
        {series.map((s, si) => {
          const pts = s.points.filter((p) => p.y != null).sort((a, b) => (a.x > b.x ? 1 : -1));
          const d = pts.map((p, i) => `${i ? "L" : "M"}${x(p.x)},${y(p.y as number)}`).join(" ");
          const c = PALETTE[si % PALETTE.length];
          return (
            <g key={s.name}>
              {si === 0 && pts.length > 1 && <path d={`${d} L${x(pts[pts.length - 1].x)},${H - P.b} L${x(pts[0].x)},${H - P.b} Z`} fill={`url(#${gid})`} />}
              <path d={d} fill="none" stroke={c} strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />
              {pts.map((p) => <circle key={String(p.x)} cx={x(p.x)} cy={y(p.y as number)} r="4" fill="#fff" stroke={c} strokeWidth="2"><title>{`${s.name} ${p.x}: ${formatY(p.y as number)}`}</title></circle>)}
            </g>
          );
        })}
      </svg>
      {series.length > 1 && (
        <figcaption className="mt-2 flex flex-wrap gap-3 text-xs text-ink-600">
          {series.map((s, i) => <span key={s.name} className="inline-flex items-center gap-1.5"><span className="h-2 w-4 rounded-full" style={{ background: PALETTE[i % PALETTE.length] }} />{s.name}</span>)}
        </figcaption>
      )}
    </figure>
  );
}

export function BarChart({ data, height = 200, format = (v: number) => v.toLocaleString("en-IN") }: { data: { label: string; value: number }[]; height?: number; format?: (v: number) => string }) {
  if (!data.length) return <p className="py-8 text-center text-sm text-ink-500">No data to chart.</p>;
  const max = Math.max(...data.map((d) => d.value), 1);
  return (
    <div className="flex items-end gap-2" style={{ height }} role="img" aria-label="Bar chart">
      {data.map((d) => (
        <div key={d.label} className="flex h-full min-w-0 flex-1 flex-col items-center justify-end gap-1">
          <span className="text-[11px] font-semibold text-ink-600">{format(d.value)}</span>
          <div className="w-full rounded-t-lg bg-gradient-to-t from-royal-600 to-royal-400" style={{ height: `${Math.max(2, (d.value / max) * 85)}%` }} title={`${d.label}: ${format(d.value)}`} />
          <span className="w-full truncate text-center text-[11px] text-ink-500">{d.label}</span>
        </div>
      ))}
    </div>
  );
}

export function Meter({ value, label }: { value: number; label?: string }) {
  const v = Math.max(0, Math.min(100, value));
  return (
    <div>
      {label && <div className="mb-1 flex justify-between text-xs font-medium text-ink-600"><span>{label}</span><span>{Math.round(v)}%</span></div>}
      <div className="h-2.5 overflow-hidden rounded-full bg-ink-100" role="progressbar" aria-valuenow={Math.round(v)} aria-valuemin={0} aria-valuemax={100} aria-label={label}>
        <div className="h-full rounded-full bg-gradient-to-r from-royal-500 to-royal-700 transition-all" style={{ width: `${v}%` }} />
      </div>
    </div>
  );
}

export function RangeBar({ low, high, point, max }: { low: number; high: number; point: number; max: number }) {
  const s = (v: number) => `${Math.min(100, (Math.log10(Math.max(1, v)) / Math.log10(Math.max(10, max))) * 100)}%`;
  return (
    <div className="relative mt-6 h-3 rounded-full bg-ink-100" aria-hidden>
      <div className="absolute inset-y-0 rounded-full bg-gradient-to-r from-royal-300 to-royal-600" style={{ left: s(low), right: `calc(100% - ${s(high)})` }} />
      <div className="absolute -top-1.5 h-6 w-1.5 -translate-x-1/2 rounded-full bg-saffron-500 shadow" style={{ left: s(point) }} />
    </div>
  );
}
