import React, { useState, useEffect } from 'react';
import { motion, useReducedMotion, AnimatePresence } from 'framer-motion';
import { AlertTriangle, Clock, Pause, Play } from 'lucide-react';

type Stage = 'nominal' | 'warning' | 'critical';
const STAGES: Stage[] = ['nominal', 'warning', 'critical'];
const STAGE_MS = 5500;
const STORY: Record<Stage, string> = {
  nominal: '1 · Orders flow normally. The model watches every new order.',
  warning: '2 · Risk rises: the model flags a likely delay - and SHAP explains why.',
  critical: '3 · A manager reviews the evidence and decides what to do.',
};

interface CinematicSceneProps {
  /** Optional: force a stage (used by tests). Leave empty for the auto-playing story. */
  externalRiskStage?: Stage;
  onStageChange?: (stage: Stage) => void;
}

/**
 * Hero animation - a short looping story (normal -> warning -> critical).
 * Auto-plays by default; hover pauses it and buttons jump to a specific stage.
 */
export const CinematicScene: React.FC<CinematicSceneProps> = ({ externalRiskStage, onStageChange }) => {
  const shouldReduceMotion = useReducedMotion();
  const [{ idx, progress }, setScene] = useState({ idx: 0, progress: 0 });
  const [playing, setPlaying] = useState(true);
  const [hover, setHover] = useState(false);

  const currentStage: Stage = externalRiskStage ?? STAGES[idx];
  const running = playing && !hover && !externalRiskStage && !shouldReduceMotion;

  useEffect(() => {
    if (!running) return;
    const step = 100;
    const t = setInterval(() => {
      setScene((s) => {
        const next = s.progress + step / STAGE_MS;
        if (next >= 1) {
          return { idx: (s.idx + 1) % STAGES.length, progress: 0 };
        }
        return { ...s, progress: next };
      });
    }, step);
    return () => clearInterval(t);
  }, [running]);

  useEffect(() => { onStageChange?.(currentStage); }, [currentStage, onStageChange]);

  const jumpTo = (i: number) => setScene({ idx: i, progress: 0 });

  const routeColor = currentStage === 'nominal' ? '#ffffff' : currentStage === 'warning' ? '#f59e0b' : '#ef4444';
  const routeStatusText = currentStage === 'nominal' ? 'NORMAL' : currentStage === 'warning' ? 'WARNING' : 'CRITICAL';

  return (
    <div
      className="relative w-full max-w-5xl mx-auto my-6 rounded-2xl bg-black border border-neutral-800 p-5 sm:p-7 overflow-hidden shadow-2xl"
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
    >
      
      {/* Background Subtle Grid Texture */}
      <div className="absolute inset-0 bg-grid-pattern opacity-25 pointer-events-none" aria-hidden="true"></div>

      {/* Top Telemetry Strip */}
      <div className="relative z-10 flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-neutral-800 text-xs font-mono">
        <div className="flex items-center gap-2.5">
          <span
            className={`w-2.5 h-2.5 rounded-full transition-colors ${
              currentStage === 'critical'
                ? 'bg-red-500 animate-pulse'
                : currentStage === 'warning'
                ? 'bg-amber-400'
                : 'bg-white'
            }`}
          ></span>
          <span className="text-white font-bold tracking-wider">
            SHIPPING ROUTE STATUS: {routeStatusText}
          </span>
        </div>

        {/* Story controls: play/pause + jump to a stage */}
        <div className="flex items-center gap-1.5">
          <button
            onClick={() => setPlaying((p) => !p)}
            className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-neutral-900 hover:bg-neutral-800 text-neutral-200 border border-neutral-700 transition-colors text-[11px] cursor-pointer"
            aria-label={playing ? 'Pause the animation' : 'Play the animation'}
          >
            {playing ? <Pause className="w-3 h-3" /> : <Play className="w-3 h-3" />}
            <span>{playing ? (hover ? 'Paused (hover)' : 'Pause') : 'Play'}</span>
          </button>
          {STAGES.map((st, i) => (
            <button
              key={st}
              onClick={() => jumpTo(i)}
              className={`px-2.5 py-1 rounded border text-[11px] uppercase tracking-wider cursor-pointer transition-colors ${
                currentStage === st
                  ? st === 'critical' ? 'bg-red-500/20 border-red-500/60 text-red-300' : st === 'warning' ? 'bg-amber-500/20 border-amber-500/60 text-amber-300' : 'bg-white text-black border-white'
                  : 'bg-neutral-950 border-neutral-800 text-neutral-400 hover:text-white'
              }`}
              aria-pressed={currentStage === st}
            >
              {st === 'nominal' ? 'Normal' : st === 'warning' ? 'Warning' : 'Critical'}
            </button>
          ))}
        </div>
      </div>

      {/* Story line + progress bar */}
      <div className="relative z-10 mt-3">
        <AnimatePresence mode="wait">
          <motion.p
            key={currentStage}
            initial={shouldReduceMotion ? false : { opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.3 }}
            className="text-left text-xs font-mono text-neutral-300"
          >
            {STORY[currentStage]}
          </motion.p>
        </AnimatePresence>
        <div className="mt-2 h-0.5 w-full bg-neutral-900 rounded overflow-hidden">
          <div className="h-full transition-[width] duration-100 ease-linear" style={{ width: `${Math.round(progress * 100)}%`, background: routeColor }} />
        </div>
      </div>

      {/* Central Visual Composition */}
      <div className="relative z-10 grid grid-cols-1 lg:grid-cols-12 gap-6 items-center mt-6">
        
        {/* Left / Center: Interactive SVG Scene (Globe + Routes + Warehouse + Connectors) */}
        <div className="lg:col-span-7 flex items-center justify-center relative min-h-[340px]">
          <svg
            viewBox="0 0 620 370"
            className="w-full h-auto max-w-[580px] overflow-visible select-none"
            aria-label="Global Logistics Globe and Miniature Warehouse Visual Scene"
          >
            <defs>
              <linearGradient id="gridGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#262626" stopOpacity="0.4" />
                <stop offset="100%" stopColor="#0a0a0a" stopOpacity="0.1" />
              </linearGradient>

              <filter id="alertGlow" x="-20%" y="-20%" width="140%" height="140%">
                <feGaussianBlur stdDeviation="3" result="blur" />
                <feComposite in="SourceGraphic" in2="blur" operator="over" />
              </filter>
            </defs>

            {/* 1. STYLIZED ROTATING GLOBAL LOGISTICS GLOBE */}
            <g transform="translate(180, 185)">
              {/* Outer Wireframe Sphere */}
              <circle cx="0" cy="0" r="130" fill="url(#gridGrad)" stroke="#404040" strokeWidth="1" strokeDasharray="3 3" />

              {/* Latitude Rings */}
              <ellipse cx="0" cy="0" rx="130" ry="42" fill="none" stroke="#525252" strokeWidth="0.8" opacity="0.4" />
              <ellipse cx="0" cy="0" rx="130" ry="86" fill="none" stroke="#525252" strokeWidth="0.8" opacity="0.3" />
              <ellipse cx="0" cy="-55" rx="112" ry="28" fill="none" stroke="#525252" strokeWidth="0.6" opacity="0.25" />
              <ellipse cx="0" cy="55" rx="112" ry="28" fill="none" stroke="#525252" strokeWidth="0.6" opacity="0.25" />

              {/* Longitude Meridians */}
              <ellipse cx="0" cy="0" rx="48" ry="130" fill="none" stroke="#525252" strokeWidth="0.8" opacity="0.35" />
              <ellipse cx="0" cy="0" rx="94" ry="130" fill="none" stroke="#525252" strokeWidth="0.8" opacity="0.25" />

              {/* Stylized Rotating Orbital Ring */}
              <motion.ellipse
                style={{ originX: '0px', originY: '0px' }}
                cx="0"
                cy="0"
                rx="148"
                ry="52"
                fill="none"
                stroke="#a3a3a3"
                strokeWidth="1.2"
                strokeDasharray="6 8"
                opacity="0.6"
                animate={shouldReduceMotion ? {} : { rotate: 360 }}
                transition={{ duration: 45, repeat: Infinity, ease: 'linear' }}
              />

              {/* Animated Location Nodes on Globe */}
              {/* Node 1: East Asia / Taiwan Supplier Hub */}
              <g transform="translate(-75, -25)">
                <circle cx="0" cy="0" r="4.5" fill="#ffffff" />
                <circle cx="0" cy="0" r="10" fill="none" stroke="#ffffff" strokeWidth="0.8" opacity="0.5">
                  <animate attributeName="r" values="4;13;4" dur="2.8s" repeatCount="indefinite" />
                  <animate attributeName="opacity" values="0.7;0;0.7" dur="2.8s" repeatCount="indefinite" />
                </circle>
                <text x="-12" y="-10" fill="#d4d4d4" fontSize="9" fontFamily="monospace" fontWeight="bold">
                  SUPPLIER
                </text>
              </g>

              {/* Node 2: Europe / Rotterdam Hub */}
              <g transform="translate(15, -50)">
                <circle cx="0" cy="0" r="4" fill="#a3a3a3" />
                <text x="7" y="-3" fill="#a3a3a3" fontSize="8" fontFamily="monospace">
                  ROTTERDAM
                </text>
              </g>

              {/* Node 3: North America Gateway */}
              <g transform="translate(65, 20)">
                <circle cx="0" cy="0" r="5" fill="#ffffff" />
                <text x="8" y="4" fill="#ffffff" fontSize="9" fontFamily="monospace" fontWeight="bold">
                  US GATEWAY
                </text>
              </g>

              {/* Curved Secondary Shipping Route (APAC to Europe) */}
              <path
                d="M -75 -25 Q -30 -75 15 -50"
                fill="none"
                stroke="#525252"
                strokeWidth="1.2"
                strokeDasharray="4 4"
              />

              {/* MAIN DYNAMIC SHIPMENT ROUTE (APAC to US Gateway) */}
              {/* Changes from White -> Amber -> Red based on currentStage */}
              <path
                d="M -75 -25 Q -5 45 65 20"
                fill="none"
                stroke={routeColor}
                strokeWidth={currentStage === 'critical' ? '3.5' : currentStage === 'warning' ? '2.5' : '2'}
                filter={currentStage === 'critical' ? 'url(#alertGlow)' : undefined}
                className="transition-colors duration-500"
              />

              {/* Moving Shipment Transit Indicator along main route */}
              <circle key={`pkt-${currentStage}`} r={currentStage === 'critical' ? '5' : '3.5'} fill={routeColor}>
                <animateMotion
                  path="M -75 -25 Q -5 45 65 20"
                  dur={currentStage === 'critical' ? '5.5s' : currentStage === 'warning' ? '4s' : '2.6s'}
                  repeatCount="indefinite"
                />
              </circle>
            </g>

            {/* 2. THIN CONNECTING LINES FROM GLOBE TO WAREHOUSE & DATA PANELS */}
            {/* Line from US Gateway (245, 205) into Warehouse Inbound Bay (430, 205) */}
            <path
              d="M 245 205 C 310 205, 370 205, 430 205"
              fill="none"
              stroke="#525252"
              strokeWidth="1.2"
              strokeDasharray="3 3"
            />
            {/* Moving Inbound Cargo Indicator */}
            <circle r="3" fill="#ffffff">
              <animateMotion
                path="M 245 205 C 310 205, 370 205, 430 205"
                dur="2.8s"
                repeatCount="indefinite"
              />
            </circle>

            {/* Thin Telemetry Conduits to Data Panels */}
            <line x1="245" y1="205" x2="280" y2="80" stroke="#404040" strokeWidth="0.8" strokeDasharray="2 2" />
            <line x1="430" y1="205" x2="480" y2="330" stroke="#404040" strokeWidth="0.8" strokeDasharray="2 2" />

            {/* 3. MINIATURE WAREHOUSE WITH SHELVES, PACKAGES, CONVEYOR */}
            <g transform="translate(430, 135)">
              {/* Outer Warehouse Structure */}
              <rect
                x="0"
                y="0"
                width="160"
                height="135"
                rx="6"
                fill="#0a0a0a"
                stroke={currentStage === 'critical' ? '#ef4444' : currentStage === 'warning' ? '#f59e0b' : '#333333'}
                strokeWidth="1.5"
              />

              {/* Header Label Bar */}
              <rect x="0" y="0" width="160" height="24" rx="4" fill="#141414" />
              <text x="12" y="16" fill="#ffffff" fontSize="9" fontFamily="monospace" fontWeight="bold">
                WAREHOUSE
              </text>
              <circle
                cx="146"
                cy="12"
                r="3.5"
                fill={currentStage === 'critical' ? '#ef4444' : currentStage === 'warning' ? '#f59e0b' : '#ffffff'}
              />

              {/* Shelf A (Top) */}
              <g transform="translate(14, 36)">
                <line x1="0" y1="20" x2="60" y2="20" stroke="#404040" strokeWidth="1.8" />
                <line x1="0" y1="42" x2="60" y2="42" stroke="#404040" strokeWidth="1.8" />
                {/* Packages on Shelf A */}
                <rect x="4" y="9" width="12" height="11" rx="1" fill="#737373" />
                <rect x="20" y="9" width="12" height="11" rx="1" fill="#737373" />
                <rect
                  x="36"
                  y="9"
                  width="12"
                  height="11"
                  rx="1"
                  fill={currentStage === 'critical' ? '#ef4444' : currentStage === 'warning' ? '#f59e0b' : '#a3a3a3'}
                />
                {/* Lower Packages */}
                <rect x="6" y="30" width="14" height="12" rx="1" fill="#525252" />
                <rect x="24" y="30" width="14" height="12" rx="1" fill="#525252" />
                <rect
                  x="42"
                  y="30"
                  width="14"
                  height="12"
                  rx="1"
                  fill={currentStage === 'critical' ? '#dc2626' : currentStage === 'warning' ? '#d97706' : '#525252'}
                />
              </g>

              {/* Shelf B (Right) */}
              <g transform="translate(86, 36)">
                <line x1="0" y1="20" x2="60" y2="20" stroke="#404040" strokeWidth="1.8" />
                <line x1="0" y1="42" x2="60" y2="42" stroke="#404040" strokeWidth="1.8" />
                <rect x="6" y="9" width="12" height="11" rx="1" fill="#a3a3a3" />
                <rect x="22" y="9" width="12" height="11" rx="1" fill="#a3a3a3" />
                <rect
                  x="38"
                  y="9"
                  width="12"
                  height="11"
                  rx="1"
                  fill={currentStage === 'critical' ? '#ef4444' : '#a3a3a3'}
                />
                <rect x="8" y="30" width="14" height="12" rx="1" fill="#525252" />
                <rect x="26" y="30" width="14" height="12" rx="1" fill="#525252" />
              </g>

              {/* Moving Shipment Conveyor Track */}
              <g transform="translate(14, 95)">
                <rect x="0" y="0" width="132" height="18" rx="2" fill="#141414" stroke="#262626" strokeWidth="1" />
                <line x1="25" y1="0" x2="25" y2="18" stroke="#404040" strokeWidth="1" strokeDasharray="2 2" />
                <line x1="55" y1="0" x2="55" y2="18" stroke="#404040" strokeWidth="1" strokeDasharray="2 2" />
                <line x1="85" y1="0" x2="85" y2="18" stroke="#404040" strokeWidth="1" strokeDasharray="2 2" />
                <line x1="110" y1="0" x2="110" y2="18" stroke="#404040" strokeWidth="1" strokeDasharray="2 2" />

                {/* Moving Pallet on Conveyor */}
                <rect key={`pal-${currentStage}`} x="8" y="3" width="18" height="12" rx="1" fill={routeColor}>
                  <animate
                    attributeName="x"
                    values={currentStage === 'critical' ? '8;40;8' : '8;105;8'}
                    dur={currentStage === 'critical' ? '6s' : '3s'}
                    repeatCount="indefinite"
                  />
                </rect>
              </g>

              {/* Warehouse Capacity Footer */}
              <text x="14" y="127" fill="#737373" fontSize="8" fontFamily="monospace">
                STORAGE STATUS: {currentStage === 'critical' ? 'STOCK LOW' : 'OPERATIONAL'}
              </text>
            </g>
          </svg>
        </div>

        {/* Right: Floating Alert Panel & Supporting Data Panels */}
        <div className="lg:col-span-5 flex flex-col gap-3 font-mono">
          
          {/* FLOATING ALERT PANEL: "EARLY WARNING" */}
          <div
            className={`p-4 rounded-xl border transition-all ${
              currentStage === 'critical'
                ? 'bg-red-950/40 border-red-500/70'
                : currentStage === 'warning'
                ? 'bg-amber-950/30 border-amber-500/60'
                : 'bg-neutral-950 border-neutral-800'
            }`}
          >
            <div className="flex items-start gap-3">
              <div
                className={`p-2 rounded-lg shrink-0 ${
                  currentStage === 'critical'
                    ? 'bg-red-500/20 text-red-400'
                    : currentStage === 'warning'
                    ? 'bg-amber-500/20 text-amber-400'
                    : 'bg-neutral-800 text-neutral-300'
                }`}
              >
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <span
                    className={`text-xs font-black uppercase tracking-wider ${
                      currentStage === 'critical'
                        ? 'text-red-400'
                        : currentStage === 'warning'
                        ? 'text-amber-400'
                        : 'text-neutral-200'
                    }`}
                  >
                    EARLY WARNING
                  </span>
                  <span
                    className={`text-[9px] px-1.5 py-0.5 rounded font-bold uppercase tracking-wider ${
                      currentStage === 'critical'
                        ? 'bg-red-900/60 text-red-200'
                        : currentStage === 'warning'
                        ? 'bg-amber-900/60 text-amber-200'
                        : 'bg-neutral-800 text-neutral-400'
                    }`}
                  >
                    {currentStage === 'critical' ? 'CRITICAL' : currentStage === 'warning' ? 'WARNING' : 'NORMAL'}
                  </span>
                </div>
                <p className="mt-1 text-xs text-neutral-300 leading-snug">
                  {currentStage === 'critical'
                    ? 'Critical status: transit delays trigger buffer depletion and immediate inventory risk.'
                    : currentStage === 'warning'
                    ? 'Warning status: delivery transit slowing down, prompting proactive supplier review.'
                    : 'Normal status: deliveries are on schedule with balanced inventory levels.'}
                </p>
              </div>
            </div>
          </div>

          {/* 3 SUPPORTING LABELS SPECIFIED BY REQUIREMENTS */}
          
          {/* Label 1: SUPPLIER RISK: HIGH */}
          <div className="p-3.5 rounded-xl border border-neutral-800 bg-neutral-950 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <span className={`w-2 h-2 rounded-full ${currentStage === 'critical' ? 'bg-red-500 animate-pulse' : 'bg-neutral-600'}`}></span>
              <span className="text-xs text-neutral-400 uppercase tracking-wider">SUPPLIER RISK</span>
            </div>
            <span
              className={`text-xs font-bold ${
                currentStage === 'critical'
                  ? 'text-red-400 font-extrabold'
                  : currentStage === 'warning'
                  ? 'text-amber-400'
                  : 'text-neutral-300'
              }`}
            >
              {currentStage === 'critical' ? 'HIGH' : currentStage === 'warning' ? 'ELEVATED' : 'NOMINAL'}
            </span>
          </div>

          {/* Label 2: INVENTORY COVERAGE: 3.2 DAYS */}
          <div className="p-3.5 rounded-xl border border-neutral-800 bg-neutral-950 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <span className={`w-2 h-2 rounded-full ${currentStage === 'critical' ? 'bg-red-500 animate-pulse' : 'bg-neutral-600'}`}></span>
              <span className="text-xs text-neutral-400 uppercase tracking-wider">INVENTORY COVERAGE</span>
            </div>
            <div className="text-right">
              <span
                className={`text-xs font-bold ${
                  currentStage === 'critical'
                    ? 'text-red-400 font-extrabold'
                    : currentStage === 'warning'
                    ? 'text-amber-400'
                    : 'text-neutral-200'
                }`}
              >
                {currentStage === 'critical' ? '3.2 DAYS' : currentStage === 'warning' ? '9.4 DAYS' : '28.4 DAYS'}
              </span>
              <span className="text-[10px] text-neutral-400 block">
                {currentStage === 'critical' ? 'Stock May Run Out' : 'Stock OK'}
              </span>
            </div>
          </div>

          {/* Label 3: DELIVERY DELAY DETECTED */}
          <div className="p-3.5 rounded-xl border border-neutral-800 bg-neutral-950 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <Clock className={`w-3.5 h-3.5 ${currentStage === 'critical' ? 'text-red-400' : 'text-neutral-400'}`} />
              <span className="text-xs text-neutral-400 uppercase tracking-wider">FREIGHT STATUS</span>
            </div>
            <span
              className={`text-xs font-bold ${
                currentStage === 'critical'
                  ? 'text-red-400 font-extrabold'
                  : currentStage === 'warning'
                  ? 'text-amber-400'
                  : 'text-neutral-300'
              }`}
            >
              {currentStage === 'critical'
                ? 'DELIVERY DELAYED'
                : currentStage === 'warning'
                ? 'MAY BE SLOW'
                : 'ON-SCHEDULE'}
            </span>
          </div>

        </div>
      </div>

    </div>
  );
};
