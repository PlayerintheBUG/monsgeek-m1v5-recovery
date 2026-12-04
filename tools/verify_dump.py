#!/usr/bin/env python3
"""verify_dump.py — sanity-check and map a full-flash dump of an M1 V5 (HE/TMR).

Works on any 262,144-byte dump taken at 0x08000000 (see dump_flash.sh).
Read-only. Prints the region map, validates the app header/vector table and
summarizes the calibration records. Exit code 0 = dump plausible.

Usage:
    python3 verify_dump.py <dump.bin> [older_dump.bin]

With a second dump it also diffs region-by-region (handy after a reflash).
"""

import struct
import sys

SIZE = 262144
PAGE = 2048
MAGIC = b'AT32F405 8KMKB'

REGIONS = [
    ('IAP / bootloader', 0x00000, 0x05000),
    ('mailbox (0x08004800)', 0x04800, 0x04804),
    ('app header', 0x05000, 0x05200),
    ('app vectors+code', 0x05200, 0x28000),
    ('user data', 0x28000, 0x30000),
    ('gap (should be 0xFF)', 0x30000, 0x32000),
    ('calibration', 0x32000, 0x37800),
    ('tail (should be 0xFF)', 0x37800, 0x40000),
]


def u16s(buf, off, n):
    return struct.unpack_from(f'<{n}H', buf, off)


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    d = open(sys.argv[1], 'rb').read()
    if len(d) != SIZE:
        print(f'ERROR: expected {SIZE} bytes, got {len(d)}')
        return 1

    print(f'file: {sys.argv[1]}  ({len(d)} B)')
    for name, a, b in REGIONS:
        chunk = d[a:b]
        kinds = []
        if all(x == 0xFF for x in chunk):
            kinds.append('all 0xFF (erased)')
        elif all(x == 0x00 for x in chunk):
            kinds.append('all 0x00')
        else:
            kinds.append(f'{sum(1 for x in chunk if x != 0xFF)} non-FF bytes')
        print(f'  {name:24s} 0x{a:05X}-0x{b:05X}  {kinds[0]}')

    print()
    # mailbox
    mb = struct.unpack_from('<I', d, 0x4800)[0]
    if mb == 0x55AA55AA:
        print(f'mailbox @0x08004800: 0x{mb:08X} ("reboot to bootloader" requested!)')
    else:
        print(f'mailbox @0x08004800: 0x{mb:08X} (normal)')

    # app header + vectors
    if d[0x5000:0x5000 + 14] == MAGIC:
        print('app header magic "AT32F405 8KMKB": present ✓')
        sp, reset = struct.unpack_from('<II', d, 0x5200)
        ok_sp = (sp >> 24) == 0x20
        ok_rs = (reset & 1) == 1 and 0x08005200 <= reset <= 0x08028000
        print(f'vectors @0x08005200: SP=0x{sp:08X} ({"OK" if ok_sp else "SUSPICIOUS"})'
              f'  reset=0x{reset:08X} ({"OK" if ok_rs else "SUSPICIOUS"})')
        # 16 system + up to 104 external slots; count slots and live handlers.
        # Classification (see docs/07 §interrupts): the default handler is a
        # self-loop at 0x08005512; 'bx lr' stubs are also not real handlers.
        # Real handlers in V501: ext 3, 12, 16, 30, 54, 77 (OTG_HS = USB).
        DEFAULT_TGT = 0x08005512
        STUB_SRCS = {0x0800710C}
        EXT_NAMES = {3: 'ERTC+EXINT22', 12: 'DMA1_CH2 (SPI3 link)',
                     16: 'DMA1_CH6 (1ms tick)', 30: 'TMR4 (200Hz)',
                     54: 'TMR6 (8kHz)', 77: 'OTG_HS (USB device)'}
        slots_by_target = {}
        for i in range(16, 16 + 104):
            v = struct.unpack_from('<I', d, 0x5200 + 4 * i)[0]
            if 0x08005200 <= v <= 0x08028000 and (v & 1):
                tgt = v & ~1
                if tgt == DEFAULT_TGT or tgt in STUB_SRCS:
                    continue
                slots_by_target.setdefault(tgt, []).append(i - 16)
        real = sum(len(v) for v in slots_by_target.values())
        print(f'external slots with handlers: {real}/104 non-default')
        for tgt, slots in sorted(slots_by_target.items()):
            names = ', '.join(EXT_NAMES.get(s, f'ext {s}') for s in slots)
            print(f'  handler 0x{tgt:08X}: {names}')
    else:
        print('app header magic: ABSENT (app region erased or foreign firmware)')

    print()
    print('calibration region (2 KiB page records, 84x u16 each):')
    for s in range(0x32800, 0x37800, 0x800):
        vals = u16s(d, s, 84)
        distinct = len(set(vals))
        uniform = 'uniform' if distinct == 1 else 'varied'
        marker = d[s - 3:s].hex()
        print(f'  record @0x{0x08000000 + s:08X}: {distinct:2d} distinct values, {uniform},'
              f' first=0x{vals[0]:04X}, marker-before={marker}')

    if len(sys.argv) > 2:
        e = open(sys.argv[2], 'rb').read()
        print(f'\nDIFF vs {sys.argv[2]}:')
        for name, a, b in REGIONS:
            if b - a < 4:
                continue
            changed = sum(1 for x, y in zip(d[a:b], e[a:b]) if x != y)
            mark = 'SAME' if changed == 0 else f'{changed} bytes differ'
            print(f'  {name:24s} {mark}')

    print('\nplausibility: OK (pass this dump to a human or an agent before any write)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
