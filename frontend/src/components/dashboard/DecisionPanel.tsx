import React, { useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Check, History, Pencil, X, BookOpen } from 'lucide-react';
import { apiPost } from '../../lib/api';
import { SourceTag } from './ui';
import type { Decision, Recommendation } from './types';

const decisionStyle: Record<string, string> = {
  accepted: 'text-emerald-300 border-emerald-500/40 bg-emerald-500/10',
  rejected: 'text-red-300 border-red-500/40 bg-red-500/10',
  modified: 'text-sky-300 border-sky-500/40 bg-sky-500/10',
};

/**
 * Suggestions with Accept / Reject / Modify. Every choice is saved to the decision log
 * (who, when, why, the evidence shown and the model version) - the human stays in charge.
 */
export const DecisionPanel: React.FC<{
  entityType: 'shipment' | 'supplier' | 'inventory';
  entityId: string;
  recommendations: Recommendation[];
  decisions?: Decision[];
  modelVersion?: string | null;
  riskProbability?: number | null;
  datasetId?: string;
  onSaved?: () => void;
}> = ({ entityType, entityId, recommendations, decisions = [], modelVersion, riskProbability, datasetId = 'default', onSaved }) => {
  const [open, setOpen] = useState<{ code: string; mode: 'rejected' | 'modified' } | null>(null);
  const [reason, setReason] = useState('');
  const [action, setAction] = useState('');
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [local, setLocal] = useState<Decision[]>([]);
  const history = [...local, ...decisions.filter((d) => !local.some((l) => l.id === d.id))];

  const save = async (r: Recommendation, decision: 'accepted' | 'rejected' | 'modified') => {
    setSaving(true);
    setMsg(null);
    try {
      const d = await apiPost<Decision>('/decisions', {
        dataset_id: datasetId,
        entity_type: entityType, entity_id: entityId.slice(0, 60), recommendation_code: r.code,
        recommendation_text: r.text, recommendation_source: r.source, evidence: { ...r.evidence, docs: r.docs },
        model_version: modelVersion ?? null, risk_probability: riskProbability ?? null, decision,
        final_action: decision === 'modified' ? action : undefined, reason: reason || undefined,
      });
      setLocal((l) => [d, ...l]);
      setMsg({ ok: true, text: `Saved: ${decision} (decision #${d.id}).` });
      setOpen(null); setReason(''); setAction('');
      onSaved?.();
    } catch (e) {
      setMsg({ ok: false, text: (e as Error).message });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-3">
      <div className="text-[11px] font-mono uppercase tracking-wider text-neutral-400">Suggested actions · you decide</div>
      {recommendations.length === 0 && <div className="text-xs text-neutral-400">No suggestion for this case.</div>}
      {recommendations.map((r) => {
        const isOpen = open?.code === r.code;
        return (
          <motion.div layout key={r.code} className="p-3.5 rounded-xl border border-neutral-800 bg-neutral-950">
            <div className="flex items-start justify-between gap-3">
              <div className="space-y-1.5">
                <p className="text-sm text-neutral-100 leading-snug">{r.text}</p>
                <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-mono">
                  <SourceTag source={r.source} />
                  <span className="px-1.5 py-0.5 rounded bg-neutral-900 border border-neutral-800 text-neutral-400">{r.code}</span>
                  {r.docs.map((d) => (
                    <span key={d} className="flex items-center gap-1 px-1.5 py-0.5 rounded bg-violet-500/10 border border-violet-500/30 text-violet-300" title="Approved playbook section">
                      <BookOpen className="w-3 h-3" />{d}
                    </span>
                  ))}
                </div>
              </div>
              <div className="flex shrink-0 gap-1">
                <button disabled={saving} onClick={() => save(r, 'accepted')} title="Accept"
                  className="p-1.5 rounded border border-emerald-500/40 text-emerald-300 hover:bg-emerald-500/20 cursor-pointer disabled:opacity-40"><Check className="w-4 h-4" /></button>
                <button disabled={saving} onClick={() => { setOpen({ code: r.code, mode: 'modified' }); setAction(r.text); }} title="Modify"
                  className="p-1.5 rounded border border-sky-500/40 text-sky-300 hover:bg-sky-500/20 cursor-pointer disabled:opacity-40"><Pencil className="w-4 h-4" /></button>
                <button disabled={saving} onClick={() => setOpen({ code: r.code, mode: 'rejected' })} title="Reject"
                  className="p-1.5 rounded border border-red-500/40 text-red-300 hover:bg-red-500/20 cursor-pointer disabled:opacity-40"><X className="w-4 h-4" /></button>
              </div>
            </div>
            <details className="mt-2 text-[11px] text-neutral-400">
              <summary className="cursor-pointer select-none">Evidence behind this suggestion</summary>
              <div className="mt-1.5 grid grid-cols-2 gap-x-4 gap-y-0.5 font-mono">
                {Object.entries(r.evidence).map(([k, v]) => (
                  <div key={k} className="truncate"><span className="text-neutral-500">{k}:</span> <span className="text-neutral-200">{String(v)}</span></div>
                ))}
              </div>
            </details>
            <AnimatePresence>
              {isOpen && (
                <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
                  <div className="mt-3 space-y-2">
                    {open?.mode === 'modified' && (
                      <label className="block text-[10px] font-mono uppercase text-neutral-400">Your action
                        <textarea value={action} onChange={(e) => setAction(e.target.value)} rows={2} maxLength={500}
                          className="mt-1 w-full bg-neutral-900 border border-neutral-700 rounded p-2 text-xs text-white normal-case focus:outline-none focus:border-white" />
                      </label>
                    )}
                    <label className="block text-[10px] font-mono uppercase text-neutral-400">Reason (required)
                      <input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} placeholder="e.g. carrier already confirmed by phone"
                        className="mt-1 w-full bg-neutral-900 border border-neutral-700 rounded p-2 text-xs text-white normal-case focus:outline-none focus:border-white" />
                    </label>
                    <div className="flex gap-2">
                      <button disabled={saving || !reason.trim() || (open?.mode === 'modified' && !action.trim())} onClick={() => save(r, open!.mode)}
                        className="px-3 py-1.5 rounded bg-white text-black text-xs font-bold uppercase cursor-pointer disabled:opacity-40">
                        Save {open?.mode === 'modified' ? 'modified action' : 'rejection'}
                      </button>
                      <button onClick={() => setOpen(null)} className="px-3 py-1.5 rounded border border-neutral-700 text-xs text-neutral-300 cursor-pointer">Cancel</button>
                    </div>
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </motion.div>
        );
      })}
      <AnimatePresence>
        {msg && (
          <motion.div initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
            className={`text-xs px-3 py-2 rounded border ${msg.ok ? 'border-emerald-500/40 text-emerald-300 bg-emerald-500/10' : 'border-red-500/40 text-red-300 bg-red-500/10'}`}>
            {msg.text}
          </motion.div>
        )}
      </AnimatePresence>
      {history.length > 0 && (
        <div className="pt-2">
          <div className="flex items-center gap-1.5 text-[11px] font-mono uppercase tracking-wider text-neutral-400 mb-2"><History className="w-3.5 h-3.5" /> Decision history</div>
          <div className="space-y-1.5">
            {history.map((d) => (
              <div key={d.id} className="text-[11px] font-mono flex flex-wrap items-center gap-2 text-neutral-300">
                <span className={`px-1.5 py-0.5 rounded border uppercase ${decisionStyle[d.decision]}`}>{d.decision}</span>
                <span className="text-neutral-500">{d.decided_at}</span>
                <span className="truncate max-w-[22rem]">{d.final_action ?? d.recommendation_text}</span>
                {d.reason && <span className="text-neutral-500">— {d.reason}</span>}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
