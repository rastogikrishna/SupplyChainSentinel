import React, { useState } from 'react';
import { useApi, num } from '../../lib/api';
import { Card, DataBadge, Explain, Fade, Kpi, LoadState, Select, StatusPill, UnavailableBanner } from './ui';
import { StackedBars } from './viz';
import { Drawer } from './Drawer';
import { DecisionPanel } from './DecisionPanel';
import type { InventoryResp, UploadItemDetail } from './types';

export const UploadItemDrawer: React.FC<{
  datasetId: string;
  itemId: string | null;
  onClose: () => void;
  onSaved?: () => void;
}> = ({ datasetId, itemId, onClose, onSaved }) => {
  const det = useApi<UploadItemDetail>(
    itemId ? `/inventory/item/${encodeURIComponent(itemId)}?dataset_id=${encodeURIComponent(datasetId)}` : null
  );
  const d = det.data;
  const it = d?.item;

  return (
    <Drawer
      open={Boolean(itemId)}
      onClose={onClose}
      title={it ? `${it.product_name} (${it.sku_id})` : itemId ? `Item ${itemId}` : ''}
      subtitle={it ? `${it.warehouse ?? 'Not in this file'} · ${it.category ?? '—'} · Supplier: ${it.supplier ?? 'Not in this file'}` : 'Loading item details…'}
    >
      {!itemId ? null : det.loading || det.error || !d || !it ? (
        <LoadState loading={det.loading} error={det.error ?? (!det.loading ? 'Item not found.' : null)} onRetry={det.reload} />
      ) : (
        <div className="space-y-5">
          <div className="p-4 rounded-xl bg-neutral-900 border border-neutral-800 space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <StatusPill status={it.stock_status} />
              <span className="text-xs font-mono text-neutral-300">
                {num(it.days_of_supply, 1)} days of cover · Lead time {it.lead_time_days != null ? `${it.lead_time_days}d` : 'Not in this file'}
              </span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono">
              <div className="p-2.5 rounded-lg bg-black border border-neutral-800">
                <div className="text-[10px] text-neutral-500 uppercase">Stock on hand</div>
                <div className="text-white font-bold">{num(it.stock_on_hand)}</div>
              </div>
              <div className="p-2.5 rounded-lg bg-black border border-neutral-800">
                <div className="text-[10px] text-neutral-500 uppercase">Daily demand</div>
                <div className="text-white font-bold">{num(it.avg_daily_demand, 1)}</div>
              </div>
              <div className="p-2.5 rounded-lg bg-black border border-neutral-800">
                <div className="text-[10px] text-neutral-500 uppercase">Reorder point</div>
                <div className="text-white font-bold">{num(it.reorder_point)}</div>
              </div>
              <div className="p-2.5 rounded-lg bg-black border border-neutral-800">
                <div className="text-[10px] text-neutral-500 uppercase">Suggested order</div>
                <div className="text-amber-300 font-bold">{it.suggested_order_qty ? `${num(it.suggested_order_qty)} u` : '—'}</div>
              </div>
            </div>
          </div>

          <DecisionPanel
            entityType="inventory"
            entityId={String(it.sku_id).slice(0, 60)}
            recommendations={d.recommendations}
            decisions={d.decisions}
            modelVersion="inventory-rule-v1"
            riskProbability={null}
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

export const InventoryAnalytics: React.FC<{ datasetId?: string }> = ({ datasetId = 'default' }) => {
  const [wh, setWh] = useState('All');
  const [cat, setCat] = useState('All');
  const [sup, setSup] = useState('All');
  const [st, setSt] = useState('All');
  const [selectedItemId, setSelectedItemId] = useState<string | null>(null);
  const qs = new URLSearchParams({ dataset_id: datasetId, warehouse: wh, category: cat, supplier: sup, status: st }).toString();
  const r = useApi<InventoryResp>(`/inventory?${qs}`);
  const d = r.data;

  if (d && d.is_available === false) {
    return (
      <Fade>
        <div className="space-y-6">
          <UnavailableBanner
            title="Inventory Analytics Unavailable"
            reason={d.missing_reason ?? "The selected dataset does not contain inventory product or warehouse stock fields."}
            columnsNeeded={d.needs_columns ?? "sku_id (or product_name), stock_on_hand, avg_daily_demand"}
          />
        </div>
      </Fade>
    );
  }

  return (
    <Fade>
      <div className="space-y-6">
        <Explain>
          {datasetId === 'default' ? (
            <>
              <b>DEMO DATA.</b> 40 made-up products. <b>Days of supply</b> = stock on hand / daily demand. A product is
              <b> Critical</b> when its days of supply are fewer than the supplier's usual delivery time, because the stock would finish before a new order arrives.
            </>
          ) : (
            <>
              <b>Dynamic Inventory Analytics.</b> Evaluated from SKU inventory levels and daily demand rates in the selected dataset.
            </>
          )}
        </Explain>

        <div className="flex flex-wrap gap-4 items-end">
          <Select label="Warehouse" value={wh} options={d?.options.warehouses ?? []} onChange={setWh} />
          <Select label="Category" value={cat} options={d?.options.categories ?? []} onChange={setCat} />
          <Select label="Supplier" value={sup} options={d?.options.suppliers ?? []} onChange={setSup} />
          <Select label="Status" value={st} options={d?.options.statuses ?? []} onChange={setSt} />
        </div>

        {!d ? <LoadState loading={r.loading} error={r.error} onRetry={r.reload} /> : (
          <>
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              <Kpi label="Products shown" value={num(d.kpis.total_skus)} />
              <Kpi label="Critical" value={num(d.kpis.critical_skus)} tone={d.kpis.critical_skus == null ? 'normal' : 'bad'} hint={d.kpis.critical_skus == null ? 'Lead time not in file' : 'Stock ends before a delivery arrives'} />
              <Kpi label="Reorder soon" value={num(d.kpis.reorder_skus)} tone={d.kpis.reorder_skus == null ? 'normal' : 'warn'} hint="At or below reorder point" />
              <Kpi label="Avg days of supply" value={num(d.kpis.avg_days_of_supply, 1)} />
            </div>

            {d.note && <Explain><b>Note:</b> {d.note}</Explain>}

            {(d.by_supplier.length > 0 || d.by_warehouse.length > 0) && (
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                {d.by_supplier.length > 0 && (
                  <Card title="Stock status by supplier" types={['Diagnostic']} badge={<DataBadge kind="UPLOAD" />}
                        note="Suppliers with long delivery times leave less room for error, so more of their products become critical.">
                    <StackedBars labelKey="label"
                      series={[{ key: 'critical', label: 'Critical', color: '#ef4444' }, { key: 'reorder', label: 'Reorder', color: '#f59e0b' }, { key: 'ok', label: 'OK', color: '#34d399' }]}
                      rows={d.by_supplier.map((s) => ({ label: s.lead_time_days != null ? `${s.supplier} (${s.lead_time_days}d)` : s.supplier, critical: s.critical, reorder: s.reorder, ok: s.ok }))} />
                  </Card>
                )}
                {d.by_warehouse.length > 0 && (
                  <Card title="Stock status by warehouse" types={['Descriptive']} badge={<DataBadge kind="UPLOAD" />}
                        note="How many products are in each status in each warehouse.">
                    <StackedBars labelKey="warehouse"
                      series={[{ key: 'critical', label: 'Critical', color: '#ef4444' }, { key: 'reorder', label: 'Reorder', color: '#f59e0b' }, { key: 'ok', label: 'OK', color: '#34d399' }]}
                      rows={d.by_warehouse} />
                  </Card>
                )}
              </div>
            )}

            <Card title="Items to watch (lowest days of cover first)" types={['Descriptive', 'Prescriptive']} badge={<DataBadge kind="UPLOAD" />}
                  note={`Suggested order = ${d.rules.suggested_order ?? 'Reorder formula'}. Click any item row to review and record a decision.`}>
              <div className="overflow-auto max-h-[420px]">
                <table className="w-full text-xs font-mono">
                  <thead className="sticky top-0 bg-neutral-950">
                    <tr className="text-left text-neutral-400 border-b border-neutral-800">
                      {['Product', 'Warehouse', 'Supplier', 'Stock', 'Daily demand', 'Days of cover', 'Lead time', 'Status', 'Suggested order', 'Action'].map((h) => (
                        <th key={h} className="py-2 pr-4 font-normal uppercase tracking-wider text-[10px] whitespace-nowrap">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {d.items.map((i, idx) => (
                      <tr
                        key={`${i.sku_id}-${i.warehouse ?? 'none'}-${i.supplier ?? 'none'}-${idx}`}
                        onClick={() => datasetId !== 'default' && setSelectedItemId(i.sku_id)}
                        className={`border-b border-neutral-900 text-neutral-200 ${datasetId !== 'default' ? 'cursor-pointer hover:bg-neutral-900/80 transition-colors' : ''}`}
                      >
                        <td className="py-1.5 pr-4 text-white whitespace-nowrap">{i.product_name}</td>
                        <td className="pr-4 whitespace-nowrap text-neutral-400">{i.warehouse ?? '—'}</td>
                        <td className="pr-4 whitespace-nowrap text-neutral-400">{i.supplier ?? '—'}</td>
                        <td className="pr-4">{num(i.stock_on_hand)}</td>
                        <td className="pr-4">{num(i.avg_daily_demand, 1)}</td>
                        <td className="pr-4 font-bold">{num(i.days_of_supply, 1)}</td>
                        <td className="pr-4">{i.lead_time_days != null ? `${i.lead_time_days} d` : '—'}</td>
                        <td className="pr-4"><StatusPill status={i.stock_status} /></td>
                        <td className="pr-4">{i.suggested_order_qty ? `${num(i.suggested_order_qty)} units` : '—'}</td>
                        <td className="text-sky-400 font-sans text-[11px] whitespace-nowrap">{datasetId !== 'default' ? 'Decide →' : '–'}</td>
                      </tr>
                    ))}
                    {d.items.length === 0 && <tr><td colSpan={10} className="py-6 text-center text-neutral-500">No products match these filters.</td></tr>}
                  </tbody>
                </table>
              </div>
            </Card>

            <Card title="How the rules work">
              <ul className="space-y-1.5 text-xs text-neutral-300 font-sans list-disc pl-5">
                {Object.entries(d.rules).map(([k, v]) => <li key={k}><b className="font-mono">{k.replace('_', ' ')}:</b> {v}</li>)}
              </ul>
            </Card>
          </>
        )}
      </div>
      {datasetId !== 'default' && (
        <UploadItemDrawer
          datasetId={datasetId}
          itemId={selectedItemId}
          onClose={() => setSelectedItemId(null)}
          onSaved={r.reload}
        />
      )}
    </Fade>
  );
};
