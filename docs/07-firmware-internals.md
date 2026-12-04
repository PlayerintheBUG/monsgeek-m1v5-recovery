# Firmware internals (from disassembly)

Static analysis of the V501 application image (ARM Cortex-M4F, Thumb-2) using
Capstone 5.0.7, cross-checked against the *AT32F402/405 Series Reference
Manual* (Rev 2.01, 2024.06.24) for peripheral names, base addresses and IRQ
positions. Labels: **[V]** = verified by disassembly/observation,
**[I]** = inferred (high confidence, not pinned to a single instruction),
**[open]** = unknown. Nothing vendor-owned is reproduced here beyond small
factual excerpts and addresses.

## Executive summary

The 256 KB flash hosts **two cooperating firmwares**:

1. the vendor **IAP/bootloader** (`0x08000000–0x08004FFF`), which boots the app
   unless the mailbox page says otherwise, and
2. the **application** (`0x08005000–0x08026200`), a poll-driven state machine
   with only **six** live interrupts — including the **USB device interrupt,
 serviced on-chip by the OTG_HS controller at `0x40040000`**. The second QFN
   on the PCB is *not* the USB owner; it is reached over an SPI3+DMA1 link
   (see [The co-processor link](#the-co-processor-link-v-code-i-identity)).

Persistent state (config, Hall calibration) is written by the app itself
through the on-chip flash controller; firmware updates are delegated to the
IAP through a one-word mailbox handshake.

## Startup chain [V]

```
reset 0x080054F8
  └─ SystemInit 0x08013770      FPU enable (CPACR), CRM clocks, VTOR
      └─ main 0x080053E0        CRT wrapper, NOT the app:
           ├─ scatter-load 0x0800541C   decompress .data (683 B @0x080259AC → 1460 B @0x20000000)
           ├─ zero-fill  0x08005478     .bss (0x200005B4–0x200126F0)
           ├─ FPSCR = 0x03000000
           └─ tail-jump → app entry 0x08016FAC
                ├─ nvic_vector_table_set(0x08005200)   (VTOR = 0x08005200)
                ├─ clock_config 0x08019458             HEXT × 72 / 4 = 216 MHz
                ├─ ERTC wake + EXINT line 22 init
                ├─ NVIC: ext 3, 12, 16, 30, 54 (USB init adds ext 77 later)
                ├─ TMR4 (200 Hz), TMR6 (8 kHz), TMR3 (1 ms tick source) init
                ├─ DMA1 CH6 + ADC1 + GPIOA/B/C + SPI3 pins
                └─ main loop @ 0x08017080  (poll state machine, state @0x2000C064)
```

**The compressed blob**: the app's `.data` section is stored LZ-compressed in
flash (`683 B` at `0x080259AC`, expanding to exactly `1460 B` = `0x5B4` at RAM
`0x20000000`) and is decompressed at every boot by the Keil scatter-load
decompressor at `0x0800541C` (not by a C++ constructor — the decompression
happens in `__scatterload`, before any constructor runs). The zero-fill entry
(`0x08005478`) covers `0x200005B4–0x200126F0`, and `0x200126F0` is precisely
the initial SP in the vector table — the decompressed image is the whole
`.data`+`.bss` of the app. The USB/HID descriptors live in this section —
which is why they cannot be found or patched as plain bytes in flash
(see [`08-usb-protocol.md`](08-usb-protocol.md) §3 for the algorithm and a
Python port).

## Clock tree [V]

- CRM at `0x40023800`; PLL config `HEXT × 72 / 4` → **SCLK = 216 MHz**
  (for a 12 MHz HEXT).
- PWC `+0x10 |= 3` (required boost above ~200 MHz), flash wait-states `PSR=0x156`.
- ⚠️ Open question: the PCB crystal marked near the radio reads `28.000`; the
  PLL math implies **12 MHz** for the RY5088 — likely two different crystals
  (radio vs MCU). Not yet resolved.

## Interrupt architecture [V]

The vector table at `0x08005200` has 16 system + **104 external slots**
(table ends `0x080053CC`); `VTOR` is set to `0x08005200` at boot
(`nvic_vector_table_set` at `0x08017318`, called with `0x08005200`), so the
flash table **is** the live table — no RAM relocation. Unused slots are `0`
or point to a default self-loop handler. Only **six** external IRQs have real
handlers. Positions below follow the AT32F402/405 reference manual:

| Ext position | VT word | Handler | Peripheral / role |
|---|---|---|---|
| 3  | 19 | `0x08007230` | ERTC wakeup + EXINT line 22 (sleep/wake timing) |
| 12 | 28 | `0x0800700C` | **DMA1 CH2** (request-mapped to SPI3_RX) — SPI3 service (co-processor link) |
| 16 | 32 | `0x08007070` | **DMA1 CH6** ← TMR3 — 1 ms system tick (ms counter at `0x20009E88`) |
| 30 | 46 | `0x08013808` | **TMR4** overflow — 200 Hz (key scan/debounce) |
| 54 | 70 | `0x08013880` | **TMR6** overflow — 8 kHz (fast loop; Hall-sampling class) |
| 77 | 93 | `0x0801271C` | **OTG_HS global** — the USB device interrupt (see below) |

Timers: TMR3 `0x40000400`, TMR4 `0x40000800` (PSC 4999/ARR 215), TMR6
`0x40001000` (PSC 124/ARR 215). SysTick is never programmed.

### The USB interrupt path [V]

The on-chip **OTG_HS** controller (base `0x40040000`, reference-manual name)
is the wired USB device peripheral, used by *both* the IAP and the app:

```
ext 77 (VT word 93) → 0x0801271C:
    ldr r0, =0x40040000        ; OTG_HS base (literal pool)
    b.w 0x0801AE98             ; OTG_HS interrupt dispatcher
```

- The app's USB init task (`0x08014E08`) waits on RTOS event `0x1A`, then
  calls `usbd_core_init(0x2000B93C, speed=0, usb_id=1, …)`; the hw-id helper
  `FUN_08019F8C(1)` returns **`0x40040000`** (OTG_HS). The same helper's
  fallback is `0x50000000` (OTG_FS1) — **unused here**: the OTG_FS1 vector
  slot (ext 67) is an empty self-loop.
- `nvic_irq_enable(77, 0, 0)` is called right after init (`0x08014E3E`).
- The IAP has its own twin stack: its VT word 93 points to
  `0x08000478 → 0x08002FD2`, and its hw-id helper (`0x08001ED0`) is
  byte-for-byte the same dual-base pattern. The IAP USB device you see as
  `3151:502A` therefore also runs on OTG_HS.
- The endpoint hardware access uses the DesignWare-style device register
  layout: `DIEPCTL(n)`/`DIEPTSIZ(n)` at `base+0x900+n·0x20` (transfer size in
  bits 0–18, packet count in bits 19–28 of `DIEPTSIZ`).

### Pitfalls for future analysts

1. **The peripheral base can be an immediate, not a literal.** The first
   analysis pass searched flash for literal-pool words `0x50000000` and
   `0x40013400`, found neither, and concluded "no USB code in the app". Wrong
   twice over: the real base `0x40040000` *is* in a literal pool (5 hits), and
   the SDK's dual-controller helper returns the *other* base (`0x50000000`)
   as a **`mov.w` immediate** that no word-search can find. Conclusion: sweep
   immediates too (or trust the VT + call graph).
2. **`0x40003C00` is SPI3, not USB.** The manual maps
   `0x40003C00–0x40003FFF` to `SPI3/I2S3`; the code around that literal
   manipulates SPI CR1/STS bits (RXNE `0x80`, SSM `0x8000`, SSI `0x4000`,
   RXONLY `0x400`). The SPI3 flag-test helper is a generic "peripheral flag
   set?" utility, which makes base+flag misattribution easy.
3. **Folded NVIC constants.** The vendor SDK's `nvic_irq_enable`
   (`0x08017278`) writes NVIC ISER/IPR through *position-folded constants*
   (`(irq>>5)*4 − 0x1FFF2000 + 0x100`), so **no `0xE000E100` literal exists**
   in the image — naive literal sweeps wrongly suggest "no interrupts".
4. **Float-constant false positives** in literal pools (e.g. `0x4000F500`).
5. **Vector-table zero slots**: the table contains `0` slots for
   family-reserved IRQs — don't stop your slot count at the first `0`.

## Reboot-to-bootloader: the mailbox protocol [V]

The vendor's own "enter bootloader" (used by the updater before flashing):

1. host sends a command frame whose **bytes `[3..6] = 55 AA 55 AA`**;
2. app handler `0x080142DA`:
   - `flash_unlock()` (FMC `0x40023C00`, keys `0x45670123`/`0xCDEF89AB`),
   - **erases the user-config page `0x08028000` and the 8 calibration pages
     `0x08033800–0x08037000`**,
   - erases the mailbox page `0x08004800`, programs **`0x55AA55AA`**,
     verifies against a RAM mirror (≤1000 retries), locks,
   - resets via **`SCB->AIRCR = (old & 0x700) | 0x05FA0004`**
     (plain `NVIC_SystemReset`, no watchdog);
3. IAP startup (`0x08001360/70`) sees the magic, clears it, jumps to the app
   vector table `0x08005200`.

> ⚠️ **Practical warning:** the vendor's software "enter bootloader" path
> **wipes config and most calibration pages by design** ("fresh cal after
> flash"). If you want to keep your keymap and calibration, enter boot mode by
> erasing *only the app region* from ROM DFU instead — the IAP will be in boot
> mode with your data intact. (The physical Hall baseline record at
> `0x08032800` and the first settings record at `0x08033000` are *not* in the
> wipe list.)

## Flash self-programming (FMC) [V]

| Function | Address | Behavior |
|---|---|---|
| `flash_unlock` | `0x08016558` | keys `0x45670123`, `0xCDEF89AB` → `FMC+0x04` |
| `flash_lock` | `0x0801630C` | `CTRL |= 0x80` |
| `flash_status_wait` | `0x0801631C` | poll `STS (+0x0C)` bits 0/2/4 |
| `page_erase` | `0x0801652C` | `CTRL |= 2; ADDR = addr; CTRL |= 0x40` (start) |
| `word_program` | `0x08016570` | `CTRL |= 1`; store word; wait |
| `program_bytes` | `0x08016594` | byte loop over `word_program` |

Used by: config save (`0x08014530`, mirrors at `0x2000CD54`/`0x2000D3A4`),
calibration records, and the mailbox writer. The IAP's app-erase loop uses the
same primitive over `0x08005000 + i·0x800` for `i < 70` (the whole app region,
70 × 2 KB pages) [V].

## The co-processor link [V code, I identity]

- The app talks to the second QFN (BT/2.4 GHz radio on the wireless variants
  of this PCB family) over **SPI3 (`0x40003C00`) + DMA1** (CH2, request-mapped
  to SPI3_RX, serviced by ext IRQ 12), with state buffers at
  `0x2000BC80`/`0x2000BCD3`/`0x2000BD26`.
- The wired USB device does **not** travel over this link — it is handled
  entirely on-chip by OTG_HS (section above). What the co-processor does on
  this wired TMR board (its radio is populated but unused?) is [open].
- Wire protocol (frame format, CRC, report channel): [open].

## Peripheral inventory (register bases touched) [V]

CRM `0x40023800` · FMC/FLASH `0x40023C00` · PWC `0x40007000` · ERTC
`0x40002800` · EXINT `0x40013C00` · GPIOA/B/C `0x40020000/0400/0800` · DMA1
`0x40026000` (DMA2 `0x40026400` supported by the flag helpers) · ADC1
`0x40012000` (6-channel scan, TMR3-triggered class [I]) · **OTG_HS
`0x40040000` (USB device — active)** · SPI3 `0x40003C00` · SPI2 `0x40003800`
(role open) · TMR3/4/6 · SCB/NVIC core regs. OTG_FS1 (`0x50000000`) is mapped
by the SDK helper but never used.

## Architecture diagram

```mermaid
flowchart TB
  subgraph FLASH["Flash 0x08000000-0x0803FFFF (256 KB)"]
    IAP["IAP bootloader 0x08000000-0x04FFF<br/>DFU main 0x080012D0 · mailbox check 0x08001360"]
    MBX["mailbox page 0x08004800<br/>0x55AA55AA"]
    VT["app header+VT 0x08005000/0x08005200<br/>16 sys + 104 ext slots"]
    APP["app code 0x080054F8-0x08026200"]
    CDATA["compressed .data 0x080259AC<br/>(683 B → 1460 B, contains USB descriptors)"]
    CFG["user config 0x08028000"]
    CAL["calibration 0x08032000-0x080377FF"]
  end
  RST["Reset 0x080054F8"] --> SI["SystemInit 0x08013770"] --> CRT["main CRT 0x080053E0<br/>scatter-load: .data decomp + .bss zero"] --> AE["app entry 0x08016FAC"]
  AE --> CLK["clock: HEXT×72/4 = 216 MHz"]
  AE --> LOOP["main loop 0x08017080 (poll state machine)"]
  LOOP --> T["TMR3 1ms tick · TMR4 200Hz · TMR6 8kHz"]
  LOOP --> USB["OTG_HS 0x40040000<br/>USB device · ext IRQ 77"]
  LOOP --> SPI3["SPI3 + DMA1 CH2 (ext 12)<br/>co-processor link"]
  LOOP --> FW["flash API 0x08016380<br/>save cfg/cal"]
  FW --> MBXW["mailbox writer 0x080142DA<br/>55AA55AA @0x08004800 → AIRCR reset"]
  MBXW --> MBX
  MBX -->|boot decision| IAP
  IAP -->|jump to VT| VT
  VT --> RST
  CDATA -.->|decompressed at boot| APP
  USB --> HOST["USB host (wired)"]
  SPI3 <-->|frames| RADIO["co-processor QFN<br/>BT/2.4G radio (role on TMR: open)"]
```

## Method notes (for future analysts)

- Disassembly: Capstone 5.0.7, Thumb-2; literal-pool sweeps + BL-target
  cross-references + byte-pattern scans; vector-table classification by
  target grouping (default `b .` vs `bx lr` stub vs real handler).
- The traps are documented in §Pitfalls: **folded NVIC constants**,
  **float-constant false positives**, **immediate-encoded peripheral bases**,
  **SPI3-vs-USB base misattribution**, and **zero VT slots**.
- Reference manual used for naming: *AT32F402/405 Series Reference Manual*
  Rev 2.01 (arterychip.com) — peripheral bases and IRQ positions in this
  document follow it.
- Open questions: HEXT value (12 vs 28 MHz), SPI3 wire protocol, SPI2's role,
  the co-processor's role on this wired board, and the meaning of the 6-phase
  counter at `0x20008F33`.
