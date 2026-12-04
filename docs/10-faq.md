# FAQ & troubleshooting

## The keyboard crash-loops on USB (`-32` / `-71`, never enumerates)

App firmware is broken. Go to [`00-start-here.md`](00-start-here.md) →
[`04-rom-dfu-recovery.md`](04-rom-dfu-recovery.md). The board is not dead.

## `dfu-util` says "No DFU capable USB device available"

- Is `lsusb` showing `2e3c:df11`? If not, the BOOT1 bridge didn't take: bridge
  the pad to the **square** J2 hole (3.3 V) exactly while plugging the cable,
  hold ~3 s.
- Front-panel / hub ports often fail: use a rear motherboard port.
- Permissions: install the udev rule (see
  [`04-rom-dfu-recovery.md`](04-rom-dfu-recovery.md)) or run dfu-util with sudo.

## `dfu-util` rejects my `.dfu` file ("Only DfuSe file version 1.1a is supported")

Your container has `bcdDFU = 0x0100`. Rebuild with
[`tools/make_dfuse.py`](../tools/make_dfuse.py) — see
[`05-dfuse-and-dfu-util.md`](05-dfuse-and-dfu-util.md) for every format gotcha.

## Can I flash the firmware from Linux without the vendor tool?

Yes, **if** you have an app image (your own prior dump, or a dump of a healthy
same-model unit): ROM DFU → erase app → `dfu-util -D`. What you cannot do
without the vendor tool is *decrypt* the official `x*.dat` packages — those are
for `ry_upgrade.exe` (Windows or Wine).

## Will recovery erase my keymap/macros?

Not if you only erase the app region. User data (`0x08028000+`) survives an
app-only erase. It *is* rewritten by the official installer (`merge_upgrade`)
and by a donor full-image flash — keep a dump beforehand.

## Are the Hall settings lost if I erase the calibration region?

Erasing calibration forces a fresh per-key calibration pass from the vendor
driver. Never erase the physical baseline record (`0x08032800`) as a "fix" —
it is measured physics of *your* switches. The vendor driver's "recalibration"
does not rewrite it anyway.

## My keyboard shows `3151:502A` and stays — is it bricked?

No. That's the vendor IAP boot mode: there is no valid app. Flash one
(updater or dfu-util) and it will boot. See
[`02-boot-process.md`](02-boot-process.md).

## Can I dump the flash of a *working* keyboard to help a friend?

Yes — it's read-only and safe: enter ROM DFU and use
[`tools/dump_flash.sh`](../tools/dump_flash.sh). Two warnings:
- the dump contains your keymap/macros (personal data) and your unit's Hall
  calibration; share the **app region** (`0x5000`, 143,360 bytes) rather than
  the whole flash, or strip the private regions first;
- never write another unit's calibration or bootloader.

## Is entering ROM DFU with a paperclip risky?

No: the mask ROM is in silicon and the ROM DFU never erases anything by
itself. The only genuinely risky operations are writing the IAP region and
touching option bytes — which our guides never do.

## Does this work for the VIA/QMK variant of the M1 V5?

The VIA variant is a different board (different MCU family, QMK/VIA
bootloader). Our BOOT1/J2 bridge and DFU IDs are for the **TMR/HE** RY5088
variant. Check [`01-hardware.md`](01-hardware.md) for the identifiers before
applying anything.

## Tools referenced

| Tool | Purpose |
|---|---|
| [`tools/dump_flash.sh`](../tools/dump_flash.sh) | double-read dump + verify |
| [`tools/verify_dump.py`](../tools/verify_dump.py) | parse a dump: regions, magic, vectors, calibration records |
| [`tools/make_dfuse.py`](../tools/make_dfuse.py) | build DfuSe containers (single/multi element) |
| [`tools/make_erase_dfu.py`](../tools/make_erase_dfu.py) | build an erase container for N pages |
| [`tools/udev/70-artery-dfu.rules`](../tools/udev/70-artery-dfu.rules) | udev rule for the ROM DFU |
