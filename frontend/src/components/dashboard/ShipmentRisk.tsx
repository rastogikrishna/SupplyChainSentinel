import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { Search, ChevronRight } from 'lucide-react';
import { useApi, num, pct } from '../../lib/api';
import { Card, DataBadge, Explain, LoadState, StatusPill } from './ui';
import { Drawer } from './Drawer';
import { DecisionPanel } from './DecisionPanel';
import { Gauge, ShapWaterfall } from './viz';
import type { AtRiskOrder, ShipmentDetail } from './types';

const SET_STYLE: Record<string, string> = {
  late: 'text-red-300 border-red-500/40 bg-red-500/10',
  on_time: 'text-emerald-300 border-emerald-500/40 bg-emerald-500/10',
  uncertain: 'text-amber-300 border-amber-500/40 bg-amber-500/10',
  empty: 'text-neutral-300 border-neutral-600 bg-neutral-800',
};
const SET_LABEL: Record<string, string> = { late: 'Sure: late', on_time: 'Sure: on time', uncertain: 'Uncertain', empty: 'Unusual' };

export const SetPill: React.FC<{ set?: string | null }> = ({ set }) =>
  set ? <span className={`px-2 py-0.5 rounded border text-[10px] font-mono font-bold uppercase ${SET_STYLE[set] ?? SET_STYLE.empty}`}>{SET_LABEL[set] ?? set}</span> : null;

/** Full explanation of one order: gauge, prediction set, SHAP waterfall, suggestions + decisions. */
export const OrderDrawer: React.FC<{ orderId: number | null; onClose: () => void }> = ({ orderId, onClose }) => {
  const r = useApi<ShipmentDetail>(orderId === null ? null : `/shipments/${orderId}`);
  const d = r.data && r.data.order.order_id === orderId ? r.data : null;
  return (
    <Drawer open={orderId !== null} onClose={onClose} title={`Order ${orderId ?? ''}`}
      subtitle={d ? <span>{String(d.order.shipping_mode)} · {String(d.order.order_region)} · placed {String(d.order.order_date)}</span> : 'Loading...'}>
      {!d ? <LoadState loading={r.loading} error={r.error} onRetry={r.reload} /> : (
        <>
          <div className="flex flex-wrap items-center gap-2"><DataBadge kind="REAL" text="REAL · DataCo" /><StatusPill status={d.prediction.band} /><SetPill set={d.prediction.prediction_set} />
            {d.order.in_test_period && <span className="text-[10px] font-mono text-neutral-400">Real outcome: <b className={d.order.is_late ? 'text-red-300' : 'text-emerald-300'}>{d.order.is_late ? 'LATE' : 'NOT LATE'}</b> ({String(d.order.actual_days)} days vs {String(d.order.scheduled_days)} scheduled)</span>}
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-center">
            <Gauge value={d.prediction.probability} label="Calibrated chance of being late" bands={d.prediction.bands} />
            <div className="space-y-1.5 text-xs font-mono text-neutral-300">
              <div>Raw model score: <b className="text-white">{pct(d.prediction.raw_probability)}</b></div>
              <div>Alert threshold: <b className="text-white">{pct(d.prediction.threshold)}</b> → {d.prediction.alert ? <span className="text-red-300">warning raised</span> : <span className="text-emerald-300">no warning</span>}</div>
              <div>{d.prediction.prediction_set_text}</div>
              <div className="text-[10px] text-neutral-500">{d.prediction.model} · {d.prediction.model_version}</div>
            </div>
          </div>
          {d.prediction.explanation && (
            <Card title="Why this score? (SHAP)" types={['Diagnostic']} note={d.prediction.explanation.sentence}>
              <ShapWaterfall base={d.prediction.explanation.base_value} prediction={d.prediction.explanation.prediction} contributions={d.prediction.explanation.contributions} />
            </Card>
          )}
          <Explain>{d.outcome_note}</Explain>
          <DecisionPanel entityType="shipment" entityId={String(d.order.order_id)} recommendations={d.recommendations} decisions={d.decisions}
            modelVersion={d.prediction.model_version} riskProbability={d.prediction.probability} />
        </>
      )}
    </Drawer>
  );
};

export const ShipmentRisk: React.FC = () => {
  const [band, setBand] = useState('High');
  const [setF, setSetF] = useState('All');
  const [open, setOpen] = useState<number | null>(null);
  const [lookup, setLookup] = useState('');
  const qs = new URLSearchParams({ band, limit: '60', ...(setF !== 'All' ? { prediction_set: setF } : {}) }).toString();
  const r = useApi<{ orders: AtRiskOrder[]; band_counts: Record<string, number>; note: string }>(`/shipments/at-risk?${qs}`);
  const d = r.data;
  return (
    <Card title="Order risk explorer" types={['Predictive', 'Prescriptive']} badge={<DataBadge kind="REAL" text="REAL · test-period replay" />}
      note="Newest 20% of orders, scored by the model that never saw them. Click an order to see WHY it is risky and to decide what to do.">
      <div className="flex flex-wrap items-end gap-3 mb-4">
        <div className="flex gap-1.5">
          {['High', 'Medium', 'Low', 'All'].map((b) => (
            <button key={b} onClick={() => setBand(b)} className={`px-3 py-1.5 rounded text-[11px] font-mono uppercase border cursor-pointer ${band === b ? 'bg-white text-black border-white' : 'border-neutral-700 text-neutral-300 hover:border-neutral-500'}`}>
              {b}{d?.band_counts?.[b] !== undefined && <span className="ml-1 opacity-60">{num(d.band_counts[b])}</span>}
            </button>
          ))}
        </div>
        <select value={setF} onChange={(e) => setSetF(e.target.value)} className="bg-neutral-900 border border-neutral-700 rounded px-2.5 py-1.5 text-xs text-white font-mono cursor-pointer">
          <option value="All">Any certainty</option><option value="late">Sure: late</option><option value="uncertain">Uncertain</option><option value="on_time">Sure: on time</option>
        </select>
        <form className="flex items-center gap-1.5 ml-auto" onSubmit={(e) => { e.preventDefault(); const n = Number(lookup); if (n > 0) setOpen(n); }}>
          <Search className="w-3.5 h-3.5 text-neutral-500" />
          <input value={lookup} onChange={(e) => setLookup(e.target.value.replace(/\D/g, ''))} placeholder="Any order id" className="w-32 bg-neutral-900 border border-neutral-700 rounded px-2 py-1.5 text-xs text-white font-mono focus:outline-none focus:border-white" />
          <button className="px-2.5 py-1.5 rounded bg-white text-black text-[11px] font-bold uppercase cursor-pointer">Explain</button>
        </form>
      </div>
      {!d ? <LoadState loading={r.loading} error={r.error} onRetry={r.reload} /> : (
        <div className="max-h-[420px] overflow-y-auto pr-1 space-y-1.5">
          {d.orders.length === 0 && <div className="text-xs text-neutral-400 py-6 text-center">No orders match these filters.</div>}
          {d.orders.map((o, i) => (
            <motion.button key={o.order_id} onClick={() => setOpen(o.order_id)} initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: Math.min(i * 0.015, 0.4) }}
              className="w-full flex items-center gap-3 p-2.5 rounded-lg border border-neutral-800 bg-black hover:border-neutral-600 hover:bg-white/[0.03] text-left cursor-pointer group">
              <div className="w-12 text-right font-mono font-black text-white">{pct(o.risk_probability)}</div>
              <div className="w-20 h-1.5 rounded bg-neutral-900 overflow-hidden"><div className="h-full rounded" style={{ width: `${100 * o.risk_probability}%`, background: o.risk_probability >= 0.7 ? '#ef4444' : o.risk_probability >= 0.4 ? '#f59e0b' : '#34d399' }} /></div>
              <div className="flex-1 min-w-0 text-xs font-mono">
                <div className="text-neutral-100 truncate">#{o.order_id} · {o.shipping_mode} · {o.order_region}</div>
                <div className="text-[10px] text-neutral-500 truncate">{o.order_date.slice(0, 10)} · value {num(o.order_sales)}{o.top_factor ? ` · top factor ${o.top_factor}` : ''}</div>
              </div>
              <SetPill set={o.prediction_set} />
              <span className={`text-[10px] font-mono ${o.actually_late ? 'text-red-300' : 'text-emerald-300'}`} title="Real outcome (replay)">{o.actually_late ? 'was late' : 'was on time'}</span>
              <ChevronRight className="w-4 h-4 text-neutral-600 group-hover:text-white" />
            </motion.button>
          ))}
        </div>
      )}
      <OrderDrawer orderId={open} onClose={() => setOpen(null)} />
    </Card>
  );
};
