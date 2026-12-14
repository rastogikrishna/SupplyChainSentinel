import { Navbar } from './components/Navbar';
import { Hero } from './components/Hero';
import { HowItWorks } from './components/HowItWorks';
import { Dashboard } from './components/Dashboard';
import { Footer } from './components/Footer';

export function App() {
  const scrollTo = (id: string) => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' });

  return (
    <div className="min-h-screen bg-black text-[#f3f4f6] selection:bg-red-500 selection:text-white relative font-sans">
      <Navbar onOpenDashboard={() => scrollTo('dashboard')} onExploreSystem={() => scrollTo('how-it-works')} />

      <main>
        <Hero
          onExploreSystem={() => scrollTo('how-it-works')}
          onViewDemo={() => scrollTo('dashboard')}
        />
        <HowItWorks />
        <Dashboard />
      </main>

      <Footer onOpenDashboard={() => scrollTo('dashboard')} />
    </div>
  );
}

export default App;
