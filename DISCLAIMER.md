# Disclaimer & legal notes

## No affiliation

This is an independent community project. It is **not** affiliated with, endorsed
by, or connected to AKKO, MonsGeek, RongYuan (RY), Artery Technology, or any
keyboard vendor. "MonsGeek", "AKKO", "Artery" and product names are trademarks of
their respective owners; they are used here solely for identification.

## No vendor firmware, no vendor binaries

This repository intentionally does **not** contain:

- any vendor firmware image or flash dump (neither encrypted `x*.dat` resources
  nor decrypted images);
- the vendor updater `ry_upgrade.exe` or any other vendor binary — it is
  proprietary software; **do not ask us to add it**. Obtain the official update
  package directly from AKKO/MonsGeek support for your own device;
- any personal data from the unit we analyzed (keymaps, macros, calibration of
  the specific board).

The documentation describes *facts and procedures* (memory maps, protocols,
boot behavior, tool behavior) learned from lawful analysis of hardware we own,
for **interoperability and repair** purposes. If you are a vendor representative
and believe something here oversteps, please open an issue and we will fix it.

## You are responsible for your hardware

The recovery procedures here involve erasing and rewriting flash memory of your
keyboard. They worked on *our* unit; every board is different. Follow the guides
at your own risk:

- **Always dump before writing.** If you skip this, recovery from a mistake may
  be impossible.
- Never touch the bootloader region (`0x08000000–0x08004FFF`) unless you fully
  understand [`docs/02-boot-process.md`](docs/02-boot-process.md).
- Never use dfu-util's `:unprotect`, `:mass-erase`, or alt setting 1 (option
  bytes) on these keyboards.
- A failed bootloader write can hard-brick the device beyond USB recovery.

## Warranty

Opening the case and bridging test pads may void your warranty. Contact
AKKO/MonsGeek support first if your keyboard is under warranty.
