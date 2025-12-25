import React from 'react';
import { motion } from 'framer-motion';
import './DataSourceToggle.css';

interface DataSourceToggleProps {
  isSimulation: boolean;
  onToggle: (isSimulation: boolean) => void;
  mqttConnected: boolean;
}

const DataSourceToggle: React.FC<DataSourceToggleProps> = ({ 
  isSimulation, 
  onToggle, 
  mqttConnected 
}) => {
  return (
    <div className="data-source-toggle">
      <div className="toggle-container">
        <span className={`toggle-label ${isSimulation ? 'active' : ''}`}>
          Simulation
        </span>
        <motion.button
          className={`toggle-switch ${isSimulation ? 'simulation' : 'real'}`}
          onClick={() => onToggle(!isSimulation)}
          whileHover={{ scale: 1.05 }}
          whileTap={{ scale: 0.95 }}
        >
          <motion.div
            className="toggle-slider"
            layout
            transition={{ type: "spring", stiffness: 500, damping: 30 }}
          />
        </motion.button>
        <span className={`toggle-label ${!isSimulation ? 'active' : ''}`}>
          Real Data
        </span>
      </div>
      
      {!isSimulation && (
        <motion.div
          className="mqtt-status"
          initial={{ opacity: 0, y: -10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3 }}
        >
          <div className={`status-indicator ${mqttConnected ? 'connected' : 'disconnected'}`}>
            <span className="status-dot"></span>
            <span className="status-text">
              MQTT: {mqttConnected ? 'Connected ✓' : 'Connecting...'}
            </span>
          </div>
        </motion.div>
      )}
    </div>
  );
};

export default DataSourceToggle;
