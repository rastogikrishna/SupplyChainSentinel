import React, { useEffect } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { X } from 'lucide-react';

/** Slide-in panel from the right. Closes with Esc, the X button or a click on the dark background. */
export const Drawer: React.FC<{ open: boolean; onClose: () => void; title: string; subtitle?: React.ReactNode; children: React.ReactNode }> = ({ open, onClose, title, subtitle, children }) => {
  const reduce = useReducedMotion();
  useEffect(() => {
    if (!open) return;
    const k = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', k);
    return () => window.removeEventListener('keydown', k);
  }, [open, onClose]);
  return (
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-[60] flex justify-end" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
          <div className="absolute inset-0 bg-black/70 backdrop-blur-sm" onClick={onClose} />
          <motion.aside role="dialog" aria-modal="true" aria-label={title}
            className="relative h-full w-full max-w-2xl bg-[#08080a] border-l border-neutral-800 overflow-y-auto shadow-2xl"
            initial={reduce ? false : { x: 60, opacity: 0 }} animate={{ x: 0, opacity: 1 }} exit={{ x: 60, opacity: 0 }} transition={{ type: 'spring', stiffness: 260, damping: 28 }}>
            <div className="sticky top-0 z-10 bg-[#08080a]/95 backdrop-blur border-b border-neutral-800 px-5 py-4 flex items-start justify-between gap-3">
              <div>
                <h3 className="text-base font-mono font-black text-white uppercase tracking-wide">{title}</h3>
                {subtitle && <div className="mt-1 text-xs text-neutral-400">{subtitle}</div>}
              </div>
              <button onClick={onClose} className="p-1.5 rounded border border-neutral-700 text-neutral-300 hover:text-white hover:border-white cursor-pointer" aria-label="Close panel">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 space-y-5">{children}</div>
          </motion.aside>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
