import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Bell, Boxes, Factory, Truck, ChevronRight } from 'lucide-react';
import { apiPost, useApi } from '../../lib/api';
import { Card, DataBadge, Explain, Fade, LoadState, SourceTag, StatusPill } from './ui';
import { Columns, Gauge, ShapWaterfall } from './viz';
import { OrderDrawer, SetPill } from './ShipmentRisk';
import { InventoryWhatIfCard, ItemDrawer } from './InventoryM5';
import { VendorDrawer } from './Suppliers';
import type { AlertsResp, Explanation, M5Assumptions, WhatIfOptions } from './types';

interface ShipWhatIf {
  probability: number; band: string; prediction_set: string; prediction_set_text: string; alert: boolean; threshold: number;
  explanation: Explanation; model: string; note: string;
  compare: { shipping_mode: string; scheduled_days: number; probability: number; level: string; prediction_set: string; historical_late_rate_pct: number }[];
  advice: { text: string; source: string; code?: string; docs?: string[] }[];
}
type Opts = WhatIfOptions & { m5_depts?: string[]; m5_assumptions?: M5Assumptions | null; inventory_available?: boolean };
const ICON = { shipment: Truck, inventory: Boxes, supplier: Factory } as const;
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

const ShipmentWhatIf: React.FC<{ opt: Opts }> = ({ opt }) => {
  const [mode, setMode] = useState(opt.shipping_modes.includes('Standard Class') ? 'Standard Class' : opt.shipping_modes[0]);
  const [region, setRegion] = useState(opt.regions.find((r) => r.region === 'Western Europe')?.region ?? opt.regions[0]?.region);
  const [segment, setSegment] = useState(opt.customer_segments[0]);
  const [payment, setPayment] = useState(opt.payment_types[0]);
  const [qty, setQty] = useState(3);
  const [month, setMonth] = useState(6);
  const [hour, setHour] = useState(12);
  const [weekday, setWeekday] = useState(2);
  const [res, setRes] = useState<ShipWhatIf | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => {
      setBusy(true);
      apiPost<ShipWhatIf>('/whatif/shipment', { shipping_mode: mode, order_region: region, customer_segment: segment, payment_type: payment,
        total_quantity: qty, order_month: month, order_hour: hour, order_weekday: weekday })
        .then((r) => { setRes(r); setErr(null); }).catch((e: Error) => setErr(e.message)).finally(() => setBusy(false));
    }, 300);
    return () => clearTimeout(t);
  }, [mode, region, segment, payment, qty, month, hour, weekday]);
  const sel = (label: string, v: string, set: (s: string) => void, options: string[]) => (
    <label className="flex flex-col gap-1 text-[10px] font-mono text-neutral-400 uppercase">{label}
      <select value={v} onChange={(e) => set(e.target.value)} className="bg-neutral-900 border border-neutral-700 rounded px-2 py-1.5 text-xs text-white normal-case cursor-pointer">{options.map((o) => <option key={o}>{o}</option>)}</select></label>
  );
  const range = (label: string, v: number, set: (n: number) => void, min: number, max: number, fmt?: (n: number) => string) => (
    <label className="block text-[10px] font-mono text-neutral-400 uppercase">{label}: <b className="text-white">{fmt ? fmt(v) : v}</b>
      <input type="range" min={min} max={max} value={v} onChange={(e) => set(Number(e.target.value))} className="w-full accent-red-500" /></label>
  );
  return (
    <Card title="Order what-if (live)" types={['Predictive', 'Prescriptive']} badge={<DataBadge kind="REAL" text="REAL · DataCo model" />}
      note="Describe an order; the calibrated risk, its explanation and suggestions update as you change anything.">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="space-y-3">
          {sel('Shipping mode', mode, setMode, opt.shipping_modes)}
          {sel('Order region', region, setRegion, opt.regions.map((r) => r.region))}
          <div className="grid grid-cols-2 gap-2">{sel('Segment', segment, setSegment, opt.customer_segments)}{sel('Payment', payment, setPayment, opt.payment_types)}</div>
          {range('Total quantity', qty, setQty, 1, 50)}
          {range('Order month', month, setMonth, 1, 12)}
          {range('Order hour', hour, setHour, 0, 23, (n) => `${n}:00`)}
          {range('Weekday', weekday, setWeekday, 0, 6, (n) => DAYS[n])}
        </div>
        <div className="lg:col-span-2 space-y-4">
          {err && <div className="text-xs text-red-300">{err}</div>}
          {res && (
            <motion.div animate={{ opacity: busy ? 0.6 : 1 }} className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-center">
                <Gauge value={res.probability} label="Calibrated chance of being late" bands={{ medium_min: 0.4, high_min: 0.7 }} />
                <div className="space-y-2 font-mono text-xs">
                  <div className="flex items-center gap-2"><StatusPill status={res.band} /><SetPill set={res.prediction_set} /></div>
                  <div className="text-neutral-300">{res.prediction_set_text}</div>
                  <div className="text-neutral-400">Threshold {Math.round(res.threshold * 100)}% → {res.alert ? <span className="text-red-300">warning</span> : <span className="text-emerald-300">no warning</span>}</div>
                </div>
              </div>
              <div>
                <div className="text-[10px] font-mono uppercase text-neutral-400 mb-2">Same order, every shipping mode</div>
                <Columns unit="%" max={100} items={res.compare.map((c) => ({ label: c.shipping_mode.replace(' Class', ''), value: Math.round(100 * c.probability), sub: `history ${c.historical_late_rate_pct}%`, color: c.shipping_mode === mode ? '#ffffff' : c.probability >= 0.7 ? '#ef4444' : c.probability >= 0.4 ? '#f59e0b' : '#34d399' }))} />
              </div>
              <ShapWaterfall base={res.explanation.base_value} prediction={res.explanation.prediction} contributions={res.explanation.contributions} max={6} />
              <div className="space-y-2">
                {res.advice.map((a) => (
                  <div key={a.text} className="flex items-start gap-2 p-2.5 rounded-lg border border-neutral-800 bg-black text-xs text-neutral-200"><SourceTag source={a.source} /><span>{a.text}</span></div>
                ))}
              </div>
              <p className="text-[10px] text-neutral-500">{res.note}</p>
            </motion.div>
          )}
        </div>
      </div>
    </Card>
  );
};

export const WhatIfLab: React.FC = () => {
  const al = useApi<AlertsResp & { modules?: Record<string, boolean> }>('/alerts');
  const opt = useApi<Opts>('/whatif/options');
  const [filter, setFilter] = useState<'all' | 'shipment' | 'inventory' | 'supplier'>('all');
  const [order, setOrder] = useState<number | null>(null);
  const [item, setItem] = useState<string | null>(null);
  const [vendor, setVendor] = useState<string | null>(null);
  const list = (al.data?.alerts ?? []).filter((a) => filter === 'all' || a.type === filter);
  const openAlert = (a: AlertsResp['alerts'][number] & { entity_id?: string }) => {
    const id = a.entity_id ?? a.id.split('-').slice(1).join('-');
    if (a.type === 'shipment') setOrder(Number(id));
    else if (a.type === 'inventory') setItem(id);
    else setVendor(id);
  };
  return (
    <Fade>
      <div className="space-y-6">
        <Explain>
          Alerts from all three modules in one place. Each says where it comes from: <SourceTag source="ML MODEL" /> an estimate, or <SourceTag source="RULE" /> a fixed rule.
          Click an alert to open its evidence and decide. Below, two live what-if tools let you test scenarios.
        </Explain>
        {!al.data ? <LoadState loading={al.loading} error={al.error} onRetry={al.reload} /> : (
          <Card title="Alerts" types={['Prescriptive']} note={`${al.data.high_risk_shipments_total} test-period orders are in the High band; the 12 riskiest are shown.`}>
            <div className="flex flex-wrap gap-2 mb-4">
              {(['all', 'shipment', 'inventory', 'supplier'] as const).map((k) => (
                <button key={k} onClick={() => setFilter(k)} className={`px-3 py-1.5 rounded text-[11px] font-mono font-bold uppercase cursor-pointer border ${filter === k ? 'bg-white text-black border-white' : 'bg-neutral-900 text-neutral-300 border-neutral-700'}`}>
                  {k === 'all' ? 'All' : `${k === 'inventory' ? 'inventory' : k + 's'} (${al.data!.counts?.[k] ?? 0})`}
                </button>
              ))}
            </div>
            {al.data.modules && (!al.data.modules.inventory || !al.data.modules.suppliers) && (
              <p className="mb-3 text-[11px] text-sky-300">{[!al.data.modules.inventory && 'M5 inventory', !al.data.modules.suppliers && 'Olist supplier'].filter(Boolean).join(' and ')} alerts appear once that data is installed (see the Inventory / Suppliers tabs).</p>
            )}
            <div className="space-y-2 max-h-[460px] overflow-y-auto pr-1">
              <AnimatePresence initial={false}>
                {list.map((a, i) => {
                  const Icon = ICON[a.type];
                  return (
                    <motion.button layout key={a.id} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ delay: Math.min(i * 0.02, 0.3) }}
                      onClick={() => openAlert(a)} className="w-full text-left p-3 rounded-xl border border-neutral-800 bg-black hover:border-neutral-600 cursor-pointer group flex items-start gap-3">
                      <div className="p-2 rounded-lg bg-red-500/10 text-red-400 shrink-0"><Icon className="w-4 h-4" /></div>
                      <div className="flex-1 min-w-0">
                        <div className="flex flex-wrap items-center gap-2"><span className="text-sm text-white font-bold">{a.title}</span><SourceTag source={a.source} /></div>
                        <p className="text-xs text-neutral-400 mt-0.5">{a.detail}</p>
                        <p className="text-xs text-neutral-200 mt-1">→ {a.action}</p>
                      </div>
                      <ChevronRight className="w-4 h-4 text-neutral-600 group-hover:text-white mt-1" />
                    </motion.button>
                  );
                })}
              </AnimatePresence>
              {list.length === 0 && <div className="text-xs text-neutral-500 py-6 text-center flex flex-col items-center gap-2"><Bell className="w-5 h-5" />No alerts in this group.</div>}
            </div>
          </Card>
        )}
        {opt.data ? <ShipmentWhatIf opt={opt.data} /> : <LoadState loading={opt.loading} error={opt.error} onRetry={opt.reload} />}
        {opt.data?.inventory_available && opt.data.m5_assumptions && <InventoryWhatIfCard depts={opt.data.m5_depts ?? []} defaults={opt.data.m5_assumptions} />}
        <OrderDrawer orderId={order} onClose={() => setOrder(null)} />
        <ItemDrawer itemId={item} onClose={() => setItem(null)} />
        <VendorDrawer vendor={vendor} onClose={() => setVendor(null)} />
      </div>
    </Fade>
  );
};
