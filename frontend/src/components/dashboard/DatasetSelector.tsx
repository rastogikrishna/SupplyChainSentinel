import React, { useState } from 'react';
import { Upload, ChevronDown, Layers, Trash2 } from 'lucide-react';
import type { DatasetInfo } from './types';

interface DatasetSelectorProps {
  datasets: DatasetInfo[];
  selectedId: string;
  onSelect: (id: string) => void;
  onOpenUpload: () => void;
  onDelete?: (id: string) => Promise<void> | void;
}

export const DatasetSelector: React.FC<DatasetSelectorProps> = ({
  datasets,
  selectedId,
  onSelect,
  onOpenUpload,
  onDelete,
}) => {
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const current = datasets.find((d) => d.id === selectedId) || datasets[0];
  const canDelete = Boolean(onDelete && current && !current.is_builtin && selectedId !== 'default');

  const getBadge = (kind?: string) => {
    switch (kind) {
      case 'REAL':
        return { label: 'REAL DATA', cls: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30' };
      case 'USER_UPLOAD':
        return { label: 'YOUR UPLOAD', cls: 'bg-violet-500/10 text-violet-400 border-violet-500/30' };
      default:
        return { label: 'DEMO DATA', cls: 'bg-amber-500/10 text-amber-400 border-amber-500/30' };
    }
  };

  const badge = getBadge(current?.kind);

  const handleConfirmDelete = async () => {
    if (!onDelete || deleting) return;
    setDeleting(true);
    try {
      await onDelete(selectedId);
      setConfirming(false);
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 p-3.5 rounded-xl bg-neutral-900/60 border border-neutral-800 font-mono">
      <div className="flex items-center gap-3">
        <div className="w-8 h-8 rounded-lg bg-neutral-800 border border-neutral-700 flex items-center justify-center text-white">
          <Layers className="w-4 h-4 text-neutral-300" />
        </div>
        <div>
          <div className="flex items-center gap-2">
            <span className="text-[10px] text-neutral-400 uppercase tracking-widest font-bold">Active Dataset:</span>
            <span className={`px-2 py-0.5 rounded border text-[9px] font-bold uppercase tracking-wider ${badge.cls}`}>
              {badge.label}
            </span>
          </div>
          <div className="relative mt-0.5">
            <select
              value={selectedId}
              onChange={(e) => { setConfirming(false); onSelect(e.target.value); }}
              aria-label="Select active dataset"
              className="appearance-none bg-transparent pr-7 text-xs font-bold text-white uppercase tracking-wider cursor-pointer focus:outline-none hover:text-neutral-200"
            >
              {datasets.map((d) => (
                <option key={d.id || d.name} value={d.id || 'default'} className="bg-neutral-950 text-neutral-200">
                  {d.name} ({d.rows.toLocaleString()} rows)
                </option>
              ))}
            </select>
            <ChevronDown className="w-3.5 h-3.5 text-neutral-400 absolute right-1 top-0.5 pointer-events-none" />
          </div>
        </div>
      </div>

      <div className="flex items-center gap-2">
        {canDelete && !confirming && (
          <button
            onClick={() => setConfirming(true)}
            className="px-3 py-1.5 rounded-lg border border-red-500/40 text-red-300 hover:bg-red-500/10 text-xs font-bold uppercase tracking-wider flex items-center gap-1.5 transition-colors cursor-pointer"
          >
            <Trash2 className="w-3.5 h-3.5" />
            <span>Delete</span>
          </button>
        )}
        {canDelete && confirming && (
          <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg border border-red-500/50 bg-red-500/10 text-[11px]">
            <span className="text-red-200">Are you sure?</span>
            <button
              disabled={deleting}
              onClick={handleConfirmDelete}
              className="px-2 py-0.5 rounded bg-red-500 text-white font-bold uppercase cursor-pointer disabled:opacity-50"
            >
              {deleting ? 'Deleting...' : 'Confirm'}
            </button>
            <button
              disabled={deleting}
              onClick={() => setConfirming(false)}
              className="px-2 py-0.5 rounded border border-neutral-700 text-neutral-300 hover:text-white uppercase cursor-pointer"
            >
              Cancel
            </button>
          </div>
        )}
        <button
          onClick={onOpenUpload}
          className="px-3.5 py-1.5 rounded-lg bg-white hover:bg-neutral-200 text-black text-xs font-bold uppercase tracking-wider flex items-center gap-1.5 transition-colors cursor-pointer"
        >
          <Upload className="w-3.5 h-3.5" />
          <span>Upload Dataset</span>
        </button>
      </div>
    </div>
  );
};
