import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { ChevronRight } from 'lucide-react';
import { apiPost, useApi, num, pct } from '../../lib/api';
import { Card, DataBadge, Explain, Fade, Kpi, LoadState, StatusPill } from './ui';
import { Drawer } from './Drawer';
import { DecisionPanel } from './DecisionPanel';
import { InstallGuide } from './InstallGuide';
import { ForecastChart, Gauge, HBar, StackedBars, colorFor } from './viz';
import type { InventoryV3, InvWhatIfV3, M5ItemDetail, Unavailable } from './types';

const ASSUMED = <DataBadge kind="ASSUMED" text="REAL SALES · STOCK ASSUMED" />;

export const ItemDrawer: React.FC<{ itemId: string | null; onClose: () => void }> = ({ itemId, onClose }) => {
  const r = useApi<M5ItemDetail>(itemId ? `/inventory/item/${encodeURIComponent(itemId)}` : null);
  const d = r.data && r.data.item.item_id === itemId ? r.data : null;
  return (
    <Drawer open={itemId !== null} onClose={onClose} title={itemId ?? ''} subtitle={d ? `${d.item.dept_id} · forecast ${d.item.forecast_daily} units/day` : 'Loading...'}>
      {!d ? <LoadState loading={r.loading} error={r.error} onRetry={r.reload} /> : (
        <>
          <div className="flex flex-wrap gap-2 items-center">{ASSUMED}<StatusPill status={d.item.status} /></div>
          {d.item.sales_stopped_flag && (
            <Explain><b className="text-violet-300">Sales stopped.</b> This item usually sells about {d.item.longrun_daily_sales} units a day, but sold only {d.item.recent_daily_sales} a day in the last 28 days.
              That often means it is <b>already out of stock</b> on the shelf - check the store first. (M5 has no stock records, so this cannot be confirmed.)</Explain>
          )}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-center">
            <Gauge value={d.item.shortage_probability} label="Chance of running short before a new order arrives" bands={{ medium_min: 0.2, high_min: 0.5 }} />
            <div className="grid grid-cols-2 gap-2">
              <Kpi label="Assumed stock" value={num(d.item.assumed_on_hand)} hint={`${d.assumptions.stock_cover_days} days of recent sales`} />
              <Kpi label="Days of cover" value={num(d.item.days_of_cover, 1)} tone={d.item.days_of_cover < d.assumptions.lead_time_days ? 'bad' : 'normal'} hint={`Lead time ${d.assumptions.lead_time_days} days`} />
              <Kpi label="Lead-time demand" value={num(d.item.lead_time_demand, 1)} hint={`± ${num(d.item.lead_time_sd, 1)} (forecast)`} />
              <Kpi label="Suggested order" value={num(d.item.suggested_order_qty)} tone="warn" />
            </div>
          </div>
          <Card title="Sales history and 28-day forecast" types={['Predictive']} note="Shaded area = forecast window. The real sales line lets you judge each forecast.">
            <ForecastChart history={d.history} forecast={d.forecast} />
          </Card>
          <Explain>
            Checked against what really sold: real demand in the lead time was <b>{num(d.item.actual_lead_time_demand, 1)}</b> units
            {d.item.realised_shortage_in_lead_time ? <span className="text-red-300"> - more than the assumed stock (a shortage under this assumption).</span> : <span className="text-emerald-300"> - within the assumed stock.</span>}
            {' '}M5 has no real stock records, so this is never a claim about a real Walmart stock-out.
          </Explain>
          <DecisionPanel entityType="inventory" entityId={d.item.item_id} recommendations={d.recommendations} decisions={d.decisions} riskProbability={d.item.shortage_probability} />
        </>
      )}
    </Drawer>
  );
};

export const InventoryWhatIfCard: React.FC<{ depts: string[]; defaults: { stock_cover_days: number; lead_time_days: number; service_level: number } }> = ({ depts, defaults }) => {
  const [cover, setCover] = useState(defaults.stock_cover_days);
  const [lead, setLead] = useState(defaults.lead_time_days);
  const [svc, setSvc] = useState(defaults.service_level);
  const [demand, setDemand] = useState(0);
  const [dept, setDept] = useState('All');
  const [res, setRes] = useState<InvWhatIfV3 | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => {
      setBusy(true);
      apiPost<InvWhatIfV3>('/whatif/inventory', { stock_cover_days: cover, lead_time_days: lead, service_level: svc, demand_change_pct: demand, dept: dept === 'All' ? null : dept })
        .then((r) => { setRes(r); setErr(null); }).catch((e: Error) => setErr(e.message)).finally(() => setBusy(false));
    }, 350);
    return () => clearTimeout(t);
  }, [cover, lead, svc, demand, dept]);
  const slider = (label: string, v: number, set: (n: number) => void, min: number, max: number, step: number, fmt: (n: number) => string) => (
    <label className="block"><span className="text-[10px] uppercase text-neutral-400">{label}: <b className="text-white">{fmt(v)}</b></span>
      <input type="range" min={min} max={max} step={step} value={v} onChange={(e) => set(Number(e.target.value))} className="w-full accent-sky-400" /></label>
  );
  return (
    <Card title="Stock-policy what-if (live)" types={['Prescriptive']} badge={ASSUMED}
      note="Change the ASSUMPTIONS and watch how many items become risky. Results update as you move the sliders.">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="space-y-3 font-mono">
          {slider('Assumed stock (days of cover)', cover, setCover, 1, 60, 1, (n) => `${n} d`)}
          {slider('Replenishment lead time', lead, setLead, 1, 28, 1, (n) => `${n} d`)}
          {slider('Service level', svc, setSvc, 0.5, 0.99, 0.01, (n) => `${Math.round(n * 100)}%`)}
          {slider('Demand change', demand, setDemand, -50, 150, 5, (n) => `${n > 0 ? '+' : ''}${n}%`)}
          <select value={dept} onChange={(e) => setDept(e.target.value)} className="w-full bg-neutral-900 border border-neutral-700 rounded px-2.5 py-1.5 text-xs text-white cursor-pointer">
            <option value="All">All departments</option>{depts.map((d) => <option key={d} value={d}>{d}</option>)}
          </select>
          <button onClick={() => { setCover(defaults.stock_cover_days); setLead(defaults.lead_time_days); setSvc(defaults.service_level); setDemand(0); setDept('All'); }}
            className="text-[11px] text-neutral-400 underline cursor-pointer">Reset to defaults</button>
        </div>
        <div className="lg:col-span-2 space-y-4">
          {err && <div className="text-xs text-red-300">{err}</div>}
          {res && res.is_available && (
            <motion.div animate={{ opacity: busy ? 0.6 : 1 }} className="space-y-4">
              <div className="grid grid-cols-3 gap-3">
                {(['Critical', 'Reorder', 'OK'] as const).map((k) => (
                  <div key={k} className="p-3 rounded-xl border border-neutral-800 bg-black font-mono">
                    <div className="text-[10px] uppercase text-neutral-400">{k}</div>
                    <div className="text-2xl font-black text-white">{res.before[k]} → <span className={k === 'OK' ? 'text-emerald-300' : k === 'Critical' ? 'text-red-400' : 'text-amber-300'}>{res.after[k]}</span></div>
                  </div>
                ))}
              </div>
              <div className="text-xs font-mono text-neutral-300">Suggested units: {num(res.suggested_units_before)} → <b className="text-white">{num(res.suggested_units_after)}</b> · average shortage probability {pct(res.mean_shortage_probability_after, 1)}</div>
              {res.advice.map((a) => <Explain key={a.text}>{a.text} <span className="text-neutral-500">({a.source}{a.doc ? ` · ${a.doc}` : ''})</span></Explain>)}
              {res.changed.length > 0 && (
                <div className="max-h-48 overflow-y-auto text-[11px] font-mono space-y-1">
                  {res.changed.map((c) => (
                    <div key={c.item_id} className="flex items-center gap-2"><span className="w-32 text-neutral-200">{c.item_id}</span><StatusPill status={c.status_before} /><span>→</span><StatusPill status={c.status_after} />
                      <span className="text-neutral-500">cover {c.days_of_cover_before}→{c.days_of_cover_after} d</span></div>
                  ))}
                  {res.changed_total > res.changed.length && <div className="text-neutral-500">+{res.changed_total - res.changed.length} more</div>}
                </div>
              )}
              <p className="text-[10px] text-neutral-500">{res.note}</p>
            </motion.div>
          )}
        </div>
      </div>
    </Card>
  );
};

export const InventoryM5: React.FC = () => {
  const [status, setStatus] = useState('All');
  const [dept, setDept] = useState('All');
  const [open, setOpen] = useState<string | null>(null);
  const qs = new URLSearchParams({ ...(status !== 'All' ? { status } : {}), ...(dept !== 'All' ? { dept } : {}) }).toString();
  const r = useApi<InventoryV3 | Unavailable>(`/inventory?${qs}`);
  const d = r.data;
  if (!d) return <LoadState loading={r.loading} error={r.error} onRetry={r.reload} />;
  if (!d.is_available) {
    return <InstallGuide title="Inventory module: M5 Walmart data not installed yet" reason={d.reason} howTo={d.how_to}
      files={['calendar.csv', 'sell_prices.csv', 'sales_train_evaluation.csv']} folder="data/raw/m5/" script="python python/m5_forecast.py"
      source="Kaggle - M5 Forecasting - Accuracy (accept the competition rules first)" />;
  }
  const s = d.summary;
  const wq = s.warning_quality;
  return (
    <Fade>
      <div className="space-y-6">
        <Explain>
          <b>Real Walmart sales (M5), store {s.data.store}, {s.data.items} best-selling items.</b> The model forecasts the next {s.horizon_days} days of demand.
          M5 has <b>no stock data</b>, so stock is an <b>assumption</b> ({s.assumptions.stock_cover_days} days of recent sales, {s.assumptions.lead_time_days}-day lead time, {Math.round(s.assumptions.service_level * 100)}% service level). Change it in the what-if below.
        </Explain>
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <Kpi label="Items modelled" value={num(d.kpis.items)} hint={`${s.data.first_date} → ${s.data.last_date}`} />
          <Kpi label="Critical" value={num(d.kpis.critical)} tone="bad" hint="Could run out before a new order arrives" />
          <Kpi label="Reorder" value={num(d.kpis.reorder)} tone="warn" hint="At or below the reorder point" />
          <Kpi label="Forecast error (WAPE)" value={pct(s.mean_scores[s.chosen_forecast]?.wape, 1)} tone="good" hint={`${s.chosen_forecast}, backtest mean`} />
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card title="Forecast accuracy vs simple baselines" types={['Predictive']} badge={<DataBadge kind="REAL" text="REAL · M5" />} note={s.evaluation}>
            <HBar digits={3} items={Object.entries(s.mean_scores).map(([k, v], i) => ({ label: k, value: v.wape, sub: `RMSSE ${v.rmsse} · bias ${v.bias}`, color: colorFor(k, i) }))} />
            <p className="mt-2 text-[10px] text-neutral-500">WAPE = total absolute error / total sales. Lower is better.</p>
          </Card>
          <Card title="Did the warnings come true?" types={['Diagnostic']} badge={ASSUMED} note={wq.meaning}>
            <div className="grid grid-cols-2 gap-3 font-mono text-xs">
              {(['model', 'moving_average'] as const).map((k) => (
                <div key={k} className="p-3 rounded-xl border border-neutral-800 bg-black space-y-1">
                  <div className="text-[10px] uppercase text-neutral-400">{k === 'model' ? 'With ML forecast' : 'With 28-day average'}</div>
                  <div>Warnings: <b className="text-white">{wq[k].warnings}</b></div>
                  <div>Came true: <b className="text-emerald-300">{wq[k].true_warnings}</b> · false: <b className="text-amber-300">{wq[k].false_alarms}</b></div>
                  <div>Missed: <b className="text-red-300">{wq[k].missed_shortages}</b></div>
                  <div className="text-neutral-500">Precision {pct(wq[k].precision)} · recall {pct(wq[k].recall)}</div>
                </div>
              ))}
            </div>
          </Card>
        </div>
        <InventoryWhatIfCard depts={d.options.depts} defaults={s.assumptions} />
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <Card title="Status by department" types={['Descriptive']} badge={ASSUMED}>
            <StackedBars rows={d.by_dept as unknown as Record<string, string | number>[]} labelKey="dept_id"
              series={[{ key: 'critical', label: 'Critical', color: '#ef4444' }, { key: 'reorder', label: 'Reorder', color: '#f59e0b' }, { key: 'ok', label: 'OK', color: '#34d399' }]} />
          </Card>
          <Card title="Items (most urgent first)" className="lg:col-span-2" types={['Predictive', 'Prescriptive']} badge={ASSUMED} note="Click an item for its forecast chart, evidence and suggested actions.">
            <div className="flex flex-wrap gap-2 mb-3">
              {['All', 'Critical', 'Reorder', 'OK'].map((st) => (
                <button key={st} onClick={() => setStatus(st)} className={`px-3 py-1 rounded text-[11px] font-mono uppercase border cursor-pointer ${status === st ? 'bg-white text-black border-white' : 'border-neutral-700 text-neutral-300'}`}>{st}</button>
              ))}
              <select value={dept} onChange={(e) => setDept(e.target.value)} className="bg-neutral-900 border border-neutral-700 rounded px-2 py-1 text-xs text-white cursor-pointer">
                <option value="All">All departments</option>{d.options.depts.map((x) => <option key={x}>{x}</option>)}
              </select>
            </div>
            <div className="max-h-[380px] overflow-y-auto space-y-1.5 pr-1">
              {d.items.map((it) => (
                <button key={it.item_id} onClick={() => setOpen(it.item_id)} className="w-full flex items-center gap-3 p-2.5 rounded-lg border border-neutral-800 bg-black hover:border-neutral-600 text-left cursor-pointer group">
                  <StatusPill status={it.status} />
                  <div className="flex-1 min-w-0 font-mono text-xs"><div className="text-neutral-100">{it.item_id}
                    {it.sales_stopped_flag && <span className="ml-2 px-1.5 py-0.5 rounded bg-violet-500/15 border border-violet-500/40 text-violet-300 text-[9px] uppercase" title="Recent sales far below the 1-year average: possibly already out of stock (M5 cannot confirm)">sales stopped</span>}</div>
                    <div className="text-[10px] text-neutral-500">{it.days_of_cover} days of cover · {it.forecast_daily}/day forecast</div></div>
                  <div className="w-24"><div className="h-1.5 rounded bg-neutral-900 overflow-hidden"><div className="h-full bg-red-500" style={{ width: `${100 * it.shortage_probability}%` }} /></div>
                    <div className="text-[10px] font-mono text-neutral-400 text-right">{pct(it.shortage_probability)} short</div></div>
                  <ChevronRight className="w-4 h-4 text-neutral-600 group-hover:text-white" />
                </button>
              ))}
            </div>
          </Card>
        </div>
        <Card title="Sensitivity: how much do the assumptions matter?" types={['Diagnostic']} badge={ASSUMED} note="Critical items under other stock-cover and lead-time assumptions.">
          <div className="overflow-x-auto"><table className="text-xs font-mono"><thead><tr className="text-neutral-400 text-[10px]"><th className="pr-4 text-left">Cover \ lead</th>
            {[...new Set(s.sensitivity.map((x) => x.lead_time_days))].map((l) => <th key={l} className="px-3">{l} d</th>)}</tr></thead>
            <tbody>{[...new Set(s.sensitivity.map((x) => x.stock_cover_days))].map((c) => (
              <tr key={c}><td className="pr-4 py-1 text-neutral-300">{c} days</td>
                {s.sensitivity.filter((x) => x.stock_cover_days === c).map((x) => {
                  const share = x.critical / Math.max(d.kpis.items, 1);
                  return <td key={x.lead_time_days} className="px-3 text-center"><span className="inline-block min-w-10 px-1.5 py-0.5 rounded" style={{ background: `rgba(239,68,68,${0.1 + 0.8 * share})` }}>{x.critical}</span></td>;
                })}</tr>
            ))}</tbody></table></div>
        </Card>
        <Card title="Limitations" types={['Descriptive']}>
          <ul className="list-disc pl-5 space-y-1 text-xs text-neutral-300">{s.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
        </Card>
        <ItemDrawer itemId={open} onClose={() => setOpen(null)} />
      </div>
    </Fade>
  );
};
