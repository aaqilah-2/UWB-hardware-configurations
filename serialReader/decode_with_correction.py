import serial
import struct
import time
from collections import deque

# -------------------- CONFIG --------------------
PORT = "COM9"
BAUD = 115200

HEAD = b"CmdM:4"
CRLF = b"\r\n"

# Your calibration (from your table):
# corrected_m ≈ 1.0002 * measured_m - 0.1592
A_CORR = 1.0002
B_CORR = -0.1592  # meters

# If you know your distance always appears in a specific slot, set it here (0-7).
# If None, we use the first valid slot found from Mask.
FORCE_SLOT = None  # e.g. 1

# Tag filtering:
# Your frames currently show Tagid = 0. If yours stays 0, leave TARGET_TAG_ID = None to accept all.
# If your firmware starts populating Tagid properly, set e.g. TARGET_TAG_ID = 0x0002
TARGET_TAG_ID = None  # e.g. 0x0002

# Averaging: number of measurements to average
N_SAMPLES = 5

# Max time allowed to collect N samples (seconds) before we reset the sample window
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
    Parses one CmdM frame and returns:
      tagid, seq, slot_index, measured_m, corrected_m, mask, kal_en
    """
    ln = frame[6]
    payload = frame[7:7 + ln]

    # Need at least timer(4)+tagid(2)+ancid(2)+seq(1)+mask(1)+raw(32) = 44 bytes
    if len(payload) < 44:
        return None

    tagid = struct.unpack_from("<H", payload, 4)[0]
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

    for i in slots:
        mm = kal_mm[i] if kal_en == 1 else raw_mm[i]
        if mm > 0:
            measured_m = mm / 1000.0
            corrected_m = (A_CORR * measured_m) + B_CORR
            return tagid, seq, i, measured_m, corrected_m, mask, kal_en

    return tagid, seq, None, None, None, mask, kal_en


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


# -------------------- MAIN --------------------
def main():
    ser = serial.Serial(
        PORT,
        BAUD,
        bytesize=serial.EIGHTBITS,
        parity=serial.PARITY_NONE,
        stopbits=serial.STOPBITS_ONE,
        timeout=0.2
    )

    buf = bytearray()
    avg = SampleAverager(N_SAMPLES, COLLECT_TIMEOUT_S)

    print(f"Opened {PORT} @ {BAUD} 8N1.")
    print(f"Correction: corrected_m = {A_CORR} * measured_m + ({B_CORR})")
    print(f"Averaging: {N_SAMPLES} samples, timeout {COLLECT_TIMEOUT_S}s")
    if TARGET_TAG_ID is None:
        print("Tag filter: OFF (accept all tags)")
    else:
        print(f"Tag filter: ON (only tagid=0x{TARGET_TAG_ID:04X})")
    print("Reading... (Ctrl+C to stop)\n")

    try:
        while True:
            buf.extend(ser.read(1024))

            for fr in extract_frames(buf):
                parsed = parse_measurement(fr)
                if not parsed:
                    continue

                tagid, seq, slot, measured_m, corrected_m, mask, kal_en = parsed

                # Tag filter
                if TARGET_TAG_ID is not None and tagid != TARGET_TAG_ID:
                    continue

                # If no valid distance in this frame
                if corrected_m is None or slot is None:
                    continue

                # Add sample; when we have N samples, print average and reset window
                ready = avg.add(corrected_m)
                if ready:
                    avg_val = avg.average()
                    print(
                        f"[AVG] tag=0x{tagid:04X} slot={slot} "
                        f"avg_corrected={avg_val:.3f} m "
                        f"(mask=0x{mask:02X}, kal_en={kal_en}, last_seq={seq})"
                    )
                    avg.reset()

            time.sleep(0.01)

    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        ser.close()


if __name__ == "__main__":
    main()
