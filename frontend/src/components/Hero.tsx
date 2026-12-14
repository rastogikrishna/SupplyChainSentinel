import React from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { ArrowRight, Play, ChevronDown } from 'lucide-react';
import { CinematicScene } from './CinematicScene';

interface HeroProps {
  onExploreSystem: () => void;
  onViewDemo: () => void;
  riskStage?: 'nominal' | 'warning' | 'critical';
  onStageChange?: (stage: 'nominal' | 'warning' | 'critical') => void;
}

export const Hero: React.FC<HeroProps> = ({
  onExploreSystem,
  onViewDemo,
  riskStage,
  onStageChange,
}) => {
  const shouldReduceMotion = useReducedMotion();

  return (
    <section className="relative min-h-screen pt-28 pb-16 flex flex-col justify-center overflow-hidden bg-black text-white">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 relative z-10 w-full text-center">
        
        {/* Top Minimal Tagline Badge */}
        <motion.div
          initial={shouldReduceMotion ? { opacity: 1 } : { opacity: 0, y: -15 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5 }}
          className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-neutral-900 border border-neutral-800 text-xs font-mono text-neutral-300 mb-6"
        >
          <span className="w-1.5 h-1.5 rounded-full bg-red-500"></span>
          <span className="tracking-widest uppercase">SUPPLY CHAIN EARLY-WARNING SYSTEM</span>
        </motion.div>

        {/* Large Headline: "SEE RISK. BEFORE IT ARRIVES." */}
        <motion.h1
          initial={shouldReduceMotion ? { opacity: 1 } : { opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.7, delay: 0.1 }}
          className="text-5xl sm:text-7xl md:text-8xl lg:text-9xl font-black tracking-tighter uppercase text-white font-mono leading-[0.95]"
        >
          SEE RISK<span className="text-red-500">.</span>
          <br />
          <span>BEFORE IT ARRIVES<span className="text-neutral-500 font-light">.</span></span>
        </motion.h1>

        {/* Plain-English Subtitle */}
        <motion.p
          initial={shouldReduceMotion ? { opacity: 1 } : { opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.7, delay: 0.25 }}
          className="max-w-3xl mx-auto mt-6 text-base sm:text-lg md:text-xl text-neutral-300 font-normal leading-relaxed"
        >
          An early-warning system for delivery delays, demand-driven stock shortages and unreliable suppliers. It explains every warning, says how reliable it is, and lets people decide.
        </motion.p>

        {/* Buttons: "EXPLORE THE SYSTEM" and "VIEW DEMO" */}
        <motion.div
          initial={shouldReduceMotion ? { opacity: 1 } : { opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.7, delay: 0.35 }}
          className="mt-8 flex flex-wrap items-center justify-center gap-4"
        >
          <button
            onClick={onExploreSystem}
            className="px-7 py-3.5 rounded bg-white hover:bg-neutral-200 text-black font-mono text-xs sm:text-sm uppercase font-bold tracking-wider transition-colors flex items-center gap-2 cursor-pointer focus:outline-none focus:ring-2 focus:ring-white"
          >
            <span>EXPLORE THE SYSTEM</span>
            <ArrowRight className="w-4 h-4" />
          </button>

          <button
            onClick={onViewDemo}
            className="px-7 py-3.5 rounded bg-neutral-900 hover:bg-neutral-800 text-white border border-neutral-700 font-mono text-xs sm:text-sm uppercase tracking-wider transition-colors flex items-center gap-2 cursor-pointer focus:outline-none focus:ring-2 focus:ring-neutral-400"
          >
            <Play className="w-3.5 h-3.5 fill-current text-amber-400" />
            <span>OPEN DASHBOARD</span>
          </button>
        </motion.div>

        {/* Central Animated Visual */}
        <motion.div
          initial={shouldReduceMotion ? { opacity: 1 } : { opacity: 0, scale: 0.98 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.8, delay: 0.45 }}
          className="mt-10"
        >
          {/* Illustration of the idea - not real data. Auto-plays; hover to pause. */}
          <CinematicScene externalRiskStage={riskStage} onStageChange={onStageChange} />
        </motion.div>

        {/* Scroll Indicator */}
        <div className="mt-10 flex flex-col items-center justify-center text-neutral-500 text-xs font-mono">
          <span className="tracking-widest uppercase text-[10px]">SCROLL TO EXPLORE</span>
          <ChevronDown className="w-4 h-4 mt-1 animate-bounce text-neutral-500" />
        </div>

      </div>
    </section>
  );
};
