# ML Correction Service Testing Guide

## What We're Testing
Your trained ML model (from `uwb_ml_model_training.ipynb`) with your exact anchor configuration without hardware.

## Architecture
```
Test Publisher → MQTT Broker → ML Correction Service → Results
(simulated data)  (HiveMQ)     (loads your .pkl models)  (position + accuracy)
```

## How to Run

### Step 1: Start ML Correction Service (Terminal 1)
```bash
cd /Users/aaqilahnihad/Desktop/uwb-hardware-config/serialReader
source ../.venv/bin/activate
python ml_correction_service.py
```

**Expected output:**
```
======================================================================
UWB ML ERROR CORRECTION SERVICE
======================================================================
All models loaded successfully
Connected to MQTT broker: broker.hivemq.com
📡 Subscribed to: uwb/anchor/+/range
Waiting for UWB measurements...
```

### Step 2: Run Test Publisher (Terminal 2)
```bash
cd /Users/aaqilahnihad/Desktop/uwb-hardware-config/serialReader
source ../.venv/bin/activate
python test_mqtt_publisher.py
```

**Expected output:**
```
======================================================================
🎯 TEST: Center of workspace
======================================================================
True Position: (1.000, 0.800) meters
  A1 distance: 1.5630 m (156.30 cm)
  A2 distance: 1.7507 m (175.07 cm)
  A3 distance: 1.5483 m (154.83 cm)

📊 RESULTS:
----------------------------------------------------------------------
📍 Triangulation (Baseline):
   Position:     (1.015, 0.785) m
   Error:        (1.50, -1.50) cm
   Magnitude:    2.12 cm

🤖 ML Corrected:
   Position:     (1.003, 0.798) m
   Error:        (0.30, -0.20) cm
   Magnitude:    0.36 cm
   Correction:   2.05 cm applied

📈 ML Improvement:
   ✅ Error reduced by 1.76 cm (83.0%)
   🌟 Excellent: < 5cm error!
```

## What Gets Tested

The test publisher simulates **10 positions** across your workspace:
1. Near A3 (bottom-left)
2. Center of workspace
3. Upper-right area
4. Very close to A3
5. Near A1 (right side)
6. Near A2 (top-left)
7. Bottom-center
8. Right-center
9. Top-center
10. Middle region

For each position:
- ✅ Calculates true distances to all 3 anchors
- ✅ Publishes via MQTT (same format as real hardware)
- ✅ ML service triangulates position (baseline)
- ✅ ML service applies trained model correction
- ✅ Compares corrected vs true position
- ✅ Shows improvement percentage

## Success Criteria

### 🌟 Excellent (Production Ready)
- ML corrected error < 5 cm
- ML improves upon triangulation
- Consistent across all test positions

### ✅ Good (Acceptable)
- ML corrected error < 10 cm
- ML improves triangulation by > 30%

### ⚠️ Needs Work
- ML corrected error > 15 cm
- ML doesn't improve triangulation
- High variance across positions

## Troubleshooting

### "Error loading models"
```bash
# Check if .pkl files exist
ls -la /Users/aaqilahnihad/Desktop/uwb-hardware-config/production_models/
```

### "Timeout waiting for results"
- Ensure `ml_correction_service.py` is running in Terminal 1
- Check both terminals are connected to same MQTT broker
- Verify internet connection (uses HiveMQ cloud broker)

### High Errors
- Verify anchor positions match your physical setup
- Check if you need more calibration data
- Review anchor configuration in both scripts

## Next Steps After Testing

If tests pass:
1. Models are working correctly
2. Ready to connect real UWB hardware
3. Can integrate with dashboard

If tests fail:
1. Collect more calibration data
2. Verify anchor positions are accurate
3. Check training data quality
4. Re-train models with more samples

## Files Created

- `ml_correction_service.py` - Main correction service (already existed)
- `test_mqtt_publisher.py` - Test data publisher (NEW)
- `TEST_GUIDE.md` - This file (NEW)

## MQTT Topics Used

**Published by test_mqtt_publisher.py:**
- `uwb/anchor/1/range` - A1 distance
- `uwb/anchor/2/range` - A2 distance  
- `uwb/anchor/3/range` - A3 distance

**Published by ml_correction_service.py:**
- `uwb/position/triangulated` - Baseline (no ML)
- `uwb/position/ml_corrected` - ML corrected

**Architecture:**
```
test_mqtt_publisher.py:
  - Simulates known tag positions
  - Calculates true distances
  - Publishes to uwb/anchor/+/range

ml_correction_service.py:
  - Subscribes to uwb/anchor/+/range
  - Loads your trained .pkl models
  - Triangulates position (baseline)
  - Applies ML correction
  - Publishes both results

test_mqtt_publisher.py:
  - Subscribes to results
  - Compares with true position
  - Shows accuracy metrics
```

This tests your **EXACT production pipeline** without needing UWB hardware!
