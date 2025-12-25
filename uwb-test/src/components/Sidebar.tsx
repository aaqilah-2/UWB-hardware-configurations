import React from 'react';
import { motion } from 'framer-motion';
import './Sidebar.css';

interface SidebarProps {
  activeExperiment: number;
  onExperimentChange: (experiment: number) => void;
}

const Sidebar: React.FC<SidebarProps> = ({ activeExperiment, onExperimentChange }) => {
  const experiments = [
    { id: 1, name: 'EXP 01' },
    { id: 2, name: 'EXP 02' },
    { id: 3, name: 'EXP 03' },
  ];

  return (
    <div className="sidebar">
      <div className="sidebar-header">
        <h1 className="sidebar-title">UWB Sensor</h1>
        <div className="status-indicator">
          <span className="status-dot"></span>
          <span className="status-text">ACTIVE</span>
        </div>
      </div>
      
      <nav className="sidebar-nav">
        {experiments.map((exp) => (
          <motion.button
            key={exp.id}
            className={`nav-item ${activeExperiment === exp.id ? 'active' : ''}`}
            onClick={() => onExperimentChange(exp.id)}
            whileHover={{ scale: 1.02, x: 5 }}
            whileTap={{ scale: 0.98 }}
          >
            <span className="nav-number">{String(exp.id).padStart(2, '0')}</span>
            <span className="nav-name">{exp.name}</span>
            {activeExperiment === exp.id && (
              <motion.div
                className="nav-indicator"
                layoutId="activeIndicator"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                transition={{ duration: 0.3 }}
              />
            )}
          </motion.button>
        ))}
      </nav>
      
      <div className="sidebar-footer">
        <div className="footer-info">
          <span className="footer-label">System Status</span>
          <span className="footer-value">Operational</span>
        </div>
      </div>
    </div>
  );
};

export default Sidebar;
