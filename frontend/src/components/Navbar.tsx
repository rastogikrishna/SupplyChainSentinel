import React, { useState, useEffect } from 'react';
import { ShieldAlert, ArrowRight, Menu, X } from 'lucide-react';

interface NavbarProps {
  onOpenDashboard: () => void;
  onExploreSystem: () => void;
}

export const Navbar: React.FC<NavbarProps> = ({
  onOpenDashboard,
  onExploreSystem,
}) => {
  const [scrolled, setScrolled] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  useEffect(() => {
    const handleScroll = () => {
      setScrolled(window.scrollY > 20);
    };
    window.addEventListener('scroll', handleScroll);
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);

  return (
    <nav
      aria-label="Main Navigation"
      className={`fixed top-0 left-0 right-0 z-50 transition-all duration-200 ${
        scrolled
          ? 'bg-black/90 backdrop-blur-md border-b border-neutral-800 py-3.5'
          : 'bg-transparent py-5'
      }`}
    >
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between">
          
          {/* Logo & Brand Wordmark */}
          <a
            href="#"
            className="flex items-center gap-3 focus:outline-none focus:ring-1 focus:ring-white"
            aria-label="SupplyChain Sentinel Home"
          >
            <div className="w-8 h-8 rounded border border-neutral-700 bg-neutral-900 flex items-center justify-center">
              <ShieldAlert className="w-4 h-4 text-white" aria-hidden="true" />
            </div>
            <div className="flex flex-col">
              <span className="font-mono text-sm tracking-[0.2em] font-extrabold text-white uppercase">
                SUPPLYCHAIN SENTINEL
              </span>
              <span className="text-[9px] tracking-widest text-neutral-400 uppercase font-mono">
                EARLY-WARNING SYSTEM
              </span>
            </div>
          </a>

          {/* Links */}
          <div className="hidden md:flex items-center gap-8 text-xs font-mono tracking-wider text-neutral-300">
            <button
              onClick={onExploreSystem}
              className="hover:text-white transition-colors cursor-pointer focus:outline-none focus:underline"
            >
              HOW IT WORKS
            </button>
            <button
              onClick={onOpenDashboard}
              className="hover:text-white transition-colors cursor-pointer focus:outline-none focus:underline"
            >
              DASHBOARD
            </button>
          </div>

          {/* CTA Button: ENTER CONTROL TOWER */}
          <div className="hidden sm:flex items-center gap-4">
            <button
              onClick={onOpenDashboard}
              className="px-4 py-2 text-xs font-mono uppercase tracking-wider text-black bg-white hover:bg-neutral-200 font-bold rounded transition-colors flex items-center gap-2 cursor-pointer focus:outline-none focus:ring-2 focus:ring-white"
            >
              <span>OPEN DASHBOARD</span>
              <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
            </button>
          </div>

          {/* Mobile Menu Toggle */}
          <div className="md:hidden flex items-center">
            <button
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              className="p-2 text-neutral-400 hover:text-white focus:outline-none"
              aria-label={mobileMenuOpen ? 'Close Navigation Menu' : 'Open Navigation Menu'}
              aria-expanded={mobileMenuOpen}
            >
              {mobileMenuOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
            </button>
          </div>
        </div>

        {/* Mobile Dropdown Menu */}
        {mobileMenuOpen && (
          <div className="md:hidden mt-3 pt-3 pb-4 border-t border-neutral-800 bg-neutral-950 rounded-lg px-4 flex flex-col gap-3 font-mono text-xs text-neutral-300">
            <button
              onClick={() => {
                setMobileMenuOpen(false);
                onExploreSystem();
              }}
              className="py-1.5 text-left hover:text-white cursor-pointer"
            >
              How it works
            </button>
            <button
              onClick={() => {
                setMobileMenuOpen(false);
                onOpenDashboard();
              }}
              className="w-full mt-2 py-2.5 bg-white text-black font-bold uppercase rounded text-center cursor-pointer"
            >
              Open Dashboard
            </button>
          </div>
        )}
      </div>
    </nav>
  );
};
