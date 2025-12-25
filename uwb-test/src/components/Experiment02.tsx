import React, { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import DistanceWidget from './DistanceWidget';
import Visualization2D from './Visualization2D';
import Visualization3D from './Visualization3D';
import DataSourceToggle from './DataSourceToggle';
import BrokerSelector, { AVAILABLE_BROKERS, type BrokerConfig } from './BrokerSelector';
import type { Anchor, Tag } from '../types/uwb';
import { mqttService } from '../services/mqttService';
import './Experiment02.css';

const Experiment02: React.FC = () => {
  const [isSimulation, setIsSimulation] = useState(true);
  const [mqttConnected, setMqttConnected] = useState(false);
  const [selectedBroker, setSelectedBroker] = useState<BrokerConfig>(AVAILABLE_BROKERS[0]);
  
  // Two anchors 68cm apart along X-axis (Anchor 1 at origin)
  const [anchors] = useState<Anchor[]>([
    { id: 'A1', position: { x: 0, y: 0, z: 0 }, label: 'Anchor 1' },
    { id: 'A2', position: { x: 0.68, y: 0, z: 0 }, label: 'Anchor 2' },
  ]);

  const [tag, setTag] = useState<Tag>({
    id: 'T1',
    position: { x: 0.34, y: 0, z: 0 }, // Start at center
    label: 'Tag 1',
  });

  const [distance1, setDistance1] = useState<number>(0.34); // Distance to Anchor 1
  const [distance2, setDistance2] = useState<number>(0.34); // Distance to Anchor 2
  
  // Store real-time distances from MQTT
  const [mqttDistance1, setMqttDistance1] = useState<number | null>(null);
  const [mqttDistance2, setMqttDistance2] = useState<number | null>(null);

  // Simulate tag movement between anchors
  useEffect(() => {
    if (!isSimulation) return;
    
    const interval = setInterval(() => {
      const time = Date.now() / 1000;
      
      // Tag moves back and forth along X-axis between anchors (0 to 0.68m)
      // Center point at 0.34m
      const xPos = 0.34 + Math.sin(time * 0.6) * 0.3; // 0.04 to 0.64m range
      
      setTag((prevTag) => ({
        ...prevTag,
        position: { x: xPos, y: 0, z: 0 },
      }));
    }, 50);

    return () => clearInterval(interval);
  }, [isSimulation]);

  // Calculate distances from tag to both anchors
  useEffect(() => {
    // Distance to Anchor 1
    const dist1 = Math.sqrt(
      Math.pow(tag.position.x - anchors[0].position.x, 2) +
      Math.pow(tag.position.y - anchors[0].position.y, 2) +
      Math.pow(tag.position.z - anchors[0].position.z, 2)
    );
    setDistance1(dist1);

    // Distance to Anchor 2
    const dist2 = Math.sqrt(
      Math.pow(tag.position.x - anchors[1].position.x, 2) +
      Math.pow(tag.position.y - anchors[1].position.y, 2) +
      Math.pow(tag.position.z - anchors[1].position.z, 2)
    );
    setDistance2(dist2);
  }, [tag, anchors]);

  // Triangulation: Calculate tag position from two distance measurements
  const triangulatePosition = (d1: number, d2: number) => {
    // Anchors are at (0, 0, 0) and (0.68, 0, 0)
    // Total distance between anchors: 0.68m
    const anchorDistance = 0.68;
    
    // Using the formula for positioning on a line between two points
    // x = (d1² - d2² + L²) / (2L)
    const xPos = (d1 * d1 - d2 * d2 + anchorDistance * anchorDistance) / (2 * anchorDistance);
    
    // Clamp position between anchors
    const clampedX = Math.max(0, Math.min(0.68, xPos));
    
    return { x: clampedX, y: 0, z: 0 };
  };

  // MQTT connection management for both anchors
  useEffect(() => {
    if (!isSimulation) {
      console.log('🎯 [EXP 02] Switching to Real Data mode - Initializing MQTT...');
      console.log(`   Selected broker: ${selectedBroker.name} (${selectedBroker.host}:${selectedBroker.port})`);
      
      // Note: Currently connecting to anchor 1 topic
      // For dual anchor support, you'll need to publish to both topics:
      // - sensor/anchor/1/range
      // - sensor/anchor/2/range
      
      mqttService.connect(
        {
          host: selectedBroker.host,
          port: selectedBroker.port,
          topic: 'sensor/anchor/+/range', // Subscribe to both anchor topics using wildcard
          secure: selectedBroker.secure,
        },
        (rangeData: number, topic?: string) => {
          const clampedDistance = Math.max(0.05, Math.min(1.0, rangeData));
          
          // Determine which anchor based on topic
          if (topic?.includes('anchor/1')) {
            setMqttDistance1(clampedDistance);
            console.log(`📍 [Anchor 1] Distance: ${clampedDistance.toFixed(3)}m`);
          } else if (topic?.includes('anchor/2')) {
            setMqttDistance2(clampedDistance);
            console.log(`📍 [Anchor 2] Distance: ${clampedDistance.toFixed(3)}m`);
          } else {
            // Fallback: if no topic info, update anchor 1
            setMqttDistance1(clampedDistance);
            console.log(`📍 [Anchor 1] Distance: ${clampedDistance.toFixed(3)}m`);
          }
        }
      );

      // Check connection status
      const statusInterval = setInterval(() => {
        const connected = mqttService.isConnected();
        setMqttConnected(connected);
      }, 1000);

      return () => {
        console.log('🛑 [EXP 02] Cleaning up MQTT connection...');
        clearInterval(statusInterval);
        mqttService.disconnect();
      };
    } else {
      console.log('🎮 [EXP 02] Switching to Simulation mode');
      mqttService.disconnect();
      setMqttConnected(false);
      setMqttDistance1(null);
      setMqttDistance2(null);
    }
  }, [isSimulation, selectedBroker]);

  // Update tag position when both MQTT distances are available
  useEffect(() => {
    if (!isSimulation && mqttDistance1 !== null && mqttDistance2 !== null) {
      const newPos = triangulatePosition(mqttDistance1, mqttDistance2);
      console.log(`📐 Triangulated position: X=${newPos.x.toFixed(3)}m from distances D1=${mqttDistance1.toFixed(3)}m, D2=${mqttDistance2.toFixed(3)}m`);
      
      setTag((prevTag) => ({
        ...prevTag,
        position: newPos,
      }));
    }
  }, [mqttDistance1, mqttDistance2, isSimulation]);

  const handleBrokerChange = (broker: BrokerConfig) => {
    console.log(`🔄 [EXP 02] Changing broker to: ${broker.name}`);
    setSelectedBroker(broker);
    
    if (!isSimulation) {
      mqttService.disconnect();
      setMqttConnected(false);
    }
  };

  return (
    <motion.div
      className="experiment-02"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.5 }}
    >
      <div className="control-panel">
        <DataSourceToggle
          isSimulation={isSimulation}
          onToggle={setIsSimulation}
          mqttConnected={mqttConnected}
        />
        
        {!isSimulation && (
          <BrokerSelector 
            selectedBroker={selectedBroker}
            onBrokerChange={handleBrokerChange}
          />
        )}
      </div>
      
      <div className="experiment-content">
        <div className="experiment-header">
          <h2 className="experiment-title">EXP 02</h2>
          <p className="experiment-description">
            Two anchors (68cm apart) - 2D positioning via triangulation
          </p>
          {!isSimulation && (
            <p className="experiment-note">
              📡 Listening on: sensor/anchor/1/range & sensor/anchor/2/range
            </p>
          )}
        </div>

        <div className="experiment-grid-dual">
          {/* Left Column: Distance Widgets + Position */}
          <div className="left-column">
            <div className="left-panel-container">
              <div className="distance-widgets-row">
                <div className="distance-widget-half">
                  <DistanceWidget
                    distance={distance1}
                    tagId={tag.id}
                    anchorId={anchors[0].id}
                  />
                </div>
                <div className="distance-widget-half">
                  <DistanceWidget
                    distance={distance2}
                    tagId={tag.id}
                    anchorId={anchors[1].id}
                  />
                </div>
              </div>
              <div className="position-display">
                <div className="position-label">Tag Position (X-axis)</div>
                <div className="position-value">
                  {(tag.position.x * 100).toFixed(1)} cm
                </div>
                <div className="position-info">
                  From Anchor 1 (0cm = A1, 68cm = A2, 34cm = center)
                </div>
              </div>
            </div>
          </div>

          {/* Right Column: 2D Visualization */}
          <div className="right-column">
            <div className="viz-item viz-2d-section">
              <h3 className="viz-title">2D Position Tracking</h3>
              <Visualization2D anchors={anchors} tag={tag} singleAnchorMode={false} />
            </div>
          </div>

          {/* Bottom Row: 3D Visualization Full Width */}
          <div className="bottom-row">
            <div className="viz-item viz-3d-section">
              <h3 className="viz-title">3D Position Tracking</h3>
              <Visualization3D anchors={anchors} tag={tag} singleAnchorMode={false} />
            </div>
          </div>
        </div>
      </div>
    </motion.div>
  );
};

export default Experiment02;
