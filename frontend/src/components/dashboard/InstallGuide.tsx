import React from 'react';
import { motion } from 'framer-motion';
import { Download, Terminal } from 'lucide-react';

/** Shown when a real dataset has not been downloaded yet. Explains exactly what to do. */
export const InstallGuide: React.FC<{ title: string; reason?: string; howTo?: string; files: string[]; folder: string; script: string; source: string }> = ({ title, reason, howTo, files, folder, script, source }) => (
  <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="p-6 rounded-2xl border border-sky-500/30 bg-sky-500/5 font-mono space-y-4">
    <div className="flex items-center gap-2 text-sky-300 text-sm font-bold"><Download className="w-4 h-4" /> {title}</div>
    <p className="text-xs text-neutral-300 font-sans leading-relaxed">
      This module uses <b>real public data</b> that is not included in the project zip (size and licence terms). {reason && <span className="text-neutral-400">({reason})</span>}
    </p>
    <ol className="space-y-2 text-xs text-neutral-200 list-decimal pl-5">
      <li>Download from <span className="text-sky-300">{source}</span></li>
      <li>Put {files.length > 1 ? 'these files' : 'the file'} in <span className="text-white bg-neutral-900 px-1.5 py-0.5 rounded">{folder}</span>: {files.join(', ')}</li>
      <li className="flex items-center gap-2"><Terminal className="w-3.5 h-3.5 shrink-0" /> Run <span className="text-white bg-neutral-900 px-1.5 py-0.5 rounded">{script}</span> (or run_data_pipeline.bat), then restart the backend.</li>
    </ol>
    {howTo && <p className="text-[11px] text-neutral-400 font-sans">{howTo}</p>}
    <p className="text-[11px] text-neutral-500 font-sans">Step-by-step guide: README.md</p>
  </motion.div>
);
