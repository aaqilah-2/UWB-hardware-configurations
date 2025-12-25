import { useState } from 'react';
import { motion } from 'framer-motion';
import './BrokerSelector.css';

export interface BrokerConfig {
  name: string;
  host: string;
  port: number;
  description: string;
  secure?: boolean;
}

export const AVAILABLE_BROKERS: BrokerConfig[] = [
  {
    name: 'HiveMQ',
    host: 'broker.hivemq.com',
    port: 8000,
    description: 'Public HiveMQ broker (WebSocket)',
  },
  {
    name: 'HiveMQ (Secure)',
    host: 'broker.hivemq.com',
    port: 8884,
    description: 'Public HiveMQ broker (WSS - Secure)',
    secure: true,
  },
  {
    name: 'Mosquitto',
    host: 'test.mosquitto.org',
    port: 8080,
    description: 'Eclipse Mosquitto test broker',
  },
  {
    name: 'Mosquitto (Secure)',
    host: 'test.mosquitto.org',
    port: 8081,
    description: 'Eclipse Mosquitto test broker (WSS)',
    secure: true,
  },
  {
    name: 'EMQX',
    host: 'broker.emqx.io',
    port: 8083,
    description: 'EMQX public broker',
  },
  {
    name: 'EMQX (Secure)',
    host: 'broker.emqx.io',
    port: 8084,
    description: 'EMQX public broker (WSS)',
    secure: true,
  },
];

interface BrokerSelectorProps {
  selectedBroker: BrokerConfig;
  onBrokerChange: (broker: BrokerConfig) => void;
}

export default function BrokerSelector({ selectedBroker, onBrokerChange }: BrokerSelectorProps) {
  const [isOpen, setIsOpen] = useState(false);

  return (
    <div className="broker-selector">
      <label className="broker-label">MQTT Broker:</label>
      
      <div className="broker-dropdown">
        <motion.button
          className="broker-selected"
          onClick={() => setIsOpen(!isOpen)}
          whileHover={{ scale: 1.02 }}
          whileTap={{ scale: 0.98 }}
        >
          <div className="broker-info">
            <span className="broker-name">{selectedBroker.name}</span>
            <span className="broker-detail">
              {selectedBroker.host}:{selectedBroker.port}
              {selectedBroker.secure && <span className="secure-badge">🔒</span>}
            </span>
          </div>
          <span className="dropdown-arrow">{isOpen ? '▲' : '▼'}</span>
        </motion.button>

        {isOpen && (
          <motion.div
            className="broker-options"
            initial={{ opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
          >
            {AVAILABLE_BROKERS.map((broker, index) => (
              <motion.button
                key={index}
                className={`broker-option ${selectedBroker.host === broker.host && selectedBroker.port === broker.port ? 'active' : ''}`}
                onClick={() => {
                  onBrokerChange(broker);
                  setIsOpen(false);
                }}
                whileHover={{ backgroundColor: 'rgba(0, 255, 255, 0.1)' }}
                whileTap={{ scale: 0.98 }}
              >
                <div className="option-main">
                  <span className="option-name">
                    {broker.name}
                    {broker.secure && <span className="secure-badge">🔒</span>}
                  </span>
                  <span className="option-host">
                    {broker.host}:{broker.port}
                  </span>
                </div>
                <span className="option-description">{broker.description}</span>
              </motion.button>
            ))}
          </motion.div>
        )}
      </div>

      <div className="broker-hint">
        💡 Try different brokers if connection fails (VPN/firewall may block some)
      </div>
    </div>
  );
}
