import React, { useMemo, useState } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import type { Contribution } from './types';

// Colour per series. Shared by every chart so a model keeps its colour everywhere.
export const SERIES_COLORS: Record<string, string> = {
  'Dummy baseline': '#737373',
  'Business rule (shipping mode)': '#f59e0b',
  "Business rule (vendor's past late rate)": '#f59e0b',
  'Logistic Regression': '#38bdf8',
  'Random Forest': '#34d399',
  'Gradient Boosting': '#ef4444',
  XGBoost: '#a78bfa',
  'Seasonal naive (last week)': '#737373',
  '28-day moving average': '#f59e0b',
  'Gradient boosting (Poisson)': '#ef4444',
};
export const colorFor = (name: string, i = 0) =>
  SERIES_COLORS[name] ?? ['#e5e5e5', '#38bdf8', '#34d399', '#f472b6', '#a78bfa'][i % 5];

const f = (v: number, d = 2) => (Number.isFinite(v) ? v.toFixed(d) : '–');

export interface XYSeries { name: string; points: number[][]; color?: string; dashed?: boolean; width?: number }

/** Interactive line chart (0-1 axes by default). Hover shows values; legend toggles series. */
export const XYChart: React.FC<{
  series: XYSeries[]; xLabel: string; yLabel: string; height?: number;
  xDomain?: [number, number]; yDomain?: [number, number]; diagonal?: boolean; marker?: number | null;
  xFmt?: (v: number) => string; yFmt?: (v: number) => string;
}> = ({ series, xLabel, yLabel, height = 260, xDomain = [0, 1], yDomain = [0, 1], diagonal, marker, xFmt, yFmt }) => {
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [hoverX, setHoverX] = useState<number | null>(null);
  const W = 520, H = height, PL = 44, PR = 12, PT = 10, PB = 34;
  const x = (v: number) => PL + ((v - xDomain[0]) / (xDomain[1] - xDomain[0])) * (W - PL - PR);
  const y = (v: number) => PT + (1 - (v - yDomain[0]) / (yDomain[1] - yDomain[0])) * (H - PT - PB);
  const inv = (px: number) => xDomain[0] + ((px - PL) / (W - PL - PR)) * (xDomain[1] - xDomain[0]);
  const visible = series.filter((s) => !hidden.has(s.name));
  const ticks = [0, 0.25, 0.5, 0.75, 1];
  const nearest = (pts: number[][], xv: number) => pts.reduce((b, p) => (Math.abs(p[0] - xv) < Math.abs(b[0] - xv) ? p : b), pts[0]);
  const xf = xFmt ?? ((v: number) => f(v));
  const yf = yFmt ?? ((v: number) => f(v));
  return (
    <div>
      <div className="flex flex-wrap gap-2 mb-2">
        {series.map((s, i) => (
          <button key={s.name} onClick={() => setHidden((h) => { const n = new Set(h); if (n.has(s.name)) n.delete(s.name); else n.add(s.name); return n; })}
            className={`flex items-center gap-1.5 px-2 py-0.5 rounded border text-[10px] font-mono cursor-pointer transition-opacity ${hidden.has(s.name) ? 'opacity-40 border-neutral-800' : 'border-neutral-700'}`}
            title="Click to show / hide">
            <span className="w-3 h-0.5 rounded" style={{ background: s.color ?? colorFor(s.name, i) }} />
            <span className="text-neutral-200">{s.name}</span>
          </button>
        ))}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full select-none" role="img" aria-label={`${yLabel} against ${xLabel}`}
        onMouseMove={(e) => {
          const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect();
          const px = ((e.clientX - r.left) / r.width) * W;
          setHoverX(px >= PL && px <= W - PR ? inv(px) : null);
        }}
        onMouseLeave={() => setHoverX(null)}>
        {ticks.map((t) => {
          const xv = xDomain[0] + t * (xDomain[1] - xDomain[0]);
          const yv = yDomain[0] + t * (yDomain[1] - yDomain[0]);
          return (
            <g key={t}>
              <line x1={PL} x2={W - PR} y1={y(yv)} y2={y(yv)} stroke="#262626" strokeDasharray="3 3" />
              <text x={PL - 6} y={y(yv) + 3} textAnchor="end" fontSize="9" fill="#a3a3a3" fontFamily="monospace">{yf(yv)}</text>
              <text x={x(xv)} y={H - PB + 14} textAnchor="middle" fontSize="9" fill="#a3a3a3" fontFamily="monospace">{xf(xv)}</text>
            </g>
          );
        })}
        <text x={(PL + W - PR) / 2} y={H - 4} textAnchor="middle" fontSize="10" fill="#d4d4d4" fontFamily="monospace">{xLabel}</text>
        <text x={10} y={(PT + H - PB) / 2} textAnchor="middle" fontSize="10" fill="#d4d4d4" fontFamily="monospace" transform={`rotate(-90 10 ${(PT + H - PB) / 2})`}>{yLabel}</text>
        {diagonal && <line x1={x(xDomain[0])} y1={y(yDomain[0])} x2={x(xDomain[1])} y2={y(yDomain[1])} stroke="#525252" strokeDasharray="4 4" />}
        {visible.map((s) => {
          const i = series.indexOf(s);
          const d = s.points.map((p, k) => `${k ? 'L' : 'M'}${x(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`).join(' ');
          return (
            <motion.path key={s.name} d={d} fill="none" stroke={s.color ?? colorFor(s.name, i)} strokeWidth={s.width ?? 2}
              strokeDasharray={s.dashed ? '5 4' : undefined} initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 0.8 }} />
          );
        })}
        {marker !== undefined && marker !== null && (
          <line x1={x(marker)} x2={x(marker)} y1={PT} y2={H - PB} stroke="#ffffff" strokeWidth="1.5" strokeDasharray="2 3" />
        )}
        {hoverX !== null && (
          <g>
            <line x1={x(hoverX)} x2={x(hoverX)} y1={PT} y2={H - PB} stroke="#525252" />
            {visible.map((s) => {
              if (!s.points.length) return null;
              const p = nearest(s.points, hoverX);
              return <circle key={s.name} cx={x(p[0])} cy={y(p[1])} r="3.5" fill={s.color ?? colorFor(s.name, series.indexOf(s))} stroke="#000" />;
            })}
          </g>
        )}
      </svg>
      <div className="min-h-[18px] text-[10px] font-mono text-neutral-300 flex flex-wrap gap-x-3">
        {hoverX !== null && visible.map((s) => {
          if (!s.points.length) return null;
          const p = nearest(s.points, hoverX);
          return <span key={s.name}><span style={{ color: s.color ?? colorFor(s.name, series.indexOf(s)) }}>■</span> {s.name}: {xLabel} {xf(p[0])} → {yf(p[1])}</span>;
        })}
      </div>
    </div>
  );
};

/** Animated semicircle gauge for a probability. */
export const Gauge: React.FC<{ value: number; label?: string; bands?: { medium_min: number; high_min: number } }> = ({ value, label, bands }) => {
  const reduce = useReducedMotion();
  const v = Math.max(0, Math.min(1, value));
  const color = bands ? (v >= bands.high_min ? '#ef4444' : v >= bands.medium_min ? '#f59e0b' : '#34d399') : '#ef4444';
  const R = 70, C = Math.PI * R;
  return (
    <div className="flex flex-col items-center">
      <svg viewBox="0 0 180 104" className="w-44">
        <path d="M 20 95 A 70 70 0 0 1 160 95" fill="none" stroke="#262626" strokeWidth="14" strokeLinecap="round" />
        {bands && [bands.medium_min, bands.high_min].map((b) => {
          const a = Math.PI * (1 - b);
          return <line key={b} x1={90 + 58 * Math.cos(a)} y1={95 - 58 * Math.sin(a)} x2={90 + 82 * Math.cos(a)} y2={95 - 82 * Math.sin(a)} stroke="#525252" strokeWidth="1.5" />;
        })}
        <motion.path d="M 20 95 A 70 70 0 0 1 160 95" fill="none" stroke={color} strokeWidth="14" strokeLinecap="round"
          strokeDasharray={C} initial={reduce ? false : { strokeDashoffset: C }} animate={{ strokeDashoffset: C * (1 - v) }} transition={{ duration: 0.9, ease: 'easeOut' }} />
        <text x="90" y="82" textAnchor="middle" fontSize="26" fontWeight="900" fill="#fff" fontFamily="monospace">{Math.round(v * 100)}%</text>
      </svg>
      {label && <div className="text-[10px] font-mono uppercase tracking-wider text-neutral-400 -mt-1">{label}</div>}
    </div>
  );
};

/** SHAP waterfall: base value -> each contribution -> prediction. */
export const ShapWaterfall: React.FC<{ base: number; prediction: number; contributions: Contribution[]; max?: number }> = ({ base, prediction, contributions, max = 8 }) => {
  const reduce = useReducedMotion();
  const shown = contributions.slice(0, max);
  const rest = contributions.slice(max).reduce((a, c) => a + c.contribution, 0);
  const rows = [...shown.map((c) => ({ label: `${c.label} = ${c.value}`, v: c.contribution })), ...(contributions.length > max ? [{ label: `${contributions.length - max} other inputs`, v: rest }] : [])];
  let cum = base;
  const steps = rows.map((r) => { const s = cum; cum += r.v; return { ...r, start: s, end: cum }; });
  const lo = Math.min(base, prediction, ...steps.map((s) => Math.min(s.start, s.end)));
  const hi = Math.max(base, prediction, ...steps.map((s) => Math.max(s.start, s.end)));
  const pad = (hi - lo) * 0.08 || 0.05;
  const L = Math.max(0, lo - pad), Hh = Math.min(1, hi + pad);
  const px = (v: number) => ((v - L) / (Hh - L)) * 100;
  return (
    <div className="space-y-1.5 font-mono text-[11px]">
      <div className="flex items-center gap-2 text-neutral-400"><span className="w-44 shrink-0 truncate">Average order (base)</span>
        <div className="flex-1 relative h-4"><div className="absolute top-0 bottom-0 w-0.5 bg-neutral-400" style={{ left: `${px(base)}%` }} /></div>
        <span className="w-14 text-right">{Math.round(base * 100)}%</span></div>
      {steps.map((s, i) => {
        const up = s.v >= 0;
        const left = px(Math.min(s.start, s.end));
        const width = Math.max(Math.abs(px(s.end) - px(s.start)), 0.6);
        return (
          <div key={i} className="flex items-center gap-2" title={`${s.label}: ${up ? '+' : ''}${(s.v * 100).toFixed(1)} percentage points`}>
            <span className="w-44 shrink-0 truncate text-neutral-200">{s.label}</span>
            <div className="flex-1 relative h-4 bg-neutral-900/60 rounded">
              <motion.div className={`absolute top-0.5 bottom-0.5 rounded ${up ? 'bg-red-500' : 'bg-emerald-500'}`}
                style={{ left: `${left}%` }} initial={reduce ? false : { width: 0 }} animate={{ width: `${width}%` }} transition={{ duration: 0.5, delay: i * 0.05 }} />
            </div>
            <span className={`w-14 text-right font-bold ${up ? 'text-red-400' : 'text-emerald-400'}`}>{up ? '+' : ''}{(s.v * 100).toFixed(1)}</span>
          </div>
        );
      })}
      <div className="flex items-center gap-2 text-white font-bold"><span className="w-44 shrink-0">This order</span>
        <div className="flex-1 relative h-4"><div className="absolute top-0 bottom-0 w-1 bg-white rounded" style={{ left: `${px(prediction)}%` }} /></div>
        <span className="w-14 text-right">{Math.round(prediction * 100)}%</span></div>
      <div className="text-[10px] text-neutral-500 pt-1">Bars in percentage points. Red pushes risk up, green pulls it down. Contributions, not causes.</div>
    </div>
  );
};

/** Beeswarm-style SHAP summary: one row per input, a dot per order, colour = input value (low blue → high red). */
export const Beeswarm: React.FC<{ data: Record<string, { shap: number; value: string | number; norm: number }[]>; labels: Record<string, string> }> = ({ data, labels }) => {
  const feats = Object.keys(data);
  const all = feats.flatMap((k) => data[k].map((p) => p.shap));
  const m = Math.max(...all.map(Math.abs), 0.01);
  const W = 520, RH = 34, PL = 150, PR = 10;
  const x = (v: number) => PL + ((v + m) / (2 * m)) * (W - PL - PR);
  const col = (n: number) => `hsl(${220 - 220 * n}, 80%, 58%)`;
  const [tip, setTip] = useState<string | null>(null);
  const jitter = useMemo(() => feats.map((k) => data[k].map((_, i) => ((i * 7919) % 97) / 97 - 0.5)), [data, feats]);
  return (
    <div>
      <svg viewBox={`0 0 ${W} ${feats.length * RH + 24}`} className="w-full">
        <line x1={x(0)} x2={x(0)} y1={0} y2={feats.length * RH} stroke="#525252" />
        {feats.map((k, r) => (
          <g key={k}>
            <text x={PL - 8} y={r * RH + RH / 2 + 3} textAnchor="end" fontSize="10" fill="#e5e5e5" fontFamily="monospace">{labels[k] ?? k}</text>
            {data[k].map((p, i) => (
              <circle key={i} cx={x(p.shap)} cy={r * RH + RH / 2 + jitter[r][i] * (RH - 10)} r="2.6" fill={col(p.norm)} opacity="0.8"
                onMouseEnter={() => setTip(`${labels[k] ?? k} = ${p.value} → ${p.shap >= 0 ? '+' : ''}${(p.shap * 100).toFixed(1)} pts`)} onMouseLeave={() => setTip(null)} />
            ))}
          </g>
        ))}
        <text x={x(-m)} y={feats.length * RH + 16} fontSize="9" fill="#a3a3a3" fontFamily="monospace">lowers risk</text>
        <text x={x(m)} y={feats.length * RH + 16} textAnchor="end" fontSize="9" fill="#a3a3a3" fontFamily="monospace">raises risk</text>
      </svg>
      <div className="flex items-center justify-between text-[10px] font-mono text-neutral-400">
        <span>{tip ?? 'Hover a dot to see the order it belongs to.'}</span>
        <span className="flex items-center gap-1">value: low <span className="w-16 h-2 rounded" style={{ background: 'linear-gradient(90deg,hsl(220,80%,58%),hsl(0,80%,58%))' }} /> high</span>
      </div>
    </div>
  );
};

/** 2x2 confusion matrix with counts and plain-English labels. */
export const ConfusionMatrix: React.FC<{ c: { true_negative: number; false_positive: number; false_negative: number; true_positive: number } }> = ({ c }) => {
  const cells = [
    { k: 'Caught delay', v: c.true_positive, cls: 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300', hint: 'Predicted late · was late' },
    { k: 'Missed delay', v: c.false_negative, cls: 'bg-red-500/15 border-red-500/40 text-red-300', hint: 'Predicted on time · was late' },
    { k: 'False alarm', v: c.false_positive, cls: 'bg-amber-500/15 border-amber-500/40 text-amber-300', hint: 'Predicted late · was on time' },
    { k: 'Correct all-clear', v: c.true_negative, cls: 'bg-neutral-800/60 border-neutral-700 text-neutral-200', hint: 'Predicted on time · was on time' },
  ];
  return (
    <div className="grid grid-cols-2 gap-2 font-mono">
      {cells.map((x) => (
        <motion.div key={x.k} layout className={`p-3 rounded-lg border ${x.cls}`} title={x.hint}>
          <div className="text-[10px] uppercase tracking-wider opacity-80">{x.k}</div>
          <div className="text-2xl font-black">{x.v.toLocaleString('en-US')}</div>
          <div className="text-[10px] opacity-70">{x.hint}</div>
        </motion.div>
      ))}
    </div>
  );
};

/** Interval bar: shows a 95% interval relative to zero (e.g. AUC gain over the rule). */
export const IntervalBar: React.FC<{ lo: number; hi: number; mid: number; range?: number; unit?: string }> = ({ lo, hi, mid, range = 0.06, unit = '' }) => {
  const px = (v: number) => ((v + range) / (2 * range)) * 100;
  return (
    <div className="font-mono">
      <div className="relative h-10">
        <div className="absolute top-5 left-0 right-0 h-px bg-neutral-700" />
        <div className="absolute top-2 bottom-2 w-px bg-neutral-400" style={{ left: `${px(0)}%` }} />
        <motion.div className="absolute top-4 h-2 rounded bg-emerald-500/60" initial={{ width: 0 }} animate={{ width: `${px(hi) - px(lo)}%` }}
          style={{ left: `${px(lo)}%` }} transition={{ duration: 0.7 }} />
        <div className="absolute top-3 w-1 h-4 bg-white rounded" style={{ left: `${px(mid)}%` }} />
      </div>
      <div className="flex justify-between text-[10px] text-neutral-400">
        <span>{-range}{unit}</span><span>0 = no gain</span><span>+{range}{unit}</span>
      </div>
    </div>
  );
};

/** Forecast chart: recent history, real sales in the forecast window, and up to three forecasts. */
export const ForecastChart: React.FC<{
  history: { date: string; sales: number }[];
  forecast: { date: string; sales: number; f_snaive: number; f_ma28: number; f_gbm: number }[];
}> = ({ history, forecast }) => {
  const [show, setShow] = useState({ f_gbm: true, f_ma28: true, f_snaive: false, sales: true });
  const [hover, setHover] = useState<number | null>(null);
  const all = [...history.map((h) => ({ date: h.date, hist: h.sales })), ...forecast.map((d) => ({ ...d }))];
  const W = 640, H = 220, PL = 34, PR = 8, PT = 10, PB = 24;
  const vals = all.flatMap((d) => Object.entries(d).filter(([k]) => k !== 'date' && k !== 'day').map(([, v]) => Number(v))).filter(Number.isFinite);
  const hi = Math.max(...vals, 1);
  const x = (i: number) => PL + (i / Math.max(all.length - 1, 1)) * (W - PL - PR);
  const y = (v: number) => PT + (1 - v / hi) * (H - PT - PB);
  const n0 = history.length;
  const line = (key: string, off: number, arr: Record<string, number | string>[]) =>
    arr.map((d, i) => `${i ? 'L' : 'M'}${x(i + off).toFixed(1)},${y(Number(d[key])).toFixed(1)}`).join(' ');
  const keys: { k: keyof typeof show; name: string; color: string; dashed?: boolean }[] = [
    { k: 'sales', name: 'Real sales (forecast window)', color: '#e5e5e5' },
    { k: 'f_gbm', name: 'Gradient boosting', color: '#ef4444' },
    { k: 'f_ma28', name: '28-day average', color: '#f59e0b', dashed: true },
    { k: 'f_snaive', name: 'Seasonal naive', color: '#737373', dashed: true },
  ];
  const hv = hover !== null ? all[hover] as Record<string, number | string> : null;
  return (
    <div>
      <div className="flex flex-wrap gap-2 mb-2">
        <span className="flex items-center gap-1.5 text-[10px] font-mono text-neutral-400"><span className="w-3 h-0.5 bg-sky-400" />History</span>
        {keys.map((s) => (
          <button key={s.k} onClick={() => setShow((o) => ({ ...o, [s.k]: !o[s.k] }))}
            className={`flex items-center gap-1.5 px-2 py-0.5 rounded border text-[10px] font-mono cursor-pointer ${show[s.k] ? 'border-neutral-700' : 'opacity-40 border-neutral-800'}`}>
            <span className="w-3 h-0.5" style={{ background: s.color }} />{s.name}
          </button>
        ))}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full"
        onMouseMove={(e) => { const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect(); const px = ((e.clientX - r.left) / r.width) * W; const i = Math.round(((px - PL) / (W - PL - PR)) * (all.length - 1)); setHover(i >= 0 && i < all.length ? i : null); }}
        onMouseLeave={() => setHover(null)}>
        {[0, 0.5, 1].map((t) => (
          <g key={t}><line x1={PL} x2={W - PR} y1={y(hi * t)} y2={y(hi * t)} stroke="#262626" strokeDasharray="3 3" />
            <text x={PL - 5} y={y(hi * t) + 3} textAnchor="end" fontSize="9" fill="#a3a3a3" fontFamily="monospace">{Math.round(hi * t)}</text></g>
        ))}
        <rect x={x(n0)} y={PT} width={W - PR - x(n0)} height={H - PT - PB} fill="#ffffff" opacity="0.03" />
        <text x={x(n0) + 4} y={PT + 10} fontSize="9" fill="#a3a3a3" fontFamily="monospace">forecast window →</text>
        <path d={line('hist', 0, history.map((h) => ({ hist: h.sales })))} fill="none" stroke="#38bdf8" strokeWidth="1.5" />
        {keys.filter((s) => show[s.k]).map((s) => (
          <motion.path key={s.k} d={line(s.k, n0, forecast as unknown as Record<string, number>[])} fill="none" stroke={s.color} strokeWidth="2"
            strokeDasharray={s.dashed ? '4 3' : undefined} initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 0.7 }} />
        ))}
        {[0, n0, all.length - 1].map((i) => (
          <text key={i} x={x(i)} y={H - 6} textAnchor="middle" fontSize="9" fill="#a3a3a3" fontFamily="monospace">{all[i]?.date}</text>
        ))}
        {hover !== null && <line x1={x(hover)} x2={x(hover)} y1={PT} y2={H - PB} stroke="#525252" />}
      </svg>
      <div className="min-h-[16px] text-[10px] font-mono text-neutral-300">
        {hv && (<span>{String(hv.date)}: {hv.hist !== undefined ? `sales ${hv.hist}` : `real ${hv.sales} · GBM ${Number(hv.f_gbm).toFixed(1)} · MA ${Number(hv.f_ma28).toFixed(1)} · naive ${Number(hv.f_snaive).toFixed(1)}`}</span>)}
      </div>
    </div>
  );
};

/** Tiny bar chart for monthly values. */
export const MiniBars: React.FC<{ items: { label: string; value: number; color?: string }[]; max?: number; fmt?: (v: number) => string }> = ({ items, max, fmt }) => {
  const top = max ?? Math.max(...items.map((i) => i.value), 0.0001);
  return (
    <div className="flex items-end gap-1.5 h-28">
      {items.map((i) => (
        <div key={i.label} className="flex-1 flex flex-col items-center justify-end h-full min-w-0" title={`${i.label}: ${fmt ? fmt(i.value) : i.value}`}>
          <div className="text-[9px] font-mono text-neutral-300 mb-0.5">{fmt ? fmt(i.value) : i.value}</div>
          <motion.div className="w-full rounded-t" style={{ background: i.color ?? '#e5e5e5' }} initial={{ height: 0 }} animate={{ height: `${Math.max((i.value / top) * 100, 2)}%` }} transition={{ duration: 0.5 }} />
          <div className="text-[9px] font-mono text-neutral-500 mt-1 truncate w-full text-center">{i.label}</div>
        </div>
      ))}
    </div>
  );
};

// Simple charts (merged from charts.tsx).
const fmtNum = (n: number, d = 1) => n.toLocaleString('en-US', { maximumFractionDigits: d });

export interface BarItem { label: string; value: number; sub?: string; color?: string }

/** Horizontal bars. Good for comparing categories (suppliers, modes, markets). */
export const HBar: React.FC<{ items: BarItem[]; max?: number; unit?: string; digits?: number }> = ({ items, max, unit = '', digits = 1 }) => {
  const reduce = useReducedMotion();
  const top = max ?? Math.max(...items.map((i) => i.value), 1);
  return (
    <div className="space-y-2.5">
      {items.map((i) => (
        <div key={i.label}>
          <div className="flex items-baseline justify-between text-xs font-mono mb-1">
            <span className="text-neutral-200">{i.label}{i.sub && <span className="text-neutral-500 ml-2 text-[10px]">{i.sub}</span>}</span>
            <span className="text-white font-bold">{fmtNum(i.value, digits)}{unit}</span>
          </div>
          <div className="h-2.5 rounded bg-neutral-900 overflow-hidden">
            <motion.div
              className="h-full rounded"
              style={{ background: i.color ?? '#e5e5e5' }}
              initial={reduce ? false : { width: 0 }}
              animate={{ width: `${Math.min((i.value / top) * 100, 100)}%` }}
              transition={{ duration: 0.6 }}
            />
          </div>
        </div>
      ))}
    </div>
  );
};

export interface StackSeries { key: string; label: string; color: string }

/** Horizontal stacked bars (e.g. Critical / Reorder / OK per supplier). */
export const StackedBars: React.FC<{
  rows: Record<string, string | number>[]; labelKey: string; series: StackSeries[];
}> = ({ rows, labelKey, series }) => {
  const total = (r: Record<string, string | number>) => series.reduce((a, s) => a + Number(r[s.key] ?? 0), 0);
  const top = Math.max(...rows.map(total), 1);
  return (
    <div>
      <div className="flex flex-wrap gap-3 mb-3 text-[10px] font-mono text-neutral-300">
        {series.map((s) => (
          <span key={s.key} className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-sm" style={{ background: s.color }} /> {s.label}
          </span>
        ))}
      </div>
      <div className="space-y-2.5">
        {rows.map((r) => (
          <div key={String(r[labelKey])} className="flex items-center gap-3 text-xs font-mono">
            <span className="w-24 shrink-0 text-neutral-200">{String(r[labelKey])}</span>
            <div className="flex-1 h-5 rounded bg-neutral-900 overflow-hidden flex" style={{ width: '100%' }}>
              {series.map((s) => {
                const v = Number(r[s.key] ?? 0);
                return v > 0 ? (
                  <div key={s.key} className="h-full flex items-center justify-center text-[10px] text-black font-bold"
                       style={{ width: `${(v / top) * 100}%`, background: s.color }} title={`${s.label}: ${v}`}>
                    {v}
                  </div>
                ) : null;
              })}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

/** Simple line chart for a trend over months. */
export const LineTrend: React.FC<{
  points: { label: string; value: number }[]; unit?: string; min?: number; max?: number; color?: string;
}> = ({ points, unit = '%', min, max, color = '#ef4444' }) => {
  if (points.length < 2) return <div className="text-xs text-neutral-500 font-mono">Not enough points to draw a trend.</div>;
  const W = 640, H = 180, PL = 36, PR = 8, PT = 10, PB = 22;
  const lo = min ?? Math.floor(Math.min(...points.map((p) => p.value)) / 5) * 5;
  const hi = max ?? Math.ceil(Math.max(...points.map((p) => p.value)) / 5) * 5;
  const x = (i: number) => PL + (i / (points.length - 1)) * (W - PL - PR);
  const y = (v: number) => PT + (1 - (v - lo) / Math.max(hi - lo, 1)) * (H - PT - PB);
  const path = points.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`).join(' ');
  const ticks = [lo, (lo + hi) / 2, hi];
  const every = Math.ceil(points.length / 8);
  return (
    <div className="overflow-x-auto">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full min-w-[420px]" role="img" aria-label="Trend line chart">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={PL} x2={W - PR} y1={y(t)} y2={y(t)} stroke="#262626" strokeDasharray="3 3" />
            <text x={PL - 6} y={y(t) + 3} textAnchor="end" fontSize="9" fill="#a3a3a3" fontFamily="monospace">{fmtNum(t, 0)}{unit}</text>
          </g>
        ))}
        <path d={path} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" />
        {points.map((p, i) => (
          <g key={p.label}>
            <circle cx={x(i)} cy={y(p.value)} r="2.5" fill={color}><title>{`${p.label}: ${fmtNum(p.value)}${unit}`}</title></circle>
            {i % every === 0 && (
              <text x={x(i)} y={H - 6} textAnchor="middle" fontSize="9" fill="#a3a3a3" fontFamily="monospace">{p.label}</text>
            )}
          </g>
        ))}
      </svg>
    </div>
  );
};

/** Column chart for a few groups. */
export const Columns: React.FC<{ items: BarItem[]; unit?: string; max?: number }> = ({ items, unit = '', max }) => {
  const reduce = useReducedMotion();
  const top = max ?? Math.max(...items.map((i) => i.value), 1);
  return (
    <div className="flex items-end gap-3 h-44">
      {items.map((i) => (
        <div key={i.label} className="flex-1 flex flex-col items-center justify-end h-full min-w-0">
          <div className="text-[11px] font-mono font-bold text-white mb-1">{fmtNum(i.value)}{unit}</div>
          <motion.div
            className="w-full rounded-t"
            style={{ background: i.color ?? '#e5e5e5' }}
            initial={reduce ? false : { height: 0 }}
            animate={{ height: `${Math.max((i.value / top) * 100, 2)}%` }}
            transition={{ duration: 0.6 }}
          />
          <div className="text-[10px] font-mono text-neutral-300 mt-1.5 text-center truncate w-full">{i.label}</div>
          {i.sub && <div className="text-[9px] font-mono text-neutral-500 text-center">{i.sub}</div>}
        </div>
      ))}
    </div>
  );
};
