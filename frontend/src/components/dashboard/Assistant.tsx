import React, { useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Bot, Send, ShieldCheck, AlertTriangle, User, BookOpen } from 'lucide-react';
import { apiPost, useApi } from '../../lib/api';
import { Card, Explain, Fade } from './ui';
import type { AskResp, AssistantStatus, EvidenceItem } from './types';

const KIND: Record<string, { label: string; cls: string }> = {
  F: { label: 'Database fact', cls: 'text-sky-300 border-sky-500/40 bg-sky-500/10' },
  P: { label: 'Model prediction', cls: 'text-red-300 border-red-500/40 bg-red-500/10' },
  D: { label: 'Document', cls: 'text-violet-300 border-violet-500/40 bg-violet-500/10' },
  R: { label: 'Rule suggestion', cls: 'text-amber-300 border-amber-500/40 bg-amber-500/10' },
};

/** Turns "[F1]" markers into clickable coloured chips. */
const AnswerText: React.FC<{ text: string; onCite: (id: string) => void }> = ({ text, onCite }) => (
  <div className="space-y-2">
    {text.split(/\n\n+/).map((para, i) => (
      <p key={i} className="text-sm text-neutral-100 leading-relaxed">
        {para.split(/(\[[FPDR]\d+\])/g).map((part, j) => {
          const m = part.match(/^\[([FPDR])(\d+)\]$/);
          if (!m) return <React.Fragment key={j}>{part}</React.Fragment>;
          return (
            <button key={j} onClick={() => onCite(`${m[1]}${m[2]}`)} title={KIND[m[1]].label}
              className={`inline-flex items-center mx-0.5 px-1.5 rounded border text-[10px] font-mono font-bold align-middle cursor-pointer ${KIND[m[1]].cls}`}>
              {m[1]}{m[2]}
            </button>
          );
        })}
      </p>
    ))}
  </div>
);

const EvidenceList: React.FC<{ items: EvidenceItem[]; focus: string | null }> = ({ items, focus }) => (
  <div className="space-y-1.5">
    {items.map((e) => (
      <motion.div key={e.id} id={`ev-${e.id}`} animate={{ scale: focus === e.id ? 1.01 : 1 }}
        className={`p-2.5 rounded-lg border text-xs ${focus === e.id ? 'border-white bg-white/5' : 'border-neutral-800 bg-black'}`}>
        <div className="flex flex-wrap items-center gap-1.5 mb-1">
          <span className={`px-1.5 rounded border text-[10px] font-mono font-bold ${KIND[e.kind].cls}`}>{e.id}</span>
          <span className="text-[10px] font-mono uppercase text-neutral-400">{KIND[e.kind].label}</span>
          {e.doc_id && <span className="flex items-center gap-1 text-[10px] font-mono text-violet-300"><BookOpen className="w-3 h-3" />{e.doc_id}</span>}
          {e.source && !e.doc_id && <span className="text-[10px] font-mono text-neutral-500">{e.source}</span>}
        </div>
        <p className="text-neutral-300 leading-snug">{e.text}</p>
      </motion.div>
    ))}
  </div>
);

interface Turn { q: string; a?: AskResp; error?: string }

export const Assistant: React.FC<{ datasetId?: string }> = ({ datasetId = 'default' }) => {
  const isDefault = datasetId === 'default';
  const st = useApi<AssistantStatus>(`/assistant/status?dataset_id=${encodeURIComponent(datasetId)}`);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [useRag, setUseRag] = useState(true);
  const [focus, setFocus] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); }, [turns]);

  const ask = async (q: string) => {
    if (!q.trim() || busy) return;
    setInput('');
    setBusy(true);
    setTurns((t) => [...t, { q }]);
    try {
      const a = await apiPost<AskResp>('/assistant/ask', { question: q, use_retrieval: useRag, dataset_id: datasetId });
      setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, a } : x)));
    } catch (e) {
      setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, error: (e as Error).message } : x)));
    } finally {
      setBusy(false);
    }
  };
  const last = [...turns].reverse().find((t) => t.a)?.a;

  return (
    <Fade>
      <div className="space-y-5">
        <Explain>
          <b>Ask in plain English.</b> Answers use only three sources, each with its own colour:{' '}
          <span className="text-sky-300">{isDefault ? 'database facts' : 'dataset facts'}</span>, <span className="text-red-300">model predictions</span> and{' '}
          <span className="text-violet-300">approved documents</span>, plus <span className="text-amber-300">rule suggestions</span>. Click a chip to see the evidence.
          {isDefault
            ? <> Mention an <b>order id</b>, an <b>M5 item id</b> (e.g. FOODS_3_090) or a <b>seller id</b> (the 8 characters shown in the Suppliers tab) to get live facts.</>
            : <> Asking about your active uploaded dataset (<b>{datasetId}</b>) plus general method guides.</>}
          {st.data && <span className="block mt-1 text-neutral-400">{st.data.mode_explained} ({st.data.sections} document sections loaded.)</span>}
        </Explain>
        <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
          <Card title="Conversation" className="lg:col-span-3">
            <div className="min-h-[320px] max-h-[520px] overflow-y-auto space-y-4 pr-1">
              {turns.length === 0 && (
                <div className="py-6 space-y-3">
                  <div className="flex items-center gap-2 text-neutral-400 text-xs font-mono"><Bot className="w-4 h-4" /> Try one of these:</div>
                  <div className="flex flex-wrap gap-2">
                    {(st.data?.examples ?? []).map((e) => (
                      <motion.button key={e} whileHover={{ y: -2 }} onClick={() => ask(e)}
                        className="px-3 py-2 rounded-lg border border-neutral-700 bg-neutral-950 text-xs text-neutral-200 hover:border-white text-left cursor-pointer">{e}</motion.button>
                    ))}
                  </div>
                </div>
              )}
              <AnimatePresence initial={false}>
                {turns.map((t, i) => (
                  <motion.div key={i} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="space-y-2">
                    <div className="flex justify-end"><div className="flex items-start gap-2 max-w-[85%] p-3 rounded-xl bg-white text-black text-sm"><User className="w-4 h-4 mt-0.5 shrink-0" />{t.q}</div></div>
                    <div className="flex items-start gap-2">
                      <div className="p-1.5 rounded-lg bg-neutral-900 border border-neutral-800"><Bot className="w-4 h-4 text-red-400" /></div>
                      <div className="flex-1 p-3 rounded-xl bg-neutral-950 border border-neutral-800">
                        {!t.a && !t.error && <div className="flex gap-1 py-2">{[0, 1, 2].map((k) => <motion.span key={k} className="w-1.5 h-1.5 rounded-full bg-neutral-400" animate={{ opacity: [0.2, 1, 0.2] }} transition={{ repeat: Infinity, duration: 1, delay: k * 0.2 }} />)}</div>}
                        {t.error && <div className="text-xs text-red-300">{t.error}</div>}
                        {t.a && (
                          <div className="space-y-2">
                            <AnswerText text={t.a.answer} onCite={(id) => { setFocus(id); document.getElementById(`ev-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' }); }} />
                            <div className="flex flex-wrap items-center gap-2 pt-1 text-[10px] font-mono">
                              {t.a.checks.grounded
                                ? <span className="flex items-center gap-1 text-emerald-300"><ShieldCheck className="w-3 h-3" /> Grounded: all citations exist, all numbers found in the evidence</span>
                                : <span className="flex items-center gap-1 text-amber-300"><AlertTriangle className="w-3 h-3" /> Check: {t.a.checks.invalid_citations.length ? `unknown citations ${t.a.checks.invalid_citations.join(', ')}; ` : ''}{t.a.checks.unsupported_numbers.length ? `numbers not in evidence: ${t.a.checks.unsupported_numbers.join(', ')}` : ''}</span>}
                              <span className="text-neutral-500">· {t.a.mode} · {t.a.seconds}s</span>
                            </div>
                            {t.a.note && <div className="text-[11px] text-amber-300">{t.a.note}</div>}
                          </div>
                        )}
                      </div>
                    </div>
                  </motion.div>
                ))}
              </AnimatePresence>
              <div ref={endRef} />
            </div>
            <form className="mt-4 flex gap-2" onSubmit={(e) => { e.preventDefault(); ask(input); }}>
              <input value={input} onChange={(e) => setInput(e.target.value)}
                placeholder={isDefault ? 'e.g. Why is order 66358 risky and what should I do?' : 'Ask about orders, suppliers, inventory or model results in this dataset...'} maxLength={600}
                className="flex-1 bg-neutral-900 border border-neutral-700 rounded-lg px-3 py-2.5 text-sm text-white focus:outline-none focus:border-white" />
              <button disabled={busy || !input.trim()} className="px-4 rounded-lg bg-white text-black font-bold cursor-pointer disabled:opacity-40 flex items-center gap-1.5 text-xs uppercase"><Send className="w-4 h-4" /> Ask</button>
            </form>
            <label className="mt-2 flex items-center gap-2 text-[11px] font-mono text-neutral-400 cursor-pointer">
              <input type="checkbox" checked={useRag} onChange={(e) => setUseRag(e.target.checked)} /> Use document retrieval (RAG). Untick to compare answers without documents.
            </label>
          </Card>
          <Card title="Evidence for the latest answer" className="lg:col-span-2" note="Everything the answer was allowed to use.">
            {last ? <div className="max-h-[560px] overflow-y-auto pr-1"><EvidenceList items={last.evidence} focus={focus} /></div>
              : <div className="text-xs text-neutral-500">Ask a question to see its evidence here.</div>}
          </Card>
        </div>
      </div>
    </Fade>
  );
};
