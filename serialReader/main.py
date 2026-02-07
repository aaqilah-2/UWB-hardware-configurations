import serial
import time

PORT = "/dev/tty.usbmodem1101"
BAUD = 115200

def bytes_to_hex(b: bytes) -> str:
    return " ".join(f"{x:02X}" for x in b)

def bytes_to_safe_ascii(b: bytes) -> str:
    # printable ASCII, else dot
    return "".join(chr(x) if 32 <= x <= 126 else "." for x in b)

def main():
    ser = serial.Serial(
        port=PORT,
        baudrate=BAUD,
        bytesize=serial.EIGHTBITS,
        parity=serial.PARITY_NONE,
        stopbits=serial.STOPBITS_ONE,
        timeout=0.5,
    )

    print(f"Opened {PORT} @ {BAUD} 8N1. Reading... (Ctrl+C to stop)")
    try:
        while True:
            data = ser.read(256)  # reads up to 256 bytes (or less if timeout)
            if data:
                print(f"\n[{len(data)} bytes]")
                print("HEX  :", bytes_to_hex(data))
                print("ASCII:", bytes_to_safe_ascii(data))
            else:
                # nothing received this cycle
                pass
            time.sleep(0.05)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        ser.close()

if __name__ == "__main__":
    main()
