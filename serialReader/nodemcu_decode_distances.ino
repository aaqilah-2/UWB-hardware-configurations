/*
 * NodeMCU - UWB Binary Distance Decoder
 * 
 * Decodes binary distance packets from AI-BU04 and prints to Serial Monitor
 * No MQTT - just reads and displays distances
 * 
 * Packet Format:
 * Header: AA 25 01 00 00 00 00 (7 bytes)
 * Distance: 2 bytes (little-endian, in MILLIMETERS)
 * Footer: ~30 bytes + checksum + 55
 */

#include <SoftwareSerial.h>

const long BAUD_RATE = 115200;
SoftwareSerial uwbSerial(D6, D5);  // RX, TX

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

// Display control
bool showHex = false;  // Set to true to also show hex dump

// Calibration constants (from your calibration table)
// corrected_m = A_CORR * measured_m + B_CORR
const float A_CORR = 1.0002;
const float B_CORR = -0.1792;  // meters (-179.2 mm offset)

void setup() {
  Serial.begin(BAUD_RATE);
  delay(500);
  
  Serial.println("\n╔════════════════════════════════════════════╗");
  Serial.println("║  UWB BINARY DISTANCE DECODER              ║");
  Serial.println("╚════════════════════════════════════════════╝");
  Serial.println("Wiring: D6→TX1, D5→RX1, GND→GND, 3V→3V3");
  Serial.println("Decoding AA 25 binary packets...");
  Serial.println("Calibration: corrected = 1.0002*raw - 179.2mm");
  Serial.println("============================================\n");
  
  uwbSerial.begin(BAUD_RATE);
  startTime = millis();
  lastStatsTime = millis();
  lastPacketTime = millis();
}

void loop() {
  // Read incoming bytes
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
          float corrected_mm = corrected_m * 1000.0;
          
          // Validate distance (reasonable range: 100mm to 99m)
          if (distance_mm >= 100 && distance_mm <= 99000) {
            lastDistance = corrected_m;
            lastPacketTime = millis();
            validPackets++;
            
            // Print distance in clear format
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
            Serial.println(validPackets);
            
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
    lastStatsTime = millis();
  }
  
  delay(1);
}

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
  
  if (validPackets > 0) {
    Serial.print("║ Last Distance:   ");
    Serial.print(lastDistance, 2);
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
