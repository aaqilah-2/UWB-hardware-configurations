import React from 'react';
import { motion } from 'framer-motion';
import './DistanceWidget.css';

interface DistanceWidgetProps {
  distance: number;
  tagId: string;
  anchorId: string;
}

const DistanceWidget: React.FC<DistanceWidgetProps> = ({ distance, tagId, anchorId }) => {
  return (
    <motion.div
      className="distance-widget"
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5 }}
    >
      <div className="widget-header">
        <h3 className="widget-title">Distance Measurement</h3>
        <div className="widget-status">
          <span className="status-dot"></span>
          <span>LIVE</span>
        </div>
      </div>
      
      <div className="distance-display">
        <motion.div
          className="distance-value"
          key={distance}
          initial={{ scale: 1.1 }}
          animate={{ scale: 1 }}
          transition={{ duration: 0.2 }}
        >
          {distance.toFixed(3)}
        </motion.div>
        <div className="distance-unit">meters</div>
      </div>
      
      <div className="distance-info">
        <div className="info-item">
          <span className="info-label">Tag ID</span>
          <span className="info-value">{tagId}</span>
        </div>
        <div className="info-divider"></div>
        <div className="info-item">
          <span className="info-label">Anchor ID</span>
          <span className="info-value">{anchorId}</span>
        </div>
      </div>
      
      <div className="distance-bar">
        <motion.div
          className="distance-fill"
          initial={{ width: 0 }}
          animate={{ width: `${Math.min((distance / 1.0) * 100, 100)}%` }}
          transition={{ duration: 0.5 }}
        />
      </div>
    </motion.div>
  );
};

export default DistanceWidget;
