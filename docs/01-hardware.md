# Hardware: MonsGeek M1 V5 TMR / HE ("black gradient")

## Identification

| Item | Value |
|---|---|
| Model | MonsGeek M1 V5 TMR ISO (Hall-effect / "HE" switches), 83 keys + volume knob |
| Firmware self-identification | string ` M1 V5 HE BT1` inside the app image |
| dev_id (vendor cloud) | `4211` (shown by the vendor driver; firmware package name contains it) |
| Main MCU | RongYuan **RY5088** — an Artery **AT32F405** (Cortex-M4F) in LQFP64 with vendor boot ROM / IAP, marked `RY5088 SC42C-000` on the package |
| Radio | second large QFN near the main MCU (2.4 GHz / Bluetooth co-processor, vendor unknown); linked to the main MCU over **SPI3+DMA1** — *not* the USB owner: the wired USB device runs on the RY5088's own OTG_HS controller (see [`07-firmware-internals.md`](07-firmware-internals.md), [`08-usb-protocol.md`](08-usb-protocol.md)) |
| Crystal | 28 MHz main crystal next to the RY5088 (a second, small can crystal `Y2` sits near it — likely 32.768 kHz, unverified) |
| Flash | 256 KB on-chip (the AT32F405's internal flash), 2 KiB erase pages |
| USB IDs | app: `38ee:0040` · vendor IAP boot: `3151:502A` · mask-ROM DFU: `2e3c:df11` |

## PCB landmarks (top side, near the USB connector)

![PCB: J2 header and BOOT1 pad](../case-study/pcb-photos/pcb-boot1-j2.jpg)

Left of center, printed in silk:

- **`J2`** — 5 through-holes in a row:
  - the **SQUARE hole is pin 1 = 3.3 V** (measured 3.28 V with the board running);
  - the hole at the opposite end is GND;
  - the middle pins carry SWD (do **not** use them casually — a bad SWD sequence
    can lock the debug port).
- **`BOOT1`** — a standalone round test pad with silk `BOOT1`, pulled low
  (measured 0.01 V) during normal operation.
- **`TX`** — a second round test pad (serial traffic of the radio link, useful
  for protocol sniffing).

## Entering the mask-ROM DFU (the paperclip trick)

The AT32 mask ROM samples BOOT1 (BOOT0 in Artery terms) at reset. On this board
the pad is *not* connected to the mode switch — you bridge it manually:

1. Power switch under CapsLock → **middle** (wired mode).
2. Use a **rear motherboard USB port** (avoid hubs; watch `journalctl -k -f` —
   the port must show as e.g. `usb 1-12`, *without* a dot like `1-5.2`).
3. With a paperclip, bridge **BOOT1 pad ↔ square hole of J2 (3.3 V)** *while*
   plugging the USB cable; hold ~3 s; release as soon as
   `lsusb` shows `2e3c:df11` "Artery-Tech DFU in FS Mode".
4. The bridge is only sampled at reset — after boot it does nothing.

This is completely safe: mask ROM cannot be overwritten, and the ROM DFU itself
never erases anything on its own (the vendor IAP does).

## Mode switch

The 3-position switch under CapsLock selects wired / 2.4 GHz / Bluetooth(-ish)
positions. During flash operations keep it in the **middle** (wired) position —
this is also the vendor FAQ recommendation for the VIA variant of this board.

## Opening the case

Ball-catch clips around the perimeter — no screws. Lift the plate gently; the
PCB sits in a foam tray. Unplug nothing else; the battery is accessible but
leave it connected unless you need to isolate power.

## Photos

See [`case-study/pcb-photos/`](../case-study/pcb-photos/) for annotated PCB
photos of J2 and BOOT1.
