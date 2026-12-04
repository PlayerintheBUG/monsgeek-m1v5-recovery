#!/usr/bin/env python3
"""make_erase_dfu.py — build a DfuSe container that ERASES a flash region.

The payload is all-0xFF over the region; dfu-util issues a device-side
DFU ERASE (0x41) per 2 KiB page before writing, so downloading this container
erases exactly `npages` pages starting at `addr` and writes 0xFF everywhere.
Nothing outside the region is touched.

Tested against dfu-util 0.11 on an AT32F405 mask-ROM DFU (2e3c:df11).

Usage:
    python3 make_erase_dfu.py <addr_hex> <npages> <out.dfu>
Example — erase the 70 app pages of an M1 V5 (0x08005000..0x08027FFF):
    python3 make_erase_dfu.py 0x08005000 70 erase_app.dfu
Flash it:
    dfu-util -a 0 -d 2e3c:df11 -t 1024 -D erase_app.dfu

ALWAYS dump the flash first and verify the read-back afterwards. See
docs/04-rom-dfu-recovery.md in this repository.
"""

import sys
import zlib
import struct

PAGE = 2048
VID, PID = 0x2E3C, 0xDF11   # AT32 mask-ROM DFU


def build_dfuse(payload: bytes, addr: int, name: str) -> bytes:
    element = struct.pack('<II', addr, len(payload)) + payload
    target_name = name.encode('ascii')[:255].ljust(255, b'\x00')
    tp = struct.pack('<6sBB3s255sII', b'Target', 0, 1, b'\x00\x00\x00',
                     target_name, len(element), 1)
    assert len(tp) == 274
    suffix = struct.pack('<HHHH3sB', 0xFFFF, PID, VID, 0x011A, b'UFD', 16)
    total = 11 + 274 + len(element) + 12 + 4
    body = b'DfuSe' + struct.pack('<BIB', 0x01, total, 1) + tp + element
    crc = (~zlib.crc32(body + suffix)) & 0xFFFFFFFF
    return body + suffix + struct.pack('<I', crc)


def main() -> None:
    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(2)
    addr = int(sys.argv[1], 0)
    npages = int(sys.argv[2], 0)
    out = sys.argv[3]
    if addr % PAGE or npages < 1:
        print('address must be 2 KiB aligned, npages >= 1')
        sys.exit(2)
    payload = b'\xff' * (PAGE * npages)
    dfu = build_dfuse(payload, addr, f'erase_{npages}p')
    open(out, 'wb').write(dfu)
    print(f'wrote {out}: erase {npages} pages @0x{addr:08X}'
          f' (0x{addr:08X}-0x{addr + PAGE * npages - 1:08X}, {PAGE * npages} B)')


if __name__ == '__main__':
    main()
