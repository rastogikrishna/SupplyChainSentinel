import React, { useMemo, useState } from 'react';
import { ChevronRight, Search } from 'lucide-react';
import { useApi, num, pct } from '../../lib/api';
import { Card, DataBadge, Explain, Fade, Kpi, LoadState, StatusPill } from './ui';
import { Drawer } from './Drawer';
import { DecisionPanel } from './DecisionPanel';
import { InstallGuide } from './InstallGuide';
import { Gauge, HBar, MiniBars, XYChart, colorFor } from './viz';
import type { SuppliersV3, Unavailable, VendorDetail } from './types';

const REAL = <DataBadge kind="REAL" text="REAL · Olist sellers" />;

export const VendorDrawer: React.FC<{ vendor: string | null; onClose: () => void }> = ({ vendor, onClose }) => {
  const r = useApi<VendorDetail>(vendor ? `/suppliers/detail?vendor=${encodeURIComponent(vendor)}` : null);
  const d = r.data && r.data.vendor.vendor === vendor ? r.data : null;
  return (
    <Drawer open={vendor !== null} onClose={onClose} title={vendor ?? ''} subtitle={d ? `${num(d.vendor.orders)} shipments · last hand-over ${d.vendor.last_delivery}` : 'Loading...'}>
      {!d ? <LoadState loading={r.loading} error={r.error} onRetry={r.reload} /> : (
        <>
          <div className="flex gap-2 items-center">{REAL}<StatusPill status={d.vendor.risk_level} />{!d.vendor.ranked && <span className="text-[10px] font-mono text-amber-300">too few deliveries to rank</span>}</div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-center">
            <Gauge value={d.vendor.risk_score / 100} label="Supplier risk score (0-100)" bands={{ medium_min: 0.35, high_min: 0.6 }} />
            <div className="space-y-2">
              <div className="text-[10px] font-mono uppercase text-neutral-400">What makes up the score</div>
              <HBar max={1} digits={2} items={[
                { label: 'Late part (x0.5)', value: d.vendor.late_part, color: '#ef4444', sub: `smoothed ${pct(d.vendor.smoothed_late_rate)} late` },
                { label: 'Severity part (x0.3)', value: d.vendor.severity_part, color: '#f59e0b', sub: `${d.vendor.avg_days_late_when_late ?? '–'} days late when late` },
                { label: 'Variability part (x0.2)', value: d.vendor.variability_part, color: '#a78bfa', sub: `hand-over time CV ${d.vendor.lead_time_cv ?? '–'}` },
              ]} />
            </div>
          </div>
          <Explain>{d.score_formula}</Explain>
          {d.test_period_lines.length > 0 && (
            <Card title="Delay model: this seller's recent shipments" types={['Predictive']} note="Test-period shipments, highest predicted delay first.">
              <div className="space-y-1 text-[11px] font-mono max-h-56 overflow-y-auto">
                {d.test_period_lines.map((l, i) => (
                  <div key={i} className="flex items-center gap-2"><span className="w-10 text-right text-white font-bold">{pct(l.late_probability)}</span>
                    <span className="text-neutral-400">{l.po_date}</span><span className="truncate flex-1">{[l.customer_state, l.product_category_name].filter(Boolean).join(' · ')}</span>
                    <span className={l.is_late ? 'text-red-300' : 'text-emerald-300'}>{l.is_late ? `late ${l.days_late} d` : 'on time'}</span></div>
                ))}
              </div>
            </Card>
          )}
          <DecisionPanel entityType="supplier" entityId={d.vendor.vendor} recommendations={d.recommendations} decisions={d.decisions} riskProbability={d.vendor.smoothed_late_rate} />
        </>
      )}
    </Drawer>
  );
};

export const Suppliers: React.FC = () => {
  const r = useApi<SuppliersV3 | Unavailable>('/suppliers');
  const [open, setOpen] = useState<string | null>(null);
  const [q, setQ] = useState('');
  const [showAll, setShowAll] = useState(false);
  const d = r.data;
  const vendors = useMemo(() => (d && d.is_available ? d.vendors.filter((v) => (showAll || v.ranked) && v.vendor.toLowerCase().includes(q.toLowerCase())) : []), [d, q, showAll]);
  if (!d) return <LoadState loading={r.loading} error={r.error} onRetry={r.reload} />;
  if (!d.is_available) {
    return <InstallGuide title="Supplier module: Olist seller data not installed yet" reason={d.reason} howTo={d.how_to}
      files={['olist_orders_dataset.csv', 'olist_order_items_dataset.csv', 'olist_sellers_dataset.csv', 'olist_products_dataset.csv', 'olist_customers_dataset.csv']}
      folder="data/raw/olist/" script="python python/supplier_olist.py"
      source="Kaggle - Brazilian E-Commerce Public Dataset by Olist (free, sign in)" />;
  }
  const dm = d.delay_model;
  return (
    <Fade>
      <div className="space-y-6">
        <Explain>
          <b>Real marketplace sellers (Olist, Brazil, {d.data.first_order.slice(0, 4)}–{d.data.last_order.slice(0, 4)}).</b> Each seller is a supplier with a
          shipping deadline for every order. {d.definition} Each seller gets a transparent risk score; small sellers are pulled towards the average so a few
          late shipments do not make them look extreme. Sellers are anonymised and shown by their id plus city.
        </Explain>
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <Kpi label="Seller shipments" value={num(d.kpis.lines)} hint={`${num(d.kpis.vendors_total)} sellers`} />
          <Kpi label="Shipped late" value={`${d.kpis.late_rate_pct}%`} tone="bad" hint={`Median ${d.kpis.median_days_late_when_late ?? '–'} days late when late`} />
          <Kpi label="Customer got it late" value={d.kpis.customer_late_rate_when_seller_late_pct != null ? `${d.kpis.customer_late_rate_when_seller_late_pct}%` : '–'} tone="warn"
            hint={d.kpis.customer_late_rate_when_seller_on_time_pct != null ? `when the seller was late (vs ${d.kpis.customer_late_rate_when_seller_on_time_pct}% when on time)` : undefined} />
          <Kpi label="High-risk sellers" value={num(d.kpis.high_risk_vendors)} tone="warn" hint={`of ${num(d.kpis.vendors_ranked)} ranked (20+ shipments)`} />
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <Card title="Seller scorecard" className="lg:col-span-2" types={['Descriptive', 'Prescriptive']} badge={REAL} note="Click a seller for the score breakdown, its recent shipments and suggested actions.">
            <div className="flex flex-wrap items-center gap-2 mb-3">
              <Search className="w-3.5 h-3.5 text-neutral-500" />
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Find a seller (id or city)" className="bg-neutral-900 border border-neutral-700 rounded px-2 py-1 text-xs text-white font-mono focus:outline-none focus:border-white" />
              <label className="flex items-center gap-1.5 text-[11px] text-neutral-400 font-mono cursor-pointer"><input type="checkbox" checked={showAll} onChange={(e) => setShowAll(e.target.checked)} /> include small sellers</label>
            </div>
            <div className="max-h-[420px] overflow-y-auto space-y-1.5 pr-1">
              {vendors.map((v) => (
                <button key={v.vendor} onClick={() => setOpen(v.vendor)} className="w-full flex items-center gap-3 p-2.5 rounded-lg border border-neutral-800 bg-black hover:border-neutral-600 text-left cursor-pointer group">
                  <div className="w-10 text-right font-mono font-black text-white">{v.risk_score}</div>
                  <StatusPill status={v.risk_level} />
                  <div className="flex-1 min-w-0 font-mono text-xs"><div className="text-neutral-100 truncate">{v.vendor}</div>
                    <div className="text-[10px] text-neutral-500">{num(v.orders)} shipments · {v.late_pct}% late · median {v.median_lead_time_days ?? '–'} d to carrier</div></div>
                  <ChevronRight className="w-4 h-4 text-neutral-600 group-hover:text-white" />
                </button>
              ))}
              {vendors.length === 0 && <div className="text-xs text-neutral-500 text-center py-6">No seller matches.</div>}
            </div>
          </Card>
          <Card title="How sensitive is the ranking?" types={['Diagnostic']} badge={REAL} note="The same sellers scored with other weights. 1.0 = identical ranking.">
            <div className="space-y-2 text-[11px] font-mono">
              {d.weight_sensitivity.map((w, i) => (
                <div key={i} className="p-2 rounded border border-neutral-800">
                  <div className="text-neutral-400">late {w.weights.late} · severity {w.weights.severity} · variability {w.weights.variability}</div>
                  <div className="text-white">Rank correlation {w.rank_spearman_vs_default ?? '–'} · top-10 overlap {w.top10_overlap}/10</div>
                </div>
              ))}
            </div>
          </Card>
        </div>
        {dm.available && dm.test_results && dm.chosen_model && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card title="Seller-delay model (at order time)" types={['Predictive']} badge={REAL}
              note={`Time-based split; test period ${dm.test_period?.join(' → ')}. Compared with each seller's past late rate.`}>
              <HBar digits={3} max={1} items={Object.entries(dm.test_results).map(([k, v], i) => ({ label: k, value: v.roc_auc, sub: `PR-AUC ${v.pr_auc}`, color: k === dm.chosen_model ? '#ef4444' : colorFor(k, i) }))} />
              <p className="mt-2 text-[10px] text-neutral-500">Test ROC-AUC. Chosen on validation: {dm.chosen_model}.</p>
            </Card>
            {dm.curves && (
              <Card title="ROC curves (seller delays)" types={['Predictive']} badge={REAL}>
                <XYChart diagonal xLabel="False alarm rate" yLabel="Delays caught" series={Object.entries(dm.curves).map(([k, v], i) => ({ name: k, points: v.roc, color: colorFor(k, i) }))} />
              </Card>
            )}
          </div>
        )}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {d.patterns.by_month?.length > 0 && (
            <Card title="Late shipping by month" types={['Descriptive']} badge={REAL}>
              <MiniBars fmt={(v) => `${v}%`} items={d.patterns.by_month.map((p) => ({ label: String(p.group).slice(2), value: p.late_rate, color: p.late_rate > d.kpis.late_rate_pct ? '#ef4444' : '#e5e5e5' }))} />
            </Card>
          )}
          {d.patterns.by_seller_state?.length > 0 && (
            <Card title="Late rate by seller state" types={['Diagnostic']} badge={REAL} note="States with at least 100 shipments.">
              <HBar unit="%" max={Math.max(...d.patterns.by_seller_state.map((p) => p.late_rate), 1)} items={d.patterns.by_seller_state.map((p) => ({ label: String(p.group), value: p.late_rate, sub: `${num(p.lines)} shipments`, color: '#f59e0b' }))} />
            </Card>
          )}
          {d.patterns.by_category?.length > 0 && (
            <Card title="Product categories shipped late most often" types={['Diagnostic']} badge={REAL} note="Categories with at least 100 shipments.">
              <HBar unit="%" max={Math.max(...d.patterns.by_category.map((p) => p.late_rate), 1)} items={d.patterns.by_category.map((p) => ({ label: String(p.group).replace(/_/g, ' '), value: p.late_rate, sub: `${num(p.lines)} shipments`, color: '#e5e5e5' }))} />
            </Card>
          )}
          <Card title="Limitations" types={['Descriptive']}>
            <ul className="list-disc pl-5 space-y-1 text-xs text-neutral-300">{d.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
          </Card>
        </div>
        <VendorDrawer vendor={open} onClose={() => setOpen(null)} />
      </div>
    </Fade>
  );
};
