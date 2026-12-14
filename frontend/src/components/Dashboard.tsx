import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Bell, Bot, Boxes, Brain, ClipboardCheck, Factory, GraduationCap, LayoutDashboard, Sparkles, Truck } from 'lucide-react';
import { apiDelete, useApi } from '../lib/api';
import { ExecutiveOverview } from './dashboard/ExecutiveOverview';
import { SupplierAnalytics } from './dashboard/SupplierAnalytics';
import { InventoryAnalytics } from './dashboard/InventoryAnalytics';
import { LogisticsAnalytics } from './dashboard/LogisticsAnalytics';
import { AlertsWhatIf } from './dashboard/AlertsWhatIf';
import { DatasetSelector } from './dashboard/DatasetSelector';
import { UploadModal } from './dashboard/UploadModal';
import { Overview } from './dashboard/Overview';
import { ShipmentRisk } from './dashboard/ShipmentRisk';
import { ModelLab } from './dashboard/ModelLab';
import { InventoryM5 } from './dashboard/InventoryM5';
import { Suppliers } from './dashboard/Suppliers';
import { Assistant } from './dashboard/Assistant';
import { DecisionLog } from './dashboard/DecisionLog';
import { WhatIfLab } from './dashboard/WhatIfLab';
import type { DatasetInfo } from './dashboard/types';

// expert = only shown in Expert mode (model & audit details). Simple mode keeps the everyday tabs.
const tabs = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard, expert: false },
  { id: 'shipments', label: 'Shipments', icon: Truck, expert: false },
  { id: 'inventory', label: 'Inventory', icon: Boxes, expert: false },
  { id: 'suppliers', label: 'Suppliers', icon: Factory, expert: false },
  { id: 'alerts', label: 'Alerts & What-If', icon: Bell, expert: false },
  { id: 'assistant', label: 'Ask the Assistant', icon: Bot, expert: false },
  { id: 'lab', label: 'Model Lab', icon: Brain, expert: true },
  { id: 'decisions', label: 'Decision Log', icon: ClipboardCheck, expert: true },
] as const;

const readMode = (): 'simple' | 'expert' => {
  try { return window.localStorage.getItem('scs-mode') === 'expert' ? 'expert' : 'simple'; } catch { return 'simple'; }
};
type TabId = (typeof tabs)[number]['id'];

export const Dashboard: React.FC = () => {
  const [tab, setTab] = useState<TabId>('overview');
  const [selectedDatasetId, setSelectedDatasetId] = useState<string>('default');
  const [isUploadOpen, setIsUploadOpen] = useState(false);
  const [mode, setMode] = useState<'simple' | 'expert'>(readMode);
  useEffect(() => { try { window.localStorage.setItem('scs-mode', mode); } catch { /* storage unavailable */ } }, [mode]);
  const visibleTabs = tabs.filter((t) => mode === 'expert' || !t.expert);

  const health = useApi<{ status: string; database: boolean; model_ready: boolean }>('/health');
  const ds = useApi<DatasetInfo[]>('/datasets');
  const online = health.data?.database === true;
  const isDefault = selectedDatasetId === 'default';

  const handleDatasetSelected = (newId: string) => {
    setSelectedDatasetId(newId);
    ds.reload();
  };
  const handleDeleteDataset = async (id: string) => {
    await apiDelete(`/datasets/${encodeURIComponent(id)}`);
    setSelectedDatasetId('default');
    ds.reload();
  };
  const go = (id: string) => {
    const t = tabs.find((x) => x.id === id);
    if (t) { if (t.expert) setMode('expert'); setTab(t.id); }
    document.getElementById('dashboard-tabs')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const content = () => {
    switch (tab) {
      case 'overview':
        return isDefault ? <Overview onNavigate={go} simple={mode === 'simple'} /> : <ExecutiveOverview datasetId={selectedDatasetId} />;
      case 'shipments':
        return isDefault ? <div className="space-y-6"><ShipmentRisk /><LogisticsAnalytics datasetId="default" /></div> : <LogisticsAnalytics datasetId={selectedDatasetId} />;
      case 'inventory':
        return isDefault ? <InventoryM5 /> : <InventoryAnalytics datasetId={selectedDatasetId} />;
      case 'suppliers':
        return isDefault ? <Suppliers /> : <SupplierAnalytics datasetId={selectedDatasetId} />;
      case 'alerts':
        return isDefault ? <WhatIfLab /> : <AlertsWhatIf datasetId={selectedDatasetId} />;
      case 'assistant':
        return <Assistant datasetId={selectedDatasetId} />;
      case 'lab':
        return <ModelLab datasetId={selectedDatasetId} />;
      case 'decisions':
        return <DecisionLog datasetId={selectedDatasetId} />;
    }
  };

  return (
    <section id="dashboard" className="py-24 border-t border-neutral-800 bg-[#050507] relative">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex flex-col md:flex-row md:items-end justify-between mb-6 gap-3">
          <div>
            <div className="flex items-center gap-2 text-xs font-mono uppercase tracking-widest text-neutral-400 mb-2">
              <span className="w-2 h-2 rounded-full bg-red-500"></span>
              <span>{isDefault ? 'REAL DATA · LIVE FROM THE API' : 'YOUR UPLOAD · LIVE ANALYSIS'}</span>
            </div>
            <h2 className="text-3xl sm:text-4xl md:text-5xl font-black text-white font-mono tracking-tight uppercase">Dashboard</h2>
          </div>
          <div className="flex items-center gap-2 px-3 py-1.5 rounded bg-neutral-900 border border-neutral-800 text-[10px] font-mono uppercase tracking-wider">
            <span className={`w-2 h-2 rounded-full ${health.loading ? 'bg-neutral-500' : online ? 'bg-emerald-400' : 'bg-red-500 animate-pulse'}`} />
            <span className={online ? 'text-emerald-400' : 'text-neutral-300'}>
              {health.loading ? 'Checking backend...' : online ? 'Backend + database connected' : 'Backend not connected'}
            </span>
          </div>
        </div>

        <div className="mb-6">
          <DatasetSelector
            datasets={ds.data ?? []}
            selectedId={selectedDatasetId}
            onSelect={setSelectedDatasetId}
            onOpenUpload={() => setIsUploadOpen(true)}
            onDelete={handleDeleteDataset}
          />
        </div>

        <div id="dashboard-tabs" className="sticky top-16 z-30 -mx-4 px-4 py-2 mb-6 bg-[#050507]/90 backdrop-blur border-y border-neutral-900 scroll-mt-20">
          <div className="flex items-center gap-3">
          <div role="tablist" className="flex-1 flex gap-1.5 overflow-x-auto font-mono no-scrollbar">
            {visibleTabs.map((t) => {
              const active = tab === t.id;
              return (
                <button key={t.id} role="tab" aria-selected={active} onClick={() => setTab(t.id)}
                  className={`relative shrink-0 flex items-center gap-2 px-3.5 py-2 rounded-lg text-[11px] uppercase tracking-wider font-bold cursor-pointer transition-colors ${active ? 'text-black' : 'text-neutral-300 hover:text-white'}`}>
                  {active && <motion.span layoutId="tab-pill" className="absolute inset-0 rounded-lg bg-white" transition={{ type: 'spring', stiffness: 380, damping: 30 }} />}
                  <t.icon className="relative w-3.5 h-3.5" />
                  <span className="relative">{t.label}</span>
                </button>
              );
            })}
          </div>
          <button onClick={() => { const next = mode === 'simple' ? 'expert' : 'simple'; setMode(next); if (next === 'simple' && tabs.find((x) => x.id === tab)?.expert) setTab('overview'); }}
            title={mode === 'simple' ? 'Show the expert tabs: Model Lab and Decision Log' : 'Hide the expert tabs'}
            className={`shrink-0 flex items-center gap-1.5 px-3 py-2 rounded-lg border text-[10px] font-mono uppercase tracking-wider cursor-pointer transition-colors ${mode === 'expert' ? 'border-violet-500/50 text-violet-300 bg-violet-500/10' : 'border-neutral-700 text-neutral-300 hover:border-neutral-500'}`}>
            {mode === 'simple' ? <Sparkles className="w-3.5 h-3.5" /> : <GraduationCap className="w-3.5 h-3.5" />}
            {mode === 'simple' ? 'Show expert tabs' : 'Back to simple view'}
          </button>
          </div>
        </div>

        <AnimatePresence mode="wait">
          <motion.div key={`${tab}-${selectedDatasetId}`} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.25 }}>
            {content()}
          </motion.div>
        </AnimatePresence>

        <UploadModal isOpen={isUploadOpen} onClose={() => setIsUploadOpen(false)} onSelectDataset={handleDatasetSelected} />
      </div>
    </section>
  );
};
