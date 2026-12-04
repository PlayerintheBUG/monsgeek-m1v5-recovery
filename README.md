# MonsGeek M1 V5 (HE/TMR) — community knowledge base

Public documentation and tools for **recovering, flashing and understanding** the
MonsGeek M1 V5 keyboard with Hall-effect (TMR / "HE") switches — the RongYuan
**RY5088** based variant (Artery **AT32F405** Cortex-M4F core).

Everything here was learned by hands-on recovery of a bricked M1 V5 TMR ISO
(December 2026) plus static analysis of the firmware. It exists so that the next
person (or the next AI agent) with a dead M1 V5 does not have to rediscover it.

> **Status of this document set:** community-maintained, not affiliated with
> AKKO / MonsGeek / RongYuan. Read [`DISCLAIMER.md`](DISCLAIMER.md) first.

## What's inside

| Path | Content |
|---|---|
| [`docs/00-start-here.md`](docs/00-start-here.md) | Read-me-first: decision tree for a dead keyboard |
| [`docs/01-hardware.md`](docs/01-hardware.md) | PCB, J2 header, BOOT1 pad, mode switch (with photos) |
| [`docs/02-boot-process.md`](docs/02-boot-process.md) | How the RY5088 decides what to boot (verified at instruction level) |
| [`docs/03-flash-map.md`](docs/03-flash-map.md) | Complete 256 KB flash map (bootloader, app, config, calibration) |
| [`docs/04-rom-dfu-recovery.md`](docs/04-rom-dfu-recovery.md) | **The full recovery procedure** that unbricked our unit (paperclip + dfu-util) |
| [`docs/05-dfuse-and-dfu-util.md`](docs/05-dfuse-and-dfu-util.md) | DfuSe format rules for dfu-util 0.11 (the pitfalls that cost us hours) |
| [`docs/06-storage-layout.md`](docs/06-storage-layout.md) | Config / keymap / profiles / Hall calibration layout |
| [`docs/07-firmware-internals.md`](docs/07-firmware-internals.md) | Firmware architecture from disassembly (startup, IRQs, flash self-programming, reboot-to-bootloader) |
| [`docs/08-usb-protocol.md`](docs/08-usb-protocol.md) | USB deep dive: OTG_HS controller, compressed descriptor blob (+ decompressor port), descriptors, EP0/HID architecture, vendor config & lighting commands |
| [`docs/09-firmware-versions.md`](docs/09-firmware-versions.md) | V402 vs V501 observations, official package structure |
| [`docs/10-faq.md`](docs/10-faq.md) | FAQ + troubleshooting |
| [`tools/`](tools/) | Our own scripts: DfuSe builder, dump/verify helpers, udev rule |
| [`case-study/`](case-study/) | The full 2026-12 brick → recovery case study (methodology + timeline) |

## The 30-second version

A bricked M1 V5 TMR (crash-looping on USB, never enumerating) can be fully
recovered **from Linux, without vendor software**:

```
paperclip bridge BOOT1 pad ↔ 3.3 V (square hole of J2) while plugging USB
  → ROM DFU appears as 2e3c:df11
  → dfu-util dump (backup!), erase app region, write a known-good app image
  → unplug/replug → keyboard is back
```

Details: [`docs/04-rom-dfu-recovery.md`](docs/04-rom-dfu-recovery.md).

## Related work

- [heeen/monsgeek-akko-linux](https://github.com/heeen/monsgeek-akko-linux) — Linux
  flashing tooling and donor firmware research for these keyboards (the starting
  point of our investigation).
- The official `ry_upgrade.exe` Windows updater sent by AKKO support is the only
  sanctioned source of vendor firmware images; this repository deliberately
  **does not contain any vendor firmware or vendor binaries**
  (see [`DISCLAIMER.md`](DISCLAIMER.md)).

## License

Code in [`tools/`](tools/): MIT. Documentation: CC BY-SA 4.0.
