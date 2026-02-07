/*
 * NodeMCU - Multi-Anchor UWB Distance Publisher
 * 
 * Connects to UWB TAG and reads distance measurements from MULTIPLE anchors
 * Publishes each anchor's distance to separate MQTT topics
 * 
 * HARDWARE SETUP:
 * - 3 UWB Anchors (stationary on tripods, ~5ft high)
 * - 1 UWB Tag (moving, being tracked)
 * - 1 NodeMCU connected to Tag via serial (D6=RX from Tag TX, D5=TX to Tag RX)
 * 
 * DATA FLOW:
 * Anchors → Tag (measures distances) → NodeMCU (reads serial) → WiFi → MQTT → Computer (triangulation)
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
const char* WIFI_SSID = "Dialog 4G 127";        // CHANGE THIS
const char* WIFI_PASSWORD = "Bb7CF962";         // CHANGE THIS

// MQTT Configuration
const char* MQTT_BROKER = "broker.hivemq.com";  
const int MQTT_PORT = 1883;
const char* MQTT_CLIENT_ID = "uwb_tag_tracker_001";
const char* MQTT_TOPIC_BASE = "sensor/anchor";  // Will publish to sensor/anchor/1/range, sensor/anchor/2/range, etc.

// Serial Configuration
const long BAUD_RATE = 115200;
SoftwareSerial uwbSerial(D6, D5);  // RX, TX (connect D6 to Tag's TX1)

// ==================== PACKET FORMAT SELECTION ====================
// Your TAG might output one of two formats. Select which one:

// FORMAT 1: Simple binary (AA 25 format) - ONE distance per packet
//   - PRO: Simple to parse
//   - CON: No anchor ID! Must ASSUME tag cycles through anchors in order
//   - CON: Unreliable if packets lost or out of order
//   - RISK: You can't verify which anchor each distance is from!

// FORMAT 2: CmdM protocol - MULTIPLE anchor distances per packet
//   - PRO: Contains MASK byte showing which anchors responded
//   - PRO: All anchors in ONE packet with explicit slot IDs (0-7)
//   - PRO: Can handle missing/failed anchors gracefully
//   - RECOMMENDED: This is the better format if your tag supports it!

// HOW TO FIND OUT WHICH FORMAT YOUR TAG USES:
// 1. Upload "packet_format_detector.ino" to NodeMCU
// 2. Watch Serial Monitor for 10-20 seconds
// 3. It will tell you which format and set this flag accordingly

#define USE_SIMPLE_FORMAT 1  // Set to 1 for AA 25 format, 0 for CmdM format

// ⚠️ WARNING FOR SIMPLE FORMAT USERS:
// If using simple format, the code ASSUMES tags cycle through anchors 1→2→3→1→2→3
// This is an EDUCATED GUESS based on typical firmware behavior, but NOT guaranteed!
// For reliable anchor identification, switch to CmdM format if possible.

// ==================== FORMAT 1: SIMPLE BINARY (AA 25) ====================

#if USE_SIMPLE_FORMAT

// With simple format, we'll read distance packets that contain ONE distance
// We'll cycle through and assign to different anchors based on packet sequence
// This assumes TAG cycles through anchors in order

const byte HEADER[] = {0xAA, 0x25, 0x01, 0x00, 0x00, 0x00, 0x00};
const int HEADER_SIZE = 7;
const int DISTANCE_OFFSET = 7;

byte buffer[100];
int bufferIndex = 0;
bool foundHeader = false;
int headerMatchCount = 0;

// Track which anchor we're reading from (cycles 1, 2, 3, 1, 2, 3...)
int currentAnchorSlot = 1;
const int NUM_ANCHORS = 3;

// Store last distance for each anchor
float lastDistances[NUM_ANCHORS + 1] = {0.0};  // Index 1, 2, 3 (skip index 0)
unsigned long lastPacketTime[NUM_ANCHORS + 1] = {0};

#else

// ==================== FORMAT 2: CmdM PROTOCOL ====================

const byte CMDM_HEAD[] = {'C', 'm', 'd', 'M', ':', '4'};
const int CMDM_HEAD_SIZE = 6;
const byte CRLF[] = {'\r', '\n'};

byte cmdmBuffer[512];
int cmdmBufferIndex = 0;
bool inCmdmFrame = false;
int cmdmHeaderMatch = 0;

#endif

// ==================== COMMON ====================

// Calibration constants (from your calibration table)
const float A_CORR = 1.0002;
const float B_CORR = -0.1792;  // meters (-179.2 mm)

// Statistics
unsigned long validPackets = 0;
unsigned long totalBytes = 0;
unsigned long startTime = 0;

// MQTT & WiFi
WiFiClient espClient;
PubSubClient mqttClient(espClient);

unsigned long lastWifiRetryTime = 0;
unsigned long lastMqttRetryTime = 0;
const unsigned long WIFI_RETRY_INTERVAL = 30000;
const unsigned long MQTT_RETRY_INTERVAL = 5000;

// ==================== SETUP ====================

void setup() {
  Serial.begin(BAUD_RATE);
  delay(500);
  
  Serial.println("\n╔════════════════════════════════════════════╗");
  Serial.println("║  MULTI-ANCHOR UWB MQTT PUBLISHER          ║");
  Serial.println("╚════════════════════════════════════════════╝");
  Serial.println("Setup:");
  Serial.println("  - 3 Anchors on tripods (stationary)");
  Serial.println("  - 1 Tag moving on grid (connected here)");
  Serial.println("  - NodeMCU reads Tag's serial output");
  Serial.println("Wiring: D6→Tag TX1, D5→Tag RX1, GND, 3.3V");
  
  #if USE_SIMPLE_FORMAT
  Serial.println("Format: Simple Binary (AA 25)");
  Serial.println("⚠️  WARNING: No anchor IDs in packets!");
  Serial.println("    Assuming tag cycles: 1→2→3→1→2→3...");
  Serial.println("    This may be UNRELIABLE!");
  Serial.println("\n💡 RECOMMENDATION:");
  Serial.println("    1. Flash 'packet_format_detector.ino' first");
  Serial.println("    2. Verify if CmdM format is available");
  Serial.println("    3. If yes, set USE_SIMPLE_FORMAT = 0");
  #else
  Serial.println("Format: CmdM Protocol (multiple anchors)");
  Serial.println("✓ Each packet contains anchor IDs (reliable)");
  #endif
  
  Serial.println("============================================\n");
  
  // Initialize UWB Serial
  uwbSerial.begin(BAUD_RATE);
  
  // Connect to WiFi
  connectWiFi();
  
  // Setup MQTT
  mqttClient.setServer(MQTT_BROKER, MQTT_PORT);
  connectMQTT();
  
  Serial.println("============================================");
  Serial.println("Started! Reading UWB data from TAG...\n");
  
  startTime = millis();
}

// ==================== MAIN LOOP ====================

void loop() {
  // Maintain connections
  maintainConnections();
  
  // Read and process UWB data
  #if USE_SIMPLE_FORMAT
  processSimpleFormat();
  #else
  processCmdMFormat();
  #endif
  
  delay(1);
}

// ==================== FORMAT 1: SIMPLE BINARY PROCESSING ====================

#if USE_SIMPLE_FORMAT

void processSimpleFormat() {
  while (uwbSerial.available() > 0) {
    byte b = uwbSerial.read();
    totalBytes++;
    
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
        
        // Check if we have distance bytes (2 bytes after header)
        if (bufferIndex >= DISTANCE_OFFSET + 2) {
          // Extract distance (little-endian, in millimeters)
          uint16_t distance_mm = buffer[DISTANCE_OFFSET] | (buffer[DISTANCE_OFFSET + 1] << 8);
          float measured_m = distance_mm / 1000.0;
          
          // Apply calibration
          float corrected_m = (A_CORR * measured_m) + B_CORR;
          
          // Validate distance (100mm to 99m)
          if (distance_mm >= 100 && distance_mm <= 99000) {
            validPackets++;
            
            // Assign to current anchor slot
            lastDistances[currentAnchorSlot] = corrected_m;
            lastPacketTime[currentAnchorSlot] = millis();
            
            // Publish to MQTT
            publishAnchorDistance(currentAnchorSlot, corrected_m, measured_m, distance_mm);
            
            // Print to Serial
            Serial.print("📏 Anchor #");
            Serial.print(currentAnchorSlot);
            Serial.print(": ");
            Serial.print(corrected_m, 3);
            Serial.print(" m  (");
            Serial.print(corrected_m * 100.0, 1);
            Serial.print(" cm)");
            Serial.print("  [Raw: ");
            Serial.print(measured_m, 3);
            Serial.print("m]");
            Serial.print("  #");
            Serial.println(validPackets);
            
            // Cycle to next anchor
            currentAnchorSlot++;
            if (currentAnchorSlot > NUM_ANCHORS) {
              currentAnchorSlot = 1;
              Serial.println("--- Cycle complete (all 3 anchors read) ---");
            }
          }
          
          // Reset for next packet
          foundHeader = false;
          bufferIndex = 0;
          headerMatchCount = 0;
        }
        
        // Safety: prevent buffer overflow
        if (bufferIndex >= sizeof(buffer) - 5) {
          foundHeader = false;
          bufferIndex = 0;
          headerMatchCount = 0;
        }
      }
    }
  }
}

#endif

// ==================== FORMAT 2: CmdM PROTOCOL PROCESSING ====================

#if !USE_SIMPLE_FORMAT

void processCmdMFormat() {
  while (uwbSerial.available() > 0) {
    byte b = uwbSerial.read();
    totalBytes++;
    
    // Look for CmdM header
    if (!inCmdmFrame) {
      if (b == CMDM_HEAD[cmdmHeaderMatch]) {
        cmdmBuffer[cmdmHeaderMatch] = b;
        cmdmHeaderMatch++;
        
        if (cmdmHeaderMatch >= CMDM_HEAD_SIZE) {
          inCmdmFrame = true;
          cmdmBufferIndex = CMDM_HEAD_SIZE;
          cmdmHeaderMatch = 0;
        }
      } else {
        cmdmHeaderMatch = 0;
      }
    } else {
      // Collecting frame data
      if (cmdmBufferIndex < sizeof(cmdmBuffer)) {
        cmdmBuffer[cmdmBufferIndex++] = b;
        
        // Check if we have length byte
        if (cmdmBufferIndex == CMDM_HEAD_SIZE + 1) {
          // Length is at index CMDM_HEAD_SIZE
          // Total frame = head(6) + len(1) + payload(len) + check(1) + CRLF(2)
        }
        
        // Check for frame completion (CRLF)
        if (cmdmBufferIndex >= CMDM_HEAD_SIZE + 3 &&
            cmdmBuffer[cmdmBufferIndex - 2] == '\r' &&
            cmdmBuffer[cmdmBufferIndex - 1] == '\n') {
          
          // Frame complete, parse it
          parseCmdMFrame(cmdmBuffer, cmdmBufferIndex);
          
          // Reset for next frame
          inCmdmFrame = false;
          cmdmBufferIndex = 0;
          cmdmHeaderMatch = 0;
        }
        
        // Safety: prevent overflow
        if (cmdmBufferIndex >= sizeof(cmdmBuffer) - 5) {
          inCmdmFrame = false;
          cmdmBufferIndex = 0;
          cmdmHeaderMatch = 0;
        }
      }
    }
  }
}

void parseCmdMFrame(byte* frame, int frameLen) {
  if (frameLen < CMDM_HEAD_SIZE + 1 + 75 + 1 + 2) {
    return;  // Too short
  }
  
  int length = frame[CMDM_HEAD_SIZE];
  byte* payload = frame + CMDM_HEAD_SIZE + 1;
  
  // Parse CmdM structure:
  // timer(4), tagid(2), ancid(2), seq(1), mask(1), raw(32), kal_en(1), kal(32)
  
  if (length < 75) return;
  
  uint8_t seq = payload[8];
  uint8_t mask = payload[9];
  uint8_t kal_en = payload[42];
  
  // Extract distances (in millimeters, little-endian uint32)
  uint32_t raw_mm[8];
  uint32_t kal_mm[8];
  
  for (int i = 0; i < 8; i++) {
    raw_mm[i] = payload[10 + i*4] | (payload[11 + i*4] << 8) | 
                (payload[12 + i*4] << 16) | (payload[13 + i*4] << 24);
    kal_mm[i] = payload[43 + i*4] | (payload[44 + i*4] << 8) | 
                (payload[45 + i*4] << 16) | (payload[46 + i*4] << 24);
  }
  
  // Process each slot (anchor)
  for (int slot = 1; slot <= NUM_ANCHORS; slot++) {
    // Check if this slot is active in mask
    if (mask & (1 << slot)) {
      // Use Kalman filtered value if enabled, otherwise raw
      uint32_t mm = (kal_en == 1) ? kal_mm[slot] : raw_mm[slot];
      
      if (mm >= 100 && mm <= 99000) {  // Valid range
        float measured_m = mm / 1000.0;
        float corrected_m = (A_CORR * measured_m) + B_CORR;
        
        validPackets++;
        
        // Publish to MQTT
        publishAnchorDistance(slot, corrected_m, measured_m, mm);
        
        // Print to Serial
        Serial.print("📏 Anchor #");
        Serial.print(slot);
        Serial.print(": ");
        Serial.print(corrected_m, 3);
        Serial.print(" m");
        Serial.print("  [Mask: 0x");
        Serial.print(mask, HEX);
        Serial.print(", Seq: ");
        Serial.print(seq);
        Serial.println("]");
      }
    }
  }
}

#endif

// ==================== MQTT FUNCTIONS ====================

void publishAnchorDistance(int anchorId, float corrected_m, float raw_m, uint16_t raw_mm) {
  if (!mqttClient.connected()) {
    return;
  }
  
  // Build topic: sensor/anchor/1/range, sensor/anchor/2/range, etc.
  char topic[64];
  snprintf(topic, sizeof(topic), "%s/%d/range", MQTT_TOPIC_BASE, anchorId);
  
  // Build JSON payload
  char payload[256];
  snprintf(payload, sizeof(payload), 
    "{\"anchor_id\":%d,\"distance_m\":%.4f,\"distance_cm\":%.2f,\"raw_m\":%.4f,\"raw_mm\":%d,\"timestamp\":%lu,\"packet\":%lu}",
    anchorId, corrected_m, corrected_m * 100.0, raw_m, raw_mm, millis(), validPackets);
  
  // Publish with QoS 0 (fire and forget) for speed
  bool success = mqttClient.publish(topic, payload, false);
  
  if (!success) {
    Serial.print("⚠️ MQTT publish failed for anchor ");
    Serial.println(anchorId);
  }
}

// ==================== WIFI & MQTT CONNECTION ====================

void connectWiFi() {
  Serial.println("Initializing WiFi...");
  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  delay(1000);
  
  Serial.print("Connecting to: ");
  Serial.println(WIFI_SSID);
  
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  
  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 20) {
    delay(500);
    Serial.print(".");
    attempts++;
  }
  
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("\n✓ WiFi Connected!");
    Serial.print("  IP: ");
    Serial.println(WiFi.localIP());
    Serial.print("  RSSI: ");
    Serial.print(WiFi.RSSI());
    Serial.println(" dBm");
  } else {
    Serial.println("\n✗ WiFi Failed! Check credentials.");
  }
}

void connectMQTT() {
  if (WiFi.status() != WL_CONNECTED) return;
  
  Serial.print("Connecting to MQTT: ");
  Serial.println(MQTT_BROKER);
  
  int attempts = 0;
  while (!mqttClient.connected() && attempts < 5) {
    Serial.print("Attempt ");
    Serial.print(++attempts);
    Serial.print("...");
    
    if (mqttClient.connect(MQTT_CLIENT_ID)) {
      Serial.println(" ✓ Connected!");
    } else {
      Serial.print(" ✗ Failed (rc=");
      Serial.print(mqttClient.state());
      Serial.println(")");
      delay(2000);
    }
  }
}

void maintainConnections() {
  // Check WiFi
  if (WiFi.status() != WL_CONNECTED) {
    if (millis() - lastWifiRetryTime > WIFI_RETRY_INTERVAL) {
      Serial.println("\n⚠️ WiFi disconnected! Reconnecting...");
      connectWiFi();
      lastWifiRetryTime = millis();
    }
  }
  
  // Check MQTT
  if (WiFi.status() == WL_CONNECTED && !mqttClient.connected()) {
    if (millis() - lastMqttRetryTime > MQTT_RETRY_INTERVAL) {
      connectMQTT();
      lastMqttRetryTime = millis();
    }
  }
  
  mqttClient.loop();
}

// ==================== END ====================
