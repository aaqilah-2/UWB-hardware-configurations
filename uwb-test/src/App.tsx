import { useState } from 'react';
import { AnimatePresence } from 'framer-motion';
import Sidebar from './components/Sidebar';
import Experiment01 from './components/Experiment01';
import Experiment02 from './components/Experiment02';
import Experiment03 from './components/Experiment03';
import './App.css';

function App() {
  const [activeExperiment, setActiveExperiment] = useState(1);

  const renderExperiment = () => {
    switch (activeExperiment) {
      case 1:
        return <Experiment01 key="exp1" />;
      case 2:
        return <Experiment02 key="exp2" />;
      case 3:
        return <Experiment03 key="exp3" />;
      default:
        return <Experiment01 key="exp1" />;
    }
  };

  return (
    <div className="app">
      <Sidebar
        activeExperiment={activeExperiment}
        onExperimentChange={setActiveExperiment}
      />
      <main className="main-content">
        <AnimatePresence mode="wait">
          {renderExperiment()}
        </AnimatePresence>
      </main>
    </div>
  );
}

export default App;
