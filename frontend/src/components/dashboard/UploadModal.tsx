import React, { useState, useRef } from 'react';
import { motion } from 'framer-motion';
import { Upload, X, CheckCircle2, AlertTriangle, Loader2, ArrowRight } from 'lucide-react';
import { apiUpload } from '../../lib/api';
import type { ValidationReport } from './types';

interface UploadModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSelectDataset: (id: string) => void;
}

export const UploadModal: React.FC<UploadModalProps> = ({ isOpen, onClose, onSelectDataset }) => {
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<ValidationReport | null>(null);
  const [datasetId, setDatasetId] = useState<string | null>(null);
  const [isDragOver, setIsDragOver] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  if (!isOpen) return null;

  const handleFile = async (selectedFile: File) => {
    if (!selectedFile.name.toLowerCase().endsWith('.csv')) {
      setError('Please upload a valid .csv file.');
      return;
    }
    setFile(selectedFile);
    setError(null);
    setUploading(true);
    try {
      const res = await apiUpload<{ dataset_id: string; report: ValidationReport }>(selectedFile);
      setDatasetId(res.dataset_id);
      setReport(res.report);
    } catch (e: any) {
      setError(e.message || 'Failed to upload and validate CSV file.');
    } finally {
      setUploading(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragOver(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      handleFile(e.dataTransfer.files[0]);
    }
  };

  const handleApply = () => {
    if (datasetId) {
      onSelectDataset(datasetId);
      onClose();
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm overflow-y-auto">
      <motion.div
        initial={{ opacity: 0, scale: 0.96 }}
        animate={{ opacity: 1, scale: 1 }}
        exit={{ opacity: 0, scale: 0.96 }}
        className="w-full max-w-2xl bg-neutral-950 border border-neutral-800 rounded-2xl p-6 shadow-2xl relative max-h-[90vh] flex flex-col font-mono"
      >
        {/* Header */}
        <div className="flex items-center justify-between pb-4 border-b border-neutral-800">
          <div>
            <h2 className="text-lg font-bold text-white uppercase tracking-wider flex items-center gap-2">
              <Upload className="w-5 h-5 text-red-500" />
              Upload Supply Chain CSV
            </h2>
            <p className="text-xs text-neutral-400 font-sans mt-0.5">
              Upload any standalone CSV to automatically generate live dashboard analytics.
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-neutral-400 hover:text-white hover:bg-neutral-900 transition-colors cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content Body */}
        <div className="py-4 overflow-y-auto space-y-5 flex-1 pr-1">
          {/* Dropzone */}
          {!report && (
            <div
              onDragOver={(e) => { e.preventDefault(); setIsDragOver(true); }}
              onDragLeave={() => setIsDragOver(false)}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current?.click()}
              className={`p-8 border-2 border-dashed rounded-xl flex flex-col items-center justify-center gap-3 text-center cursor-pointer transition-colors ${
                isDragOver ? 'border-red-500 bg-red-500/5' : 'border-neutral-800 hover:border-neutral-700 bg-neutral-900/40'
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv"
                className="hidden"
                onChange={(e) => {
                  if (e.target.files && e.target.files.length > 0) handleFile(e.target.files[0]);
                }}
              />
              <div className="w-12 h-12 rounded-full bg-neutral-900 border border-neutral-800 flex items-center justify-center text-white">
                {uploading ? <Loader2 className="w-6 h-6 animate-spin text-red-500" /> : <Upload className="w-6 h-6 text-neutral-400" />}
              </div>
              <div>
                <p className="text-sm font-bold text-white uppercase tracking-wider">
                  {uploading ? 'Validating CSV Schema...' : 'Click to Browse or Drag & Drop CSV'}
                </p>
                <p className="text-xs text-neutral-400 font-sans mt-1">
                  Supports shipment, supplier, and inventory columns. Original data is never overwritten.
                </p>
              </div>
            </div>
          )}

          {error && (
            <div className="p-4 rounded-xl border border-red-500/30 bg-red-500/10 text-red-400 text-xs flex items-start gap-2.5">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              <div>
                <p className="font-bold uppercase tracking-wider">Validation Error</p>
                <p className="font-sans mt-0.5">{error}</p>
              </div>
            </div>
          )}

          {/* Validation Report */}
          {report && (
            <div className="space-y-4">
              <div className="p-4 rounded-xl bg-neutral-900/70 border border-neutral-800 flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-lg bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-center text-emerald-400">
                    <CheckCircle2 className="w-5 h-5" />
                  </div>
                  <div>
                    <h3 className="text-sm font-bold text-white uppercase tracking-wider">{report.filename}</h3>
                    <p className="text-xs text-neutral-400 font-sans mt-0.5">
                      {file ? `${(file.size / 1024).toFixed(1)} KB • ` : ''}{report.total_rows.toLocaleString()} rows • {report.total_cols} columns detected
                    </p>
                  </div>
                </div>
                <button
                  onClick={() => { setReport(null); setFile(null); }}
                  className="text-[11px] text-neutral-400 hover:text-white underline"
                >
                  Change file
                </button>
              </div>

              {/* Supported Modules Grid */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                {[
                  { key: 'overview', label: 'Overview', ok: report.capabilities.overview },
                  { key: 'logistics', label: 'Logistics', ok: report.capabilities.logistics },
                  { key: 'suppliers', label: 'Suppliers', ok: report.capabilities.suppliers },
                  { key: 'inventory', label: 'Inventory', ok: report.capabilities.inventory },
                ].map((m) => (
                  <div
                    key={m.key}
                    className={`p-2.5 rounded-lg border text-center text-xs flex items-center justify-center gap-1.5 ${
                      m.ok ? 'border-emerald-500/30 bg-emerald-500/5 text-emerald-300' : 'border-neutral-800 bg-neutral-900/30 text-neutral-500'
                    }`}
                  >
                    <span className={`w-1.5 h-1.5 rounded-full ${m.ok ? 'bg-emerald-400' : 'bg-neutral-600'}`} />
                    <span className="font-bold uppercase tracking-wider text-[11px]">{m.label}</span>
                  </div>
                ))}
              </div>

              {/* Warnings & Notes */}
              {report.missing_capabilities.length > 0 && (
                <div className="p-3.5 rounded-xl border border-amber-500/30 bg-amber-500/5 text-amber-300 text-xs font-sans space-y-1">
                  <p className="font-bold font-mono uppercase tracking-wider flex items-center gap-1.5">
                    <AlertTriangle className="w-3.5 h-3.5" /> Note on Optional Columns
                  </p>
                  <ul className="list-disc pl-4 space-y-0.5 text-neutral-300 text-[11px]">
                    {report.missing_capabilities.map((mc, idx) => (
                      <li key={idx}>{mc}</li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Data Preview */}
              <div>
                <p className="text-[11px] font-bold text-neutral-400 uppercase tracking-wider mb-2">
                  First {report.preview_rows.length} Rows Preview
                </p>
                <div className="overflow-x-auto border border-neutral-800 rounded-lg max-h-48 text-[11px]">
                  <table className="w-full text-left font-mono">
                    <thead className="bg-neutral-900 border-b border-neutral-800 sticky top-0 text-neutral-400">
                      <tr>
                        {report.preview_columns.map((col) => (
                          <th key={col} className="px-3 py-1.5 whitespace-nowrap uppercase text-[10px]">
                            {col}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-neutral-900 text-neutral-300">
                      {report.preview_rows.map((r, i) => (
                        <tr key={i} className="hover:bg-neutral-900/40">
                          {report.preview_columns.map((col) => (
                            <td key={col} className="px-3 py-1 whitespace-nowrap">
                              {r[col] !== undefined && r[col] !== null ? String(r[col]) : '–'}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Footer Actions */}
        <div className="pt-4 border-t border-neutral-800 flex items-center justify-end gap-3">
          <button
            onClick={onClose}
            className="px-4 py-2 rounded text-xs text-neutral-400 hover:text-white transition-colors cursor-pointer"
          >
            Cancel
          </button>
          {report && (
            <button
              onClick={handleApply}
              className="px-5 py-2.5 rounded bg-white hover:bg-neutral-200 text-black text-xs font-bold uppercase tracking-wider flex items-center gap-2 cursor-pointer transition-colors"
            >
              <span>Analyze This Dataset</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </motion.div>
    </div>
  );
};
