import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { ClipboardCheck } from 'lucide-react';
import { apiPatch, useApi, num, pct } from '../../lib/api';
import { Card, Explain, Fade, Kpi, LoadState } from './ui';
import { HBar } from './viz';
import type { Decision } from './types';

interface Summary {
  total: number; by_decision: Record<string, number>; acceptance_rate: number | null; note: string;
  by_recommendation: { code: string; entity_type: string; accepted: number; rejected: number; modified: number; with_outcome: number }[];
  outcomes: Record<string, number>;
}
const OUTCOMES = [
  { v: 'problem_avoided', l: 'Problem avoided' }, { v: 'problem_happened', l: 'Problem happened' },
  { v: 'no_issue', l: 'No issue' }, { v: 'unknown', l: 'Unknown' },
];
const dCls: Record<string, string> = { accepted: 'text-emerald-300', rejected: 'text-red-300', modified: 'text-sky-300' };

export const DecisionLog: React.FC<{ datasetId?: string }> = ({ datasetId = 'default' }) => {
  const [type, setType] = useState('All');
  const qs = new URLSearchParams({ dataset_id: datasetId, ...(type !== 'All' ? { entity_type: type } : {}) }).toString();
  const list = useApi<{ decisions: Decision[] }>(`/decisions?${qs}`);
  const sum = useApi<Summary>(`/decisions/summary?dataset_id=${encodeURIComponent(datasetId)}`);
  const [busy, setBusy] = useState<number | null>(null);
  const setOutcome = async (id: number, outcome: string) => {
    setBusy(id);
    try { await apiPatch(`/decisions/${id}/outcome`, { outcome }); list.reload(); sum.reload(); } finally { setBusy(null); }
  };
  const s = sum.data;
  return (
    <Fade>
      <div className="space-y-6">
        <Explain>
          <b>Audit trail.</b> Every suggestion a manager accepted, rejected or changed - with the reason, the evidence shown, the model version and the time.
          Later you can record what really happened. Only <b>real</b> decisions made in this dashboard appear here; nothing is simulated.
        </Explain>
        {!s ? <LoadState loading={sum.loading} error={sum.error} onRetry={sum.reload} /> : (
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <Kpi label="Decisions recorded" value={num(s.total)} />
            <Kpi label="Accepted" value={num(s.by_decision.accepted)} tone="good" hint={s.acceptance_rate !== null ? `${pct(s.acceptance_rate)} of all` : undefined} />
            <Kpi label="Modified" value={num(s.by_decision.modified)} />
            <Kpi label="Rejected" value={num(s.by_decision.rejected)} tone="bad" />
          </div>
        )}
        {s && s.total > 0 && (
          <Card title="Which suggestions do managers agree with?" types={['Diagnostic']} note={s.note}>
            <HBar digits={0} items={s.by_recommendation.map((r) => ({ label: r.code, value: r.accepted, sub: `${r.accepted} accepted · ${r.modified} modified · ${r.rejected} rejected`, color: '#34d399' }))} />
          </Card>
        )}
        <Card title="Decision log" types={['Prescriptive']}>
          <div className="flex gap-1.5 mb-3">
            {['All', 'shipment', 'inventory', 'supplier'].map((t) => (
              <button key={t} onClick={() => setType(t)} className={`px-3 py-1 rounded text-[11px] font-mono uppercase border cursor-pointer ${type === t ? 'bg-white text-black border-white' : 'border-neutral-700 text-neutral-300'}`}>{t}</button>
            ))}
          </div>
          {!list.data ? <LoadState loading={list.loading} error={list.error} onRetry={list.reload} /> : list.data.decisions.length === 0 ? (
            <div className="py-10 text-center text-neutral-500 text-xs font-mono flex flex-col items-center gap-2"><ClipboardCheck className="w-6 h-6" />No decisions yet. Open an order, item or vendor and accept, reject or modify a suggestion.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs font-mono">
                <thead><tr className="text-[10px] uppercase text-neutral-400 text-left border-b border-neutral-800">
                  {['#', 'When', 'What', 'Suggestion', 'Decision', 'Final action / reason', 'Outcome'].map((h) => <th key={h} className="py-2 pr-3">{h}</th>)}</tr></thead>
                <tbody>
                  {list.data.decisions.map((d) => (
                    <motion.tr key={d.id} initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="border-b border-neutral-900 align-top">
                      <td className="py-2 pr-3 text-neutral-500">{d.id}</td>
                      <td className="py-2 pr-3 whitespace-nowrap">{d.decided_at}</td>
                      <td className="py-2 pr-3 whitespace-nowrap">{d.entity_type} <span className="text-white">{d.entity_id}</span></td>
                      <td className="py-2 pr-3 max-w-xs"><div className="text-neutral-200">{d.recommendation_text}</div><div className="text-[10px] text-neutral-500">{d.recommendation_code} · {d.recommendation_source}{d.risk_probability != null ? ` · p=${d.risk_probability}` : ''}</div></td>
                      <td className={`py-2 pr-3 uppercase font-bold ${dCls[d.decision]}`}>{d.decision}</td>
                      <td className="py-2 pr-3 max-w-xs text-neutral-300">{d.final_action ?? '—'}{d.reason && <div className="text-[10px] text-neutral-500">Reason: {d.reason}</div>}</td>
                      <td className="py-2 pr-3">
                        <select disabled={busy === d.id} value={d.outcome ?? ''} onChange={(e) => setOutcome(d.id, e.target.value)}
                          className="bg-neutral-900 border border-neutral-700 rounded px-1.5 py-1 text-[11px] text-white cursor-pointer">
                          <option value="" disabled>Record outcome…</option>
                          {OUTCOMES.map((o) => <option key={o.v} value={o.v}>{o.l}</option>)}
                        </select>
                        {d.outcome_recorded_at && <div className="text-[10px] text-neutral-500 mt-0.5">{d.outcome_recorded_at}</div>}
                      </td>
                    </motion.tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>
    </Fade>
  );
};
