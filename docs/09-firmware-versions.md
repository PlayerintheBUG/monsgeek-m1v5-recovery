# Firmware versions and the official package

## Versions seen in the wild (M1 V5 TMR/HE, dev_id 4211)

| Version | Notes |
|---|---|
| v402 | shipped on early units; donor dumps circulate in community repos. A v402 write attempt on our unit produced a crash-looping app (see [case study](../case-study/2026-12-03-brick-and-recovery.md)). Statically, a v402 app uses the same `.data` compression scheme as V501 but **enumerates as `3151:5030`, bcdDevice `0x0402`** — see [`08-usb-protocol.md`](08-usb-protocol.md) §10. |
| v407 / v408 | present in community donor firmware sets (different dev_ids: 2949) |
| **V501** | the official package AKKO support sends for dev_id 4211 on request; `bcdDevice=5.01` over USB; installed happily over an erased app |

> Version numbers are *not* interchangeable across dev_ids: packages are keyed
> to the device ID (`tool_config.json` → `"id": 4211`). Donor firmware from
> another dev_id/model is a gamble (see below).

## The official package layout

`ry_upgrade.exe` (RyUpgrade Tool 1.2.12) + `resources/`:

- `tool_config.json` — targeting: `id` (dev_id), `merge_upgrade: true` (the IAP
  rewrites boot+app+config in one go), `unlimited_boot: true`, upgrade over USB.
- `support_config.json` — the device table for the driver/updater: lists USB
  VID/PID pairs per product family and names the boot method per boot USB ID —
  our boot interface `3151:502A` is listed as method **`RY5088`**.
- `x1.dat` … `x7` — **encrypted** payloads (the firmware images/resources). The
  installer decrypts them internally; they are WinZip-AES archives
  (PBKDF2-HMAC-SHA1, 1000 iterations, AES-CTR). We do not publish them or their
  plaintext ([`DISCLAIMER.md`](../DISCLAIMER.md)).

## Observed V501 installer behavior (on a real recovery)

- Writes **only the app region** `0x08005000–0x08027FFF` on our unit: IAP and
  mailbox were byte-identical before/after the install.
- Rewrites **user data** (defaults for the new version) and the per-key
  *settings* part of the calibration region; the physical per-key Hall baseline
  record stays untouched.
- Reboot into the app at the end (device re-enumerates as `38ee:0040`).

## V501 image facts (from disassembly)

- Vector table `0x08005200`, SP `0x200126F0`, reset `0x080054F9`, 16 system +
  104 external slots (6 with real handlers).
- App code ends ≈ `0x08026000`.
- Identifies itself as ` M1 V5 HE BT1`, `MonsGeek Keyboard`; HID interfaces
  `Keyboard Config` (vendor config) + `Keyboard Interface`.
- USB descriptors are stored **compressed** in the image
  ([`08-usb-protocol.md`](08-usb-protocol.md)).

## Caution: donor firmware from other models

Community donor images (`flash_256k.bin` etc.) come from *other* dev_ids (2679,
2949). Flashing a donor **app** to an M1 V5 TMR in an emergency is a judgment
call:

- plausible failure: wrong keymap/matrix, wrong Hall table version, features
  that assume a different layout;
- the app header chip-ID string is the same (`AT32F405 8KMKB`), so the IAP will
  happily boot it;
- you can always erase the app again and try something else — that's the beauty
  of app-only bricks.

Never flash another unit's **calibration** record, and never flash another
unit's **bootloader**.
