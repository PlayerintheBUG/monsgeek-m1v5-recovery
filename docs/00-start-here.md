# Start here — is your M1 V5 (HE) keyboard dead?

This page helps you decide what to do in 5 minutes. It assumes the keyboard is a
MonsGeek M1 V5 **TMR / HE** variant (Hall-effect switches, RongYuan RY5088 MCU).
See [`01-hardware.md`](01-hardware.md) to identify it.

## Symptom → action table

| Symptom | Meaning | Action |
|---|---|---|
| Works normally (enumerates as `38ee:0040`) | healthy | nothing to do here |
| Crash-loops on USB: device appears/disappears every ~2 s, kernel logs `-32`/`-71` errors, never enumerates | application firmware is broken; bootloader is fine | go to [§ ROM DFU recovery](#rom-dfu-recovery) |
| Enumerates as **`3151:502A` "USB KEYBOARD BOOT"** and *stays* | vendor IAP boot mode: no valid application found | the board is recoverable — see [§ IAP boot mode](#iap-boot-mode) |
| Enumerates as **`2e3c:df11` "Artery-Tech DFU in FS Mode"** | mask-ROM DFU is already active (you bridged BOOT1) | you can dump/flash — see [`04-rom-dfu-recovery.md`](04-rom-dfu-recovery.md) |
| Nothing at all, no USB event in `journalctl -k -f` | cable/port/5 V problem, or USB data lines damaged | try another cable + rear motherboard port first |

Verify what the OS sees:

```bash
lsusb                                   # look for 38ee:0040 / 3151:502A / 2e3c:df11
sudo dmesg -w                           # or: journalctl -k -f
```

## ROM DFU recovery

Full step-by-step guide: [`04-rom-dfu-recovery.md`](04-rom-dfu-recovery.md).

Short version:

1. Enter mask-ROM DFU: bridge the **BOOT1** test pad to **3.3 V** (the *square*
   hole of header **J2**) with a paperclip *while plugging the USB cable*.
   → device shows as `2e3c:df11`. This bypasses all firmware, so it works even on
   a fully dead app.
2. **Dump first** (256 KB, twice, compare). This is your safety net and your
   source for building restore images.
3. Erase only the app region (`0x08005000–0x08027FFF`) — the bootloader, config
   and Hall calibration stay untouched.
4. Write a known-good app image and reboot.

## IAP boot mode

If the device already enumerates as `3151:502A` (vendor IAP boot), the app is
gone but the board is not bricked:

- The vendor updater (`ry_upgrade.exe`, obtained from AKKO support) can flash a
  full image in this mode — works fine under Wine on Linux in our experience
  (see the [case study](../case-study/2026-12-03-brick-and-recovery.md)).
- Or you can write a known-good app image yourself from ROM DFU — the IAP checks
  the app header at every boot and jumps to it if valid
  ([`02-boot-process.md`](02-boot-process.md)).

## Where does a known-good app image come from?

Options, in order of trust:

1. **Dump of a working unit** (same model!) — the owner of a healthy keyboard can
   dump it in ROM DFU (read-only!) and share it *privately*. See
   [`tools/dump_flash.sh`](../tools/dump_flash.sh).
2. **Your own previous dump**, if you made one.
3. **Official vendor firmware** via `ry_upgrade.exe` (Windows, or Wine) — the
   sanctioned path; also rewrites config.

We cannot ship firmware images in this repository (see
[`DISCLAIMER.md`](../DISCLAIMER.md)).

## Golden rules

1. **Dump before any write.** No exceptions.
2. Erase/write **only** the region you diagnosed. Minimal touch wins.
3. Never touch `0x08000000–0x08004FFF` (bootloader) or option bytes (alt 1).
4. Stop on the first unexpected error and re-read the dump.
5. Hall calibration is per-unit physics — never copy it between boards.
