import React, { useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { useApi, num, pct } from '../../lib/api';
import { Card, DataBadge, Explain, Fade, Kpi, LoadState, StatusPill, UnavailableBanner } from './ui';
import { Beeswarm, ConfusionMatrix, HBar, IntervalBar, MiniBars, XYChart, colorFor } from './viz';
import type { ModelLab as Lab, ShapGlobal, UploadModelLab as UploadLab } from './types';

const SUBTABS = [
  { id: 'compare', label: 'Compare models' },
  { id: 'reliability', label: 'Reliability' },
  { id: 'threshold', label: 'Threshold explorer' },
  { id: 'explain', label: 'Explain (SHAP)' },
  { id: 'value', label: 'Does ML add value?' },
  { id: 'monitor', label: 'Monitoring' },
] as const;
type Sub = (typeof SUBTABS)[number]['id'];

export const SubTabs: React.FC<{ tabs: readonly { id: string; label: string }[]; value: string; onChange: (v: string) => void; layoutId: string }> = ({ tabs, value, onChange, layoutId }) => (
  <div className="flex flex-wrap gap-1.5 p-1 rounded-xl bg-neutral-950 border border-neutral-800 w-fit">
    {tabs.map((t) => (
      <button key={t.id} onClick={() => onChange(t.id)}
        className={`relative px-3 py-1.5 rounded-lg text-[11px] font-mono uppercase tracking-wider cursor-pointer transition-colors ${value === t.id ? 'text-black' : 'text-neutral-300 hover:text-white'}`}>
        {value === t.id && <motion.span layoutId={layoutId} className="absolute inset-0 rounded-lg bg-white" transition={{ type: 'spring', stiffness: 400, damping: 32 }} />}
        <span className="relative">{t.label}</span>
      </button>
    ))}
  </div>
);

const SplitTimeline: React.FC<{ d: Lab['split_detail'] }> = ({ d }) => {
  const parts = [
    { k: 'train', label: 'Train', color: 'bg-sky-500/70' },
    { k: 'validation_a', label: 'Valid-A (choose model, calibrate)', color: 'bg-violet-500/70' },
    { k: 'validation_b', label: 'Valid-B (threshold, sets)', color: 'bg-amber-500/70' },
    { k: 'test', label: 'Test (used once)', color: 'bg-red-500/70' },
  ];
  const total = parts.reduce((a, p) => a + (d[p.k]?.rows ?? 0), 0);
  return (
    <div className="font-mono">
      <div className="flex h-7 rounded-lg overflow-hidden border border-neutral-800">
        {parts.map((p, i) => (
          <motion.div key={p.k} className={`${p.color} flex items-center justify-center text-[10px] text-black font-bold`}
            initial={{ width: 0 }} animate={{ width: `${(100 * (d[p.k]?.rows ?? 0)) / total}%` }} transition={{ duration: 0.6, delay: i * 0.1 }}
            title={`${p.label}: ${d[p.k]?.start} → ${d[p.k]?.end}`}>{num(d[p.k]?.rows)}</motion.div>
        ))}
      </div>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mt-2 text-[10px] text-neutral-400">
        {parts.map((p) => (
          <div key={p.k}><span className="text-neutral-200">{p.label}</span><br />{d[p.k]?.start.slice(0, 10)} → {d[p.k]?.end.slice(0, 10)} · {pct(d[p.k]?.late_rate)} late</div>
        ))}
      </div>
    </div>
  );
};

const UploadModelLab: React.FC<{ datasetId: string }> = ({ datasetId }) => {
  const r = useApi<UploadLab>(`/model?dataset_id=${encodeURIComponent(datasetId)}`);
  const [sel, setSel] = useState<string | null>(null);
  const [curve, setCurve] = useState<'roc' | 'pr'>('roc');
  const d = r.data;
  if (!d) return <LoadState loading={r.loading} error={r.error} onRetry={r.reload} />;
  if (!d.available) {
    const nc = d.needed_columns;
    const colsText = nc
      ? `Target: ${nc.target.join(' / ')} (or derive from actual: ${nc.or_derive_from?.actual_days.join(', ')} and scheduled: ${nc.or_derive_from?.scheduled_days.join(', ')}).`
      : 'is_late (or actual_days + scheduled_days) and at least 50 rows with both late and on-time orders.';
    return (
      <Fade>
        <div className="space-y-6">
          <UnavailableBanner
            title="Model Lab Unavailable for This Upload"
            reason={d.reason ?? 'The uploaded CSV does not have enough late/on-time target data to train a model.'}
            columnsNeeded={colsText}
          />
          {nc && (
            <Card title="Recognized column names (from COLUMN_ALIASES)" types={['Descriptive']} badge={<DataBadge kind="UPLOAD" />}>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs font-mono text-neutral-300">
                <div><div className="text-neutral-400 uppercase text-[10px] mb-1">Late target column</div>{nc.target.join(', ')}</div>
                <div><div className="text-neutral-400 uppercase text-[10px] mb-1">Or actual + scheduled days</div>{nc.or_derive_from?.actual_days.join(', ')} | {nc.or_derive_from?.scheduled_days.join(', ')}</div>
              </div>
            </Card>
          )}
        </div>
      </Fade>
    );
  }
  const models = d.models_compared ?? Object.keys(d.test_results ?? {});
  const chosen = d.chosen_model ?? models[models.length - 1];
  const selected = sel && d.test_results?.[sel] ? sel : chosen;
  const badge = <DataBadge kind="UPLOAD" text={d.label ?? 'YOUR UPLOAD'} />;
  return (
    <Fade>
      <div className="space-y-6">
        <Explain>
          <b>Model Lab (Your Upload).</b> Trained on <b>{num(d.train_rows)}</b> rows and tested on <b>{num(d.test_rows)}</b> rows.{' '}
          <span>{d.split}</span> Chosen model: <b>{chosen}</b>.
        </Explain>
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <Kpi label="Split used" value={d.split_type === 'time-based' ? 'Time-based' : 'Stratified'} hint={`${num(d.train_rows)} train · ${num(d.test_rows)} test`} />
          <Kpi label="Chosen model" value={chosen} hint="Highest test ROC-AUC" />
          <Kpi label="Test ROC-AUC" value={d.test_results?.[chosen]?.roc_auc.toFixed(3) ?? '–'} tone="good" />
          <Kpi label="Test late rate" value={pct(d.late_rate_test)} />
        </div>
        <Card title="Model comparison" types={['Predictive']} badge={badge}
          note="Click a row to see its confusion matrix. Dummy baseline vs simple rule (when shipping_mode exists) vs Logistic Regression vs Random Forest.">
          <div className="overflow-x-auto">
            <table className="w-full text-xs font-mono">
              <thead><tr className="text-neutral-400 text-[10px] uppercase text-left border-b border-neutral-800">
                {['Model', 'ROC-AUC', 'Accuracy', 'Precision', 'Recall', 'F1'].map((h) => <th key={h} className="py-2 pr-3">{h}</th>)}
              </tr></thead>
              <tbody>
                {models.map((m, i) => {
                  const tr = d.test_results![m];
                  return (
                    <tr key={m} onClick={() => setSel(m)}
                      className={`border-b border-neutral-900 cursor-pointer transition-colors ${selected === m ? 'bg-white/5' : 'hover:bg-white/[0.03]'}`}>
                      <td className="py-2 pr-3 whitespace-nowrap"><span className="inline-block w-2 h-2 rounded-full mr-2" style={{ background: colorFor(m, i) }} />
                        <span className="text-white">{m}</span>{m === chosen && <span className="ml-2 px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 text-[9px]">CHOSEN</span>}</td>
                      <td className="py-2 pr-3 text-white font-bold">{tr.roc_auc.toFixed(3)}</td>
                      <td className="py-2 pr-3">{tr.accuracy.toFixed(3)}</td>
                      <td className="py-2 pr-3">{tr.precision.toFixed(3)}</td>
                      <td className="py-2 pr-3">{tr.recall.toFixed(3)}</td>
                      <td className="py-2 pr-3">{tr.f1.toFixed(3)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {d.curves && (
            <Card title={curve === 'roc' ? 'ROC curves' : 'Precision-recall curves'} types={['Predictive']} badge={badge}>
              <div className="flex gap-2 mb-2">
                {(['roc', 'pr'] as const).map((c) => (
                  <button key={c} onClick={() => setCurve(c)} className={`px-2.5 py-1 rounded text-[10px] font-mono uppercase cursor-pointer border ${curve === c ? 'bg-white text-black border-white' : 'border-neutral-700 text-neutral-300'}`}>{c === 'roc' ? 'ROC' : 'Precision-recall'}</button>
                ))}
              </div>
              <XYChart key={curve} diagonal={curve === 'roc'} xLabel={curve === 'roc' ? 'False alarm rate' : 'Recall'} yLabel={curve === 'roc' ? 'Delays caught (recall)' : 'Precision'}
                series={models.filter((m) => d.curves?.[m]).map((m, i) => ({ name: m, points: d.curves![m][curve], color: colorFor(m, i), width: m === chosen ? 3 : 1.5, dashed: m.startsWith('Dummy') }))} />
            </Card>
          )}
          {d.test_results?.[selected]?.confusion && (
            <Card title={`Confusion matrix · ${selected}`} types={['Predictive']} badge={badge} note="Test orders, threshold 0.5.">
              <ConfusionMatrix c={d.test_results[selected].confusion} />
            </Card>
          )}
        </div>
        {d.top_features && d.top_features.length > 0 && (
          <Card title="Top features (permutation importance)" types={['Diagnostic']} badge={badge} note="Drop in test ROC-AUC when each input column is shuffled.">
            <HBar digits={3} items={d.top_features.slice(0, 8).map((f) => ({ label: f.feature, value: Math.max(f.auc_drop, 0), color: '#ef4444' }))} />
          </Card>
        )}
      </div>
    </Fade>
  );
};

export const ModelLab: React.FC<{ datasetId?: string }> = ({ datasetId = 'default' }) => {
  if (datasetId !== 'default') return <UploadModelLab datasetId={datasetId} />;
  return <BuiltinModelLab />;
};

const BuiltinModelLab: React.FC = () => {
  const r = useApi<Lab>('/model');
  const s = useApi<ShapGlobal>('/model/shap');
  const [sub, setSub] = useState<Sub>('compare');
  const [sel, setSel] = useState<string | null>(null);
  const [curve, setCurve] = useState<'roc' | 'pr'>('roc');
  const [thr, setThr] = useState<number | null>(null);
  const [ratio, setRatio] = useState<number | null>(null);
  const [thrSet, setThrSet] = useState<'validation' | 'test'>('validation');
  const d = r.data;

  const thrRows = useMemo(() => (d ? (thrSet === 'validation' ? d.threshold_curve_validation : d.threshold_curve_test) : []), [d, thrSet]);
  const costRatio = ratio ?? d?.decision.cost_missed_delay ?? 3;
  const n = thrSet === 'validation' ? (d?.split_detail.validation_b.rows ?? 1) : (d?.split_detail.test.rows ?? 1);
  const withCost = thrRows.map((t) => ({ ...t, cost: (costRatio * t.missed_delays + t.false_alarms) / n }));
  const bestForRatio = withCost.length ? withCost.reduce((b, t) => (t.cost < b.cost ? t : b), withCost[0]) : null;
  const t = thr ?? d?.decision.threshold ?? 0.5;
  const row = withCost.find((x) => Math.abs(x.threshold - t) < 0.005);

  if (!d) return <LoadState loading={r.loading} error={r.error} onRetry={r.reload} />;
  const chosen = d.chosen_model;
  const selected = sel ?? chosen;
  const boot = d.ml_vs_rule.bootstrap_auc_difference_vs_rule;
  const badge = <DataBadge kind="REAL" text="REAL · DataCo test period" />;

  return (
    <Fade>
      <div className="space-y-6">
        <Explain>
          <b>Model Lab.</b> {d.models_compared.length} approaches are trained on <b>older</b> orders and tested once on the <b>newest</b> orders they have never seen.
          The chosen model is <b>{chosen}</b> (picked on validation data, not on the test). Version: <span className="font-mono text-neutral-400">{d.model_version}</span>
        </Explain>
        <Card title="How the data was split (by time)" types={['Descriptive']} badge={badge} note={d.selection_rule}>
          <SplitTimeline d={d.split_detail} />
        </Card>
        <SubTabs tabs={SUBTABS} value={sub} onChange={(v) => setSub(v as Sub)} layoutId="lab-sub" />

        <AnimatePresence mode="wait">
          <motion.div key={sub} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.25 }} className="space-y-6">
            {sub === 'compare' && (
              <>
                <Card title="Model comparison" types={['Predictive']} badge={badge}
                  note="Click a row to see its confusion matrix. Threshold 0.5 on the raw score. Higher ROC-AUC / PR-AUC is better; lower Brier is better.">
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs font-mono">
                      <thead><tr className="text-neutral-400 text-[10px] uppercase text-left border-b border-neutral-800">
                        {['Model', 'Valid ROC-AUC', 'Test ROC-AUC', 'Test PR-AUC', 'Brier', 'Recall', 'Precision', 'F1', 'Accuracy'].map((h) => <th key={h} className="py-2 pr-3">{h}</th>)}
                      </tr></thead>
                      <tbody>
                        {d.models_compared.map((m, i) => {
                          const tr = d.test_results[m];
                          return (
                            <tr key={m} onClick={() => setSel(m)}
                              className={`border-b border-neutral-900 cursor-pointer transition-colors ${selected === m ? 'bg-white/5' : 'hover:bg-white/[0.03]'}`}>
                              <td className="py-2 pr-3 whitespace-nowrap"><span className="inline-block w-2 h-2 rounded-full mr-2" style={{ background: colorFor(m, i) }} />
                                <span className="text-white">{m}</span>{m === chosen && <span className="ml-2 px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 text-[9px]">CHOSEN</span>}</td>
                              <td className="py-2 pr-3">{d.validation_scores[m]?.roc_auc.toFixed(3)}</td>
                              <td className="py-2 pr-3 text-white font-bold">{tr.roc_auc.toFixed(3)}</td>
                              <td className="py-2 pr-3">{tr.pr_auc.toFixed(3)}</td>
                              <td className="py-2 pr-3">{tr.brier.toFixed(3)}</td>
                              <td className="py-2 pr-3">{tr.recall.toFixed(3)}</td>
                              <td className="py-2 pr-3">{tr.precision.toFixed(3)}</td>
                              <td className="py-2 pr-3">{tr.f1.toFixed(3)}</td>
                              <td className="py-2 pr-3">{tr.accuracy.toFixed(3)}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                  {Object.entries(d.model_availability).filter(([, v]) => !v.available).map(([k, v]) => (
                    <p key={k} className="mt-3 text-[11px] text-amber-300 font-sans">{k} was not run on this computer ({v.detail}). Install it with <span className="font-mono">pip install -r requirements.txt</span> and re-run <span className="font-mono">python python/train_model.py</span>.</p>
                  ))}
                </Card>
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                  <Card title={curve === 'roc' ? 'ROC curves' : 'Precision-recall curves'} types={['Predictive']} badge={badge}
                    note={curve === 'roc' ? 'Further up-left = better at separating late from on-time orders. Dashed line = guessing.' : 'How precise the warnings stay as more delays are caught.'}>
                    <div className="flex gap-2 mb-2">
                      {(['roc', 'pr'] as const).map((c) => (
                        <button key={c} onClick={() => setCurve(c)} className={`px-2.5 py-1 rounded text-[10px] font-mono uppercase cursor-pointer border ${curve === c ? 'bg-white text-black border-white' : 'border-neutral-700 text-neutral-300'}`}>{c === 'roc' ? 'ROC' : 'Precision-recall'}</button>
                      ))}
                    </div>
                    <XYChart key={curve} diagonal={curve === 'roc'} xLabel={curve === 'roc' ? 'False alarm rate' : 'Recall'} yLabel={curve === 'roc' ? 'Delays caught (recall)' : 'Precision'}
                      series={d.models_compared.map((m, i) => ({ name: m, points: d.curves[m][curve], color: colorFor(m, i), width: m === chosen ? 3 : 1.5, dashed: m.startsWith('Dummy') }))} />
                  </Card>
                  <Card title={`Confusion matrix · ${selected}`} types={['Predictive']} badge={badge} note="Test orders, threshold 0.5 on the raw score.">
                    <ConfusionMatrix c={d.test_results[selected].confusion} />
                    <div className="mt-3 text-[11px] text-neutral-400">With the chosen alert threshold ({d.decision.threshold}) and calibrated scores, {chosen} catches {pct(d.chosen_model_test.calibrated_at_chosen_threshold.recall, 1)} of delays with {num(d.chosen_model_test.calibrated_at_chosen_threshold.false_alarms)} false alarms.</div>
                  </Card>
                </div>
              </>
            )}

            {sub === 'reliability' && (
              <>
                <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                  <Kpi label="Calibration method" value={d.calibration.method} hint="Chosen on Valid-B by Brier score" />
                  <Kpi label="Brier raw → calibrated" value={`${d.calibration.brier_raw.toFixed(3)} → ${d.calibration.brier_calibrated.toFixed(3)}`}
                    tone={d.calibration.brier_calibrated <= d.calibration.brier_raw ? 'good' : 'warn'} hint="Test period. Lower is better." />
                  <Kpi label="Calibration error (ECE)" value={`${d.calibration.ece_raw.toFixed(3)} → ${d.calibration.ece_calibrated.toFixed(3)}`}
                    tone={d.calibration.ece_calibrated <= d.calibration.ece_raw ? 'good' : 'warn'} hint="Average gap between promised and real rates" />
                  <Kpi label="Prediction-set coverage" value={pct(d.conformal.observed_coverage, 1)} tone={d.conformal.observed_coverage >= d.conformal.target_coverage - 0.02 ? 'good' : 'warn'}
                    hint={`Target ${pct(d.conformal.target_coverage)} (conformal)`} />
                </div>
                {d.calibration.brier_calibrated > d.calibration.brier_raw && (
                  <Explain><b>Honest result:</b> calibration improved the validation period but <b>not</b> the newer test period. The test orders come from different markets (see Monitoring), so a mapping learned earlier does not fully carry over. The dashboard still labels scores "calibrated", and this page shows how far to trust them.</Explain>
                )}
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                  <Card title="Calibration curve" types={['Diagnostic']} badge={badge} note="Each point = a group of test orders. On the dashed line, a 70% estimate really means 70% were late.">
                    <XYChart diagonal xLabel="Predicted probability" yLabel="Observed late rate" series={[
                      { name: 'Raw score', points: d.calibration.raw.map((b) => [b.mean_predicted, b.observed_rate]), color: '#737373' },
                      { name: `Calibrated (${d.calibration.method})`, points: d.calibration.calibrated.map((b) => [b.mean_predicted, b.observed_rate]), color: '#ef4444', width: 3 },
                    ]} />
                  </Card>
                  <Card title="Do the risk bands separate risk?" types={['Diagnostic']} badge={badge}
                    note={`Bands use the calibrated probability: Low < ${d.risk_bands.medium_from}, Medium ${d.risk_bands.medium_from}–${d.risk_bands.high_from}, High ≥ ${d.risk_bands.high_from}.`}>
                    <div className="space-y-3">
                      {(['Low', 'Medium', 'High'] as const).map((b) => {
                        const v = d.risk_bands.test_summary[b];
                        return (
                          <div key={b} className="flex items-center gap-3 font-mono text-xs">
                            <span className="w-16"><StatusPill status={b} /></span>
                            <div className="flex-1">
                              <HBar max={100} unit="%" items={[{ label: `${num(v.orders)} orders · predicted ${pct(v.mean_predicted)}`, value: 100 * (v.actual_late_rate ?? 0), color: b === 'High' ? '#ef4444' : b === 'Medium' ? '#f59e0b' : '#34d399' }]} />
                            </div>
                          </div>
                        );
                      })}
                      {(d.risk_bands.test_summary.Medium.actual_late_rate ?? 0) <= (d.risk_bands.test_summary.Low.actual_late_rate ?? 0) && (
                        <p className="text-[11px] text-amber-300">Low and Medium have about the same real late rate, so the Medium band adds little. High clearly stands out.</p>
                      )}
                    </div>
                  </Card>
                </div>
                <Card title="Prediction sets: when is the model sure?" types={['Predictive']} badge={badge}
                  note="Split-conformal prediction at a 90% target. 'Uncertain' means both outcomes are plausible - review manually.">
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    {[['late', 'Confident: late', '#ef4444'], ['on_time', 'Confident: on time', '#34d399'], ['uncertain', 'Uncertain', '#f59e0b']].map(([k, l, c]) => (
                      <div key={k} className="p-4 rounded-xl border border-neutral-800 bg-black">
                        <div className="text-[10px] font-mono uppercase text-neutral-400">{l}</div>
                        <div className="text-3xl font-black font-mono" style={{ color: c }}>{pct(d.conformal.set_share[k], 1)}</div>
                        <div className="text-[11px] text-neutral-400">of test orders{k !== 'uncertain' && d.conformal.accuracy_when_confident[k] != null ? ` · right ${pct(d.conformal.accuracy_when_confident[k], 0)} of the time` : ''}</div>
                      </div>
                    ))}
                  </div>
                </Card>
              </>
            )}

            {sub === 'threshold' && (
              <>
                <Explain>
                  <b>Threshold explorer.</b> A warning is raised when the calibrated probability is at or above the threshold.
                  Move the sliders: the <b>cost ratio</b> says how much worse a missed delay is than a false alarm.
                  The project uses {d.decision.cost_missed_delay}:1, which gave threshold <b>{d.decision.threshold}</b> on Valid-B. Because most DataCo orders are late, a costly miss pushes the threshold low - nearly every order gets a warning.
                </Explain>
                <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                  <Card title="Controls" className="lg:col-span-1">
                    <div className="space-y-5 font-mono text-xs">
                      <div className="flex gap-2">
                        {(['validation', 'test'] as const).map((k) => (
                          <button key={k} onClick={() => setThrSet(k)} className={`px-2.5 py-1 rounded text-[10px] uppercase border cursor-pointer ${thrSet === k ? 'bg-white text-black border-white' : 'border-neutral-700 text-neutral-300'}`}>{k === 'validation' ? 'Valid-B (used to choose)' : 'Test (report)'}</button>
                        ))}
                      </div>
                      <label className="block"><span className="text-neutral-400 uppercase text-[10px]">Threshold: <b className="text-white">{t.toFixed(2)}</b></span>
                        <input type="range" min={0.05} max={0.95} step={0.01} value={t} onChange={(e) => setThr(Number(e.target.value))} className="w-full accent-red-500" /></label>
                      <label className="block"><span className="text-neutral-400 uppercase text-[10px]">Missed delay costs <b className="text-white">{costRatio}×</b> a false alarm</span>
                        <input type="range" min={1} max={10} step={0.5} value={costRatio} onChange={(e) => setRatio(Number(e.target.value))} className="w-full accent-amber-400" /></label>
                      {bestForRatio && (
                        <button onClick={() => setThr(bestForRatio.threshold)} className="w-full px-3 py-2 rounded border border-amber-500/40 text-amber-300 hover:bg-amber-500/10 text-[11px] cursor-pointer">
                          Jump to cheapest threshold for {costRatio}:1 → {bestForRatio.threshold.toFixed(2)}
                        </button>
                      )}
                      {row && (
                        <div className="grid grid-cols-2 gap-2">
                          <Kpi label="Recall" value={pct(row.recall, 1)} tone="good" />
                          <Kpi label="Precision" value={pct(row.precision)} />
                          <Kpi label="Warned orders" value={pct(row.alerts_share)} tone="warn" />
                          <Kpi label="Cost / order" value={row.cost.toFixed(3)} />
                          <Kpi label="False alarms" value={num(row.false_alarms)} tone="warn" />
                          <Kpi label="Missed delays" value={num(row.missed_delays)} tone="bad" />
                        </div>
                      )}
                    </div>
                  </Card>
                  <Card title="Trade-off by threshold" className="lg:col-span-2" badge={badge}>
                    <XYChart marker={t} xLabel="Threshold" yLabel="Share" series={[
                      { name: 'Recall (delays caught)', points: withCost.map((x) => [x.threshold, x.recall]), color: '#34d399', width: 2.5 },
                      { name: 'Precision', points: withCost.map((x) => [x.threshold, x.precision]), color: '#38bdf8', width: 2.5 },
                      { name: 'Orders warned', points: withCost.map((x) => [x.threshold, x.alerts_share]), color: '#f59e0b', dashed: true },
                      { name: 'Cost per order (scaled)', points: withCost.map((x) => [x.threshold, Math.min(x.cost / Math.max(...withCost.map((w) => w.cost)), 1)]), color: '#ef4444', dashed: true },
                    ]} />
                  </Card>
                </div>
              </>
            )}

            {sub === 'explain' && (
              s.data ? (
                <>
                  <Explain><b>Why does the model say what it says?</b> {s.data.method}. Explained output: {s.data.explained_output}. {s.data.caution}</Explain>
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                    <Card title="Global importance (mean |SHAP|)" types={['Diagnostic']} badge={badge} note={`Average size of each input's push on ${s.data.rows_explained} test orders, in percentage points.`}>
                      <HBar digits={1} unit=" pts" items={s.data.global_importance.map((g, i) => ({ label: g.label, value: 100 * g.mean_abs_shap, color: i < 2 ? '#ef4444' : '#e5e5e5' }))} />
                    </Card>
                    <Card title="Each order as a dot" types={['Diagnostic']} badge={badge} note="Right = pushes risk up. Colour = the input's value for that order.">
                      <Beeswarm data={s.data.beeswarm} labels={Object.fromEntries(s.data.global_importance.map((g) => [g.feature, g.label]))} />
                    </Card>
                  </div>
                  <Card title="Are the explanations stable and sensible?" types={['Diagnostic']} badge={badge} note="Checks run by train_model.py. Values near 1 mean stable.">
                    <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                      <Kpi label="Ranking with another background" value={s.data.stability.background_swap_rank_spearman.toFixed(2)} hint="Spearman correlation" tone="good" />
                      <Kpi label="Same top factor per order" value={pct(s.data.stability.background_swap_top_feature_agreement)} hint="Background swapped" tone="good" />
                      <Kpi label="Exact vs fast method" value={s.data.stability.exact_vs_permutation ? `±${(100 * s.data.stability.exact_vs_permutation.max_abs_difference).toFixed(1)} pts` : '–'} hint="Largest difference, 6 orders" />
                      <Kpi label="Agrees with logistic model" value={s.data.stability.logistic_regression_comparison ? s.data.stability.logistic_regression_comparison.spearman_with_chosen.toFixed(2) : '–'} hint="Ranking correlation" />
                    </div>
                    <p className="mt-3 text-[11px] text-neutral-400">Order hour ranks high. Following this up revealed a noon cut-off for Same Day orders (see "Does ML add value?"). SHAP found the pattern; it does not prove why it exists.</p>
                  </Card>
                </>
              ) : <LoadState loading={s.loading} error={s.error} onRetry={s.reload} />
            )}

            {sub === 'value' && (
              <>
                <Explain><b>Does machine learning add enough over a simple rule?</b> The rule just uses the past late rate of each shipping mode. This is the key question, so it is tested several ways.</Explain>
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                  <Card title={`ROC-AUC gain: ${chosen} vs rule`} types={['Diagnostic']} badge={badge} note={`Paired bootstrap, ${boot.resamples} resamples of the test orders. White = average; green = 95% interval.`}>
                    <IntervalBar lo={boot.ci95[0]} hi={boot.ci95[1]} mid={boot.mean_difference} />
                    <p className="mt-3 text-xs text-neutral-300">Average gain <b>{boot.mean_difference.toFixed(3)}</b> (95% interval {boot.ci95[0].toFixed(3)} to {boot.ci95[1].toFixed(3)}). {boot.ci95[0] > 0 ? 'Small but above zero.' : 'The interval includes zero - no clear gain.'}</p>
                  </Card>
                  <Card title="Feature ablation" types={['Diagnostic']} badge={badge} note={`${d.experiments.feature_ablation.model} retrained with groups of inputs removed. Test ROC-AUC.`}>
                    <HBar digits={3} max={1} items={d.experiments.feature_ablation.rows.map((a) => ({ label: a.feature_set, value: a.test_roc_auc, color: a.test_roc_auc < 0.6 ? '#737373' : '#e5e5e5' }))} />
                  </Card>
                  <Card title="Inside each shipping mode" types={['Diagnostic']} badge={badge} note="If the model only learned the mode, its ROC-AUC inside one mode would be about 0.5.">
                    <table className="w-full text-xs font-mono"><thead><tr className="text-neutral-400 text-[10px] uppercase text-left"><th className="py-1">Mode</th><th>Orders</th><th>Late</th><th>ROC-AUC inside</th></tr></thead>
                      <tbody>{d.ml_vs_rule.within_mode_roc_auc.map((w) => (
                        <tr key={w.shipping_mode} className="border-t border-neutral-900"><td className="py-1.5 text-white">{w.shipping_mode}</td><td>{num(w.orders)}</td><td>{pct(w.late_rate)}</td>
                          <td className={w.roc_auc_within_mode == null ? 'text-neutral-500' : w.roc_auc_within_mode > 0.6 ? 'text-emerald-300' : 'text-neutral-300'}>{w.roc_auc_within_mode == null ? 'all same outcome' : w.roc_auc_within_mode.toFixed(3)}</td></tr>
                      ))}</tbody></table>
                  </Card>
                  <Card title="Reproducibility & robustness" types={['Descriptive']} badge={badge}>
                    <div className="space-y-3 text-xs font-mono">
                      <div>
                        <div className="text-neutral-400 text-[10px] uppercase mb-1">Earlier reported vs reproduced now {d.experiments.historical_reproduction.matches ? <span className="text-emerald-300">· MATCH</span> : <span className="text-red-300">· DIFFERENT</span>}</div>
                        {Object.entries(d.experiments.historical_reproduction.reported_before).map(([k, v]) => (
                          <div key={k} className="flex justify-between"><span className="text-neutral-300">{k}</span><span>{v.toFixed(4)} → <b className="text-white">{d.experiments.historical_reproduction.reproduced_now[k]?.toFixed(4)}</b></span></div>
                        ))}
                      </div>
                      {d.experiments.full_dataset_check && !d.experiments.full_dataset_check.error && (
                        <div className="pt-2 border-t border-neutral-900">
                          <div className="text-neutral-400 text-[10px] uppercase mb-1">All {num(d.experiments.full_dataset_check.orders)} DataCo orders (not just the 10k sample)</div>
                          <div className="flex justify-between"><span>Rule</span><b className="text-white">{d.experiments.full_dataset_check.rule_test_roc_auc.toFixed(4)}</b></div>
                          <div className="flex justify-between"><span>{chosen}</span><b className="text-white">{d.experiments.full_dataset_check.model_test_roc_auc.toFixed(4)}</b></div>
                        </div>
                      )}
                    </div>
                  </Card>
                </div>
                {d.experiments.rule_with_noon_cutoff && (() => {
                  const nr = d.experiments.rule_with_noon_cutoff!;
                  const b = nr.bootstrap_model_minus_rule;
                  return (
                    <Card title="Key finding: a smarter rule matches the model" types={['Diagnostic']} badge={badge} note={nr.description}>
                      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 items-center">
                        <div className="p-4 rounded-xl border border-neutral-800 bg-black font-mono text-xs space-y-1">
                          <div className="text-[10px] uppercase text-neutral-400">Same Day orders (training data)</div>
                          <div>before 12:00 → <b className="text-emerald-300">{pct(nr.same_day_train_late_rate_before_noon)}</b> late</div>
                          <div>from 12:00 → <b className="text-red-300">{pct(nr.same_day_train_late_rate_after_noon)}</b> late</div>
                        </div>
                        <HBar digits={3} max={1} items={[
                          { label: 'Rule: mode + noon cut-off', value: nr.rule_test_roc_auc, color: '#f59e0b' },
                          { label: chosen, value: nr.model_test_roc_auc, color: '#34d399' },
                        ]} />
                        <div className="text-xs text-neutral-300">Model minus rule: <b>{b.mean_difference.toFixed(3)}</b> (95% interval {b.ci95[0].toFixed(3)} to {b.ci95[1].toFixed(3)}).
                          {' '}{b.ci95[1] < 0 ? 'The rule is better.' : b.ci95[0] > 0 ? 'The model is better.' : 'No clear difference - the simple rule is as good as the model.'}</div>
                      </div>
                      <p className="mt-3 text-[11px] text-neutral-400">SHAP pointed at "order hour"; inspecting it revealed a noon cut-off for Same Day orders. A two-input rule built from that insight performs as well as the machine-learning model on this dataset - an example of explainability improving the decision logic itself.</p>
                    </Card>
                  );
                })()}
                <Card title="Shipping-mode audit (possible dataset shortcut)" types={['Diagnostic']} badge={badge}>
                  <table className="w-full text-xs font-mono"><thead><tr className="text-neutral-400 text-[10px] uppercase text-left"><th className="py-1">Mode</th><th>Orders</th><th>Late rate</th><th>Scheduled days</th><th>Actual days range</th></tr></thead>
                    <tbody>{d.ml_vs_rule.shipping_mode_audit.map((m) => (
                      <tr key={m.shipping_mode} className="border-t border-neutral-900"><td className="py-1.5 text-white">{m.shipping_mode}</td><td>{num(m.orders)}</td>
                        <td className={m.late_rate === 1 ? 'text-red-300 font-bold' : ''}>{pct(m.late_rate, 1)}</td><td>{m.scheduled_days}</td><td>{m.min_actual}–{m.max_actual}</td></tr>
                    ))}</tbody></table>
                  <ul className="mt-3 space-y-1 text-[11px] text-neutral-400 list-disc pl-4">{d.caveats.map((c) => <li key={c}>{c}</li>)}</ul>
                </Card>
              </>
            )}

            {sub === 'monitor' && (
              <>
                <Explain><b>Model monitoring.</b> {d.monitoring.note} {d.monitoring.rule_of_thumb}</Explain>
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                  <Card title="ROC-AUC by month" types={['Diagnostic']} badge={badge}>
                    <MiniBars fmt={(v) => v.toFixed(2)} max={1} items={d.monitoring.by_month.map((m) => ({ label: m.month.slice(2), value: m.roc_auc ?? 0, color: (m.roc_auc ?? 0) >= 0.75 ? '#34d399' : '#f59e0b' }))} />
                  </Card>
                  <Card title="Predicted vs real late rate by month" types={['Diagnostic']} badge={badge}>
                    <XYChart height={200} xDomain={[0, Math.max(d.monitoring.by_month.length - 1, 1)]} yDomain={[0.3, 0.9]} xLabel="Month (test period)" yLabel="Late rate"
                      xFmt={(v) => d.monitoring.by_month[Math.round(v)]?.month.slice(2) ?? ''} series={[
                        { name: 'Real', points: d.monitoring.by_month.map((m, i) => [i, m.actual_late_rate]), color: '#e5e5e5', width: 2.5 },
                        { name: 'Predicted (mean)', points: d.monitoring.by_month.map((m, i) => [i, m.mean_predicted]), color: '#ef4444', dashed: true },
                      ]} />
                  </Card>
                </div>
                <Card title="Data drift: training vs test period (PSI)" types={['Diagnostic']} badge={badge} note="How much each input's distribution moved. Above 0.2 = large shift.">
                  <HBar digits={2} items={d.monitoring.feature_drift_train_vs_test.map((x) => ({ label: x.label, value: x.psi, color: x.psi > 0.2 ? '#ef4444' : x.psi > 0.1 ? '#f59e0b' : '#34d399' }))} />
                </Card>
              </>
            )}
          </motion.div>
        </AnimatePresence>
      </div>
    </Fade>
  );
};
