"""
Test MQTT Publisher for ML Correction Service
==============================================
Publishes simulated UWB distances to test the ML correction pipeline.

Usage:
    python test_mqtt_publisher.py

Features:
    - Simulates known tag positions
    - Calculates true distances to anchors
    - Publishes via MQTT (same format as hardware)
    - Compares ML-corrected vs true position

Author: UWB Testing Framework
Date: February 2026
"""

import paho.mqtt.client as mqtt
import json
import numpy as np
import time
from datetime import datetime

# ============================================================================
# CONFIGURATION
# ============================================================================

MQTT_BROKER = "broker.hivemq.com"
MQTT_PORT = 1883

# Topics
TOPIC_ANCHOR_RANGES = "uwb/anchor/{}/range"
TOPIC_TRIANGULATED = "uwb/position/triangulated"
TOPIC_ML_CORRECTED = "uwb/position/ml_corrected"

# Anchor Positions (MUST MATCH ml_correction_service.py)
ANCHORS = {
    1: np.array([2.0, 1.0, 1.548]),    # meters
    2: np.array([0.0, 1.6, 1.548]),
    3: np.array([0.0, 0.0, 1.548])
}

TAG_HEIGHT = 0.025  # 2.5 cm above floor

# Test positions (X, Y in meters, Z = 0.025m)
TEST_POSITIONS = [
    (0.5, 0.5, "Near A3 (bottom-left)"),
    (1.0, 0.8, "Center of workspace"),
    (1.5, 1.2, "Upper-right area"),
    (0.3, 0.3, "Very close to A3"),
    (1.8, 0.9, "Near A1 (right side)"),
    (0.2, 1.4, "Near A2 (top-left)"),
    (1.0, 0.3, "Bottom-center"),
    (1.6, 0.5, "Right-center"),
    (0.8, 1.3, "Top-center"),
    (1.2, 0.6, "Middle region")
]

# ============================================================================
# DISTANCE CALCULATION
# ============================================================================

def calculate_distance(tag_pos, anchor_pos, add_noise=True):
    """
    Calculate 3D Euclidean distance from tag to anchor with realistic UWB noise.
    
    Args:
        tag_pos: (x, y) in meters
        anchor_pos: numpy array [x, y, z] in meters
        add_noise: Whether to add realistic measurement noise
    
    Returns:
        distance in meters (with noise if enabled)
    """
    tag_3d = np.array([tag_pos[0], tag_pos[1], TAG_HEIGHT])
    true_distance = np.linalg.norm(tag_3d - anchor_pos)
    
    if add_noise:
        # Realistic UWB measurement noise characteristics:
        # - Base noise: ±2-5 cm (Gaussian)
        # - Distance-dependent error: ~1-2% of distance
        # - Occasional outliers from multipath/NLOS
        
        base_noise_cm = np.random.normal(0, 3.0)  # ±3cm std dev
        distance_dependent_error = true_distance * 0.015  # 1.5% of distance
        distance_noise_cm = np.random.normal(0, distance_dependent_error * 100)
        
        # 10% chance of multipath outlier (additional ±5-15cm)
        if np.random.random() < 0.1:
            outlier_noise_cm = np.random.uniform(5, 15) * np.random.choice([-1, 1])
        else:
            outlier_noise_cm = 0
        
        total_noise_cm = base_noise_cm + distance_noise_cm + outlier_noise_cm
        noisy_distance = true_distance + (total_noise_cm / 100)  # cm to meters
        
        # Ensure distance is positive
        return max(0.01, noisy_distance)
    
    return true_distance

# ============================================================================
# MQTT CLIENT SETUP
# ============================================================================

# Global variables to store results
received_triangulated = None
received_ml_corrected = None
results_ready = False

def on_connect(client, userdata, flags, rc):
    """Callback when connected to MQTT broker"""
    if rc == 0:
        print(f"✅ Connected to broker: {MQTT_BROKER}")
        # Subscribe to result topics
        client.subscribe(TOPIC_TRIANGULATED)
        client.subscribe(TOPIC_ML_CORRECTED)
        print(f"📡 Subscribed to result topics")
    else:
        print(f"❌ Connection failed with code {rc}")

def on_message(client, userdata, msg):
    """Callback when MQTT message received"""
    global received_triangulated, received_ml_corrected, results_ready
    
    try:
        data = json.loads(msg.payload.decode())
        
        if msg.topic == TOPIC_TRIANGULATED:
            received_triangulated = data
        elif msg.topic == TOPIC_ML_CORRECTED:
            received_ml_corrected = data
            results_ready = True  # Both results received
    
    except json.JSONDecodeError:
        print(f"❌ Invalid JSON from {msg.topic}")

# ============================================================================
# TEST EXECUTION
# ============================================================================

def publish_test_position(client, true_x, true_y, description, add_noise=True):
    """
    Publish simulated distances for a known tag position.
    
    Args:
        client: MQTT client
        true_x, true_y: True tag position in meters
        description: Human-readable description
        add_noise: Whether to add realistic UWB measurement noise
    """
    global received_triangulated, received_ml_corrected, results_ready
    
    noise_label = " (with realistic noise)" if add_noise else " (perfect distances)"
    print(f"\n{'='*70}")
    print(f"🎯 TEST: {description}{noise_label}")
    print(f"{'='*70}")
    print(f"True Position: ({true_x:.3f}, {true_y:.3f}) meters")
    
    # Calculate true distances to each anchor
    distances = {}
    for anchor_id, anchor_pos in ANCHORS.items():
        dist = calculate_distance((true_x, true_y), anchor_pos, add_noise=add_noise)
        distances[anchor_id] = dist
        noise_indicator = "📡" if add_noise else "📏"
        print(f"  {noise_indicator} A{anchor_id} distance: {dist:.4f} m ({dist*100:.2f} cm)")
    
    # Reset result flags
    results_ready = False
    received_triangulated = None
    received_ml_corrected = None
    
    # Publish distances to MQTT (one per anchor)
    timestamp = int(time.time() * 1000)
    for anchor_id, distance in distances.items():
        message = {
            "anchor_id": anchor_id,
            "distance": distance,  # in meters
            "timestamp": timestamp
        }
        topic = TOPIC_ANCHOR_RANGES.format(anchor_id)
        client.publish(topic, json.dumps(message))
    
    # Wait for ML service to process and publish results
    print("\n⏳ Waiting for ML correction service...")
    timeout = 5  # seconds
    start_time = time.time()
    
    while not results_ready and (time.time() - start_time < timeout):
        time.sleep(0.1)  # Let MQTT client process messages
    
    if not results_ready:
        print("❌ Timeout waiting for results. Is ml_correction_service.py running?")
        return
    
    # Display results
    print("\n📊 RESULTS:")
    print("-" * 70)
    
    # Triangulated (baseline)
    if received_triangulated:
        tri_x = received_triangulated['x'] / 100  # cm to meters
        tri_y = received_triangulated['y'] / 100
        tri_error_x = tri_x - true_x
        tri_error_y = tri_y - true_y
        tri_error_mag = np.sqrt(tri_error_x**2 + tri_error_y**2) * 100  # cm
        
        print(f"\n📍 Triangulation (Baseline):")
        print(f"   Position:     ({tri_x:.3f}, {tri_y:.3f}) m")
        print(f"   Error:        ({tri_error_x*100:.2f}, {tri_error_y*100:.2f}) cm")
        print(f"   Magnitude:    {tri_error_mag:.2f} cm")
    
    # ML Corrected
    if received_ml_corrected:
        ml_x = received_ml_corrected['x'] / 100  # cm to meters
        ml_y = received_ml_corrected['y'] / 100
        ml_error_x = ml_x - true_x
        ml_error_y = ml_y - true_y
        ml_error_mag = np.sqrt(ml_error_x**2 + ml_error_y**2) * 100  # cm
        
        correction_mag = received_ml_corrected.get('correction_magnitude', 0)
        
        print(f"\n🤖 ML Corrected:")
        print(f"   Position:     ({ml_x:.3f}, {ml_y:.3f}) m")
        print(f"   Error:        ({ml_error_x*100:.2f}, {ml_error_y*100:.2f}) cm")
        print(f"   Magnitude:    {ml_error_mag:.2f} cm")
        print(f"   Correction:   {correction_mag:.2f} cm applied")
    
    # Compare improvement
    if received_triangulated and received_ml_corrected:
        improvement = tri_error_mag - ml_error_mag
        improvement_pct = (improvement / tri_error_mag * 100) if tri_error_mag > 0 else 0
        
        print(f"\n📈 ML Improvement:")
        if improvement > 0:
            print(f"   ✅ Error reduced by {improvement:.2f} cm ({improvement_pct:.1f}%)")
        elif improvement < 0:
            print(f"   ⚠️  Error increased by {abs(improvement):.2f} cm")
        else:
            print(f"   ➖ No change")
        
        # Verdict
        if ml_error_mag < 5:
            print(f"   🌟 Excellent: < 5cm error!")
        elif ml_error_mag < 10:
            print(f"   ✅ Good: < 10cm error")
        elif ml_error_mag < 15:
            print(f"   ⚠️  Moderate: < 15cm error")
        else:
            print(f"   ❌ High error: > 15cm")

# ============================================================================
# MAIN
# ============================================================================

def main():
    """Main execution"""
    print("="*70)
    print("UWB ML CORRECTION SERVICE - TEST PUBLISHER")
    print("="*70)
    print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"\nMQTT Broker: {MQTT_BROKER}:{MQTT_PORT}")
    print(f"Publishing to: {TOPIC_ANCHOR_RANGES}")
    print(f"Listening to: {TOPIC_TRIANGULATED}, {TOPIC_ML_CORRECTED}")
    
    print(f"\n📍 Anchor Configuration:")
    for aid, pos in ANCHORS.items():
        print(f"   A{aid}: ({pos[0]:.3f}, {pos[1]:.3f}, {pos[2]:.3f}) m")
    
    print(f"\n🏷️  Tag Height: {TAG_HEIGHT*100:.1f} cm")
    print(f"\n📋 Running {len(TEST_POSITIONS)} test positions WITH REALISTIC NOISE")
    print(f"    (UWB measurement noise: ±3cm base + 1.5% distance-dependent + 10% multipath outliers)")
    
    # Setup MQTT client
    client = mqtt.Client()
    client.on_connect = on_connect
    client.on_message = on_message
    
    try:
        print(f"\n⏳ Connecting to MQTT broker...")
        client.connect(MQTT_BROKER, MQTT_PORT, 60)
        client.loop_start()
        
        # Wait for connection
        time.sleep(2)
        
        # Test each position with realistic noise
        print(f"\n{'='*70}")
        print("TESTING WITH REALISTIC UWB NOISE (like real hardware)")
        print(f"{'='*70}")
        for x, y, desc in TEST_POSITIONS:
            publish_test_position(client, x, y, desc, add_noise=True)
            time.sleep(1)  # Pause between tests
        
        # Summary
        print(f"\n{'='*70}")
        print(f"✅ All tests completed!")
        print(f"{'='*70}")
        print("\n💡 Next Steps:")
        print("   1. Review the error magnitudes above")
        print("   2. Check if ML correction reduces errors")
        print("   3. If errors are high, collect more calibration data")
        print("   4. Verify anchor positions are accurate")
        
        # Keep running briefly to catch any delayed messages
        time.sleep(2)
        
    except KeyboardInterrupt:
        print("\n🛑 Test stopped by user")
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        client.loop_stop()
        client.disconnect()
        print("\n👋 Test publisher disconnected")

if __name__ == "__main__":
    main()
