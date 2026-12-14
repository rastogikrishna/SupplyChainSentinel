import React from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { AlertTriangle, Loader2, RefreshCw } from 'lucide-react';

export type AnalyticsType = 'Descriptive' | 'Diagnostic' | 'Predictive' | 'Prescriptive';

export type DataKind = 'REAL' | 'DEMO' | 'UPLOAD' | 'ASSUMED' | 'RULE';
const kindStyle: Record<DataKind, { cls: string; dot: string; text: string; tip: string }> = {
  REAL: { cls: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30', dot: 'bg-emerald-400', text: 'REAL DATA', tip: 'Real public dataset' },
  ASSUMED: { cls: 'bg-sky-500/10 text-sky-300 border-sky-500/30', dot: 'bg-sky-300', text: 'REAL + ASSUMPTION', tip: 'Real data combined with a stated assumption (e.g. stock level)' },
  UPLOAD: { cls: 'bg-neutral-700/30 text-neutral-300 border-neutral-600', dot: 'bg-neutral-300', text: 'YOUR UPLOAD', tip: 'Uploaded CSV dataset' },
  DEMO: { cls: 'bg-amber-500/10 text-amber-400 border-amber-500/30', dot: 'bg-amber-400', text: 'DEMO DATA', tip: 'Synthetic demo data' },
  RULE: { cls: 'bg-neutral-800 text-neutral-300 border-neutral-600', dot: 'bg-neutral-400', text: 'RULE', tip: 'Fixed, documented business rule' },
};

/** Shows clearly what kind of data a card is built on. */
export const DataBadge: React.FC<{ kind: DataKind; text?: string }> = ({ kind, text }) => {
  const k = kindStyle[kind];
  return (
    <span title={k.tip}
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded border text-[10px] font-mono font-bold tracking-wider uppercase ${k.cls}`}>
      <span className={`w-1.5 h-1.5 rounded-full ${k.dot}`} />
      {text ?? k.text}
    </span>
  );
};

const typeStyle: Record<AnalyticsType, string> = {
  Descriptive: 'text-sky-300 border-sky-500/30 bg-sky-500/10',
  Diagnostic: 'text-violet-300 border-violet-500/30 bg-violet-500/10',
  Predictive: 'text-red-300 border-red-500/30 bg-red-500/10',
  Prescriptive: 'text-amber-300 border-amber-500/30 bg-amber-500/10',
};

export const TypeTag: React.FC<{ type: AnalyticsType }> = ({ type }) => (
  <span className={`px-2 py-0.5 rounded border text-[10px] font-mono font-bold uppercase tracking-wider ${typeStyle[type]}`}>
    {type}
  </span>
);

/** Rules vs machine learning, shown on every suggestion. */
export const SourceTag: React.FC<{ source: string }> = ({ source }) => {
  const ml = source.toUpperCase().includes('ML');
  return (
    <span
      className={`px-2 py-0.5 rounded border text-[10px] font-mono font-bold uppercase tracking-wider ${
        ml ? 'text-red-300 border-red-500/30 bg-red-500/10' : 'text-neutral-300 border-neutral-600 bg-neutral-800'
      }`}
      title={ml ? 'Estimated by the machine-learning model' : 'Simple fixed business rule (not machine learning)'}
    >
      {ml ? 'ML MODEL' : 'RULE'}
    </span>
  );
};

export const Kpi: React.FC<{
  label: string; value: string; hint?: string; tone?: 'normal' | 'bad' | 'warn' | 'good';
}> = ({ label, value, hint, tone = 'normal' }) => {
  const color = { normal: 'text-white', bad: 'text-red-400', warn: 'text-amber-400', good: 'text-emerald-400' }[tone];
  return (
    <div className="p-4 rounded-xl bg-black border border-neutral-800">
      <div className="text-[10px] text-neutral-400 uppercase tracking-wider font-mono">{label}</div>
      <div className={`text-3xl font-black mt-1 font-mono ${color}`}>{value}</div>
      {hint && <div className="text-[11px] text-neutral-400 mt-1 font-sans leading-snug">{hint}</div>}
    </div>
  );
};

export const Card: React.FC<{
  title: string; types?: AnalyticsType[]; badge?: React.ReactNode; note?: string; children: React.ReactNode; className?: string;
}> = ({ title, types, badge, note, children, className = '' }) => (
  <div className={`p-5 rounded-2xl bg-neutral-950 border border-neutral-800 ${className}`}>
    <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
      <h3 className="text-sm font-mono font-bold text-white uppercase tracking-wide">{title}</h3>
      <div className="flex items-center gap-1.5 flex-wrap">
        {types?.map((t) => <TypeTag key={t} type={t} />)}
        {badge}
      </div>
    </div>
    {note && <p className="text-xs text-neutral-400 mb-4 font-sans leading-relaxed">{note}</p>}
    {!note && <div className="mb-3" />}
    {children}
  </div>
);

export const Explain: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div className="p-3.5 rounded-xl bg-neutral-900/60 border border-neutral-800 text-xs text-neutral-300 font-sans leading-relaxed">
    {children}
  </div>
);

export const LoadState: React.FC<{ loading: boolean; error: string | null; onRetry: () => void }> = ({ loading, error, onRetry }) => {
  if (loading) {
    return (
      <div className="py-16 flex items-center justify-center gap-3 text-neutral-400 font-mono text-xs">
        <Loader2 className="w-4 h-4 animate-spin" /> Loading...
      </div>
    );
  }
  if (error) {
    return (
      <div className="p-6 rounded-2xl border border-red-500/30 bg-red-500/5 font-mono">
        <div className="flex items-center gap-2 text-red-400 text-sm font-bold mb-2">
          <AlertTriangle className="w-4 h-4" /> Could not load data
        </div>
        <p className="text-xs text-neutral-300 font-sans mb-3">{error}</p>
        <p className="text-[11px] text-neutral-400 font-sans mb-3">
          Is the backend running? Start it with <span className="text-white font-mono">run_backend.bat</span> and make sure MySQL is running.
          If a module says its data is missing, see <span className="text-white font-mono">README.md</span>.
        </p>
        <button onClick={onRetry} className="px-3 py-1.5 rounded bg-white text-black text-xs font-bold uppercase flex items-center gap-2 cursor-pointer">
          <RefreshCw className="w-3 h-3" /> Try again
        </button>
      </div>
    );
  }
  return null;
};

export const Select: React.FC<{
  label: string; value: string; options: string[]; onChange: (v: string) => void;
}> = ({ label, value, options, onChange }) => (
  <label className="flex flex-col gap-1 text-[10px] font-mono text-neutral-400 uppercase tracking-wider">
    {label}
    <select
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="bg-neutral-900 border border-neutral-700 rounded px-2.5 py-1.5 text-xs text-white normal-case tracking-normal focus:outline-none focus:border-white cursor-pointer"
    >
      <option value="All">All</option>
      {options.map((o) => <option key={o} value={o}>{o}</option>)}
    </select>
  </label>
);

export const StatusPill: React.FC<{ status: string }> = ({ status }) => {
  const s = status.toLowerCase();
  const cls =
    s === 'critical' || s === 'high'
      ? 'bg-red-500/20 text-red-400 border-red-500/30'
      : s === 'reorder' || s === 'medium'
      ? 'bg-amber-500/20 text-amber-400 border-amber-500/30'
      : s === 'not available' || s === 'unknown' || s === '—'
      ? 'bg-neutral-800 text-neutral-400 border-neutral-700'
      : 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30';
  return <span className={`px-2 py-0.5 rounded border text-[10px] font-mono font-bold uppercase ${cls}`}>{status}</span>;
};

export const Fade: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const reduce = useReducedMotion();
  return (
    <motion.div initial={reduce ? false : { opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35 }}>
      {children}
    </motion.div>
  );
};

export const UnavailableBanner: React.FC<{
  title: string;
  reason?: string;
  columnsNeeded?: string;
}> = ({ title, reason, columnsNeeded }) => (
  <div className="p-6 rounded-2xl border border-amber-500/30 bg-amber-500/5 font-mono space-y-2">
    <div className="flex items-center gap-2 text-amber-400 text-sm font-bold">
      <AlertTriangle className="w-4 h-4" /> {title}
    </div>
    <p className="text-xs text-neutral-300 font-sans leading-relaxed">
      {reason ?? 'This analytics section is unavailable for the selected dataset because required fields are missing.'}
    </p>
    {columnsNeeded && (
      <div className="text-[11px] text-neutral-400 font-mono bg-neutral-900/80 p-2.5 rounded border border-neutral-800">
        Expected columns: <span className="text-amber-300">{columnsNeeded}</span>
      </div>
    )}
  </div>
);
