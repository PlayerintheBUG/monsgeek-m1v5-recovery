#!/usr/bin/env bash
# dump_flash.sh — safe full-flash dump of an AT32 mask-ROM DFU device (2e3c:df11).
#
# Reads the WHOLE 256 KB flash TWICE, verifies both reads are byte-identical,
# prints the SHA-256. READ-ONLY: no erase, no write, ever.
#
# Usage:  ./dump_flash.sh [output_dir]     (default: ./dump-<timestamp>)
#
# Requirements: dfu-util 0.11, device in ROM DFU (2e3c:df11).
# For the MonsGeek M1 V5 HE/TMR: bridge BOOT1 pad <-> 3.3 V (square J2 hole)
# while plugging the cable. See docs/01-hardware.md.
set -euo pipefail

OUT="${1:-dump-$(date +%Y%m%d-%H%M%S)}"
SIZE=262144           # 256 KiB — the full internal flash of the AT32F405
BASE=0x08000000

mkdir -p "$OUT"

dfu-util -a 0 -d 2e3c:df11 -s "$BASE:$SIZE" -U "$OUT/dump_1.bin"
dfu-util -a 0 -d 2e3c:df11 -s "$BASE:$SIZE" -U "$OUT/dump_2.bin"

if ! cmp "$OUT/dump_1.bin" "$OUT/dump_2.bin"; then
    echo "ERROR: the two reads differ — the device is unstable." >&2
    echo "DO NOT write anything to this device. Retry the dump." >&2
    exit 1
fi

sha256sum "$OUT/dump_1.bin" | tee "$OUT/SHA256SUMS"

if [ "$(stat -c%s "$OUT/dump_1.bin")" -ne "$SIZE" ]; then
    echo "ERROR: dump is not $SIZE bytes." >&2
    exit 1
fi

# quick sanity: a read-protected chip returns all-0x00 or all-0xFF
python3 - "$OUT/dump_1.bin" <<'EOF'
import sys
d = open(sys.argv[1], 'rb').read()
if all(b == 0xFF for b in d) or all(b == 0x00 for b in d):
    print("WARNING: dump is uniform (all 0x00/0xFF) — flash read protection (FAP)"
          " is probably ENABLED. Do NOT write anything; investigate first.")
    sys.exit(1)
print("dump looks sane (not uniform) ✓")
EOF

echo
echo "Dump OK in: $OUT/"
echo "Next: verify the region map with verify_dump.py, keep this dump forever."
