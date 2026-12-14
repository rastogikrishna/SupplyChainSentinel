import React, { useState } from 'react';
import { useApi, num } from '../../lib/api';
import { Card, DataBadge, Explain, Fade, Kpi, LoadState, SourceTag, StatusPill, TypeTag, UnavailableBanner } from './ui';
import { Columns, LineTrend } from './viz';
import { UploadOrderDrawer } from './LogisticsAnalytics';
import { UploadItemDrawer } from './InventoryAnalytics';
import { UploadVendorDrawer } from './SupplierAnalytics';
import type { AlertItem, AlertsResp, DatasetInfo, Overview } from './types';

export const ExecutiveOverview: React.FC<{ datasetId?: string }> = ({ datasetId = 'default' }) => {
  const ov = useApi<Overview>(`/overview?dataset_id=${datasetId}`);
  const ds = useApi<DatasetInfo[]>('/datasets');
  const al = useApi<AlertsResp>(`/alerts?dataset_id=${datasetId}`);
  const [selectedOrderId, setSelectedOrderId] = useState<string | null>(null);
  const [selectedItemId, setSelectedItemId] = useState<string | null>(null);
  const [selectedVendor, setSelectedVendor] = useState<string | null>(null);

  if (!ov.data) return <LoadState loading={ov.loading} error={ov.error} onRetry={ov.reload} />;
  const { shipments: s, inventory: i } = ov.data;
  const modeColor = (r: number) => (r >= 80 ? '#ef4444' : r >= 50 ? '#f59e0b' : '#e5e5e5');
  const isDefault = datasetId === 'default';

  const openAlertDrawer = (a: AlertItem) => {
    if (isDefault) return;
    const entityId = a.entity_id ?? a.id.replace(/^(ship|inv|sup)-/, '');
    if (a.type === 'shipment') setSelectedOrderId(entityId);
    else if (a.type === 'inventory') setSelectedItemId(entityId);
    else if (a.type === 'supplier') setSelectedVendor(entityId);
  };

  return (
    <Fade>
      <div className="space-y-6">
        <Explain>
          {isDefault ? (
            <>
              This page gives a quick summary. <b>Shipments</b> use real public data. <b>Inventory and suppliers</b> use demo data
              made by our own script. The two are kept separate and never joined together.
            </>
          ) : (
            <>
              Dynamic Overview generated from the selected dataset. Analytics automatically reflect the uploaded transaction data.
            </>
          )}
        </Explain>

        {/* Shipments Section */}
        <div>
          <div className="flex items-center gap-2 mb-3">
            <h3 className="text-xs font-mono font-bold text-white uppercase tracking-wider">Shipments</h3>
            <DataBadge kind={isDefault ? 'REAL' : 'UPLOAD'} text={s.label ?? (isDefault ? 'REAL DATA • DataCo' : 'DATASET TRANSACTIONS')} />
            <TypeTag type="Descriptive" />
          </div>
          {s.is_available === false ? (
            <UnavailableBanner title="Shipment Analytics Unavailable" reason={s.missing_reason} columnsNeeded="order_id, shipping_mode, scheduled_days, actual_days" />
          ) : (
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              <Kpi label="Total orders" value={num(s.total_orders)} hint="Total recorded orders" />
              <Kpi label="Late deliveries" value={s.late_orders == null ? 'Not in this file' : num(s.late_orders)} tone={s.late_orders == null ? 'normal' : 'bad'} hint={s.note ?? 'Actual days > scheduled days'} />
              <Kpi label="Late rate" value={s.late_rate_pct == null ? '—' : `${s.late_rate_pct}%`} tone={s.late_rate_pct == null ? 'normal' : 'bad'} hint={s.note ?? 'Late orders / all orders'} />
              <Kpi label="Avg days over schedule" value={num(s.avg_days_over_when_late, 1)} tone={s.avg_days_over_when_late == null ? 'normal' : 'warn'} hint="Only for late orders" />
            </div>
          )}
        </div>

        {/* Inventory & Suppliers Section */}
        <div>
          <div className="flex items-center gap-2 mb-3">
            <h3 className="text-xs font-mono font-bold text-white uppercase tracking-wider">Inventory & suppliers</h3>
            <DataBadge kind="UPLOAD" text={i.label ?? 'INVENTORY STATUS'} />
            <TypeTag type="Descriptive" />
          </div>
          {i.is_available === false ? (
            <UnavailableBanner title="Inventory Analytics Unavailable" reason={i.missing_reason} columnsNeeded={i.needs_columns ?? "sku_id / product_name, stock_on_hand, avg_daily_demand"} />
          ) : (
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              <Kpi label="Products tracked" value={num(i.total_skus)} hint="Catalog SKUs" />
              <Kpi label="Critical stock" value={i.critical_skus == null ? '—' : num(i.critical_skus)} tone={i.critical_skus == null ? 'normal' : 'bad'} hint={i.critical_skus == null ? 'Lead time not in this file' : 'Will run out before a new order arrives'} />
              <Kpi label="High-risk suppliers" value={`${ov.data.high_risk_suppliers} / ${ov.data.suppliers_total}`} tone="warn" hint="Risk score 60 or more" />
              <Kpi label="Avg days of supply" value={num(i.avg_days_of_supply, 1)} hint="Stock / daily demand" />
            </div>
          )}
        </div>

        {/* Charts */}
        {(ov.data.late_by_mode.some((m) => m.late_rate_pct != null) || ov.data.late_by_month.length > 0) && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {ov.data.late_by_mode.some((m) => m.late_rate_pct != null) && (
              <Card title="Late rate by shipping mode" types={['Diagnostic']} badge={<DataBadge kind={isDefault ? 'REAL' : 'UPLOAD'} />}
                    note="Which shipping mode is late most often? The scheduled days are shown under each name.">
                <Columns unit="%" max={100}
                         items={ov.data.late_by_mode.filter((m) => m.late_rate_pct != null).slice().sort((a, b) => (a.scheduled_days ?? 0) - (b.scheduled_days ?? 0)).map((m) => ({
                           label: m.shipping_mode.replace(' Class', ''), value: m.late_rate_pct!, sub: m.scheduled_days != null ? `${m.scheduled_days} day plan` : `${num(m.orders)} orders`, color: modeColor(m.late_rate_pct!),
                         }))} />
              </Card>
            )}
            {ov.data.late_by_month.length > 0 && (
              <Card title="Late rate by month" types={['Descriptive']} badge={<DataBadge kind={isDefault ? 'REAL' : 'UPLOAD'} />}
                    note="Share of orders that arrived late, by order month.">
                <LineTrend points={ov.data.late_by_month.map((m) => ({ label: m.month, value: m.late_rate_pct }))} min={0} max={100} />
              </Card>
            )}
          </div>
        )}

        {/* Business Analytics Key Findings */}
        <Card title="Key findings" note="Each sentence is built from the database numbers when you open this page.">
          <ul className="space-y-2.5">
            {ov.data.findings.map((f, idx) => (
              <li key={idx} className="flex flex-wrap items-center gap-2 text-sm text-neutral-200 font-sans">
                <TypeTag type={f.type} />
                <DataBadge kind={f.label.startsWith('REAL') ? 'REAL' : 'UPLOAD'} text={f.label} />
                <span>{f.text}</span>
              </li>
            ))}
          </ul>
        </Card>

        {/* Active Alerts to Watch */}
        {al.data && (
          <Card
            title="Active alerts to watch"
            types={['Prescriptive']}
            badge={<DataBadge kind={isDefault ? 'REAL' : 'UPLOAD'} />}
            note={isDefault ? 'Active operational alerts across shipments, inventory and suppliers.' : 'Click any alert row to open its decision drawer and record an action.'}
          >
            {al.data.alerts.length === 0 ? (
              <p className="text-xs text-neutral-400 font-sans">No active alerts triggered for this dataset.</p>
            ) : (
              <div className="space-y-2.5 max-h-[380px] overflow-auto pr-1">
                {al.data.alerts.slice(0, 12).map((a, idx) => (
                  <div
                    key={`${a.id}-${idx}`}
                    onClick={() => openAlertDrawer(a)}
                    className={`p-3 rounded-xl bg-black border border-neutral-800 flex flex-wrap items-center justify-between gap-3 ${
                      !isDefault ? 'cursor-pointer hover:border-neutral-600 hover:bg-neutral-900/70 transition-colors' : ''
                    }`}
                  >
                    <div className="space-y-1 flex-1 min-w-[240px]">
                      <div className="flex flex-wrap items-center gap-2">
                        <StatusPill status={a.severity} />
                        <SourceTag source={a.source} />
                        <DataBadge kind={isDefault ? 'REAL' : 'UPLOAD'} text={a.label} />
                      </div>
                      <div className="text-sm font-bold text-white font-sans">{a.title}</div>
                      <div className="text-xs text-neutral-400 font-sans">{a.detail}</div>
                    </div>
                    {!isDefault && <span className="text-xs font-sans text-sky-400 whitespace-nowrap">Decide →</span>}
                  </div>
                ))}
              </div>
            )}
          </Card>
        )}

        {/* Datasets Catalog */}
        <Card title="Available Datasets" note="Switch or upload datasets at any time using the selector above.">
          {ds.data ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {ds.data.map((d) => (
                <div key={d.name} className="p-4 rounded-xl bg-black border border-neutral-800 text-xs font-sans text-neutral-300 space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-bold text-white text-sm">{d.name}</span>
                    <DataBadge kind={d.kind === 'REAL' ? 'REAL' : 'UPLOAD'} text={d.kind === 'REAL' ? 'REAL DATA' : (d.kind === 'USER_UPLOAD' ? 'YOUR UPLOAD' : 'DEMO DATA')} />
                  </div>
                  <div>{num(d.rows)} {d.unit}{d.extra_rows ? ` + ${num(d.extra_rows)} ${d.extra_unit}` : ''}</div>
                  <div><span className="text-neutral-500">Source:</span> {d.source}</div>
                  {d.licence && <div><span className="text-neutral-500">Licence:</span> {d.licence}</div>}
                  <div className="text-neutral-400">{d.note}</div>
                </div>
              ))}
            </div>
          ) : <LoadState loading={ds.loading} error={ds.error} onRetry={ds.reload} />}
        </Card>
      </div>
      {!isDefault && (
        <>
          <UploadOrderDrawer datasetId={datasetId} orderId={selectedOrderId} onClose={() => setSelectedOrderId(null)} onSaved={al.reload} />
          <UploadItemDrawer datasetId={datasetId} itemId={selectedItemId} onClose={() => setSelectedItemId(null)} onSaved={al.reload} />
          <UploadVendorDrawer datasetId={datasetId} vendor={selectedVendor} onClose={() => setSelectedVendor(null)} onSaved={al.reload} />
        </>
      )}
    </Fade>
  );
};
