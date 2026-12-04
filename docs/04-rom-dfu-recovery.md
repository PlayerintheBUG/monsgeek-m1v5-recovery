# ROM DFU recovery guide (Linux, no vendor software)

This is the procedure that unbricked our M1 V5 TMR in ~30 minutes. It uses only
`dfu-util` and a paperclip. **Read [`DISCLAIMER.md`](../DISCLAIMER.md) first.**

## Prerequisites

- Linux with `dfu-util` 0.11 (`sudo pacman -S dfu-util` on Arch/CachyOS).
- A paperclip (or a short wire).
- For flashing: a **known-good app image for the same model** (a dump from a
  healthy unit, or a full dump you made before the accident). This repo ships
  *no* firmware — see [`00-start-here.md`](00-start-here.md).

Optional but recommended, so `dfu-util` works without sudo:

```bash
sudo tee /etc/udev/rules.d/70-artery-dfu.rules >/dev/null <<'EOF'
# Artery AT32 mask-ROM DFU (RongYuan RY5088 keyboards: MonsGeek/AKKO M1 V5 ...)
SUBSYSTEM=="usb", ATTRS{idVendor}=="2e3c", ATTRS{idProduct}=="df11", MODE="0666"
EOF
sudo udevadm control --reload-rules
```

(a copy is in [`tools/udev/70-artery-dfu.rules`](../tools/udev/70-artery-dfu.rules))

## Step 1 — enter mask-ROM DFU

1. Mode switch under CapsLock → **middle** (wired).
2. Rear motherboard USB port, no hubs. Open `journalctl -k -f` in a terminal.
3. Bridge **BOOT1 pad ↔ square hole of J2 (3.3 V)** with a paperclip *while
   plugging the cable*; hold ~3 s; release when `lsusb` shows
   `2e3c:df11`. Landmarks: [`01-hardware.md`](01-hardware.md).
4. Max 3 attempts, then stop and re-check the bridge points.

Expected kernel messages:

```
usb 1-12: New USB device found, idVendor=2e3c, idProduct=df11
```

## Step 2 — DUMP FIRST (mandatory, read-only)

```bash
mkdir -p /tmp/m1v5 && cd /tmp/m1v5
dfu-util -a 0 -d 2e3c:df11 -s 0x08000000:262144 -U dump_1.bin
dfu-util -a 0 -d 2e3c:df11 -s 0x08000000:262144 -U dump_2.bin
cmp dump_1.bin dump_2.bin && sha256sum dump_1.bin
```

- `dump_1.bin` must be exactly **262,144** bytes and both reads identical.
- If the read fails or returns all-`0x00`/`0xFF` (read protection active):
  **STOP. Do not write anything.**
- Analyze before writing: [`tools/verify_dump.py`](../tools/verify_dump.py)
  prints the region map from any dump. Key offsets are in
  [`03-flash-map.md`](03-flash-map.md).
- Copy the dumps somewhere permanent. They are your only backup.

## Step 3 — diagnose

Typical brick: app region damaged, everything else fine. Check with
[`tools/verify_dump.py`](../tools/verify_dump.py):

- app header magic `AT32F405 8KMKB` at offset `0x5000` present or erased?
- IAP region `0x00000–0x04FFF` intact (compare with a healthy dump if you have one)?
- user data `0x28000` and calibration `0x32000` look structured (not all-FF)?

## Step 4 — erase the app region only

The erase is performed *by the device* (dfu-util sends an ERASE command per
2 KiB page). Build an erase container for the app region
(`0x08005000`, 70 pages) with our tool:

```bash
python3 tools/make_erase_dfu.py 0x08005000 70 erase_app.dfu
dfu-util -a 0 -d 2e3c:df11 -t 1024 -D erase_app.dfu
```

Nothing outside `0x08005000–0x08027FFF` is touched. (The vendor IAP erases the
same 70 pages by itself whenever it enters boot mode — this step makes the
erasure explicit and deterministic.)

Read-back verify (device stays in DFU, no replug needed):

```bash
dfu-util -a 0 -d 2e3c:df11 -s 0x08005000:176128 -U rb_app.bin
python3 - <<'EOF'
rb = open('rb_app.bin','rb').read()
assert len(rb) == 176128 and set(rb) == {0xFF}, "app region not fully erased!"
print("app region fully erased ✓")
EOF
dfu-util -a 0 -d 2e3c:df11 -s 0x08000000:20480 -U rb_iap.bin     # must equal dump[0:20480]
dfu-util -a 0 -d 2e3c:df11 -s 0x08030000:65536 -U rb_tail.bin    # must equal dump[0x30000:0x40000]
```

## Step 5 — write a known-good app image

From a healthy-unit dump slice (offset `0x5000`, length `0x23000`):

```bash
python3 tools/make_dfuse.py healthy_app.bin 0x08005000 restore_app.dfu app_restore
dfu-util -a 0 -d 2e3c:df11 -t 1024 -D restore_app.dfu
```

(If you have a full restore container with several regions, e.g. our
`restore_working_v501.dfu` built from a post-recovery snapshot, one command
writes all elements in order — see
[`05-dfuse-and-dfu-util.md`](05-dfuse-and-dfu-util.md).)

## Step 6 — reboot test

Unplug (no bridge) → replug. Two healthy outcomes:

- app valid → enumerates as `38ee:0040` (done!), or
- app absent/invalid → enumerates as `3151:502A` "USB KEYBOARD BOOT" —
  then either run the official updater against it, or go back to step 5 with a
  valid image.

A crash-loop (`-32`/`-71`) after an app-only erase means something else is
wrong → stop, analyze the dump, do **not** blind-write.

## Recovery without any custom image (vendor path)

If you have no healthy dump: after step 4 the device sits in `3151:502A`
boot mode. Get the official update package for **your** dev_id from AKKO/MonsGeek
support and run `ry_upgrade.exe`:

- on native Windows, or
- under **Wine on Linux** (worked in our case study; the tool talks to the
  `3151:502A` HID boot interface).

The updater decrypts its `resources/x*.dat` payloads itself and rewrites
boot+app+config (`merge_upgrade`). Afterwards: replug, re-pair your keymap,
recalibrate in the vendor driver if keys feel off.

## What we deliberately did NOT do

- erase user data / calibration (not needed — and calibration is per-unit physics);
- touch option bytes (alt 1), `:unprotect`, `:mass-erase`;
- write to the IAP region.

All of the above are unnecessary for an app brick and only add risk.
