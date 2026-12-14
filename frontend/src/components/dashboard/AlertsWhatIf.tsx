import React, { useState } from 'react';
import { apiPost, useApi } from '../../lib/api';
import { Card, DataBadge, Explain, Fade, LoadState, Select, SourceTag, StatusPill, UnavailableBanner } from './ui';
import { UploadOrderDrawer } from './LogisticsAnalytics';
import { UploadItemDrawer } from './InventoryAnalytics';
import { UploadVendorDrawer } from './SupplierAnalytics';
import type { AlertItem, AlertsResp, InvWhatIfResp, ShipWhatIfResp, WhatIfOptions } from './types';

type Filter = 'all' | 'inventory' | 'supplier' | 'shipment';

export const AlertsWhatIf: React.FC<{ datasetId?: string }> = ({ datasetId = 'default' }) => {
  const al = useApi<AlertsResp>(`/alerts?dataset_id=${datasetId}`);
  const opt = useApi<WhatIfOptions>(`/whatif/options?dataset_id=${datasetId}`);
  const [filter, setFilter] = useState<Filter>('all');
  const [selectedOrderId, setSelectedOrderId] = useState<string | null>(null);
  const [selectedItemId, setSelectedItemId] = useState<string | null>(null);
  const [selectedVendor, setSelectedVendor] = useState<string | null>(null);
  const isDefault = datasetId === 'default';

  const openAlertDrawer = (a: AlertItem) => {
    if (isDefault) return;
    const entityId = a.entity_id ?? a.id.replace(/^(ship|inv|sup)-/, '');
    if (a.type === 'shipment') setSelectedOrderId(entityId);
    else if (a.type === 'inventory') setSelectedItemId(entityId);
    else if (a.type === 'supplier') setSelectedVendor(entityId);
  };

  // shipment what-if
  const [mode, setMode] = useState('Standard Class');
  const [region, setRegion] = useState('Western Europe');
  const [segment] = useState('Consumer');
  const [qty] = useState(3);
  const [month] = useState(6);
  const [shipRes, setShipRes] = useState<ShipWhatIfResp | null>(null);
  const [shipErr, setShipErr] = useState<string | null>(null);

  // inventory what-if
  const [demand, setDemand] = useState(30);
  const [delay, setDelay] = useState(5);
  const [supplier, setSupplier] = useState('All');
  const [invRes, setInvRes] = useState<InvWhatIfResp | null>(null);
  const [invErr, setInvErr] = useState<string | null>(null);

  const runShip = () => {
    setShipErr(null);
    apiPost<ShipWhatIfResp>(`/whatif/shipment?dataset_id=${datasetId}`, {
      shipping_mode: mode,
      order_region: region,
      customer_segment: segment,
      total_quantity: qty,
      order_month: month,
    })
      .then(setShipRes)
      .catch((e: Error) => setShipErr(e.message));
  };

  const runInv = () => {
    setInvErr(null);
    apiPost<InvWhatIfResp>(`/whatif/inventory?dataset_id=${datasetId}`, {
      demand_change_pct: demand,
      extra_delay_days: delay,
      supplier,
    })
      .then(setInvRes)
      .catch((e: Error) => setInvErr(e.message));
  };

  const list = (al.data?.alerts ?? []).filter((a) => filter === 'all' || a.type === filter);

  return (
    <Fade>
      <div className="space-y-6">
        <Explain>
          {isDefault ? (
            <>
              Every alert indicates whether its recommendation comes from <SourceTag source="RULE" /> a fixed business rule, or <SourceTag source="ML MODEL" /> an
              estimate from the machine-learning model.
            </>
          ) : (
            <>
              <b>Dynamic Alerts & Disruption Simulation.</b> Evaluated from anomalies and operational stress parameters in the selected dataset.
            </>
          )}
        </Explain>

        {!al.data ? <LoadState loading={al.loading} error={al.error} onRetry={al.reload} /> : (
          <Card title="Operational Alerts" types={['Prescriptive']}
                note={`Showing ${list.length} alerts for the active dataset.`}>
            <div className="flex flex-wrap gap-2 mb-4">
              {([['all', 'All'], ['inventory', `Inventory (${al.data.counts?.inventory ?? 0})`], ['supplier', `Suppliers (${al.data.counts?.supplier ?? 0})`], ['shipment', `Shipments (${al.data.counts?.shipment ?? 0})`]] as [Filter, string][]).map(([k, label]) => (
                <button key={k} onClick={() => setFilter(k)}
                        className={`px-3 py-1.5 rounded text-[11px] font-mono font-bold uppercase cursor-pointer border ${filter === k ? 'bg-white text-black border-white' : 'bg-neutral-900 text-neutral-300 border-neutral-700 hover:border-neutral-500'}`}>
                  {label}
                </button>
              ))}
            </div>
            <div className="space-y-3 max-h-[520px] overflow-auto pr-1">
              {list.map((a, idx) => (
                <div
                  key={`${a.id}-${idx}`}
                  onClick={() => openAlertDrawer(a)}
                  className={`p-3.5 rounded-xl bg-black border border-neutral-800 ${
                    !isDefault ? 'cursor-pointer hover:border-neutral-600 hover:bg-neutral-900/70 transition-colors' : ''
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusPill status={a.severity} />
                      <SourceTag source={a.source} />
                      <DataBadge kind={isDefault ? 'REAL' : 'UPLOAD'} text={a.label} />
                    </div>
                    {!isDefault && <span className="text-xs font-sans text-sky-400">Decide →</span>}
                  </div>
                  <div className="text-sm font-bold text-white font-sans">{a.title}</div>
                  <div className="text-xs text-neutral-400 font-sans mt-1">{a.detail}</div>
                  <div className="text-xs text-amber-300 font-sans mt-2 flex items-center gap-1.5">
                    <span className="font-mono font-bold uppercase text-[10px] text-neutral-400">Action:</span>
                    <span>{a.action}</span>
                  </div>
                </div>
              ))}
              {list.length === 0 && (
                <div className="py-8 text-center text-neutral-500 font-mono text-xs">
                  No active alerts in this category for the selected dataset.
                </div>
              )}
            </div>
          </Card>
        )}

        {/* What-If Simulators */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Shipment What-If */}
          <Card title="Freight Mode What-If" types={['Predictive']} badge={<DataBadge kind={isDefault ? 'REAL' : 'UPLOAD'} />}
                note="Select order details to estimate late delivery risk across all 4 shipping modes.">
            {!isDefault && al.data?.capabilities && !al.data.capabilities.logistics ? (
              <UnavailableBanner title="Shipment Simulator Unavailable" reason="This uploaded CSV does not contain shipment mode or delivery delay columns." columnsNeeded="shipping_mode, scheduled_days, actual_days (or is_late)" />
            ) : (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3">
                <Select label="Shipping mode" value={mode} options={opt.data?.shipping_modes ?? ['Same Day', 'First Class', 'Second Class', 'Standard Class']} onChange={setMode} />
                <Select label="Region" value={region} options={opt.data?.regions?.map((r) => r.region) ?? ['Western Europe', 'US West', 'East Asia']} onChange={setRegion} />
              </div>
              <button onClick={runShip} className="w-full py-2.5 rounded bg-white hover:bg-neutral-200 text-black text-xs font-bold uppercase tracking-wider cursor-pointer transition-colors font-mono">
                Simulate Delivery Risk
              </button>
              {shipErr && <div className="text-xs text-red-400 font-mono">{shipErr}</div>}
              {shipRes && shipRes.is_available === false && (
                <UnavailableBanner title="Shipment Simulator Unavailable" reason={shipRes.missing_reason} columnsNeeded={shipRes.needs_columns} />
              )}
              {shipRes && shipRes.is_available !== false && (
                <div className="p-4 rounded-xl bg-black border border-neutral-800 space-y-3 font-mono text-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-neutral-400 uppercase text-[10px]">Predicted Delay Risk:</span>
                    <span className={`text-sm font-bold ${shipRes.level === 'High' ? 'text-red-400' : 'text-emerald-400'}`}>
                      {shipRes.probability != null ? `${(shipRes.probability * 100).toFixed(1)}% (${shipRes.level})` : '—'}
                    </span>
                  </div>
                  <div className="space-y-1.5 pt-2 border-t border-neutral-900">
                    <span className="text-[10px] text-neutral-500 uppercase">Mode Comparison:</span>
                    {shipRes.compare.map((c) => (
                      <div key={c.shipping_mode} className="flex justify-between items-center text-[11px] text-neutral-300">
                        <span>{c.shipping_mode}</span>
                        <span className={c.level === 'High' ? 'text-red-400 font-bold' : 'text-neutral-400'}>
                          {(c.probability * 100).toFixed(1)}%
                        </span>
                      </div>
                    ))}
                  </div>
                  {shipRes.advice?.map((adv, idx) => (
                    <div key={idx} className="p-2 rounded bg-neutral-900 text-amber-300 text-[11px] font-sans">
                      {adv.text}
                    </div>
                  ))}
                </div>
              )}
            </div>
            )}
          </Card>

          {/* Inventory What-If */}
          <Card title="Inventory Stress Simulator" types={['Prescriptive']} badge={<DataBadge kind="UPLOAD" />}
                note="Simulate sudden demand spikes or supplier delays to test supply chain resilience.">
            {!isDefault && al.data?.capabilities && !al.data.capabilities.inventory ? (
              <UnavailableBanner title="Inventory Simulator Unavailable" reason="This uploaded CSV does not contain SKU or stock/demand columns." columnsNeeded="sku_id (or product_name), stock_on_hand, avg_daily_demand" />
            ) : (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3">
                <label className="flex flex-col gap-1 text-[10px] font-mono text-neutral-400 uppercase tracking-wider">
                  Demand Change: +{demand}%
                  <input type="range" min="-30" max="150" step="10" value={demand} onChange={(e) => setDemand(+e.target.value)} className="accent-red-500 cursor-pointer" />
                </label>
                <label className="flex flex-col gap-1 text-[10px] font-mono text-neutral-400 uppercase tracking-wider">
                  Extra Supplier Delay: +{delay} days
                  <input type="range" min="0" max="25" step="1" value={delay} onChange={(e) => setDelay(+e.target.value)} className="accent-red-500 cursor-pointer" />
                </label>
              </div>
              <Select label="Filter by Supplier" value={supplier} options={['All', ...(opt.data?.suppliers ?? [])]} onChange={setSupplier} />
              <button onClick={runInv} className="w-full py-2.5 rounded bg-white hover:bg-neutral-200 text-black text-xs font-bold uppercase tracking-wider cursor-pointer transition-colors font-mono">
                Run Disruption Simulation
              </button>
              {invErr && <div className="text-xs text-red-400 font-mono">{invErr}</div>}
              {invRes && invRes.is_available === false && (
                <UnavailableBanner title="Inventory Simulator Unavailable" reason={invRes.missing_reason} columnsNeeded={invRes.needs_columns} />
              )}
              {invRes && invRes.is_available !== false && (
                <div className="p-4 rounded-xl bg-black border border-neutral-800 space-y-3 font-mono text-xs">
                  <div className="grid grid-cols-3 gap-2 text-center">
                    <div className="p-2 rounded bg-red-500/10 border border-red-500/30">
                      <span className="text-[10px] text-red-400 uppercase block">Critical</span>
                      <span className="text-sm font-bold text-red-400">{invRes.before.Critical} → {invRes.after.Critical}</span>
                    </div>
                    <div className="p-2 rounded bg-amber-500/10 border border-amber-500/30">
                      <span className="text-[10px] text-amber-400 uppercase block">Reorder</span>
                      <span className="text-sm font-bold text-amber-400">{invRes.before.Reorder} → {invRes.after.Reorder}</span>
                    </div>
                    <div className="p-2 rounded bg-emerald-500/10 border border-emerald-500/30">
                      <span className="text-[10px] text-emerald-400 uppercase block">Healthy OK</span>
                      <span className="text-sm font-bold text-emerald-400">{invRes.before.OK} → {invRes.after.OK}</span>
                    </div>
                  </div>
                  {invRes.advice?.map((adv, idx) => (
                    <div key={idx} className="p-2 rounded bg-neutral-900 text-amber-300 text-[11px] font-sans">
                      {adv.text}
                    </div>
                  ))}
                </div>
              )}
            </div>
            )}
          </Card>
        </div>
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
