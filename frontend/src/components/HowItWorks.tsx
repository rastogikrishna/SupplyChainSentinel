import React, { useState } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { FileSpreadsheet, Server, Database, Cpu, BarChart3, ArrowRight, CheckCircle2, AlertTriangle, Lightbulb } from 'lucide-react';

export const HowItWorks: React.FC = () => {
  const [activeStage, setActiveStage] = useState(0);
  const shouldReduceMotion = useReducedMotion();

  // 5 pipeline stages (simple English)
  const pipeline = [
    {
      id: 'business-data',
      name: 'REAL DATA',
      stageNum: '01',
      icon: FileSpreadsheet,
      tech: 'Three public datasets',
      summary: 'Three real datasets, each used for its own task. They are never joined.',
      details: [
        'Shipments: 10,000 real DataCo orders (CC BY 4.0) for delay prediction.',
        'Demand: M5 Walmart daily sales for forecasting. Stock levels are ASSUMED and always labelled.',
        'Suppliers: Olist marketplace sellers (shipping deadline vs real hand-over date per seller).',
      ],
    },
    {
      id: 'mysql',
      name: 'PREDICT',
      stageNum: '02',
      icon: Server,
      tech: 'Scikit-learn • XGBoost • MySQL',
      summary: 'Six models are compared fairly on newer, unseen data.',
      details: [
        'Dummy, business rule, Logistic Regression, Random Forest, Gradient Boosting, XGBoost.',
        'Time-based split: older data trains, newest data tests - used once.',
        'We report honestly when a model only beats the simple rule by a little.',
      ],
    },
    {
      id: 'sql-analytics',
      name: 'EXPLAIN',
      stageNum: '03',
      icon: Database,
      tech: 'SHAP • calibration • prediction sets',
      summary: 'Every score says WHY, and HOW RELIABLE it is.',
      details: [
        'SHAP shows which inputs pushed the risk up or down for one order.',
        'Calibrated probabilities: "80%" should mean late about 80% of the time.',
        'Prediction sets flag orders where the model honestly cannot tell.',
      ],
    },
    {
      id: 'ai-risk-engine',
      name: 'EVIDENCE',
      stageNum: '04',
      icon: Cpu,
      tech: 'Assistant (LLM + RAG)',
      summary: 'Ask questions in plain English and get answers with sources.',
      details: [
        'Facts come from the database, predictions from the model, guidance from approved documents.',
        'Every sentence carries a source tag; numbers are checked against the evidence.',
        'If there is no evidence, the assistant says so instead of guessing.',
      ],
    },
    {
      id: 'dashboard',
      name: 'DECIDE',
      stageNum: '05',
      icon: BarChart3,
      tech: 'Human-in-the-loop decision log',
      summary: 'People decide. The system suggests and records.',
      details: [
        'Each suggestion links to its evidence and playbook section.',
        'Managers accept, reject or modify it, with a reason and a timestamp.',
        'Outcomes can be recorded later, creating an audit trail.',
      ],
    },
  ];


  return (
    <section id="how-it-works" className="py-20 border-t border-neutral-800 bg-black text-white relative">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        
        {/* Section Header */}
        <div className="flex flex-col md:flex-row md:items-end justify-between mb-12">
          <div>
            <div className="flex items-center gap-2 text-xs font-mono uppercase tracking-widest text-neutral-400 mb-2">
              <span className="w-1.5 h-1.5 rounded-full bg-red-500"></span>
              <span>HOW IT WORKS</span>
            </div>
            <h2 className="text-3xl sm:text-4xl md:text-5xl font-black text-white font-mono tracking-tight uppercase">
              PROBLEM & SOLUTION
            </h2>
          </div>
          <p className="mt-3 md:mt-0 text-xs sm:text-sm font-mono text-neutral-400 max-w-md">
            From raw data to early warnings, in five steps.
          </p>
        </div>

        {/* Concise Problem vs Solution Overview Card */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-12 font-mono">
          
          {/* The Problem */}
          <div className="p-6 sm:p-7 rounded-2xl bg-neutral-950 border border-neutral-800 flex flex-col justify-between">
            <div>
              <div className="flex items-center gap-2.5 text-red-400 text-xs font-bold uppercase tracking-wider mb-3">
                <AlertTriangle className="w-4 h-4 shrink-0" />
                <span>THE OPERATIONAL PROBLEM</span>
              </div>
              <h3 className="text-xl sm:text-2xl font-black text-white mb-3">
                Disconnected Data & Late Warnings
              </h3>
              <p className="text-neutral-300 text-sm leading-relaxed font-sans">
                Supply chains often suffer from blind spots. Companies discover supplier delays only when shipments fail to arrive, or run out of stock because replenishment takes longer than current inventory can last. Managing these problems with disconnected spreadsheets leads to costly emergency freight and missed orders.
              </p>
            </div>
            <div className="mt-6 pt-4 border-t border-neutral-900 flex items-center justify-between text-[11px] text-neutral-500">
              <span>TRADITIONAL METHOD</span>
              <span className="text-neutral-400">Reactive fixes • Unplanned delays</span>
            </div>
          </div>

          {/* The Solution */}
          <div className="p-6 sm:p-7 rounded-2xl bg-neutral-950 border border-neutral-800 flex flex-col justify-between">
            <div>
              <div className="flex items-center gap-2.5 text-white text-xs font-bold uppercase tracking-wider mb-3">
                <Lightbulb className="w-4 h-4 shrink-0 text-amber-400" />
                <span>THE SENTINEL SOLUTION</span>
              </div>
              <h3 className="text-xl sm:text-2xl font-black text-white mb-3">
                Early Warnings Before Disruptions
              </h3>
              <p className="text-neutral-300 text-sm leading-relaxed font-sans">
                SupplyChain Sentinel brings supplier orders, warehouse inventory, and shipping records into one structured system. By calculating how many days of inventory remain and flagging delivery delay risks early, teams can make informed decisions before problems affect customers.
              </p>
            </div>
            <div className="mt-6 pt-4 border-t border-neutral-900 flex items-center justify-between text-[11px] text-neutral-500">
              <span>SENTINEL APPROACH</span>
              <span className="text-white font-semibold">Clear metrics • Timely alerts</span>
            </div>
          </div>

        </div>

        {/* 5-Stage Architecture Flow */}
        <div className="mb-8 p-4 sm:p-6 rounded-2xl bg-neutral-950 border border-neutral-800">
          <div className="flex items-center justify-between text-[11px] font-mono text-neutral-400 uppercase tracking-widest mb-4">
            <span>END-TO-END PIPELINE:</span>
            <span className="text-neutral-500">CLICK ANY STAGE TO INSPECT</span>
          </div>

          <div className="flex flex-col lg:flex-row items-stretch lg:items-center justify-between gap-2">
            {pipeline.map((item, idx) => {
              const Icon = item.icon;
              const isSelected = activeStage === idx;
              return (
                <React.Fragment key={item.id}>
                  <button
                    onClick={() => setActiveStage(idx)}
                    className={`flex-1 p-3.5 rounded-xl border text-left transition-all font-mono cursor-pointer relative ${
                      isSelected
                        ? 'bg-neutral-900 border-white text-white shadow-lg'
                        : 'bg-neutral-950/90 border-neutral-800 text-neutral-400 hover:border-neutral-700 hover:text-neutral-200'
                    }`}
                  >
                    {isSelected && (
                      <span className="absolute top-0 left-0 right-0 h-0.5 bg-red-500"></span>
                    )}
                    <div className="flex items-center justify-between text-[11px] text-neutral-400 mb-1.5">
                      <span>STAGE {item.stageNum}</span>
                      <Icon className={`w-3.5 h-3.5 ${isSelected ? 'text-white' : 'text-neutral-500'}`} />
                    </div>
                    <div className="text-xs sm:text-sm font-black tracking-tight text-white uppercase truncate">
                      {item.name}
                    </div>
                  </button>

                  {idx < pipeline.length - 1 && (
                    <div className="hidden lg:flex items-center justify-center px-1 text-neutral-600">
                      <ArrowRight className="w-4 h-4" />
                    </div>
                  )}
                </React.Fragment>
              );
            })}
          </div>
        </div>

        {/* Active Stage Detailed Breakdown */}
        <motion.div
          key={activeStage}
          initial={shouldReduceMotion ? { opacity: 1 } : { opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25 }}
          className="p-6 sm:p-8 rounded-2xl bg-neutral-950 border border-neutral-800 font-mono"
        >
          <div className="flex flex-col lg:flex-row lg:items-center justify-between pb-6 border-b border-neutral-800 gap-4">
            <div>
              <div className="flex items-center gap-2">
                <span className="px-2 py-0.5 rounded bg-neutral-900 border border-neutral-700 text-xs font-bold text-red-400">
                  STAGE {pipeline[activeStage].stageNum}
                </span>
                <span className="text-xs text-neutral-400">
                  {pipeline[activeStage].tech}
                </span>
              </div>
              <h3 className="text-2xl sm:text-3xl font-black text-white uppercase mt-2">
                {pipeline[activeStage].name}
              </h3>
            </div>

            <div className="text-xs text-neutral-400">
              PHASE {activeStage + 1} OF 5
            </div>
          </div>

          <p className="mt-6 text-sm sm:text-base text-neutral-300 leading-relaxed font-sans max-w-4xl">
            {pipeline[activeStage].summary}
          </p>

          <div className="mt-6 pt-6 border-t border-neutral-800/80">
            <div className="text-xs font-bold uppercase text-neutral-400 tracking-wider mb-3">
              WHAT THIS STAGE DOES:
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {pipeline[activeStage].details.map((point, i) => (
                <div key={i} className="p-3.5 rounded-xl bg-neutral-900/60 border border-neutral-800 flex items-start gap-2 text-xs text-neutral-300">
                  <CheckCircle2 className="w-4 h-4 text-neutral-400 shrink-0 mt-0.5" />
                  <span>{point}</span>
                </div>
              ))}
            </div>
          </div>
        </motion.div>

      </div>
    </section>
  );
};
