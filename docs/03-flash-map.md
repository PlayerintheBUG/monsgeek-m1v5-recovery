# Flash map (256 KB, 2 KiB pages)

Verified by reading back the full flash of a working unit via the mask-ROM DFU
and diffing across a firmware change. File offsets below are for a 262,144-byte
dump (offset 0 = flash address `0x08000000`).

```
0x08000000 ┌─────────────────────────────────────────────┐
           │ IAP / bootloader (vendor, ~20 KiB used)      │ NEVER write
0x08004800 │   └ mailbox flag (0x55AA55AA = enter IAP)    │
0x08004FFF ├─────────────────────────────────────────────┤
0x08005000 │ App header: "AT32F405 8KMKB" (chip-ID)       │
0x08005200 │   vector table (SP, reset, 104 ext. IRQs)    │ APPLICATION
           │   code + rodata                              │ 70 pages
0x080259AC │   compressed .data (683 B → 1 460 B in RAM,
           │   contains the USB descriptors)
0x08027FFF ├─────────────────────────────────────────────┤
0x08028000 │ USER DATA: header + keymap profiles          │
           │   (0x28800+0x800·n) + slot pages + RGB page  │ CONFIG /
0x0802F800 │   per-key RGB (3 B/key)                      │ KEYMAP
0x0802FFFF ├─────────────────────────────────────────────┤
0x08030000 │ empty (all 0xFF) — 8 KiB gap                 │ never write
0x08031FFF ├─────────────────────────────────────────────┤
0x08032000 │ CALIBRATION region:                          │
0x08032800 │   ADC rest/pressed tables (126 × u16)        │ CALIBRATION
0x08033000 │   key-class page                             │ + PER-KEY
0x08033800 │   per-key parameter blocks (4 KiB × 4,       │ SETTINGS
           │   one per profile)                           │
0x080377FF ├─────────────────────────────────────────────┤
0x08037800 │ empty (all 0xFF)                             │
0x0803FFFF └─────────────────────────────────────────────┘
```

## Notes

- **2 KiB is the erase page size.** Writes are done to freshly erased pages;
  dfu-util issues an ERASE (0x41) per 2 KiB page before writing.
- The **mailbox** at `0x08004800` lives *inside* the IAP region but is the one
  word the *application* is allowed (expected!) to write: `0x55AA55AA` means
  "reboot into bootloader". After any reset without that magic it reads back as
  `0xFFFFFFFF`.
- The **app header** `AT32F405 8KMKB` is both a firmware tag and the chip-ID the
  IAP checks: an erased app region is *the* signal for "stay in boot mode".
- **User data** (`0x08028000`) holds keymap/config and is device-unique (macros).
  The vendor updater rewrites it (`merge_upgrade`), wiping your keymap — keep a
  dump. Layout: [`06-storage-layout.md`](06-storage-layout.md).
- The calibration region holds the **rest/pressed ADC tables** (`0x08032000` /
  `0x08032800`, 126 × u16), a **key-class page** (`0x08033000`) and **four 4 KiB
  per-key parameter blocks** (one per profile). Validity is marker-based
  (`66 99` for V501) — details and the v402→V501 marker change in
  [`06-storage-layout.md`](06-storage-layout.md). These tables are
  unit-specific physics: never copy them between boards.
- `0x08030000–0x08031FFF` and `0x08037800+` were empty (all `0xFF`) on our unit
  across two firmware versions — treat as scratch/never-write.

## Read-only safety

Everything above can be *read* with `dfu-util -U` without any risk:

```bash
dfu-util -a 0 -d 2e3c:df11 -s 0x08000000:262144 -U full_dump.bin
```

FAP (flash read protection) was **disabled** on our unit — a full read-back
returned real data. If yours is protected, the read returns garbage/all-FF:
stop and do not write anything.
