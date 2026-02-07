"""
UWB ML Error Correction Service
================================
Real-time positioning correction using trained Ridge Regression models.

Subscribes to: uwb/anchor/+/range
Publishes to:
  - uwb/position/triangulated (baseline, no ML)
  - uwb/position/ml_corrected (ML-corrected)

Author: UWB Positioning System
Date: February 2026
"""

import paho.mqtt.client as mqtt
import json
import numpy as np
import pandas as pd
import joblib
import os
import time
from datetime import datetime

# ============================================================================
# CONFIGURATION
# ============================================================================

# MQTT Broker Configuration
MQTT_BROKER = "broker.hivemq.com"
MQTT_PORT = 1883
MQTT_KEEPALIVE = 60

# Topics
TOPIC_ANCHOR_RANGES = "sensor/anchor/+/range"
TOPIC_TRIANGULATED = "uwb/position/triangulated"
TOPIC_ML_CORRECTED = "uwb/position/ml_corrected"

# Anchor Positions (MUST MATCH TRAINING SETUP)
ANCHOR_POSITIONS = {
    1: {'x': 200, 'y': 100, 'z': 154.8},  # A1: 2m X, 1m Y, 1.548m Z
    2: {'x': 0, 'y': 160, 'z': 154.8},    # A2: 0m X, 1.6m Y, 1.548m Z
    3: {'x': 0, 'y': 0, 'z': 154.8}       # A3: Origin, 1.548m Z
}

# Model paths
MODEL_DIR = '../production_models'
MODEL_PATHS = {
    'ridge_x': os.path.join(MODEL_DIR, 'ridge_model_x.pkl'),
    'ridge_y': os.path.join(MODEL_DIR, 'ridge_model_y.pkl'),
    'poly': os.path.join(MODEL_DIR, 'poly_transformer.pkl'),
    'scaler': os.path.join(MODEL_DIR, 'scaler.pkl')
}

# ============================================================================
# LOAD ML MODELS
# ============================================================================

print("="*70)
print("UWB ML ERROR CORRECTION SERVICE")
print("="*70)
print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
print(f"\nLoading ML models from: {os.path.abspath(MODEL_DIR)}")

try:
    ridge_model_x = joblib.load(MODEL_PATHS['ridge_x'])
    ridge_model_y = joblib.load(MODEL_PATHS['ridge_y'])
    poly_transformer = joblib.load(MODEL_PATHS['poly'])
    scaler = joblib.load(MODEL_PATHS['scaler'])
    print("✅ All models loaded successfully")
except Exception as e:
    print(f"❌ Error loading models: {e}")
    print("Please ensure models are exported from notebook first!")
    exit(1)

# ============================================================================
# TRIANGULATION FUNCTION
# ============================================================================

def triangulate(ranges):
    """
    Triangulate position from 3 anchor distances using trilateration.
    
    Args:
        ranges: dict {1: dist_a1, 2: dist_a2, 3: dist_a3} in cm
    
    Returns:
        (x, y) position in cm, or (None, None) if calculation fails
    """
    try:
        # Extract positions and ranges
        x1, y1 = ANCHOR_POSITIONS[1]['x'], ANCHOR_POSITIONS[1]['y']
        x2, y2 = ANCHOR_POSITIONS[2]['x'], ANCHOR_POSITIONS[2]['y']
        x3, y3 = ANCHOR_POSITIONS[3]['x'], ANCHOR_POSITIONS[3]['y']
        
        r1, r2, r3 = ranges[1], ranges[2], ranges[3]
        
        # Account for height difference (tag at 2.5cm, anchors at 250cm)
        height_diff = ANCHOR_POSITIONS[1]['z'] - 2.5
        
        # Adjust ranges to 2D distances (Pythagorean theorem)
        r1_2d = np.sqrt(max(0, r1**2 - height_diff**2))
        r2_2d = np.sqrt(max(0, r2**2 - height_diff**2))
        r3_2d = np.sqrt(max(0, r3**2 - height_diff**2))
        
        # Trilateration math
        A = 2 * (x2 - x1)
        B = 2 * (y2 - y1)
        C = r1_2d**2 - r2_2d**2 - x1**2 + x2**2 - y1**2 + y2**2
        
        D = 2 * (x3 - x2)
        E = 2 * (y3 - y2)
        F = r2_2d**2 - r3_2d**2 - x2**2 + x3**2 - y2**2 + y3**2
        
        # Solve system of equations
        denom = A * E - B * D
        if abs(denom) < 1e-6:
            return None, None
        
        x = (C * E - F * B) / denom
        y = (C * D - A * F) / (-denom)
        
        return x, y
    
    except Exception as e:
        print(f"❌ Triangulation error: {e}")
        return None, None

# ============================================================================
# FEATURE ENGINEERING
# ============================================================================

def create_extended_features(ranges, x_tri, y_tri):
    """
    Create extended features for ML model.
    CRITICAL: Must match notebook feature engineering exactly!
    
    Args:
        ranges: dict {1: r1, 2: r2, 3: r3} in cm
        x_tri: triangulated X in cm
        y_tri: triangulated Y in cm
    
    Returns:
        pandas DataFrame with 13 features (preserves column names from training)
    """
    import pandas as pd
    
    r1, r2, r3 = ranges[1], ranges[2], ranges[3]
    range_vals = np.array([r1, r2, r3])
    
    # Create features with EXACT column names from training notebook
    features = {
        # Base features (5)
        'Range A1 (cm)': r1,
        'Range A2 (cm)': r2,
        'Range A3 (cm)': r3,
        'Calculated X (cm)': x_tri,
        'Calculated Y (cm)': y_tri,
        
        # Geometric features (8) - exact names from notebook
        'Range_Variance': np.var(range_vals),
        'Range_Std': np.std(range_vals),
        'Range_Mean': np.mean(range_vals),
        'Range_Ratio': np.clip(np.max(range_vals) / (np.min(range_vals) + 1.0), 1.0, 10.0),
        'Range_Consistency': (abs(r1 - r2) + abs(r1 - r3) + abs(r2 - r3)) / 3,
        'Calc_X_Squared': x_tri ** 2,
        'Calc_Y_Squared': y_tri ** 2,
        'Distance_from_Center': np.sqrt((x_tri - 100)**2 + (y_tri - 100)**2)
    }
    
    return pd.DataFrame([features])

# ============================================================================
# ML CORRECTION
# ============================================================================

def apply_ml_correction(ranges, x_tri, y_tri):
    """
    Apply ML error correction to triangulated position.
    
    Args:
        ranges: dict {1: dist_a1, 2: dist_a2, 3: dist_a3} in cm
        x_tri: triangulated X in cm
        y_tri: triangulated Y in cm
    
    Returns:
        (x_corrected, y_corrected, correction_magnitude) in cm
    """
    try:
        # 1. Create 13 extended features (returns DataFrame)
        features_extended = create_extended_features(ranges, x_tri, y_tri)
        
        # 2. Polynomial expansion (13 → 104 features)
        # Returns numpy array but we need to preserve column names
        features_poly_array = poly_transformer.transform(features_extended)
        
        # Get polynomial feature names
        poly_feature_names = poly_transformer.get_feature_names_out(features_extended.columns)
        
        # Convert back to DataFrame with proper column names
        features_poly_df = pd.DataFrame(features_poly_array, columns=poly_feature_names)
        
        # 3. Scale features (StandardScaler expects DataFrame with column names)
        features_scaled_array = scaler.transform(features_poly_df)
        
        # Convert to numpy array for Ridge prediction
        features_final = features_scaled_array
        
        # 4. Predict errors (triangulated - actual)
        error_x = ridge_model_x.predict(features_final)[0]
        error_y = ridge_model_y.predict(features_final)[0]
        
        # 5. Apply corrections (SUBTRACT the predicted error)
        # Model predicts: Error = Triangulated - Actual
        # Therefore: Actual = Triangulated - Error
        x_corrected = x_tri - error_x
        y_corrected = y_tri - error_y
        
        # 6. Calculate correction magnitude
        correction_mag = np.sqrt(error_x**2 + error_y**2)
        
        return x_corrected, y_corrected, correction_mag
    
    except Exception as e:
        print(f"❌ ML correction error: {e}")
        import traceback
        traceback.print_exc()
        return x_tri, y_tri, 0.0  # Fallback to triangulation

# ============================================================================
# MQTT HANDLING
# ============================================================================

# Global state to collect ranges from 3 anchors
collected_ranges = {}
last_update_time = time.time()

def on_connect(client, userdata, flags, rc):
    """Callback when connected to MQTT broker"""
    if rc == 0:
        print(f"✅ Connected to MQTT broker: {MQTT_BROKER}")
        client.subscribe(TOPIC_ANCHOR_RANGES)
        print(f"📡 Subscribed to: {TOPIC_ANCHOR_RANGES}")
    else:
        print(f"❌ Connection failed with code {rc}")

def on_message(client, userdata, msg):
    """Callback when MQTT message received"""
    global collected_ranges, last_update_time
    
    try:
        # Parse message
        data = json.loads(msg.payload.decode())
        
        # Validate data format (support both 'distance' and 'distance_m')
        if 'anchor_id' not in data:
            print(f"⚠️ Invalid message format: {data}")
            return
        
        # Handle both distance formats
        if 'distance_m' in data:
            distance_m = float(data['distance_m'])
        elif 'distance' in data:
            distance_m = float(data['distance'])
        else:
            print(f"⚠️ No distance field in message: {data}")
            return
        
        anchor_id = int(data['anchor_id'])
        distance_cm = distance_m * 100  # Convert to cm
        
        # Collect range measurement
        collected_ranges[anchor_id] = distance_cm
        
        # When all 3 anchors received, process position
        if len(collected_ranges) == 3:
            timestamp = data.get('timestamp', int(time.time() * 1000))
            
            # 1. Triangulate (baseline)
            x_tri, y_tri = triangulate(collected_ranges)
            
            if x_tri is None or y_tri is None:
                print("⚠️ Triangulation failed, skipping...")
                collected_ranges.clear()
                return
            
            # 2. Apply ML correction
            x_ml, y_ml, correction_mag = apply_ml_correction(
                collected_ranges, x_tri, y_tri
            )
            
            # 3. Publish baseline (triangulated)
            baseline_msg = {
                'x': round(x_tri, 2),
                'y': round(y_tri, 2),
                'timestamp': timestamp,
                'method': 'triangulation'
            }
            result1 = client.publish(TOPIC_TRIANGULATED, json.dumps(baseline_msg), qos=1)
            print(f"  ✉️  Pub Tri: {TOPIC_TRIANGULATED} → rc={result1.rc}")
            
            # 4. Publish ML-corrected
            corrected_msg = {
                'x': round(x_ml, 2),
                'y': round(y_ml, 2),
                'correction_x': round(x_ml - x_tri, 2),
                'correction_y': round(y_ml - y_tri, 2),
                'correction_magnitude': round(correction_mag, 2),
                'timestamp': timestamp,
                'method': 'ml_corrected'
            }
            result2 = client.publish(TOPIC_ML_CORRECTED, json.dumps(corrected_msg), qos=1)
            print(f"  ✉️  Pub ML: {TOPIC_ML_CORRECTED} → rc={result2.rc}")
            
            # 5. Log to console
            current_time = time.time()
            latency_ms = (current_time - last_update_time) * 1000
            last_update_time = current_time
            
            print(f"📍 Tri: ({x_tri:6.1f}, {y_tri:6.1f}) → ML: ({x_ml:6.1f}, {y_ml:6.1f}) | "
                  f"Δ={correction_mag:5.2f}cm | {latency_ms:.0f}ms")
            
            # 6. Warn if large correction (possible issue)
            if correction_mag > 30:
                print(f"⚠️ Large correction detected: {correction_mag:.1f}cm - check anchor positions!")
            
            # Clear for next cycle
            collected_ranges.clear()
    
    except json.JSONDecodeError:
        print(f"❌ Invalid JSON: {msg.payload}")
    except Exception as e:
        print(f"❌ Error processing message: {e}")

def on_disconnect(client, userdata, rc):
    """Callback when disconnected from MQTT broker"""
    if rc != 0:
        print(f"⚠️ Unexpected disconnect. Reconnecting...")

# ============================================================================
# MAIN EXECUTION
# ============================================================================

def main():
    """Main execution loop"""
    print(f"\n{'='*70}")
    print("CONFIGURATION")
    print(f"{'='*70}")
    print(f"MQTT Broker: {MQTT_BROKER}:{MQTT_PORT}")
    print(f"Subscribe:   {TOPIC_ANCHOR_RANGES}")
    print(f"Publish:     {TOPIC_TRIANGULATED}")
    print(f"             {TOPIC_ML_CORRECTED}")
    print(f"\nAnchor Positions:")
    for aid, pos in ANCHOR_POSITIONS.items():
        print(f"  A{aid}: ({pos['x']:3.0f}, {pos['y']:3.0f}, {pos['z']:3.0f}) cm")
    
    print(f"\n{'='*70}")
    print("STARTING ML CORRECTION SERVICE")
    print(f"{'='*70}")
    print("Waiting for UWB measurements...\n")
    
    # Setup MQTT client
    client = mqtt.Client()
    client.on_connect = on_connect
    client.on_message = on_message
    client.on_disconnect = on_disconnect
    
    # Connect and start loop
    try:
        client.connect(MQTT_BROKER, MQTT_PORT, MQTT_KEEPALIVE)
        client.loop_forever()
    except KeyboardInterrupt:
        print("\n\n🛑 Service stopped by user")
        client.disconnect()
    except Exception as e:
        print(f"\n❌ Error: {e}")
        client.disconnect()

if __name__ == "__main__":
    main()
