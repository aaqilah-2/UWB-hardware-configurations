import serial
from collections import Counter
import time

PORT = "COM9"
BAUD = 115200

HDR = b"CmdM:4["  # your header

def u16_le(b: bytes) -> int:
    return int.from_bytes(b, "little", signed=False)

def extract_frames(buf: bytearray):
    while True:
        start = buf.find(HDR)
        if start == -1:
            if len(buf) > 8192:
                del buf[:-1024]
            return

        if start > 0:
            del buf[:start]

        next_start = buf.find(HDR, len(HDR))
        if next_start == -1:
            return

        frame = bytes(buf[:next_start])
        del buf[:next_start]
        yield frame

def values_from_frame(frame: bytes):
    """Extract uint16 values where pattern is: [vv vv 00 00 00 00]"""
    payload = frame[len(HDR):]
    vals = []
    for i in range(0, len(payload) - 6 + 1):
        if payload[i+2:i+6] == b"\x00\x00\x00\x00":
            v = u16_le(payload[i:i+2])
            vals.append(v)
    return vals

def pick_one_distance_m(vals_u16, last_m=None):
    # Convert to plausible mm distances (tune these bounds if needed)
    mm = [v for v in vals_u16 if 50 <= v <= 20000]  # 5cm..20m

    if not mm:
        return None

    c = Counter(mm)

    # Prefer values that repeat within the same frame (your "0.300 | 0.300" case)
    repeated = [v for v, n in c.items() if n >= 2]
    if repeated:
        # If multiple repeat, choose the most frequent;
        # tie-break by closeness to last distance (if available), else smallest.
        repeated.sort(key=lambda v: (-c[v], abs(v/1000.0 - last_m) if last_m is not None else v))
        return repeated[0] / 1000.0

    # Fallback: choose the value closest to last_m if we have it
    if last_m is not None:
        return min(mm, key=lambda v: abs(v/1000.0 - last_m)) / 1000.0

    # Otherwise choose median-ish (avoid tiny telemetry values if any slipped in)
    mm_sorted = sorted(mm)
    return mm_sorted[len(mm_sorted)//2] / 1000.0

def main():
    ser = serial.Serial(
        PORT, BAUD,
        bytesize=serial.EIGHTBITS,
        parity=serial.PARITY_NONE,
        stopbits=serial.STOPBITS_ONE,
        timeout=0.2,
    )
    print(f"Opened {PORT} @ {BAUD} 8N1. Decoding ONE distance per frame...")

    buf = bytearray()
    last = None

    try:
        while True:
            buf.extend(ser.read(1024))

            for frame in extract_frames(buf):
                vals = values_from_frame(frame)
                dist_m = pick_one_distance_m(vals, last_m=last)
                if dist_m is not None:
                    last = dist_m
                    print(f"Distance: {dist_m:.3f} m")

            time.sleep(0.01)

    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        ser.close()

if __name__ == "__main__":
    main()
