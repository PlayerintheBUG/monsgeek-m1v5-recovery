# DfuSe files and dfu-util 0.11 — the pitfalls

Everything below was verified against the **dfu-util 0.11 source** (both the
0.11 tarball and master, files `dfu_file.c` / `dfuse.c`) after our containers
were rejected or mis-parsed. If you build DfuSe `.dfu` files for these
keyboards yourself, these rules save you hours.

## The format, as dfu-util 0.11 actually parses it

```
offset  size  field
0       5     "DfuSe" magic
5       1     bVersion = 0x01
6       4     dwFileSize = TOTAL file size (header+targets+suffix+CRC included)
10      1     bTargets (usually 1)
11      274   target prefix:                 ← NOT the 271 bytes of the ST spec PDF!
  +0    6     "Target"
  +6    1     bAlternate
  +7    1     bNamed = 1
  +8    3     3 NUL bytes (dfu-util skips over them)
  +11   255   szTargetName, NUL-padded
  +266  4     dwTargetSize (bytes of ALL elements that follow)
  +270  4     dwNbElements                   ← dfu-util reads nb elements at +270
285     N     elements, one after the other; each:
  +0    4     dwElementAddress (flash address)
  +4    4     dwElementSize (must be a multiple of the 2 KiB page)
  +8    N     payload
…       12    DFU suffix: bcdDevice(2) idProduct(2) idVendor(2) bcdDFU(2) "UFD"(3) bLength=16(1)
…       4     CRC32
```

## Rules that actually matter

1. **`bcdDFU` must be `0x011A`** (DfuSe 1.1a). `0x0100` is rejected by dfu-util
   *before any device I/O* with "Only DfuSe file version 1.1a is supported".
   Many generators get this wrong.
2. **Target prefix is 274 bytes**, with `dwNbElements` at offset +270 — not the
   271-byte prefix from the old ST DfuSe spec PDF (some scripts floating around
   build 271 → dfu-util mis-parses the element count and size).
3. **Suffix CRC** = `~crc32(everything before the CRC field)`, computed with
   init `0xffffffff` and **no final XOR** (dfu-util's `crc32_byte`). In Python:
   `(~zlib.crc32(body)) & 0xFFFFFFFF`.
4. **`dwFileSize` includes the 16-byte suffix** (12 suffix bytes + 4 CRC bytes).
5. **Element addresses and sizes must be 2 KiB aligned** (flash page size).
6. **Multi-element containers are fine**: dfu-util downloads each element in
   order, and the AT32 ROM DFU accepts the DfuSe SET-ADDRESS pointer +
   ERASE-per-page + data sequence. One container can carry
   app + config + calibration in a single command.
7. The device reports `wTransferSize=2048`; passing `-t 1024` to dfu-util is
   the safe, tested choice.
8. alt setting 0 = whole 256 KB flash; alt setting 1 = option bytes
   (`0x1FFFF800`) — **never download to alt 1** (FAP lives there).

## Erase behavior

For a DfuSe download, **dfu-util sends `DFU_DNLOAD` ERASE (0x41) per 2 KiB page
before writing the first chunk of that page** — the erase happens on-device.
Consequences:

- a container whose payload is all `0xFF` over a region *is* an erase container;
- overwriting a valid app with a same-size image needs no separate erase step;
- the vendor IAP auto-erases the 70 app pages on entering boot mode anyway.

## Tools

- [`tools/make_dfuse.py`](../tools/make_dfuse.py) — builds single- or
  multi-element DfuSe containers that dfu-util 0.11 accepts, with a
  parse-like-dfu-util selfcheck. Regenerates every container we used
  byte-identically.
- [`tools/make_erase_dfu.py`](../tools/make_erase_dfu.py) — convenience wrapper
  that builds an erase container for an address+page-count.
- Known-bad: `make_config_erase_dfu.py` from community repos packs a 271-byte
  prefix — do not use its output with dfu-util 0.11.
