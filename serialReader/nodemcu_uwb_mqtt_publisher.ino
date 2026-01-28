/*
 * NodeMCU - UWB Binary Distance Decoder with MQTT Publishing
 * 
 * Decodes binary distance packets from AI-BU04 and publishes to MQTT broker
 * Also prints to Serial Monitor for debugging
 * 
 * Packet Format:
 * Header: AA 25 01 00 00 00 00 (7 bytes)
 * Distance: 2 bytes (little-endian, in MILLIMETERS)
 * Footer: ~30 bytes + checksum + 55
 * 
 * LIBRARIES NEEDED:
 * - ESP8266WiFi (built-in)
 * - PubSubClient (install via Library Manager)
 */

#include <SoftwareSerial.h>
#include <ESP8266WiFi.h>
#include <PubSubClient.h>

// ==================== CONFIGURATION ====================

// WiFi Configuration
const char* WIFI_SSID = "Dialog 4G 1275";        // CHANGE THIS
const char* WIFI_PASSWORD = "Bb7CF962"; // CHANGE THIS

// MQTT Configuration
const char* MQTT_BROKER = "broker.hivemq.com";  // Public broker (or use your own)
const int MQTT_PORT = 1883;
const char* MQTT_CLIENT_ID = "uwb_nodemcu_001";
const char* MQTT_TOPIC_DISTANCE = "sensor/anchor/1/range";  // Distance topic
const char* MQTT_TOPIC_STATUS = "sensor/anchor/1/status";    // Status topic

// Serial Configuration
const long BAUD_RATE = 115200;
SoftwareSerial uwbSerial(D6, D5);  // RX, TX

// ==================== UWB DECODER ====================

// Packet structure
const byte HEADER[] = {0xAA, 0x25, 0x01, 0x00, 0x00, 0x00, 0x00};
const int HEADER_SIZE = 7;
const int DISTANCE_OFFSET = 7;

// State machine
byte buffer[100];
int bufferIndex = 0;
bool foundHeader = false;
int headerMatchCount = 0;

// Statistics
unsigned long validPackets = 0;
unsigned long invalidPackets = 0;
unsigned long totalBytes = 0;
unsigned long lastStatsTime = 0;
unsigned long startTime = 0;
float lastDistance = 0;
unsigned long lastPacketTime = 0;
unsigned long lastMqttPublishTime = 0;

// Retry timing
unsigned long lastWifiRetryTime = 0;
unsigned long lastMqttRetryTime = 0;
const unsigned long WIFI_RETRY_INTERVAL = 30000;  // Retry WiFi every 30 seconds
const unsigned long MQTT_RETRY_INTERVAL = 5000;   // Retry MQTT every 5 seconds

// Display control
bool showHex = false;  // Set to true to also show hex dump

// Calibration constants (from your calibration table)
// corrected_m = A_CORR * measured_m + B_CORR
const float A_CORR = 1.0002;
const float B_CORR = -0.1792;  // meters (-179.2 mm offset)

// ==================== MQTT & WIFI ====================

WiFiClient espClient;
PubSubClient mqttClient(espClient);

// ==================== SETUP ====================

void setup() {
  Serial.begin(BAUD_RATE);
  delay(500);
  
  Serial.println("\n╔════════════════════════════════════════════╗");
  Serial.println("║  UWB MQTT DISTANCE PUBLISHER              ║");
  Serial.println("╚════════════════════════════════════════════╝");
  Serial.println("Wiring: D6→TX1, D5→RX1, GND→GND, 3V→3V3");
  Serial.println("Decoding AA 25 binary packets...");
  Serial.println("Calibration: corrected = 1.0002*raw - 179.2mm");
  Serial.println("============================================\n");
  
  // Initialize UWB Serial
  uwbSerial.begin(BAUD_RATE);
  
  // Setup WiFi mode first
  Serial.println("Initializing WiFi...");
  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  delay(1000);
  
  // Connect to WiFi - MUST connect before continuing
  Serial.print("Connecting to WiFi SSID: ");
  Serial.println(WIFI_SSID);
  Serial.print("Password length: ");
  Serial.println(strlen(WIFI_PASSWORD));
  Serial.println("Waiting for WiFi connection...\n");
  
  int attemptNumber = 1;
  while (WiFi.status() != WL_CONNECTED) {
    Serial.print("Attempt #");
    Serial.print(attemptNumber);
    Serial.print(": ");
    
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    
    // Wait up to 15 seconds for this attempt
    int waitCount = 0;
    while (WiFi.status() != WL_CONNECTED && waitCount < 30) {
      delay(500);
      Serial.print(".");
      
      // Debug: Show WiFi status every 5 seconds
      if (waitCount % 10 == 9) {
        Serial.print(" [Status:");
        Serial.print(WiFi.status());
        Serial.print("] ");
      }
      
      waitCount++;
    }
    
    if (WiFi.status() == WL_CONNECTED) {
      break;  // Successfully connected!
    } else {
      Serial.println(" Failed!");
      Serial.print("  WiFi Status Code: ");
      Serial.print(WiFi.status());
      Serial.print(" (");
      
      // Decode status
      switch(WiFi.status()) {
        case WL_NO_SHIELD: Serial.print("NO_SHIELD"); break;
        case WL_IDLE_STATUS: Serial.print("IDLE"); break;
        case WL_NO_SSID_AVAIL: Serial.print("SSID NOT FOUND"); break;
        case WL_SCAN_COMPLETED: Serial.print("SCAN_COMPLETED"); break;
        case WL_CONNECT_FAILED: Serial.print("CONNECT FAILED - CHECK PASSWORD"); break;
        case WL_CONNECTION_LOST: Serial.print("CONNECTION_LOST"); break;
        case WL_DISCONNECTED: Serial.print("DISCONNECTED"); break;
        default: Serial.print("UNKNOWN");
      }
      Serial.println(")");
      
      Serial.println("  Retrying in 3 seconds...\n");
      WiFi.disconnect();
      delay(3000);
      attemptNumber++;
      
      // Safety: Prevent infinite loop during debugging
      if (attemptNumber > 10) {
        Serial.println("\n⚠️ 10 attempts failed. Check:");
        Serial.println("  1. SSID is correct and in range");
        Serial.println("  2. Password is correct");
        Serial.println("  3. Router allows 2.4GHz connections");
        Serial.println("  4. WiFi signal strength is adequate");
        Serial.println("\nWill keep trying...\n");
        attemptNumber = 1;  // Reset counter but keep trying
      }
    }
  }
  
  Serial.println("\n\n✓ WiFi Connected!");
  Serial.print("  IP Address: ");
  Serial.println(WiFi.localIP());
  Serial.print("  Signal Strength: ");
  Serial.print(WiFi.RSSI());
  Serial.println(" dBm");
  
  // Setup MQTT
  mqttClient.setServer(MQTT_BROKER, MQTT_PORT);
  
  // Connect to MQTT - keep trying until connected
  Serial.print("\nConnecting to MQTT broker: ");
  Serial.println(MQTT_BROKER);
  
  int mqttAttempt = 1;
  while (!mqttClient.connected()) {
    Serial.print("MQTT Attempt #");
    Serial.print(mqttAttempt);
    Serial.print(": ");
    
    if (mqttClient.connect(MQTT_CLIENT_ID)) {
      Serial.println("✓ Connected!");
      break;
    } else {
      Serial.print("✗ Failed (rc=");
      Serial.print(mqttClient.state());
      Serial.println(")");
      Serial.println("Retrying in 3 seconds...\n");
      delay(3000);
      mqttAttempt++;
    }
  }
  
  Serial.println("============================================");
  Serial.println("Started! Reading UWB data...\n");
  
  startTime = millis();
  lastStatsTime = millis();
  lastPacketTime = millis();
  lastMqttPublishTime = millis();
}

// ==================== MAIN LOOP ====================

void loop() {
  // Check WiFi connection and retry if needed
  if (WiFi.status() != WL_CONNECTED) {
    // Only retry after the interval has passed
    if (millis() - lastWifiRetryTime > WIFI_RETRY_INTERVAL) {
      Serial.println("\n⚠️ WiFi disconnected! Attempting to reconnect...");
      reconnectWiFi();
      lastWifiRetryTime = millis();
    }
  }
  
  // Maintain MQTT connection
  if (WiFi.status() == WL_CONNECTED) {
    if (!mqttClient.connected()) {
      // Only retry after the interval has passed
      if (millis() - lastMqttRetryTime > MQTT_RETRY_INTERVAL) {
        reconnectMQTT();
        lastMqttRetryTime = millis();
      }
    }
    mqttClient.loop();
  }
  
  // Read incoming bytes from UWB
  while (uwbSerial.available() > 0) {
    byte b = uwbSerial.read();
    totalBytes++;
    
    // Optional hex display for debugging
    if (showHex) {
      if (b < 0x10) Serial.print("0");
      Serial.print(b, HEX);
      Serial.print(" ");
      
      static int hexCount = 0;
      hexCount++;
      if (hexCount >= 16) {
        Serial.println();
        hexCount = 0;
      }
    }
    
    // Look for header
    if (!foundHeader) {
      if (b == HEADER[headerMatchCount]) {
        buffer[headerMatchCount] = b;
        headerMatchCount++;
        
        if (headerMatchCount >= HEADER_SIZE) {
          foundHeader = true;
          bufferIndex = HEADER_SIZE;
          headerMatchCount = 0;
        }
      } else {
        headerMatchCount = 0;
      }
    } else {
      // Collecting packet data
      if (bufferIndex < sizeof(buffer)) {
        buffer[bufferIndex++] = b;
        
        // Check if we have enough bytes for distance
        if (bufferIndex >= DISTANCE_OFFSET + 2) {
          // Extract distance (little-endian: low byte first, high byte second)
          // Distance is in MILLIMETERS
          uint16_t distance_mm = buffer[DISTANCE_OFFSET] | (buffer[DISTANCE_OFFSET + 1] << 8);
          float measured_m = distance_mm / 1000.0;  // Convert mm to meters
          
          // Apply calibration correction
          float corrected_m = (A_CORR * measured_m) + B_CORR;
          float corrected_cm = corrected_m * 100.0;
          
          // Validate distance (reasonable range: 100mm to 99m)
          if (distance_mm >= 100 && distance_mm <= 99000) {
            lastDistance = corrected_m;
            lastPacketTime = millis();
            validPackets++;
            
            // Print to Serial Monitor
            Serial.print("📏 Distance: ");
            Serial.print(corrected_m, 3);
            Serial.print(" m  (");
            Serial.print(corrected_cm, 1);
            Serial.print(" cm)");
            
            // Show raw vs corrected
            Serial.print("  [Raw: ");
            Serial.print(measured_m, 3);
            Serial.print("m → Corrected: ");
            Serial.print(corrected_m, 3);
            Serial.print("m]");
            
            // Show packet number
            Serial.print("  #");
            Serial.print(validPackets);
            
            // Publish to MQTT
            bool published = publishDistance(corrected_m, measured_m, distance_mm);
            if (published) {
              Serial.print(" ✓ MQTT");
            }
            
            Serial.println();
            
          } else {
            invalidPackets++;
            if (showHex) {
              Serial.print("⚠️ Invalid distance: ");
              Serial.print(distance_mm);
              Serial.println(" mm");
            }
          }
          
          // Reset for next packet
          foundHeader = false;
          bufferIndex = 0;
          headerMatchCount = 0;
        }
        
        // Safety: reset if buffer gets too full
        if (bufferIndex >= sizeof(buffer) - 5) {
          foundHeader = false;
          bufferIndex = 0;
          headerMatchCount = 0;
        }
      }
    }
  }
  
  // Print statistics every 10 seconds
  if (millis() - lastStatsTime > 10000) {
    printStats();
    publishStatus();
    lastStatsTime = millis();
  }
  
  delay(1);
}

// ==================== MQTT FUNCTIONS ====================

void reconnectWiFi() {
  Serial.print("Reconnecting to WiFi: ");
  Serial.print(WIFI_SSID);
  Serial.print("... ");
  
  WiFi.disconnect();
  delay(100);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  
  // Try for 10 seconds
  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 20) {
    delay(500);
    Serial.print(".");
    attempts++;
  }
  
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println(" ✓ Reconnected!");
    Serial.print("  IP: ");
    Serial.println(WiFi.localIP());
    
    // Reset MQTT retry timer to try immediately
    lastMqttRetryTime = 0;
  } else {
    Serial.println(" ✗ Failed");
  }
}

void reconnectMQTT() {
  // Only try once per call to avoid blocking
  if (!mqttClient.connected()) {
    Serial.print("Connecting to MQTT broker... ");
    
    if (mqttClient.connect(MQTT_CLIENT_ID)) {
      Serial.println("✓ Connected!");
    } else {
      Serial.print("✗ Failed (rc=");
      Serial.print(mqttClient.state());
      Serial.print(") - Will retry in ");
      Serial.print(MQTT_RETRY_INTERVAL / 1000);
      Serial.println(" seconds");
    }
  }
}

bool publishDistance(float corrected_m, float raw_m, uint16_t raw_mm) {
  if (!mqttClient.connected()) {
    return false;
  }
  
  // Build JSON payload
  char payload[200];
  snprintf(payload, sizeof(payload), 
    "{\"distance_m\":%.4f,\"distance_cm\":%.2f,\"raw_m\":%.4f,\"raw_mm\":%d,\"timestamp\":%lu,\"packet\":%lu}",
    corrected_m, corrected_m * 100.0, raw_m, raw_mm, millis(), validPackets);
  
  // Publish
  bool success = mqttClient.publish(MQTT_TOPIC_DISTANCE, payload, false);
  
  if (success) {
    lastMqttPublishTime = millis();
  }
  
  return success;
}

void publishStatus() {
  if (!mqttClient.connected()) {
    return;
  }
  
  unsigned long uptime = (millis() - startTime) / 1000;
  float packetRate = (uptime > 0) ? (float)validPackets / uptime : 0;
  
  char payload[250];
  snprintf(payload, sizeof(payload),
    "{\"valid_packets\":%lu,\"invalid_packets\":%lu,\"packet_rate\":%.2f,\"uptime\":%lu,\"last_distance\":%.3f,\"wifi_rssi\":%d}",
    validPackets, invalidPackets, packetRate, uptime, lastDistance, WiFi.RSSI());
  
  mqttClient.publish(MQTT_TOPIC_STATUS, payload, false);
}

// ==================== STATISTICS ====================

void printStats() {
  unsigned long uptime = (millis() - startTime) / 1000;
  unsigned long timeSinceLast = (millis() - lastPacketTime) / 1000;
  
  Serial.println("\n╔════════════════════════════════════════════╗");
  Serial.println("║         STATISTICS                         ║");
  Serial.println("╠════════════════════════════════════════════╣");
  
  Serial.print("║ Uptime:          ");
  Serial.print(uptime);
  Serial.println(" seconds");
  
  Serial.print("║ Total Bytes:     ");
  Serial.println(totalBytes);
  
  Serial.print("║ Data Rate:       ");
  if (uptime > 0) {
    Serial.print(totalBytes / uptime);
    Serial.println(" bytes/sec");
  } else {
    Serial.println("calculating...");
  }
  
  Serial.println("╠════════════════════════════════════════════╣");
  
  Serial.print("║ Valid Packets:   ");
  Serial.println(validPackets);
  
  Serial.print("║ Invalid Packets: ");
  Serial.println(invalidPackets);
  
  Serial.print("║ Packet Rate:     ");
  if (uptime > 0) {
    float rate = (float)validPackets / uptime;
    Serial.print(rate, 2);
    Serial.println(" pkt/sec");
  } else {
    Serial.println("calculating...");
  }
  
  Serial.println("╠════════════════════════════════════════════╣");
  
  // WiFi Status
  Serial.print("║ WiFi Status:     ");
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("Connected (RSSI: ");
    Serial.print(WiFi.RSSI());
    Serial.println(" dBm)");
  } else {
    Serial.println("Disconnected");
  }
  
  // MQTT Status
  Serial.print("║ MQTT Status:     ");
  if (mqttClient.connected()) {
    Serial.println("Connected ✓");
  } else {
    Serial.println("Disconnected ✗");
  }
  
  Serial.println("╠════════════════════════════════════════════╣");
  
  if (validPackets > 0) {
    Serial.print("║ Last Distance:   ");
    Serial.print(lastDistance, 3);
    Serial.println(" m");
    
    Serial.print("║ Last Update:     ");
    Serial.print(timeSinceLast);
    Serial.println(" sec ago");
    
    if (timeSinceLast > 5) {
      Serial.println("║ ⚠️  No recent data - check UWB modules");
    } else {
      Serial.println("║ ✓ Receiving data normally");
    }
  } else {
    Serial.println("║ ⚠️  No valid packets yet");
    Serial.println("║");
    Serial.println("║ Troubleshooting:");
    Serial.println("║  - Check anchor is powered and ranging");
    Serial.println("║  - Verify modules are within range");
    Serial.println("║  - Confirm wiring: D6→TX1, D5→RX1");
    Serial.println("║  - Check 3.3V power supply");
  }
  
  Serial.println("╚════════════════════════════════════════════╝\n");
}
