# Case study: bricked M1 V5 TMR ISO → fully recovered (2026-12-03)

A complete walkthrough of a real recovery: what broke, how we diagnosed it, the
decisions we made and why, and the timeline. Written so that a human **or an AI
agent with no prior context** can reproduce the reasoning, not just the commands.
(The narrative original, in Italian, is
[`la-nostra-storia-IT.md`](la-nostra-storia-IT.md).)

**Outcome:** ✅ keyboard fully recovered the same day; running official V501
firmware; owner typing on it during the documentation of this very case study.

## The incident

An M1 V5 TMR ISO (dev_id 4211) stopped enumerating after a firmware write
attempt: USB crash-loop — the device re-appeared every ~2 s and the kernel
logged `-32`/`-71` errors on every enumeration attempt. The application was
dead; the question was whether the bootloader survived.

## Methodology that made it work

1. **Two independent review rounds before touching the device.** We ran a
   proposal past 7 other LLMs, collected 7 reviews, answered the 10 best
   objections with evidence (PCB photos, multimeter measurements, instruction-
   level disassembly), then re-reviewed. This caught, among others: the wrong
   BOOT pin assumption from a vendor FAQ written for the *VIA* variant, and a
   wrong DfuSe target-prefix size (271 vs 274 bytes).
2. **Evidence levels.** Every claim got a label: *verified on this unit* /
   *verified on donor dump* / *community-reported* / *guess*. Decisions were
   allowed to depend only on the first two.
3. **Dump before any write.** Absolute rule. The dump confirmed the diagnosis
   AND gave us the pre-mortem state of every region.
4. **Minimal touch.** Erase exactly what is broken (app), never more. User data
   and calibration were preserved — and it paid off: they were never needed to
   be rewritten.
5. **Small verified steps.** Every write was followed by a read-back byte
   compare before proceeding.

## Timeline (one afternoon, ~3.5 h total)

| Time | Event |
|---|---|
| 13:55 | crash-loop captured in kernel log; diagnosis: dead app, bootloader status unknown |
| ~14:00–16:00 | research phase: vendor IAP disassembled (from a donor dump), ROM DFU entry path identified (BOOT1 pad + J2 square hole = 3.3 V), dfu-util DfuSe format rules verified against its source, proposal reviewed by 7 external LLMs + 7 reviewers, second round with verdicts |
| 16:09 | hardware: J2 pin 1 measured 3.277 V (square hole = 3.3 V), BOOT1 pad 0.010 V (pulled low) |
| 16:15 | **ROM DFU entered** with a paperclip bridge (`2e3c:df11`); full 256 KB dump, double read, byte-identical |
| 16:19 | dump analysis: IAP intact and identical to donor; app header present but firmware dead; FAP (read protection) disabled; user data + calibration structured and healthy |
| ~16:20 | decision: erase app region only (`0x08005000–0x08027FFF`, 70 pages); explicit NO to erasing user data/calibration, option bytes, mass-erase |
| ~16:22 | app region erased via DfuSe erase container; read-back verify: app all-0xFF, IAP/config/calibration byte-identical to pre-erase |
| 16:26 | replug without bridge → device enumerates **`3151:502A` "USB KEYBOARD BOOT"** and *stays* — app-only brick confirmed; bootloader healthy |
| 16:26–16:40 | official vendor updater (`ry_upgrade.exe`, package for dev_id 4211, firmware V501) run under **Wine on Linux** against the boot interface; it decrypts its own payload and reflashes |
| 16:40:19 | keyboard re-enumerates as **`38ee:0040`**, all keys verified; V501 running |
| ~17:20 | second ROM DFU session: post-recovery dump (double read, identical) for a full snapshot |
| ~17:30 | snapshot diff: IAP + mailbox untouched by the installer; user data + per-key settings rewritten (owner also recalibrated); physical Hall baseline record unchanged |
| later | restore containers built from the snapshot; this documentation |

## Key decisions and why

- **ROM DFU instead of the vendor IAP for the rescue.** The mask ROM cannot be
  corrupted and never erases on its own; the IAP *does* auto-erase the app
  region on entering boot mode. Starting from the most immutable stage maximizes
  the chance to keep evidence.
- **Erase the whole app region, not just the magic.** 2 KiB NOR pages: erasing
  only the header would also have invalidated the app, but a deterministic
  full-region erase matches exactly what the IAP does by itself. Same cost,
  fewer unknowns.
- **Do not erase user data / calibration.** Minimal-first: only if the dump had
  shown corruption. It hadn't.
- **Use the official updater for the firmware itself.** The V501 image for this
  dev_id exists only as an encrypted payload that only the vendor tool can
  decrypt; the tool also implements the flash protocol correctly. Under Wine it
  talks to the `3151:502A` boot interface without problems — no Windows
  installation needed.
- **Dump again after the recovery.** It turned a one-off fix into a permanent,
  self-contained restore point (and later, into this documentation).

## What we would do differently

- Make the dump *before* the first failed write attempt (obviously).
- Verify the DfuSe container against dfu-util's parser *before* being on the
  critical path — the 271-vs-274-byte prefix issue cost one round of debugging.
- Get the official V501 package from support *first* — we initially assumed the
  cloud would serve it; it does not (it did not exist on `iot_driver`).

## Evidence artifacts (private archive)

Full kernel logs, the dump files (private — they contain personal keymap data),
the LLM review transcripts, multimeter measurements and the annotated PCB photo
are kept in the maintainer's private archive; only sanitized and factual
material is published here. PCB landmarks:
[`pcb-photos/pcb-boot1-j2.jpg`](pcb-photos/pcb-boot1-j2.jpg).
