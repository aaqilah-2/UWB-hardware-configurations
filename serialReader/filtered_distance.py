import serial
import struct
import time

PORT = "COM9"
BAUD = 115200

HEAD = b"CmdM:4"
CRLF = b"\r\n"

def extract_frames(buf: bytearray):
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

def parse_distance(frame: bytes):
    ln = frame[6]
    payload = frame[7:7+ln]

    # Layout (minimum):
    # timer(4), tagid(2), ancid(2), seq(1), mask(1), raw(32), kal_en(1), kal(32), ...
    if len(payload) < 75:
        return None

    seq = payload[8]
    mask = payload[9]

    raw_mm = list(struct.unpack_from("<8I", payload, 10))   # 32 bytes
    kal_en = payload[42]
    kal_mm = list(struct.unpack_from("<8I", payload, 43))   # 32 bytes

    # Find first valid bit in mask
    for i in range(8):
        if mask & (1 << i):
            # Prefer Kalman if enabled, else raw
            mm = kal_mm[i] if kal_en else raw_mm[i]
            if mm > 0:
                return seq, i, mm / 1000.0, mask, kal_en
    return seq, None, None, mask, kal_en

def main():
    ser = serial.Serial(PORT, BAUD, timeout=0.2)
    buf = bytearray()
    print(f"Opened {PORT} @ {BAUD}. Printing only the valid distance...")

    try:
        while True:
            buf.extend(ser.read(1024))
            for fr in extract_frames(buf):
                out = parse_distance(fr)
                if not out:
                    continue
                seq, idx, dist_m, mask, kal_en = out
                if dist_m is not None:
                    print(f"seq={seq}  slot={idx}  dist={dist_m:.3f} m   mask=0x{mask:02X}  kal_en={kal_en}")
            time.sleep(0.01)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        ser.close()

if __name__ == "__main__":
    main()
