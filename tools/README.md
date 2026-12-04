# tools/ — our own scripts

All MIT-licensed, dependency-free (Python 3 standard library only, except
`dfu-util` itself). These are the tools we actually used (and validated) during
the 2026-12 recovery; see the
[case study](../case-study/2026-12-03-brick-and-recovery.md).

| Tool | What it does | Danger level |
|---|---|---|
| [`dump_flash.sh`](dump_flash.sh) | full 256 KB dump, double read + verify + SHA-256. Read-only. | none |
| [`verify_dump.py`](verify_dump.py) | map/validate a dump: regions, app header, vectors, calibration records; optional diff vs a second dump | none |
| [`make_dfuse.py`](make_dfuse.py) | build DfuSe `.dfu` containers (single or multi element) that dfu-util 0.11 actually accepts, with a parser-equivalent selfcheck | builds files only |
| [`make_erase_dfu.py`](make_erase_dfu.py) | build an erase container for `addr` + `npages` (device erases each 2 KiB page on download) | **the .dfu it builds erases flash when downloaded** |
| [`udev/70-artery-dfu.rules`](udev/70-artery-dfu.rules) | udev rule so the ROM DFU (`2e3c:df11`) is usable without sudo | none |

## Typical sequences

Dump (safe):

```bash
./dump_flash.sh
python3 verify_dump.py dump-*/dump_1.bin
```

Erase the app region (after a dump, after verifying the diagnosis):

```bash
python3 make_erase_dfu.py 0x08005000 70 erase_app.dfu
dfu-util -a 0 -d 2e3c:df11 -t 1024 -D erase_app.dfu
```

Write a known-good app image from a healthy dump slice:

```bash
python3 - healthy.bin <<'EOF'        # extract the app slice first
import sys
d = open(sys.argv[1], 'rb').read()
open('healthy_app.bin', 'wb').write(d[0x5000:0x28000])
EOF
python3 make_dfuse.py healthy_app.bin 0x08005000 restore_app.dfu app
dfu-util -a 0 -d 2e3c:df11 -t 1024 -D restore_app.dfu
```

## Safety notes

- Every flash write needs the **owner's explicit intent** and a fresh dump.
- After every write: read back and byte-compare against what you intended.
- Never write to `0x08000000–0x08004FFF` (bootloader) and never to alt setting 1.
