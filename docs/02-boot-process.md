# Boot process of the RY5088 (AT32F405)

This page documents what happens between power-up and a running keyboard. It was
**verified at instruction level** by disassembling the vendor IAP (bootloader)
from a donor dump and cross-checked against the behavior of a bricked unit.

## The three boot stages

```
power/reset
   └─> 1. Mask ROM DFU   (fixed in silicon, 2e3c:df11)
           │  entered only when BOOT1 is HIGH at reset (paperclip trick)
           │  otherwise falls through immediately
           ▼
       2. Vendor IAP     (flash 0x08000000-0x08004FFF, USB 3151:502A)
           │  decides: stay in IAP  or  jump to the app
           ▼
       3. Application    (flash 0x08005000-0x08027FFF, USB 38ee:0040)
```

## Stage 1: mask ROM DFU (`2e3c:df11`)

- Lives in silicon, cannot be erased or corrupted by anything we do.
- Samples **BOOT1** at reset. High → DFU mode; low → normal boot.
- In DFU mode it exposes the whole 256 KB flash as alt setting 0 and the option
  bytes as alt setting 1 (never touch the latter).
- It never erases anything by itself. Writes erase page-by-page on demand.

## Stage 2: vendor IAP (`3151:502A` "USB KEYBOARD BOOT")

The IAP decides between "stay in boot mode" and "run the app" with this logic
(reconstructed from Thumb-2 disassembly of the IAP):

```
boot_mode = 1 (stay in IAP, USB 3151:502A)
   if mailbox @0x08004800 == 0x55AA55AA            ← app asked to reboot into bootloader
   or memcmp(chip-ID @0x08005000, "AT32F405 8KMKB", 14) != 0   ← app region erased/invalid
else
   jump to app entry (vector table at 0x08005200, code from 0x08005200)
```

Corollaries (all observed in practice):

- **Erasing the app does not brick the board** — it makes the IAP stay in boot
  mode. That is the recovery exit: after an app-only erase the device reliably
  enumerates as `3151:502A`.
- **The app can request a reboot into the bootloader** by writing `0x55AA55AA`
  to the mailbox at `0x08004800` and resetting. This is exactly what the vendor
  updater triggers before flashing. See
  [`07-firmware-internals.md`](07-firmware-internals.md) for the app-side code.
  ⚠️ Note: the vendor's command that does this **also erases the user-config
  page and 8 calibration pages** — if you care about your keymap/calibration,
  prefer entering boot mode by erasing only the app region from ROM DFU.
- On entering boot mode the IAP **auto-erases the app region**
  (`0x08005000–0x08027FFF`, 70 pages, helper at IAP offset `0x420`) *before*
  initializing USB. Erasing an already-erased page is a no-op, so this is
  harmless — but it means you cannot keep a half-written app "dormant" across a
  boot-mode visit.

## Stage 3: application (`38ee:0040`)

- Vector table at `0x08005200`: initial SP `0x200126F0`, reset handler
  `0x080054F9` (Thumb). 16 system + 104 external slots; only 6 external IRQs
  have real handlers — 3, 12, 16, 30, 54 and **77 (OTG_HS, the USB device
  interrupt)** (see [`07-firmware-internals.md`](07-firmware-internals.md)).
- The header string `AT32F405 8KMKB` at `0x08005000` doubles as the chip-ID the
  IAP checks — this is why an erased app = stay-in-IAP.
- Firmware identifies itself as ` M1 V5 HE BT1` / `MonsGeek Keyboard`
  (see [`07-firmware-internals.md`](07-firmware-internals.md)).

## What this means for recovery

| You want to… | Do this |
|---|---|
| Save the current flash | ROM DFU (BOOT1 bridge) → `dfu-util -U` |
| Unbrick a crash-looping board | ROM DFU → erase app → write known-good app |
| Get into the vendor updater | erase app (or bridgeless boot if app already gone) → replug → `3151:502A` → run the updater |
| Undo a bad config write | ROM DFU → restore config/calibration regions from your dump |
