import React, { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import DistanceWidget from './DistanceWidget';
import Visualization2D from './Visualization2D';
import Visualization3D from './Visualization3D';
import type { Anchor, Tag } from '../types/uwb';
import './Experiment03.css';

const Experiment03: React.FC = () => {
  const [anchors] = useState<Anchor[]>([
    { id: 'A1', position: { x: -3, y: -3, z: 0.1 }, label: 'Anchor 1' },
    { id: 'A2', position: { x: 3, y: -3, z: 0.1 }, label: 'Anchor 2' },
    { id: 'A3', position: { x: 0, y: 3, z: 0.1 }, label: 'Anchor 3' },
  ]);

  const [tag, setTag] = useState<Tag>({
    id: 'T1',
    position: { x: 0, y: 0, z: 1 },
    label: 'Tag 1',
  });

  const [distance, setDistance] = useState<number>(0);

  // Simulate tag movement with complex pattern
  useEffect(() => {
    const interval = setInterval(() => {
      setTag((prevTag) => {
        const time = Date.now() / 1000;
        const newX = Math.sin(time * 0.5) * 2.5;
        const newY = Math.cos(time * 0.3) * 2.5;
        const newZ = 1 + Math.sin(time * 0.7) * 0.5;

        return {
          ...prevTag,
          position: { x: newX, y: newY, z: newZ },
        };
      });
    }, 50);

    return () => clearInterval(interval);
  }, []);

  // Calculate distance to nearest anchor
  useEffect(() => {
    if (anchors.length > 0) {
      const distances = anchors.map((anchor) =>
        Math.sqrt(
          Math.pow(tag.position.x - anchor.position.x, 2) +
          Math.pow(tag.position.y - anchor.position.y, 2) +
          Math.pow(tag.position.z - anchor.position.z, 2)
        )
      );
      setDistance(Math.min(...distances));
    }
  }, [tag, anchors]);

  return (
    <motion.div
      className="experiment-03"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.5 }}
    >
      <div className="experiment-header">
        <h2 className="experiment-title">Experiment 03</h2>
        <p className="experiment-description">
          Multi-anchor triangulation with 3 anchors - Complex movement pattern
        </p>
      </div>

      <div className="experiment-grid">
        <div className="grid-item distance-section">
          <DistanceWidget
            distance={distance}
            tagId={tag.id}
            anchorId={anchors[0]?.id || 'N/A'}
          />
        </div>

        <div className="grid-item viz-2d-section">
          <Visualization2D anchors={anchors} tag={tag} />
        </div>

        <div className="grid-item viz-3d-section">
          <Visualization3D anchors={anchors} tag={tag} />
        </div>
      </div>
    </motion.div>
  );
};

export default Experiment03;
