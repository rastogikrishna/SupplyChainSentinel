import React, { useState } from 'react';
import { useApi, num } from '../../lib/api';
import { Card, DataBadge, Explain, Fade, Kpi, LoadState, SourceTag, StatusPill, UnavailableBanner } from './ui';
import { Gauge, HBar, StackedBars } from './viz';
import { Drawer } from './Drawer';
import { DecisionPanel } from './DecisionPanel';
import type { SupplierResp, UploadVendorDetail } from './types';

export const UploadVendorDrawer: React.FC<{
  datasetId: string;
  vendor: string | null;
  onClose: () => void;
  onSaved?: () => void;
}> = ({ datasetId, vendor, onClose, onSaved }) => {
  const det = useApi<UploadVendorDetail>(
    vendor ? `/suppliers/detail?vendor=${encodeURIComponent(vendor)}&dataset_id=${encodeURIComponent(datasetId)}` : null
  );
  const d = det.data;
  const v = d?.vendor;

  return (
    <Drawer
      open={Boolean(vendor)}
      onClose={onClose}
      title={vendor ?? ''}
      subtitle={v ? `${num(v.total_orders)} orders · ${v.late_pct != null ? `${v.late_pct}% late` : 'Late rate not in file'} · ${v.fill_rate_pct != null ? `${v.fill_rate_pct}% fill rate` : 'Fill rate not in file'}` : 'Loading supplier details…'}
    >
      {!vendor ? null : det.loading || det.error || !d || !v ? (
        <LoadState loading={det.loading} error={det.error ?? (!det.loading ? 'Supplier not found.' : null)} onRetry={det.reload} />
      ) : (
        <div className="space-y-5">
          <div className="p-4 rounded-xl bg-neutral-900 border border-neutral-800 flex flex-wrap items-center gap-6">
            {v.risk_score != null ? (
              <Gauge value={v.risk_score / 100} label="Risk score" />
            ) : (
              <div className="text-xs font-mono text-neutral-400 px-3 py-2 border border-neutral-700 rounded">Score: Not in this file</div>
            )}
            <div className="space-y-1.5 text-xs font-sans text-neutral-300 flex-1 min-w-[200px]">
              <StatusPill status={v.risk_level} />
              <div>
                Late rate: <b>{v.late_pct != null ? `${v.late_pct}%` : '—'}</b> · Avg delay: <b>{v.avg_days_late != null ? `${v.avg_days_late}d` : '—'}</b> · Fill rate: <b>{v.fill_rate_pct != null ? `${v.fill_rate_pct}%` : '—'}</b>
              </div>
              <div>
                Lead time: <b>{v.avg_lead_days != null ? `${v.avg_lead_days}d` : '—'}</b> avg vs <b>{v.promised_lead_days != null ? `${v.promised_lead_days}d` : '—'}</b> promised
              </div>
            </div>
          </div>

          {v.risk_score != null && (
            <Card title="Risk score breakdown" note={d.score_formula}>
              <HBar
                max={50}
                items={[
                  ...(v.late_part != null ? [{ label: 'Late orders (weight 50)', value: +(50 * v.late_part).toFixed(1), color: '#ef4444' }] : []),
                  ...(v.shortage_part != null ? [{ label: 'Missing units (weight 30)', value: +(30 * v.shortage_part).toFixed(1), color: '#f59e0b' }] : []),
                  ...(v.delay_part != null ? [{ label: 'Days late (weight 20)', value: +(20 * v.delay_part).toFixed(1), color: '#a78bfa' }] : []),
                ]}
              />
            </Card>
          )}

          <DecisionPanel
            entityType="supplier"
            entityId={String(v.supplier).slice(0, 60)}
            recommendations={d.recommendations}
            decisions={d.decisions}
            modelVersion="supplier-score-v1"
            riskProbability={v.risk_score != null ? +(v.risk_score / 100).toFixed(4) : null}
            datasetId={datasetId}
            onSaved={() => {
              det.reload();
              onSaved?.();
            }}
          />

          {d.recent_orders.length > 0 && (
            <Card title="Sample transactions from this supplier">
              <div className="overflow-x-auto max-h-56">
                <table className="w-full text-xs font-mono">
                  <thead>
                    <tr className="text-left text-neutral-400 border-b border-neutral-800 text-[10px] uppercase">
                      <th className="py-1.5 pr-3">Order</th>
                      <th className="py-1.5 pr-3">Date</th>
                      <th className="py-1.5 pr-3">Lead (real/prom)</th>
                      <th className="py-1.5">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.recent_orders.map((o) => (
                      <tr key={o.order_id} className="border-b border-neutral-900 text-neutral-200">
                        <td className="py-1.5 pr-3 text-white">{o.order_id}</td>
                        <td className="pr-3 text-neutral-400">{o.order_date || '–'}</td>
                        <td className="pr-3">
                          {o.actual_lead_days != null ? `${o.actual_lead_days}d` : '–'} / {o.promised_lead_days != null ? `${o.promised_lead_days}d` : '–'}
                        </td>
                        <td>{o.is_late === 1 ? <span className="text-rose-400">Late</span> : o.is_late === 0 ? <span className="text-emerald-400">On time</span> : '–'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}
        </div>
      )}
    </Drawer>
  );
};

const levelColor: Record<string, string> = { High: '#ef4444', Medium: '#f59e0b', Low: '#34d399', 'Not available': '#737373' };

export const SupplierAnalytics: React.FC<{ datasetId?: string }> = ({ datasetId = 'default' }) => {
  const [selectedVendor, setSelectedVendor] = useState<string | null>(null);
  const r = useApi<SupplierResp>(`/suppliers?dataset_id=${datasetId}`);
  if (!r.data) return <LoadState loading={r.loading} error={r.error} onRetry={r.reload} />;

  if (r.data.is_available === false) {
    return (
      <Fade>
        <div className="space-y-6">
          <UnavailableBanner
            title="Supplier Analytics Unavailable"
            reason={r.data.missing_reason ?? "The selected dataset does not include supplier columns."}
            columnsNeeded={r.data.needs_columns ?? "supplier (or supplier_name, vendor), qty_ordered, qty_received, lead_time_days"}
          />
        </div>
      </Fade>
    );
  }

  const sup = r.data.suppliers;

  return (
    <Fade>
      <div className="space-y-6">
        <Explain>
          {datasetId === 'default' ? (
            <>
              <b>DEMO DATA.</b> These suppliers and their purchase orders are generated by our script to show how the
              calculations work. {r.data.score_formula}
            </>
          ) : (
            <>
              <b>Dynamic Supplier Performance.</b> Evaluated from supplier transactions in the active dataset. {r.data.score_formula}
            </>
          )}
        </Explain>

        {(() => {
          const onTimeVals = sup.filter((s) => s.on_time_pct != null);
          const avgOnTime = onTimeVals.length > 0 ? `${num(onTimeVals.reduce((a, s) => a + (s.on_time_pct ?? 0), 0) / onTimeVals.length, 1)}%` : '—';
          return (
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              <Kpi label="Suppliers" value={String(sup.length)} />
              <Kpi label="High risk" value={String(sup.filter((s) => s.risk_level === 'High').length)} tone="bad" />
              <Kpi label="Avg on-time rate" value={avgOnTime} hint="Simple average of suppliers" />
              <Kpi label="Purchase orders" value={num(sup.reduce((a, s) => a + s.total_orders, 0))} />
            </div>
          );
        })()}

        {sup.some((s) => s.risk_score != null) && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card title="Supplier risk score (0–100)" types={['Descriptive']} badge={<DataBadge kind="UPLOAD" />}
                  note="Higher = riskier. Red is 60 or more, amber is 35 to 59.">
              <HBar max={100} items={sup.filter((s) => s.risk_score != null).map((s) => ({ label: s.supplier, value: s.risk_score!, sub: s.risk_level, color: levelColor[s.risk_level] ?? '#737373' }))} />
            </Card>
            <Card title="Why is the score high?" types={['Diagnostic']} badge={<DataBadge kind="UPLOAD" />}
                  note="Each bar shows score points from the columns available in this file.">
              <StackedBars labelKey="supplier"
                series={[{ key: 'late', label: 'Late orders (weight 50)', color: '#ef4444' },
                         { key: 'short', label: 'Missing units (weight 30)', color: '#f59e0b' },
                         { key: 'delay', label: 'Days late (weight 20)', color: '#a78bfa' }]}
                rows={sup.filter((s) => s.risk_score != null).map((s) => ({
                  supplier: s.supplier,
                  late: +(50 * (s.late_part ?? 0)).toFixed(1),
                  short: +(30 * (s.shortage_part ?? 0)).toFixed(1),
                  delay: +(20 * (s.delay_part ?? 0)).toFixed(1),
                }))} />
            </Card>
          </div>
        )}

        {sup.some((s) => s.promised_lead_days != null && s.avg_lead_days != null) && (
          <Card title="Promised vs real lead time" types={['Diagnostic']} badge={<DataBadge kind="UPLOAD" />}
                note="Lead time = days from placing an order to receiving it. A big gap means the supplier is slower than promised.">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-x-10 gap-y-4">
              {sup.filter((s) => s.promised_lead_days != null && s.avg_lead_days != null).map((s) => (
                <div key={s.supplier} className="text-xs font-mono">
                  <div className="text-neutral-200 mb-1.5">{s.supplier}</div>
                  <HBar max={35} unit=" d" items={[
                    { label: 'Promised', value: s.promised_lead_days!, color: '#737373' },
                    { label: 'Real average', value: s.avg_lead_days!, color: s.avg_lead_days! > s.promised_lead_days! ? '#ef4444' : '#34d399' },
                  ]} />
                </div>
              ))}
            </div>
          </Card>
        )}

        <Card title="Suppliers to watch (ranked by risk)" types={['Descriptive']} badge={<DataBadge kind="UPLOAD" />}
              note="Click any supplier row to inspect metrics and record a decision.">
          <div className="overflow-x-auto">
            <table className="w-full text-xs font-mono">
              <thead>
                <tr className="text-left text-neutral-400 border-b border-neutral-800">
                  {['Supplier', 'Orders', 'On time', 'Avg delay', 'Fill rate', 'Avg lead', 'Risk', 'Action'].map((h) => (
                    <th key={h} className="py-2 pr-4 font-normal uppercase tracking-wider text-[10px] whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {sup.map((s) => (
                  <tr
                    key={s.supplier}
                    onClick={() => datasetId !== 'default' && setSelectedVendor(s.supplier)}
                    className={`border-b border-neutral-900 text-neutral-200 ${datasetId !== 'default' ? 'cursor-pointer hover:bg-neutral-900/80 transition-colors' : ''}`}
                  >
                    <td className="py-2 pr-4 text-white font-bold whitespace-nowrap">{s.supplier}</td>
                    <td className="pr-4">{s.total_orders}</td>
                    <td className="pr-4">{s.on_time_pct != null ? `${s.on_time_pct}%` : '—'}</td>
                    <td className="pr-4">{s.avg_days_late != null ? `${s.avg_days_late} d` : '—'}</td>
                    <td className="pr-4">{s.fill_rate_pct != null ? `${s.fill_rate_pct}%` : '—'}</td>
                    <td className="pr-4">{s.avg_lead_days != null ? `${s.avg_lead_days} d` : '—'}</td>
                    <td className="pr-4 whitespace-nowrap"><StatusPill status={s.risk_level} /> {s.risk_score != null && <span className="ml-1">{s.risk_score}</span>}</td>
                    <td className="text-sky-400 font-sans text-[11px] whitespace-nowrap">{datasetId !== 'default' ? 'Decide →' : '–'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-[11px] text-neutral-500 mt-3 font-sans">
            Fill rate = units received / units ordered. Avg delay = average days past promised lead time. Missing metrics show —.
          </p>
        </Card>

        <Card title="Suggested actions" types={['Prescriptive']} badge={<DataBadge kind="UPLOAD" />}
              note="Simple business rules based on the risk level. This is not machine learning.">
          <ul className="space-y-2">
            {sup.map((s) => (
              <li key={s.supplier} className="flex flex-wrap items-center gap-2 text-sm text-neutral-200 font-sans">
                <StatusPill status={s.risk_level} /> <SourceTag source={s.action.source} /> <span>{s.action.text}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
      {datasetId !== 'default' && (
        <UploadVendorDrawer
          datasetId={datasetId}
          vendor={selectedVendor}
          onClose={() => setSelectedVendor(null)}
          onSaved={r.reload}
        />
      )}
    </Fade>
  );
};
