import React, { useState } from 'react';
import { useApi, num } from '../../lib/api';
import { Card, DataBadge, Explain, Fade, Kpi, LoadState, Select, StatusPill, UnavailableBanner } from './ui';
import { Columns, Gauge, HBar, LineTrend } from './viz';
import { Drawer } from './Drawer';
import { DecisionPanel } from './DecisionPanel';
import type { LogisticsResp, ModelInfo, UploadAtRiskResp, UploadShipmentDetail } from './types';

export const UploadOrderDrawer: React.FC<{
  datasetId: string;
  orderId: string | null;
  onClose: () => void;
  onSaved?: () => void;
}> = ({ datasetId, orderId, onClose, onSaved }) => {
  const det = useApi<UploadShipmentDetail>(
    orderId ? `/shipments/${encodeURIComponent(orderId)}?dataset_id=${encodeURIComponent(datasetId)}` : null
  );
  const d = det.data;
  const o = d?.order;
  const p = d?.prediction;

  return (
    <Drawer
      open={Boolean(orderId)}
      onClose={onClose}
      title={orderId ? `Order ${orderId}` : ''}
      subtitle={
        o ? (
          <>
            {o.order_date || 'No date'} · {o.shipping_mode} · {o.order_region}
            {o.scheduled_days != null ? ` · Scheduled ${o.scheduled_days}d` : ''}
          </>
        ) : 'Loading order details…'
      }
    >
      {!orderId ? null : det.loading || det.error || !d || !o || !p ? (
        <LoadState loading={det.loading} error={det.error ?? (!det.loading ? 'Order not found.' : null)} onRetry={det.reload} />
      ) : (
        <div className="space-y-5">
          <div className="p-4 rounded-xl bg-neutral-900 border border-neutral-800 flex flex-wrap items-center gap-6">
            <Gauge value={p.probability} label="Estimated late risk" />
            <div className="space-y-1.5 text-xs font-sans text-neutral-300 flex-1 min-w-[200px]">
              <div className="flex flex-wrap items-center gap-2">
                <StatusPill status={p.band} />
                <DataBadge
                  kind={p.method === 'model' ? 'ASSUMED' : 'RULE'}
                  text={p.method === 'model' ? `Model · ${p.model}` : 'Rule · Mode + Region'}
                />
              </div>
              <div>
                Recorded outcome:{' '}
                <b>
                  {o.actually_late == null ? 'Unknown' : o.actually_late === 1 ? 'Arrived late' : 'Delivered on time'}
                </b>
                {o.actual_days != null ? ` (${o.actual_days}d actual)` : ''}
              </div>
              <div className="text-[11px] text-neutral-400">{d.outcome_note}</div>
            </div>
          </div>

          {p.explanation && (
            <Card title="Why is this order risky?" note={p.explanation.caution}>
              <p className="text-xs text-neutral-300 font-sans mb-3">{p.explanation.sentence}</p>
              <div className="space-y-2">
                {p.explanation.contributions.slice(0, 5).map((c) => {
                  const pctDiff = +(c.contribution * 100).toFixed(1);
                  const pos = c.contribution >= 0;
                  return (
                    <div key={c.feature} className="flex items-center justify-between gap-3 text-xs font-mono py-1 border-b border-neutral-900">
                      <span className="text-neutral-200 font-sans">
                        <b>{c.label}:</b> {String(c.value)}
                      </span>
                      <span className={pos ? 'text-rose-400' : 'text-emerald-400'}>
                        {pos ? '+' : ''}{pctDiff}%
                      </span>
                    </div>
                  );
                })}
              </div>
            </Card>
          )}

          <DecisionPanel
            entityType="shipment"
            entityId={String(o.order_id)}
            recommendations={d.recommendations}
            decisions={d.decisions}
            modelVersion={p.model_version}
            riskProbability={p.probability}
            datasetId={datasetId}
            onSaved={() => {
              det.reload();
              onSaved?.();
            }}
          />
        </div>
      )}
    </Drawer>
  );
};

const pct = (v: number) => `${(100 * v).toFixed(1)}%`;

export const LogisticsAnalytics: React.FC<{ datasetId?: string }> = ({ datasetId = 'default' }) => {
  const [market, setMarket] = useState('All');
  const [mode, setMode] = useState('All');
  const [year, setYear] = useState('All');
  const [riskBand, setRiskBand] = useState<'All' | 'High' | 'Medium' | 'Low'>('All');
  const [page, setPage] = useState(1);
  const [sortBy, setSortBy] = useState('risk_probability');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc');
  const [selectedOrderId, setSelectedOrderId] = useState<string | null>(null);

  const qs = new URLSearchParams({ dataset_id: datasetId, market, shipping_mode: mode, ...(year !== 'All' ? { year } : {}) }).toString();
  const r = useApi<LogisticsResp>(`/logistics?${qs}`);
  const m = useApi<ModelInfo>(`/model?dataset_id=${datasetId}`);
  const isDefault = datasetId === 'default';
  const riskQs = new URLSearchParams({
    dataset_id: datasetId,
    band: riskBand,
    page: String(page),
    page_size: '25',
    sort_by: sortBy,
    sort_dir: sortDir,
  }).toString();
  const risk = useApi<UploadAtRiskResp>(!isDefault ? `/shipments/at-risk?${riskQs}` : null);
  const d = r.data;
  const modeColor = (v: number) => (v >= 80 ? '#ef4444' : v >= 50 ? '#f59e0b' : '#e5e5e5');

  const toggleSort = (col: string) => {
    if (sortBy === col) {
      setSortDir((prev) => (prev === 'desc' ? 'asc' : 'desc'));
    } else {
      setSortBy(col);
      setSortDir(col === 'order_id' || col === 'shipping_mode' || col === 'order_region' ? 'asc' : 'desc');
    }
    setPage(1);
  };

  if (d && d.is_available === false) {
    return (
      <Fade>
        <div className="space-y-6">
          <UnavailableBanner
            title="Logistics Analytics Unavailable"
            reason={d.missing_reason ?? "The selected dataset does not include shipping mode or delivery delay records."}
            columnsNeeded="shipping_mode, scheduled_days, actual_days (or is_late)"
          />
        </div>
      </Fade>
    );
  }

  return (
    <Fade>
      <div className="space-y-6">
        <Explain>
          {isDefault ? (
            <>
              <b>REAL DATA</b> (DataCo, 10,000 orders). An order is <b>late</b> when the real shipping days are more than the scheduled days.
              Use the filters to look at one market, shipping mode or year.
            </>
          ) : (
            <>
              <b>Dynamic Logistics Performance.</b> Delay patterns, shipping mode reliability, and transit variances computed for the active dataset.
            </>
          )}
        </Explain>

        <div className="flex flex-wrap gap-4 items-end">
          <Select label="Market" value={market} options={d?.options.markets ?? []} onChange={setMarket} />
          <Select label="Shipping mode" value={mode} options={d?.options.shipping_modes ?? []} onChange={setMode} />
          <Select label="Year" value={year} options={(d?.options.years ?? []).map(String)} onChange={setYear} />
        </div>

        {!d ? <LoadState loading={r.loading} error={r.error} onRetry={r.reload} /> : d.kpis.total_orders === 0 ? (
          <Explain>No orders match these filters. Try different choices.</Explain>
        ) : (
          <>
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              <Kpi label="Orders" value={num(d.kpis.total_orders)} />
              <Kpi label="Late rate" value={d.kpis.late_rate_pct == null ? 'Not in this file' : `${d.kpis.late_rate_pct}%`} tone={d.kpis.late_rate_pct == null ? 'normal' : 'bad'} hint={d.kpis.late_orders == null ? (d.kpis.note ?? 'Late flag missing') : `${num(d.kpis.late_orders)} late orders`} />
              <Kpi label="Scheduled vs real days" value={`${num(d.kpis.avg_scheduled_days, 1)} → ${num(d.kpis.avg_actual_days, 1)}`} hint="Average days" />
              <Kpi label="Days over (late orders)" value={num(d.kpis.avg_days_over_when_late, 1)} tone={d.kpis.avg_days_over_when_late == null ? 'normal' : 'warn'} />
            </div>

            {d.kpis.has_late_data === false && (
              <Explain>
                <b>Partial shipment metrics:</b> {d.kpis.note ?? 'late/on-time column not available'}. Showing order counts without fabricated delay rates.
              </Explain>
            )}

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {d.by_mode.some((x) => x.late_rate_pct != null) ? (
                <Card title="Late rate by shipping mode" types={['Diagnostic']} badge={<DataBadge kind={isDefault ? 'REAL' : 'UPLOAD'} />}
                      note="Fast modes have little time, so they are late more often.">
                  <Columns unit="%" max={100} items={d.by_mode.filter((x) => x.late_rate_pct != null).map((x) => ({ label: x.shipping_mode.replace(' Class', ''), value: x.late_rate_pct!, sub: `${num(x.orders)} orders`, color: modeColor(x.late_rate_pct!) }))} />
                </Card>
              ) : d.by_mode.length > 0 && (
                <Card title="Orders by shipping mode" types={['Descriptive']} badge={<DataBadge kind="UPLOAD" />}
                      note="Late/on-time column is not in this file, so order counts are shown.">
                  <HBar digits={0} items={d.by_mode.map((x) => ({ label: x.shipping_mode, value: x.orders, color: '#e5e5e5' }))} />
                </Card>
              )}
              {d.by_market.length > 0 && (
                <Card title="Late rate by market" types={['Descriptive']} badge={<DataBadge kind={isDefault ? 'REAL' : 'UPLOAD'} />}
                      note="Where the order goes compared across global destination markets.">
                  <HBar max={100} unit="%" items={d.by_market.map((x) => ({ label: x.market, value: x.late_rate_pct, sub: `${num(x.orders)} orders`, color: '#e5e5e5' }))} />
                </Card>
              )}
              {d.by_month.length > 0 && (
                <Card title="Late rate over time" types={['Descriptive']} badge={<DataBadge kind={isDefault ? 'REAL' : 'UPLOAD'} />}>
                  <LineTrend points={d.by_month.map((x) => ({ label: x.month, value: x.late_rate_pct }))} min={0} max={100} />
                </Card>
              )}
              {d.days_over.length > 0 && (
                <Card title="How late are late orders?" types={['Descriptive']} badge={<DataBadge kind={isDefault ? 'REAL' : 'UPLOAD'} />}
                      note="Number of late orders grouped by days over schedule.">
                  <HBar digits={0} items={d.days_over.map((x) => ({ label: x.bucket, value: x.orders, color: '#f59e0b' }))} />
                </Card>
              )}
            </div>

            {/* Predictive ML Model Card */}
            {m.data && (
              <Card title="Machine Learning: Late-Delivery Predictor" types={['Predictive']} badge={<DataBadge kind={isDefault ? 'REAL' : 'UPLOAD'} />}
                    note="Model trained on historical orders to estimate late delivery risk at the time the order is placed.">
                {m.data.available === false ? (
                  <p className="text-xs text-neutral-400 font-sans">{m.data.reason}</p>
                ) : (
                  <div className="space-y-4">
                    <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs font-mono">
                      {(() => {
                        const md = m.data!;
                        const ch = md.chosen_model ?? '';
                        const res = md.test_results?.[ch];
                        const rule = md.test_results?.['Business rule (shipping mode)'] ?? md.test_results?.['Simple rule (shipping mode only)'];
                        return (
                          <>
                            <div className="p-3 bg-neutral-900 rounded-lg border border-neutral-800">
                              <span className="text-neutral-500 uppercase text-[10px] block">Chosen model</span>
                              <span className="text-white font-bold">{ch || '–'}</span>
                            </div>
                            <div className="p-3 bg-neutral-900 rounded-lg border border-neutral-800">
                              <span className="text-neutral-500 uppercase text-[10px] block">Test ROC-AUC</span>
                              <span className="text-emerald-400 font-bold">{res ? res.roc_auc.toFixed(4) : '–'}</span>
                            </div>
                            <div className="p-3 bg-neutral-900 rounded-lg border border-neutral-800">
                              <span className="text-neutral-500 uppercase text-[10px] block">Test accuracy</span>
                              <span className="text-white font-bold">{res ? pct(res.accuracy) : '–'}</span>
                            </div>
                            <div className="p-3 bg-neutral-900 rounded-lg border border-neutral-800">
                              <span className="text-neutral-500 uppercase text-[10px] block">Rule baseline (ROC-AUC)</span>
                              <span className="text-amber-400 font-bold">{rule ? rule.roc_auc.toFixed(4) : '–'}</span>
                            </div>
                          </>
                        );
                      })()}
                    </div>
                    {isDefault && (
                      <p className="text-[11px] text-neutral-400 font-sans">
                        Full comparison of all six models, calibration, SHAP explanations and the "does ML beat the rule?" test are in the <b>Model Lab</b> tab.
                      </p>
                    )}
                  </div>
                )}
              </Card>
            )}

            {/* Orders to watch for uploaded datasets */}
            {!isDefault && (
              <Card
                title="Orders to watch"
                types={['Predictive', 'Prescriptive']}
                badge={
                  risk.data?.method ? (
                    <DataBadge
                      kind={risk.data.method === 'model' ? 'ASSUMED' : 'RULE'}
                      text={risk.data.method === 'model'
                        ? `Scored by model · ${risk.data.model_name}`
                        : 'Scored by rule · Mode + Region'}
                    />
                  ) : (
                    <DataBadge kind="UPLOAD" />
                  )
                }
                note={risk.data?.note ?? 'Click any order row to inspect risk drivers and record a decision.'}
              >
                {risk.data && risk.data.is_available === false ? (
                  <UnavailableBanner
                    title="Order Scoring Unavailable"
                    reason={risk.data.missing_reason}
                    columnsNeeded={risk.data.needs_columns}
                  />
                ) : !risk.data ? (
                  <LoadState loading={risk.loading} error={risk.error} onRetry={risk.reload} />
                ) : (
                  <div className="space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="flex flex-wrap gap-1.5">
                        {(['All', 'High', 'Medium', 'Low'] as const).map((b) => {
                          const cnt = b === 'All'
                            ? Object.values(risk.data?.band_counts ?? {}).reduce((a, v) => a + v, 0)
                            : risk.data?.band_counts?.[b] ?? 0;
                          return (
                            <button
                              key={b}
                              type="button"
                              onClick={() => { setRiskBand(b); setPage(1); }}
                              className={`px-3 py-1 rounded text-[11px] font-mono font-bold cursor-pointer border ${
                                riskBand === b
                                  ? 'bg-white text-black border-white'
                                  : 'bg-neutral-900 text-neutral-300 border-neutral-700 hover:border-neutral-500'
                              }`}
                            >
                              {b} ({num(cnt)})
                            </button>
                          );
                        })}
                      </div>
                      <span className="text-[11px] font-mono text-neutral-400">
                        Click a row to review &amp; decide
                      </span>
                    </div>

                    <div className="overflow-x-auto">
                      <table className="w-full text-xs font-mono">
                        <thead>
                          <tr className="text-left text-neutral-400 border-b border-neutral-800">
                            {[
                              ['order_id', 'Order'],
                              ['order_date', 'Date'],
                              ['shipping_mode', 'Mode'],
                              ['order_region', 'Region'],
                              ['risk_probability', 'Risk'],
                              ['actually_late', 'Outcome'],
                            ].map(([col, label]) => (
                              <th
                                key={col}
                                onClick={() => toggleSort(col)}
                                className="py-2 pr-4 font-normal uppercase tracking-wider text-[10px] whitespace-nowrap cursor-pointer hover:text-white select-none"
                              >
                                {label} {sortBy === col ? (sortDir === 'asc' ? '↑' : '↓') : ''}
                              </th>
                            ))}
                            <th className="py-2 pr-4 font-normal uppercase tracking-wider text-[10px]">Top reasons</th>
                            <th className="py-2 font-normal uppercase tracking-wider text-[10px] text-right">Action</th>
                          </tr>
                        </thead>
                        <tbody>
                          {risk.data.orders.map((o) => (
                            <tr
                              key={o.order_id}
                              onClick={() => setSelectedOrderId(o.order_id)}
                              className="border-b border-neutral-900 text-neutral-200 cursor-pointer hover:bg-neutral-900/80 transition-colors"
                            >
                              <td className="py-2 pr-4 text-white font-bold whitespace-nowrap">{o.order_id}</td>
                              <td className="pr-4 whitespace-nowrap text-neutral-400">{o.order_date || '–'}</td>
                              <td className="pr-4 whitespace-nowrap">{o.shipping_mode}</td>
                              <td className="pr-4 whitespace-nowrap">{o.order_region}</td>
                              <td className="pr-4 whitespace-nowrap">
                                <StatusPill status={o.risk_level} />{' '}
                                <span className="ml-1 font-bold">{o.risk_pct.toFixed(0)}%</span>
                              </td>
                              <td className="pr-4 whitespace-nowrap">
                                {o.actually_late == null ? '–' : o.actually_late === 1 ? (
                                  <span className="text-rose-400">Late</span>
                                ) : (
                                  <span className="text-emerald-400">On time</span>
                                )}
                              </td>
                              <td className="pr-4 font-sans text-neutral-400 max-w-[340px]">
                                <span className="line-clamp-1">{o.reasons[0] ?? '–'}</span>
                              </td>
                              <td className="text-right text-sky-400 whitespace-nowrap font-sans text-[11px]">Decide →</td>
                            </tr>
                          ))}
                          {risk.data.orders.length === 0 && (
                            <tr>
                              <td colSpan={8} className="py-6 text-center text-neutral-500">
                                No orders in the {riskBand} risk band.
                              </td>
                            </tr>
                          )}
                        </tbody>
                      </table>
                    </div>

                    {risk.data.total_pages > 1 && (
                      <div className="flex items-center justify-between text-xs font-mono text-neutral-400 pt-2">
                        <span>
                          Page {risk.data.page} of {risk.data.total_pages} ({num(risk.data.total)} orders)
                        </span>
                        <div className="flex gap-2">
                          <button
                            type="button"
                            disabled={page <= 1}
                            onClick={() => setPage((p) => Math.max(1, p - 1))}
                            className="px-3 py-1 rounded border border-neutral-700 disabled:opacity-40 hover:bg-neutral-900 cursor-pointer"
                          >
                            Prev
                          </button>
                          <button
                            type="button"
                            disabled={page >= risk.data.total_pages}
                            onClick={() => setPage((p) => p + 1)}
                            className="px-3 py-1 rounded border border-neutral-700 disabled:opacity-40 hover:bg-neutral-900 cursor-pointer"
                          >
                            Next
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </Card>
            )}
          </>
        )}
      </div>
      <UploadOrderDrawer
        datasetId={datasetId}
        orderId={selectedOrderId}
        onClose={() => setSelectedOrderId(null)}
        onSaved={risk.reload}
      />
    </Fade>
  );
};
