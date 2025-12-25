import serial
import struct
import time
from dataclasses import dataclass
from typing import Optional, List, Tuple

PORT = "COM9"
BAUD = 115200

CMDM_HEAD = b"CmdM:4"   # 6B fixed head for USB frame
CRLF = b"\r\n"

UART2_HEAD = 0xAA
UART2_TAIL = 0x55


def xor_checksum(data: bytes) -> int:
    x = 0
    for b in data:
        x ^= b
    return x & 0xFF


def sum_checksum_mod256(data: bytes) -> int:
    return sum(data) & 0xFF


def u32_list_le(data: bytes) -> List[int]:
    return list(struct.unpack("<8I", data))  # 8 x uint32 little-endian


def mm_to_m(mm: int) -> float:
    return mm / 1000.0


# ---------------- CmdM (USB) parsing ----------------

@dataclass
class CmdmParsed:
    length: int
    timer: int
    tagid: int
    ancid: int
    seq: int
    mask: int
    rawrange_mm: List[int]         # 8 values
    kalman_enable: int
    kalman_mm: List[int]           # 8 values
    pos_enable: Optional[int] = None
    pos_dimen: Optional[int] = None
    pos_ancmask: Optional[int] = None
    pos_tag_res: Optional[int] = None
    pos_x: Optional[int] = None    # int32
    pos_y: Optional[int] = None    # int32
    pos_z: Optional[int] = Optional[int]
    check: int = 0
    computed_check: int = 0
    checksum_ok: bool = False


def extract_cmdm_frames(buf: bytearray) -> List[bytes]:
    """
    Extract complete CmdM frames:
    head(6) + len(1) + payload(len) + check(1) + CRLF(2)
    """
    frames = []
    while True:
        idx = buf.find(CMDM_HEAD)
        if idx == -1:
            # keep buffer from growing forever
            if len(buf) > 8192:
                del buf[:-1024]
            break

        if idx > 0:
            del buf[:idx]

        if len(buf) < 7:
            break

        length = buf[6]
        total_len = 6 + 1 + length + 1 + 2  # head + len + payload + check + CRLF

        if len(buf) < total_len:
            break

        frame = bytes(buf[:total_len])
        del buf[:total_len]

        # sanity: should end with CRLF
        if frame.endswith(CRLF):
            frames.append(frame)
        # if not, just drop and continue (resync)
    return frames


def parse_cmdm(frame: bytes) -> Optional[CmdmParsed]:
    if not frame.startswith(CMDM_HEAD) or not frame.endswith(CRLF):
        return None

    length = frame[6]
    payload = frame[7:7+length]
    check = frame[7+length]

    # Hackaday says XOR checksum. We XOR from head through end of payload.
    computed = xor_checksum(frame[:7+length])
    ok = (computed == check)

    # Fields per table: Timer(4) Tagid(2) Ancid(2) Seq(1) Mask(1)
    # Rawrange0-7(32) Kalman_enable(1) Kalman0-7(32)
    # Optional: Pos_enable(1) Pos_dimen(1) Pos_Ancmask(1) Pos_Tag_Res(1) Pos_TagX/Y/Z (4 each)
    # :contentReference[oaicite:2]{index=2}
    base_min = 4 + 2 + 2 + 1 + 1 + 32 + 1 + 32  # 75 bytes
    if len(payload) < base_min:
        return None

    timer = struct.unpack_from("<I", payload, 0)[0]
    tagid = struct.unpack_from("<H", payload, 4)[0]
    ancid = struct.unpack_from("<H", payload, 6)[0]
    seq = payload[8]
    mask = payload[9]

    rawrange_mm = u32_list_le(payload[10:10+32])         # 32B
    kalman_enable = payload[42]
    kalman_mm = u32_list_le(payload[43:43+32])           # 32B

    parsed = CmdmParsed(
        length=length,
        timer=timer,
        tagid=tagid,
        ancid=ancid,
        seq=seq,
        mask=mask,
        rawrange_mm=rawrange_mm,
        kalman_enable=kalman_enable,
        kalman_mm=kalman_mm,
        check=check,
        computed_check=computed,
        checksum_ok=ok,
    )

    # Optional positioning fields if present
    off = 75
    if len(payload) >= off + 1:
        parsed.pos_enable = payload[off]; off += 1
    if len(payload) >= off + 1:
        parsed.pos_dimen = payload[off]; off += 1
    if len(payload) >= off + 1:
        parsed.pos_ancmask = payload[off]; off += 1
    if len(payload) >= off + 1:
        parsed.pos_tag_res = payload[off]; off += 1
    if len(payload) >= off + 12:
        parsed.pos_x = struct.unpack_from("<i", payload, off)[0]; off += 4
        parsed.pos_y = struct.unpack_from("<i", payload, off)[0]; off += 4
        parsed.pos_z = struct.unpack_from("<i", payload, off)[0]; off += 4

    return parsed


# ---------------- UART2 (0xAA ... 0x55) parsing ----------------

@dataclass
class Uart2Parsed:
    length: int
    version: int
    distances_mm: List[int]     # 8 values (32B)
    checksum: int
    computed_checksum: int
    checksum_ok: bool


def extract_uart2_frames(buf: bytearray) -> List[bytes]:
    """
    UART2 format per table:
    Head(1)=0xAA, Len(1)=from version to tail, Version(1), Data(32), Checksum(1), Tail(1)=0x55
    :contentReference[oaicite:3]{index=3}
    """
    frames = []
    while True:
        idx = buf.find(bytes([UART2_HEAD]))
        if idx == -1:
            if len(buf) > 8192:
                del buf[:-1024]
            break

        if idx > 0:
            del buf[:idx]

        if len(buf) < 2:
            break

        ln = buf[1]
        total = 2 + ln  # head+len + (version..tail) length

        if len(buf) < total:
            break

        frame = bytes(buf[:total])
        del buf[:total]

        # sanity: tail should be 0x55
        if frame[-1] == UART2_TAIL:
            frames.append(frame)
    return frames


def parse_uart2(frame: bytes) -> Optional[Uart2Parsed]:
    if len(frame) < 1+1+1+32+1+1:
        return None
    if frame[0] != UART2_HEAD or frame[-1] != UART2_TAIL:
        return None

    ln = frame[1]
    version = frame[2]
    data = frame[3:3+32]
    checksum = frame[35]  # right after data (if standard layout)

    # Hackaday says checksum is sum from head → end mod 256 (excluding? it says head to end)
    # We'll compute over everything except checksum byte itself and tail.
    computed = sum_checksum_mod256(frame[0:35])
    ok = (computed == checksum)

    distances_mm = u32_list_le(data)

    return Uart2Parsed(
        length=ln,
        version=version,
        distances_mm=distances_mm,
        checksum=checksum,
        computed_checksum=computed,
        checksum_ok=ok,
    )


# ---------------- printing helpers ----------------

def print_cmdm(p: CmdmParsed):
    print("\n=== CmdM USB Frame ===")
    print(f"len: {p.length}")
    print(f"Timer: {p.timer}")
    print(f"Tagid: 0x{p.tagid:04X} ({p.tagid})")
    print(f"Ancid: 0x{p.ancid:04X} ({p.ancid})")
    print(f"Seq: {p.seq}")
    print(f"Mask: 0x{p.mask:02X}")
    print(f"Check: 0x{p.check:02X} | XOR computed: 0x{p.computed_check:02X} | ok={p.checksum_ok}")

    # Rawrange0-7 and Kalman0-7 are “for tags 0-7” per table
    # :contentReference[oaicite:4]{index=4}
    print("Rawrange0-7 (mm): ", p.rawrange_mm)
    print("Rawrange0-7 (m) : ", [round(mm_to_m(v), 3) for v in p.rawrange_mm])

    print(f"Kalman_enable: {p.kalman_enable}")
    print("Kalman0-7 (mm): ", p.kalman_mm)
    print("Kalman0-7 (m) : ", [round(mm_to_m(v), 3) for v in p.kalman_mm])

    if p.pos_enable is not None:
        print(f"Pos_enable: {p.pos_enable}")
    if p.pos_dimen is not None:
        print(f"Pos_dimen: {p.pos_dimen}")
    if p.pos_ancmask is not None:
        print(f"Pos_Ancmask: 0x{p.pos_ancmask:02X}")
    if p.pos_tag_res is not None:
        print(f"Pos_Tag_Res: {p.pos_tag_res}")
    if p.pos_x is not None:
        print(f"Pos_TagX/Y/Z: ({p.pos_x}, {p.pos_y}, {p.pos_z})")


def print_uart2(p: Uart2Parsed):
    print("\n=== UART2 Frame ===")
    print(f"len: {p.length}")
    print(f"version: {p.version}")
    print(f"checksum: 0x{p.checksum:02X} | computed(sum mod256): 0x{p.computed_checksum:02X} | ok={p.checksum_ok}")
    print("Data distances (mm):", p.distances_mm)
    print("Data distances (m) :", [round(mm_to_m(v), 3) for v in p.distances_mm])


def main():
    ser = serial.Serial(
        PORT, BAUD,
        bytesize=serial.EIGHTBITS,
        parity=serial.PARITY_NONE,
        stopbits=serial.STOPBITS_ONE,
        timeout=0.2,
    )
    print(f"Opened {PORT} @ {BAUD} 8N1. Reading... Ctrl+C to stop.")
    buf = bytearray()

    try:
        while True:
            chunk = ser.read(1024)
            if chunk:
                buf.extend(chunk)

            # Prefer CmdM parsing if present (your current stream is CmdM:4)
            cmdm_frames = extract_cmdm_frames(buf)
            for fb in cmdm_frames:
                p = parse_cmdm(fb)
                if p:
                    print_cmdm(p)

            # Also support UART2 frames if they appear
            uart2_frames = extract_uart2_frames(buf)
            for fb in uart2_frames:
                p = parse_uart2(fb)
                if p:
                    print_uart2(p)

            time.sleep(0.01)

    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        ser.close()


if __name__ == "__main__":
    main()
