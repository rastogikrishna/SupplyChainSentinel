import React from 'react';
import { ShieldAlert, ArrowRight, CheckCircle2 } from 'lucide-react';

interface FooterProps {
  onOpenDashboard: () => void;
}

export const Footer: React.FC<FooterProps> = ({ onOpenDashboard }) => {
  return (
    <footer className="border-t border-neutral-800 bg-black text-neutral-400 font-mono text-xs">
      
      {/* 7. FINAL CTA SECTION */}
      <div className="py-24 border-b border-neutral-800 text-center relative overflow-hidden bg-neutral-950">
        <div className="max-w-5xl mx-auto px-4 sm:px-6">
          
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-neutral-900 border border-neutral-800 text-[11px] text-neutral-400 mb-6 uppercase tracking-widest">
            <span className="w-1.5 h-1.5 rounded-full bg-red-500"></span>
            <span>EARLY-WARNING RISK PLATFORM</span>
          </div>

          {/* Headline: "MAKE YOUR NEXT MOVE BEFORE THE DISRUPTION." */}
          <h2 className="text-4xl sm:text-6xl md:text-7xl font-black text-white uppercase tracking-tighter leading-tight font-mono">
            MAKE YOUR NEXT MOVE<br />
            <span>BEFORE THE DISRUPTION<span className="text-red-500">.</span></span>
          </h2>

          <p className="max-w-2xl mx-auto mt-6 text-neutral-300 text-sm sm:text-base leading-relaxed font-sans">
            Anticipate supplier disruptions, inventory shortages, and delivery delays before they impact your business operations.
          </p>

          {/* Button: "OPEN THE DASHBOARD" */}
          <div className="mt-8 flex flex-wrap items-center justify-center gap-4">
            <button
              onClick={onOpenDashboard}
              className="px-8 py-4 bg-white hover:bg-neutral-200 text-black font-bold uppercase tracking-wider text-sm rounded transition-colors cursor-pointer flex items-center gap-2 group focus:outline-none focus:ring-2 focus:ring-white"
            >
              <span>OPEN THE DASHBOARD</span>
              <ArrowRight className="w-4 h-4 transition-transform group-hover:translate-x-1" />
            </button>
          </div>

        </div>
      </div>

      {/* Main Footer Info & Stack Verification */}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-14">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-8">
          
          {/* Brand Info */}
          <div className="md:col-span-1 space-y-3">
            <div className="flex items-center gap-2">
              <div className="w-6 h-6 rounded bg-neutral-900 border border-neutral-700 flex items-center justify-center">
                <ShieldAlert className="w-3.5 h-3.5 text-white" />
              </div>
              <span className="font-bold text-white tracking-widest uppercase">
                SUPPLYCHAIN SENTINEL
              </span>
            </div>
            <p className="text-neutral-400 text-[11px] leading-relaxed font-sans">
              "SEE RISK. BEFORE IT ARRIVES." — An early-warning system that helps identify supplier problems, low inventory, and delivery delays.
            </p>
            <div className="text-[10px] text-neutral-400 pt-1 font-mono">
              Explainable AI Supply Chain Risk &amp; Decision Support
            </div>
          </div>

          {/* Quick Links */}
          <div className="space-y-2 font-mono">
            <div className="text-white font-bold uppercase text-[11px] tracking-wider mb-3">
              NAVIGATION
            </div>
            <div>
              <a href="#how-it-works" className="hover:text-white transition-colors">
                Platform (Problem & Solution)
              </a>
            </div>
            <div>
              <a href="#dashboard" className="hover:text-white transition-colors">
                Analytics Dashboard
              </a>
            </div>
            <div>
              <a href="#dashboard" className="hover:text-white transition-colors">
                What-If Simulator
              </a>
            </div>
            <div>
              <button onClick={onOpenDashboard} className="hover:text-white transition-colors cursor-pointer text-left">
                Dashboard
              </button>
            </div>
          </div>

          {/* Pure Tech Stack */}
          <div className="space-y-2 font-mono">
            <div className="text-white font-bold uppercase text-[11px] tracking-wider mb-3">
              TECH STACK
            </div>
            <div className="flex items-center gap-1.5 text-neutral-300">
              <CheckCircle2 className="w-3.5 h-3.5 text-neutral-400" />
              <span>React + TypeScript + Vite</span>
            </div>
            <div className="flex items-center gap-1.5 text-neutral-300">
              <CheckCircle2 className="w-3.5 h-3.5 text-neutral-400" />
              <span>Tailwind CSS + Framer Motion</span>
            </div>
            <div className="flex items-center gap-1.5 text-neutral-300">
              <CheckCircle2 className="w-3.5 h-3.5 text-neutral-400" />
              <span>Python + Pandas + Scikit-learn</span>
            </div>
            <div className="flex items-center gap-1.5 text-neutral-300">
              <CheckCircle2 className="w-3.5 h-3.5 text-neutral-400" />
              <span>MySQL Database</span>
            </div>
            <div className="flex items-center gap-1.5 text-neutral-300">
              <CheckCircle2 className="w-3.5 h-3.5 text-neutral-400" />
              <span>FastAPI (Python) backend</span>
            </div>
          </div>

          {/* Data labels */}
          <div className="space-y-2 font-mono">
            <div className="text-white font-bold uppercase text-[11px] tracking-wider mb-3">
              DATA USED
            </div>
            <div className="p-3.5 rounded-xl bg-neutral-950 border border-neutral-800 space-y-2 text-[11px]">
              <div><span className="text-emerald-400 font-bold">REAL:</span> DataCo shipments (CC BY 4.0)</div>
              <div><span className="text-emerald-400 font-bold">REAL:</span> M5 Walmart demand (stock ASSUMED)</div>
              <div><span className="text-emerald-400 font-bold">REAL:</span> Olist marketplace sellers (CC BY-NC-SA 4.0)</div>
            </div>
          </div>

        </div>

        {/* Bottom Bar */}
        <div className="mt-12 pt-6 border-t border-neutral-800 flex flex-col sm:flex-row items-center justify-between gap-4 text-[10px] text-neutral-400">
          <div>
            © 2026 SUPPLYCHAIN SENTINEL. All rights reserved.
          </div>
        </div>

      </div>

    </footer>
  );
};
