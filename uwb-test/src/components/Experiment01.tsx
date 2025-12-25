import React, { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import DistanceWidget from './DistanceWidget';
import Visualization2D from './Visualization2D';
import Visualization3D from './Visualization3D';
import DataSourceToggle from './DataSourceToggle';
import BrokerSelector, { AVAILABLE_BROKERS, type BrokerConfig } from './BrokerSelector';
import type { Anchor, Tag } from '../types/uwb';
import { mqttService } from '../services/mqttService';
import './Experiment01.css';

const Experiment01: React.FC = () => {
  const [isSimulation, setIsSimulation] = useState(true);
  const [mqttConnected, setMqttConnected] = useState(false);
  const [selectedBroker, setSelectedBroker] = useState<BrokerConfig>(AVAILABLE_BROKERS[0]);
  
  const [anchors] = useState<Anchor[]>([
    { id: 'A1', position: { x: 0, y: 0, z: 0 }, label: 'Anchor 1' },
  ]);

  const [tag, setTag] = useState<Tag>({
    id: 'T1',
    position: { x: 0.5, y: 0, z: 0 },
    label: 'Tag 1',
  });

  const [distance, setDistance] = useState<number>(0);

  // Simulate tag movement along X-axis (max 1 meter back and forth)
  useEffect(() => {
    if (!isSimulation) return;
    
    const interval = setInterval(() => {
      setTag((prevTag) => {
        const time = Date.now() / 1000;
        // Distance varies from 0.1 to 1.0 meters (back and forth)
        const distanceFromAnchor = 0.55 + Math.sin(time * 0.8) * 0.45;
        
        // Tag moves along X-axis from the anchor position
        const newX = anchors[0].position.x + distanceFromAnchor;
        const newY = anchors[0].position.y;
        const newZ = anchors[0].position.z;

        return {
          ...prevTag,
          position: { x: newX, y: newY, z: newZ },
        };
      });
    }, 50);

    return () => clearInterval(interval);
  }, [anchors, isSimulation]);

  // MQTT connection management
  useEffect(() => {
    if (!isSimulation) {
      console.log('🎯 Switching to Real Data mode - Initializing MQTT...');
      console.log(`   Selected broker: ${selectedBroker.name} (${selectedBroker.host}:${selectedBroker.port})`);
      
      mqttService.connect(
        {
          host: selectedBroker.host,
          port: selectedBroker.port,
          topic: 'sensor/anchor/1/range',
          secure: selectedBroker.secure,
        },
        (rangeData: number) => {
          // Update tag position based on received range data
          const clampedDistance = Math.max(0.1, Math.min(1.0, rangeData));
          
          console.log(`📍 Updating tag position: ${clampedDistance.toFixed(3)}m`);
          
          setTag((prevTag) => ({
            ...prevTag,
            position: {
              x: anchors[0].position.x + clampedDistance,
              y: anchors[0].position.y,
              z: anchors[0].position.z,
            }
          }));
        }
      );

      // Check connection status periodically
      const statusInterval = setInterval(() => {
        const connected = mqttService.isConnected();
        setMqttConnected(connected);
        
        if (connected !== mqttConnected) {
          console.log(`🔗 MQTT Connection status changed: ${connected ? 'Connected' : 'Disconnected'}`);
        }
      }, 1000);

      return () => {
        console.log('🛑 Cleaning up MQTT connection...');
        clearInterval(statusInterval);
        mqttService.disconnect();
      };
    } else {
      console.log('🎮 Switching to Simulation mode');
      mqttService.disconnect();
      setMqttConnected(false);
    }
  }, [isSimulation, anchors, mqttConnected, selectedBroker]);

  // Calculate distance from anchor (only distance measurement, no position)
  useEffect(() => {
    if (anchors.length > 0) {
      const dist = Math.sqrt(
        Math.pow(tag.position.x - anchors[0].position.x, 2) +
        Math.pow(tag.position.y - anchors[0].position.y, 2) +
        Math.pow(tag.position.z - anchors[0].position.z, 2)
      );
      setDistance(dist);
    }
  }, [tag, anchors]);

  const handleBrokerChange = (broker: BrokerConfig) => {
    console.log(`🔄 Changing broker to: ${broker.name} (${broker.host}:${broker.port})`);
    setSelectedBroker(broker);
    
    // If in real data mode, reconnect with new broker
    if (!isSimulation) {
      mqttService.disconnect();
      setMqttConnected(false);
    }
  };

  return (
    <motion.div
      className="experiment-01"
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
          <h2 className="experiment-title">EXP 01</h2>
          <p className="experiment-description">
            Single anchor ranging - Distance measurement only (max range: 1 meter)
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
            <Visualization2D anchors={anchors} tag={tag} singleAnchorMode={true} />
          </div>

          <div className="grid-item viz-3d-section">
            <Visualization3D anchors={anchors} tag={tag} singleAnchorMode={true} />
          </div>
        </div>
      </div>
    </motion.div>
  );
};

export default Experiment01;
