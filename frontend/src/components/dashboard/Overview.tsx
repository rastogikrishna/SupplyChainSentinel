import React from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { ArrowRight, Boxes, Bot, Brain, ClipboardCheck, Database, Factory, MousePointerClick, Truck } from 'lucide-react';
import { useApi, num } from '../../lib/api';
import { Card, DataBadge, Explain, Fade, LoadState, TypeTag } from './ui';
import { Columns, LineTrend } from './viz';
import type { OverviewV3, SystemStatus } from './types';

const STEPS = [
  { tab: 'overview', icon: Database, title: 'Real data', text: '3 public datasets, kept separate' },
  { tab: 'lab', icon: Brain, title: 'Predict', text: '6 models compared fairly' },
  { tab: 'lab', icon: Brain, title: 'Explain', text: 'SHAP + calibrated probabilities' },
  { tab: 'assistant', icon: Bot, title: 'Evidence', text: 'Ask questions, get sources' },
  { tab: 'decisions', icon: ClipboardCheck, title: 'Decide', text: 'People accept, reject or modify' },
];

const Pill: React.FC<{ ok: boolean; text: string }> = ({ ok, text }) => (
  <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded border text-[10px] font-mono uppercase ${ok ? 'border-emerald-500/30 text-emerald-300' : 'border-amber-500/30 text-amber-300'}`}>
    <span className={`w-1.5 h-1.5 rounded-full ${ok ? 'bg-emerald-400' : 'bg-amber-400'}`} />{text}
  </span>
);

export const Overview: React.FC<{ onNavigate: (tab: string) => void; simple?: boolean }> = ({ onNavigate, simple = false }) => {
  const reduce = useReducedMotion();
  const r = useApi<OverviewV3>('/overview');
  const st = useApi<SystemStatus>('/system/status');
  const d = r.data;
  if (!d) return <LoadState loading={r.loading} error={r.error} onRetry={r.reload} />;
  const modules = [
    { tab: 'shipments', icon: Truck, name: 'Shipments', ds: 'DataCo (real)', ok: true,
      lines: [`${num(d.shipments.total_orders)} orders`, `${d.shipments.late_rate_pct}% late`, `${d.model.name}: ROC-AUC ${d.model.test_roc_auc}`] },
    { tab: 'inventory', icon: Boxes, name: 'Inventory', ds: 'M5 Walmart (real sales, stock assumed)', ok: d.inventory.is_available,
      lines: d.inventory.is_available ? [`${num(d.inventory.items)} items`, `${d.inventory.critical} critical · ${d.inventory.reorder} reorder`] : ['Data not installed yet', 'Click for the 3-step guide'] },
    { tab: 'suppliers', icon: Factory, name: 'Suppliers', ds: 'Olist marketplace sellers (real)', ok: d.suppliers.is_available,
      lines: d.suppliers.is_available ? [`${num(d.suppliers.lines)} seller shipments`, `${d.suppliers.late_rate_pct}% shipped late · ${d.suppliers.high_risk_vendors} high-risk sellers`] : ['Data not installed yet', 'Click for the 3-step guide'] },
  ];
  return (
    <Fade>
      <div className="space-y-6">
        {simple && (
          <div className="p-5 rounded-2xl border border-emerald-500/30 bg-emerald-500/5">
            <div className="flex items-center gap-2 text-emerald-300 font-mono text-xs font-bold uppercase tracking-wider mb-3"><MousePointerClick className="w-4 h-4" /> How to use this dashboard (3 steps)</div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-sm">
              {[
                ['1. See what needs attention', 'Open Alerts & What-If. Red cards are the most urgent orders, products and sellers.', 'alerts'],
                ['2. Click a card to see WHY', 'A panel shows the risk %, the reasons behind it and how sure the system is.', 'shipments'],
                ['3. Decide', 'Accept, change or reject the suggested action. Your choice is saved with a reason.', 'alerts'],
              ].map(([h, t, tab]) => (
                <button key={h} onClick={() => onNavigate(tab)} className="text-left p-3 rounded-xl bg-black border border-neutral-800 hover:border-emerald-500/60 cursor-pointer">
                  <div className="font-bold text-white">{h}</div><div className="text-xs text-neutral-400 mt-1">{t}</div>
                </button>
              ))}
            </div>
            <p className="mt-3 text-[11px] text-neutral-400">Colours: <span className="text-red-400">red = high risk</span>, <span className="text-amber-400">amber = watch</span>, <span className="text-emerald-400">green = fine</span>. Need the model evaluation details? Switch to <b>Expert view</b> (top right of the tab bar).</p>
          </div>
        )}
        <Explain>
          <b>Start here.</b> SupplyChain Sentinel follows one traceable path: <b>real data → prediction → explanation → evidence → human decision</b>.
          Click any step or module to jump to it. Every card shows which dataset it uses.
        </Explain>
        {st.data && (
          <div className="flex flex-wrap gap-2">
            <Pill ok={st.data.database} text={st.data.database ? 'Database connected' : 'Database offline'} />
            <Pill ok={st.data.shipment_model.ready} text={st.data.shipment_model.ready ? `Model: ${st.data.shipment_model.name}` : 'Model not trained'} />
            <Pill ok={st.data.inventory_m5.available} text={st.data.inventory_m5.available ? 'M5 ready' : 'M5 not installed'} />
            <Pill ok={st.data.suppliers.available} text={st.data.suppliers.available ? 'Olist ready' : 'Olist not installed'} />
            <Pill ok={true} text={st.data.assistant.llm.ready ? `Assistant: ${st.data.assistant.llm.provider}` : 'Assistant: offline mode'} />
          </div>
        )}
        <div className="grid grid-cols-1 md:grid-cols-5 gap-2">
          {STEPS.map((s, i) => (
            <motion.button key={s.title} onClick={() => onNavigate(s.tab)} initial={reduce ? false : { opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.08 }}
              whileHover={{ y: -3 }} className="relative p-4 rounded-xl border border-neutral-800 bg-neutral-950 hover:border-white text-left cursor-pointer group">
              <div className="flex items-center justify-between">
                <s.icon className="w-5 h-5 text-red-400" />
                <span className="text-[10px] font-mono text-neutral-500">0{i + 1}</span>
              </div>
              <div className="mt-3 text-sm font-mono font-black text-white uppercase">{s.title}</div>
              <div className="text-[11px] text-neutral-400">{s.text}</div>
              {i < STEPS.length - 1 && <ArrowRight className="hidden md:block absolute -right-3 top-1/2 -translate-y-1/2 w-4 h-4 text-neutral-600 z-10" />}
              {!reduce && <motion.span className="absolute left-0 bottom-0 h-0.5 bg-red-500" initial={{ width: 0 }} animate={{ width: ['0%', '100%', '0%'] }} transition={{ duration: 5, repeat: Infinity, delay: i * 1, repeatDelay: 0 }} />}
            </motion.button>
          ))}
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {modules.map((m, i) => (
            <motion.button key={m.name} onClick={() => onNavigate(m.tab)} initial={reduce ? false : { opacity: 0, scale: 0.98 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: 0.3 + i * 0.08 }}
              whileHover={{ y: -3 }} className={`p-5 rounded-2xl border text-left cursor-pointer ${m.ok ? 'border-neutral-800 bg-black hover:border-neutral-500' : 'border-sky-500/30 bg-sky-500/5 hover:border-sky-400'}`}>
              <div className="flex items-center justify-between mb-3"><m.icon className="w-6 h-6 text-white" />{m.ok ? <DataBadge kind={m.tab === 'inventory' ? 'ASSUMED' : 'REAL'} /> : <span className="text-[10px] font-mono text-sky-300 uppercase">Setup needed</span>}</div>
              <div className="text-lg font-mono font-black text-white uppercase">{m.name}</div>
              <div className="text-[11px] text-neutral-400 mb-3">{m.ds}</div>
              {m.lines.map((l) => <div key={l} className="text-xs font-mono text-neutral-200">{l}</div>)}
            </motion.button>
          ))}
        </div>
        <Card title="Key findings (computed from the data)" types={['Descriptive', 'Predictive', 'Prescriptive']}>
          <div className="space-y-2.5">
            {d.findings.map((f, i) => (
              <motion.div key={i} initial={reduce ? false : { opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.1 * i }}
                className="flex flex-wrap items-start gap-2 p-3 rounded-xl bg-black border border-neutral-800">
                <TypeTag type={f.type} />
                <span className="flex-1 min-w-[14rem] text-sm text-neutral-200">{f.text}</span>
                <DataBadge kind={f.data_kind === 'REAL' ? (f.module === 'inventory' ? 'ASSUMED' : 'REAL') : 'RULE'} text={f.data_kind === 'REAL' ? undefined : 'GUIDANCE'} />
              </motion.div>
            ))}
          </div>
        </Card>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card title="Late rate by shipping mode" types={['Diagnostic']} badge={<DataBadge kind="REAL" text="REAL · DataCo" />} note="Every First Class order is late in this dataset - a pattern we flag as a possible dataset artefact.">
            <Columns unit="%" max={100} items={d.late_by_mode.map((x) => ({ label: x.shipping_mode.replace(' Class', ''), value: x.late_rate_pct, sub: `${num(x.orders)} orders`, color: x.late_rate_pct >= 80 ? '#ef4444' : x.late_rate_pct >= 50 ? '#f59e0b' : '#e5e5e5' }))} />
          </Card>
          <Card title="Late rate by month" types={['Descriptive']} badge={<DataBadge kind="REAL" text="REAL · DataCo" />}>
            <LineTrend points={d.late_by_month.map((x) => ({ label: x.month, value: x.late_rate_pct }))} min={0} max={100} />
          </Card>
        </div>
      </div>
    </Fade>
  );
};
