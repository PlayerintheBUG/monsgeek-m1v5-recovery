#!/usr/bin/env python3
"""make_dfuse.py — build DfuSe .dfu containers that dfu-util 0.11 accepts.

Validated against dfu-util 0.11 / master source (dfuse.c, dfu_file.c):
  * DFU suffix CRC    = ~crc32(everything before the CRC field)  [crc32_byte, init 0xffffffff, no final XOR]
  * suffix bcdDFU     = 0x011A (DfuSe 1.1a) — NOT 0x0100, dfu-util rejects otherwise
  * target prefix     = 274 bytes: "Target"(6) + alt(1) + named(1) + 3 NULs + name(255)
                        + dwTargetSize(4) + dwNbElements(4); dfu-util reads dwNbElements at +270
  * one element       = address(4) + size(4) + payload; dfu-util ERASEs each 2 KiB page before writing

Usage:
    python3 make_dfuse.py <input.bin> <flash_address_hex> <output.dfu> [name]
    python3 make_dfuse.py --multi <output.dfu> <name> <addr1>:<file1> [addr2:file2 ...]

Example — restore user data from a dump slice:
    python3 make_dfuse.py userdata.bin 0x08028000 restore_userdata.dfu userdata_restore

Example — one target with several flash regions (dfu-util downloads each element
to its own address in order):
    python3 make_dfuse.py --multi restore.dfu v501_full_restore \
        0x08005000:app.bin 0x08028000:userdata.bin 0x08032000:calib.bin
"""

import struct
import sys
import zlib

VID, PID = 0x2E3C, 0xDF11          # Artery AT32 ROM DFU (RongYuan RY5088 keyboards)
PAGE = 2048                        # AT32F405 2 KiB pages


def build_dfuse(payload: bytes, addr: int, name: str = "restore") -> bytes:
    return build_dfuse_multi([(addr, payload)], name)


def build_dfuse_multi(regions, name: str = "restore") -> bytes:
    """regions: list of (addr, payload); all page-aligned. One target, N elements."""
    elements = b''
    for addr, payload in regions:
        assert addr % PAGE == 0, f"address {addr:#x} must be 2 KiB page-aligned"
        assert len(payload) % PAGE == 0, f"payload @{addr:#x} not page-aligned"
        elements += struct.pack('<II', addr, len(payload)) + payload

    # target prefix: exactly 274 bytes, as dfu-util's `uint8_t targetprefix[274]` expects
    target_name = name.encode('ascii')[:255].ljust(255, b'\x00')
    target_prefix = struct.pack('<6sBB3s255sII',
                                b'Target', 0, 1,
                                b'\x00\x00\x00',          # 3 bytes dfu-util skips over
                                target_name,
                                len(elements), len(regions))
    assert len(target_prefix) == 274

    # DFU suffix: bcdDFU MUST be 0x011A for DfuSe containers in dfu-util 0.11
    suffix = struct.pack('<HHHH3sB', 0xFFFF, PID, VID, 0x011A, b'UFD', 16)  # 12 bytes
    total = 11 + len(target_prefix) + len(elements) + 12 + 4   # +CRC = the 16-byte suffix
    body = b'DfuSe' + struct.pack('<BIB', 0x01, total, 1) + target_prefix + elements
    crc = (~zlib.crc32(body + suffix)) & 0xFFFFFFFF   # dfu-util convention: ~crc32, no final XOR
    return body + suffix + struct.pack('<I', crc)


def selfcheck(dfu: bytes) -> None:
    """Parse exactly like dfu-util 0.11 and assert the container is sound."""
    assert dfu[:5] == b'DfuSe' and dfu[5] == 0x01
    assert struct.unpack('<I', dfu[6:10])[0] == len(dfu)
    quad = lambda b, o: b[o] | (b[o+1] << 8) | (b[o+2] << 16) | (b[o+3] << 24)
    tp = 11
    assert dfu[tp:tp+6] == b'Target'
    nb, tsize = quad(dfu, tp+270), quad(dfu, tp+266)
    eh, end = tp + 274, tp + 274 + tsize
    addrs = []
    for _ in range(nb):
        addr, size = quad(dfu, eh), quad(dfu, eh+4)
        assert eh + 8 + size <= end, "element overruns target"
        addrs.append((addr, size))
        eh += 8 + size
    assert eh == end, "target size mismatch"
    assert 11 + 274 + 8 + 16 <= len(dfu), "dfu-util sanity check would fail"
    assert quad(dfu, len(dfu)-4) == (~zlib.crc32(dfu[:-4])) & 0xFFFFFFFF, "CRC mismatch"
    assert dfu[-16+6] == 0x1A and dfu[-16+7] == 0x01, "bcdDFU must be 0x011A"
    el = ', '.join(f'@0x{a:08X} {s} B' for a, s in addrs)
    print(f"  selfcheck OK: {nb} element(s) {el}, total {len(dfu)} B, CRC valid, bcdDFU=0x011A")


def main() -> None:
    if len(sys.argv) >= 2 and sys.argv[1] == '--multi':
        if len(sys.argv) < 5:
            print(__doc__)
            sys.exit(2)
        out, name = sys.argv[2], sys.argv[3]
        regions = []
        for spec in sys.argv[4:]:
            addr_s, path = spec.split(':', 1)
            payload = open(path, 'rb').read()
            if len(payload) % PAGE:
                payload += b'\xff' * (PAGE - len(payload) % PAGE)   # pad last page
                print(f"  {path}: padded to {len(payload)} B (page boundary)")
            regions.append((int(addr_s, 0), payload))
        dfu = build_dfuse_multi(regions, name)
    else:
        if len(sys.argv) < 4:
            print(__doc__)
            sys.exit(2)
        payload = open(sys.argv[1], 'rb').read()
        addr = int(sys.argv[2], 0)
        out, name = sys.argv[3], (sys.argv[4] if len(sys.argv) > 4 else "restore")
        if len(payload) % PAGE:
            payload += b'\xff' * (PAGE - len(payload) % PAGE)   # pad last page
            print(f"  payload padded to {len(payload)} B (page boundary)")
        dfu = build_dfuse(payload, addr, name)
    open(out, 'wb').write(dfu)
    print(f"wrote {out} ({len(dfu)} B)")
    selfcheck(dfu)


if __name__ == '__main__':
    main()
