import serial
import struct
import time
import json
from collections import deque
import paho.mqtt.client as mqtt

# -------------------- CONFIG --------------------
PORT = "/dev/tty.usbmodem1101"
BAUD = 115200

# MQTT Configuration
MQTT_BROKER = "broker.hivemq.com"
MQTT_PORT = 1883
MQTT_TOPIC_BASE = "sensor/anchor"  # Topics will be: sensor/anchor/1/range, sensor/anchor/2/range, etc.

HEAD = b"CmdM:4"
CRLF = b"\r\n"

# Your calibration (from your table):
# corrected_m ≈ 1.0002 * measured_m - 0.1592
A_CORR = 1.0002
B_CORR = -0.1792  # meters

# If you know your distance always appears in a specific slot, set it here (0-7).
# If None, we use the first valid slot found from Mask.
FORCE_SLOT = None  # e.g. 1

# Tag filtering:
TARGET_TAG_ID = None  # e.g. 0x0002

# Averaging: number of measurements to average
N_SAMPLES = 1

# Max time allowed to collect N samples (seconds)
COLLECT_TIMEOUT_S = 1.0

# Optional: Reject obvious outliers before averaging (in meters)
MAX_JUMP_M = 0.50  # set None to disable


# -------------------- FRAME EXTRACTION --------------------
def extract_frames(buf: bytearray):
    """
    Extract complete CmdM frames:
    head(6) + len(1) + payload(len) + check(1) + CRLF(2)
    """
    while True:
        idx = buf.find(HEAD)
        if idx == -1:
            if len(buf) > 8192:
                del buf[:-1024]
            return

        if idx > 0:
            del buf[:idx]

        if len(buf) < 7:
            return

        ln = buf[6]
        total = 6 + 1 + ln + 1 + 2  # head+len+payload+check+crlf

        if len(buf) < total:
            return

        frame = bytes(buf[:total])
        del buf[:total]

        if frame.endswith(CRLF):
            yield frame


# -------------------- PARSING --------------------
def parse_measurement(frame: bytes):
    """
    Parses one CmdM frame and returns a list of all valid measurements:
      [(tagid, seq, slot_index, measured_m, corrected_m, mask, kal_en, ancid), ...]
    """
    ln = frame[6]
    payload = frame[7:7 + ln]

    # Need at least timer(4)+tagid(2)+ancid(2)+seq(1)+mask(1)+raw(32) = 44 bytes
    if len(payload) < 44:
        return []

    tagid = struct.unpack_from("<H", payload, 4)[0]
    ancid = struct.unpack_from("<H", payload, 2)[0]  # Anchor ID
    seq = payload[8]
    mask = payload[9]

    raw_mm = list(struct.unpack_from("<8I", payload, 10))

    # Kalman enable offset varies by firmware; probe a few plausible offsets.
    kal_candidates = []
    for kal_en_off in (42, 43, 44, 45, 46):
        kal_arr_off = kal_en_off + 1
        if len(payload) >= kal_arr_off + 32:
            kal_en = payload[kal_en_off]
            kal_mm = list(struct.unpack_from("<8I", payload, kal_arr_off))
            kal_candidates.append((kal_en, kal_mm))

    if kal_candidates:
        # Prefer kal_en == 1 if present, else first candidate
        kal_en, kal_mm = next((c for c in kal_candidates if c[0] == 1), kal_candidates[0])
    else:
        kal_en, kal_mm = 0, [0] * 8

    # Choose slots
    if FORCE_SLOT is not None:
        slots = [FORCE_SLOT]
    else:
        slots = [i for i in range(8) if (mask & (1 << i))]

    # Return ALL valid measurements, not just the first one
    results = []
    for i in slots:
        mm = kal_mm[i] if kal_en == 1 else raw_mm[i]
        if mm > 0:
            measured_m = mm / 1000.0
            corrected_m = (A_CORR * measured_m) + B_CORR
            results.append((tagid, seq, i, measured_m, corrected_m, mask, kal_en, ancid))

    return results


# -------------------- AVERAGING LOGIC --------------------
class SampleAverager:
    def __init__(self, n_samples: int, timeout_s: float):
        self.n_samples = n_samples
        self.timeout_s = timeout_s
        self.samples = deque(maxlen=n_samples)
        self.window_start = None
        self.last_value = None

    def reset(self):
        self.samples.clear()
        self.window_start = None

    def add(self, value_m: float) -> bool:
        now = time.time()

        # Start / timeout handling
        if self.window_start is None:
            self.window_start = now
        elif (now - self.window_start) > self.timeout_s:
            # Too slow to collect samples -> start fresh
            self.reset()
            self.window_start = now

        # Optional outlier rejection
        if MAX_JUMP_M is not None and self.last_value is not None:
            if abs(value_m - self.last_value) > MAX_JUMP_M:
                # ignore this spike
                return False

        self.samples.append(value_m)
        self.last_value = value_m

        return len(self.samples) == self.n_samples

    def average(self) -> float:
        return sum(self.samples) / len(self.samples)


# -------------------- MQTT CALLBACKS --------------------
def on_connect(client, userdata, flags, rc):
    """Called when the client connects to the broker."""
    if rc == 0:
        print(f"✓ Connected to MQTT broker")
        print(f"   Host: {MQTT_BROKER}")
        print(f"   Port: {MQTT_PORT}")
    else:
        print(f"✗ Failed to connect. Return code: {rc}")


def on_disconnect(client, userdata, rc):
    """Called when the client disconnects from the broker."""
    if rc != 0:
        print(f"Unexpected disconnection. Return code: {rc}")


def on_publish(client, userdata, mid):
    """Called when a message is published."""
    pass  # Silent on success


# -------------------- MAIN --------------------
def main():
    # Set up MQTT client
    mqtt_client = mqtt.Client()
    mqtt_client.on_connect = on_connect
    mqtt_client.on_disconnect = on_disconnect
    mqtt_client.on_publish = on_publish

    try:
        mqtt_client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
        mqtt_client.loop_start()  # Start background thread for MQTT
    except Exception as e:
        print(f"✗ Failed to connect to MQTT broker: {e}")
        return

    # Set up serial port
    try:
        ser = serial.Serial(
            PORT,
            BAUD,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=0.2
        )
    except Exception as e:
        print(f"✗ Failed to open serial port {PORT}: {e}")
        mqtt_client.loop_stop()
        mqtt_client.disconnect()
        return

    buf = bytearray()
    # Create an averager per anchor
    averagers = {}
    # Track last published sequence per anchor to prevent duplicates
    last_seq = {}

    print(f"✓ Opened {PORT} @ {BAUD} 8N1.")
    print(f"✓ Correction: corrected_m = {A_CORR} * measured_m + ({B_CORR})")
    print(f"✓ Averaging: {N_SAMPLES} samples, timeout {COLLECT_TIMEOUT_S}s")
    print(f"✓ MQTT Publishing to:")
    print(f"   Host: {MQTT_BROKER}")
    print(f"   Port: {MQTT_PORT}")
    print("Reading... (Ctrl+C to stop)\n")

    try:
        while True:
            buf.extend(ser.read(1024))

            for fr in extract_frames(buf):
                measurements = parse_measurement(fr)
                if not measurements:
                    continue

                # Process each measurement (one per anchor) in the frame
                for measurement in measurements:
                    tagid, seq, slot, measured_m, corrected_m, mask, kal_en, ancid = measurement

                    # Tag filter
                    if TARGET_TAG_ID is not None and tagid != TARGET_TAG_ID:
                        continue

                    # If no valid distance in this frame
                    if corrected_m is None or slot is None:
                        continue
                    
                    # Debug: Show which slots are active (only once per frame)
                    if seq % 50 == 0 and slot == 1:  # Print only for first slot to avoid duplicates
                        active_slots = [i for i in range(8) if (mask & (1 << i))]
                        print(f"[DEBUG] Mask: 0x{mask:02X} | Active slots: {active_slots}")

                    # Use slot number to create unique averagers per anchor
                    anchor_key = f"slot_{slot}"
                    if anchor_key not in averagers:
                        averagers[anchor_key] = SampleAverager(N_SAMPLES, COLLECT_TIMEOUT_S)

                    # Skip if we just processed this exact sequence for this anchor
                    if anchor_key in last_seq and last_seq[anchor_key] == seq:
                        continue
                    
                    last_seq[anchor_key] = seq

                    avg = averagers[anchor_key]
                    ready = avg.add(corrected_m)

                    if ready:
                        avg_val = avg.average()
                        
                        # Use slot number as anchor ID (slot 1 = anchor 1, slot 2 = anchor 2, etc.)
                        anchor_id = slot
                        
                        # Publish to MQTT
                        topic = f"{MQTT_TOPIC_BASE}/{anchor_id}/range"
                        payload = json.dumps({
                            "anchor_id": anchor_id,
                            "tag_id": f"0x{tagid:04X}",
                            "slot": slot,
                            "distance_m": round(avg_val, 4),
                            "mask": f"0x{mask:02X}",
                            "kalman_enabled": kal_en,
                            "last_seq": seq,
                            "timestamp": time.time()
                        })
                        
                        mqtt_client.publish(topic, payload, qos=1)
                        
                        print(
                            f"[MQTT] {topic}\n"
                            f"        Distance: {avg_val:.4f} m | "
                            f"Tag: 0x{tagid:04X} | Seq: {seq}"
                        )
                        
                        avg.reset()

            time.sleep(0.01)

    except KeyboardInterrupt:
        print("\n\nStopped.")
    finally:
        ser.close()
        mqtt_client.loop_stop()
        mqtt_client.disconnect()
        print("Disconnected from MQTT broker.")


if __name__ == "__main__":
    main()
