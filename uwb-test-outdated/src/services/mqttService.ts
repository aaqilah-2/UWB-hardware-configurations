import mqtt from 'mqtt';

export interface MQTTConfig {
  host: string;
  port: number;
  topic: string;
  secure?: boolean;
}

export class MQTTService {
  private client: mqtt.MqttClient | null = null;
  private messageCallback: ((data: number, topic?: string) => void) | null = null;

  connect(config: MQTTConfig, onMessage: (data: number, topic?: string) => void) {
    const protocol = config.secure ? 'wss' : 'ws';
    const path = config.host.includes('mosquitto') ? '/mqtt' : '/mqtt';
    const url = `${protocol}://${config.host}:${config.port}${path}`;
    
    console.log('🔌 Attempting to connect to MQTT broker...');
    console.log(`   Broker URL: ${url}`);
    console.log(`   Protocol: ${config.secure ? 'WSS (Secure WebSocket)' : 'WS (WebSocket)'}`);
    console.log(`   Topic: ${config.topic}`);
    console.log(`   Browser: ${navigator.userAgent}`);
    
    this.messageCallback = onMessage;
    
    try {
      this.client = mqtt.connect(url, {
        reconnectPeriod: 5000,
        connectTimeout: 30000,
        keepalive: 60,
        clean: true,
        clientId: 'uwb_dashboard_' + Math.random().toString(16).substr(2, 8),
      });

      this.client.on('connect', () => {
        console.log('✅ MQTT Connected successfully!');
        console.log(`   Connected to: ${url}`);
        console.log(`   Client ID: ${this.client?.options.clientId}`);
        if (this.client) {
          this.client.subscribe(config.topic, (err) => {
            if (err) {
              console.error('❌ MQTT Subscribe Error:', err);
            } else {
              console.log(`📡 Successfully subscribed to topic: ${config.topic}`);
            }
          });
        }
      });

      this.client.on('message', (topic, message) => {
        // Support both exact topic match and wildcard subscriptions
        const topicMatches = topic === config.topic || config.topic.includes('+') || config.topic.includes('#');
        
        if (topicMatches) {
          try {
            const rawMessage = message.toString();
            let distance: number;
            
            // Try parsing as JSON first
            try {
              const jsonData = JSON.parse(rawMessage);
              
              // Extract distance from various possible field names
              distance = jsonData.distance_m || 
                        jsonData.distance || 
                        jsonData.range || 
                        jsonData.range_m ||
                        parseFloat(rawMessage);
              
              console.log('📨 MQTT Data Received:');
              console.log(`   Topic: ${topic}`);
              console.log(`   Anchor ID: ${jsonData.anchor_id || 'N/A'}`);
              console.log(`   Tag ID: ${jsonData.tag_id || 'N/A'}`);
              console.log(`   Distance: ${distance}m`);
              console.log(`   Timestamp: ${jsonData.timestamp || 'N/A'}`);
              if (jsonData.kalman_enabled !== undefined) {
                console.log(`   Kalman Filter: ${jsonData.kalman_enabled ? 'Enabled' : 'Disabled'}`);
              }
              
            } catch (jsonError) {
              // If JSON parsing fails, try parsing as plain number
              distance = parseFloat(rawMessage);
              console.log('📨 MQTT Data Received:');
              console.log(`   Topic: ${topic}`);
              console.log(`   Raw message: ${rawMessage}`);
              console.log(`   Parsed distance: ${distance.toFixed(3)}m`);
            }
            
            if (!isNaN(distance) && this.messageCallback) {
              this.messageCallback(distance, topic); // Pass topic to callback
              console.log(`   ✓ Distance processed: ${distance.toFixed(3)}m`);
            } else {
              console.warn(`   ⚠️ Invalid data format: ${rawMessage}`);
            }
          } catch (error) {
            console.error('❌ Error parsing MQTT message:', error);
          }
        }
      });

      this.client.on('error', (error) => {
        console.error('❌ MQTT Error:', error);
        console.error('   This could be due to:');
        console.error('   - VPN blocking WebSocket connections');
        console.error('   - Corporate firewall restrictions');
        console.error('   - Network proxy interference');
        console.error('   - Port blocking (8000 or 1883)');
      });

      this.client.on('offline', () => {
        console.log('⚠️ MQTT Offline - Connection lost');
        console.log('   Check your network connection');
      });

      this.client.on('reconnect', () => {
        console.log('🔄 MQTT Reconnecting...');
      });

      this.client.on('close', () => {
        console.log('🔴 MQTT Connection closed');
      });

      this.client.on('disconnect', () => {
        console.log('🔌 MQTT Disconnected from broker');
      });

    } catch (error) {
      console.error('❌ MQTT Connection Error:', error);
      console.error('💡 Troubleshooting tips:');
      console.error('   1. Try disabling VPN');
      console.error('   2. Check if WebSocket connections are allowed');
      console.error('   3. Try from personal network/mobile hotspot');
      console.error('   4. Contact IT about MQTT/WebSocket access');
    }
  }

  disconnect() {
    if (this.client) {
      console.log('🔌 Disconnecting from MQTT broker...');
      this.client.end();
      this.client = null;
      console.log('✅ MQTT Disconnected successfully');
    }
  }

  isConnected(): boolean {
    return this.client?.connected || false;
  }
}

export const mqttService = new MQTTService();
