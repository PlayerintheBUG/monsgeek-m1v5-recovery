# USB: controller, descriptors, HID and the vendor config protocol

Reverse-engineering notes on the **V501 application image**, cross-checked
against the pre-brick **V402** image and the *AT32F402/405 Series Reference
Manual* (Rev 2.01). Labels: **[V]** = verified (read from flash/disassembly or
observed on the wire), **[I]** = inferred, **[open]** = unknown.

Nothing vendor-owned is reproduced beyond small functional excerpts
(descriptor bytes, register addresses). No dump content that could embed user
data (keymap/calibration pages) is quoted.

## 0. USB identity (the three faces of the keyboard)

| Mode | VID:PID | Name | Where it lives |
|---|---|---|---|
| Running app (V501) | `38ee:0040` | `MonsGeek Keyboard` | app image, descriptors in compressed `.data` |
| Vendor IAP boot (`3151:502A`) | `3151:502A` | "USB KEYBOARD BOOT" | IAP image (`0x08000000–0x08004FFF`), its own USB stack |
| Mask ROM DFU | `2e3c:df11` | "Artery-Tech DFU in FS Mode" | chip mask ROM — see [`04-rom-dfu-recovery.md`](04-rom-dfu-recovery.md) |

`bcdDevice` of the app is the firmware version (V501 → `0x0501`).
**V402 images enumerate as `3151:5030` / bcdDevice `0x0402`** — see §10.

## 1. Who owns the USB peripheral: the RY5088 itself, on OTG_HS

**[V]** The wired USB device is driven **on-chip** by the AT32F402/405
**OTG_HS** controller (reference-manual base `0x40040000`), by *both* firmwares:

- App: ext IRQ **77** (vector-table word 93) → `0x0801271C`
  `ldr r0, =0x40040000; b.w 0x0801AE98` — the OTG_HS interrupt dispatcher.
  The USB init task (`0x08014E08`) waits on RTOS event `0x1A`, runs
  `usbd_core_init(0x2000B93C, 0, usb_id=1, …)`, then `nvic_irq_enable(77,0,0)`.
- IAP: its own VT word 93 → `0x08000478 → 0x08002FD2`, same controller, same
  twin SDK stack.
- The hw-id helper (`FUN_08019F8C` in the app, `0x08001ED0` in the IAP)
  returns `0x40040000` for id 1 and **`0x50000000` (OTG_FS1) otherwise** —
  OTG_FS1 is mapped by the SDK but never used (its VT slot is an empty
  self-loop).

**Analyst trap (this cost us a wrong conclusion once):** searching flash for
literal-pool words `0x50000000`/`0x40013400` finds nothing and suggests "no
USB code". The real base appears as a *literal* `0x40040000` (5 hits) *and* as
a `mov.w` **immediate**; and `0x40003C00`, which a hasty read may call "USB",
is **SPI3** (manual: `0x40003C00–0x40003FFF = SPI3/I2S3`) — the SPI link to
the second QFN. See [`07-firmware-internals.md`](07-firmware-internals.md)
§Pitfalls.

The application is therefore a complete USB device: descriptors, EP0 state
machine, HID class handler, vendor command processor — all in the app image.
The SPI3+DMA1 link to the radio QFN is a separate channel (role on this wired
board: [open]).

## 2. Where the USB layer lives [V]

Flash map of the USB-relevant parts (file offset = flash address − `0x08000000`):

```
0x08000000–0x08004FFF   IAP/boot region (vendor)
   ├─ complete first copy of the usbd stack: EP0 dispatcher 0x080024AC, helpers
   │  0x08002506 (EP0 recv) / 0x08002542 (EP0 send), IAP HID class handler FUN_0800090C,
   │  SET_REPORT completion FUN_08000878
   ├─ hw-id helper 0x08001ED0 (id 1 → 0x40040000, else mov.w 0x50000000)
   ├─ OTG_HS ISR 0x08000478 → 0x08002FD2
   └─ 0x08004800 mailbox (0x55AA55AA = enter IAP)
0x08005000–0x0802xxxx   application
   ├─ 0x08005200 vector table (SP 0x200126F0, reset 0x080054F9)
   ├─ app copy of the usbd stack: 0x0801A4EA (EP0 send) / 0x0801A4D2 (EP0 recv) /
   │  0x0801AC9A (EP0 rx-count) / 0x0801AA9E (EP tx) / 0x0801ADDC (usbd_core_init)
   ├─ hw-id helper 0x08019F8C · OTG_HS ISR 0x0801271C → dispatcher 0x0801AE98
   ├─ HID class handler 0x08015318, EP0-out callback 0x080151E0, lighting processor 0x0800CFF4
   ├─ static flash tables: key-matrix→LED map 0x080254E8 (256 B),
   │  LampArray report templates 0x08025907 (23 B) / 0x0802591E (29 B)
   └─ 0x080259AC compressed descriptor/.data blob (683 B)
```

**[V]** usbd data structures (literals inside `FUN_0801ADDC` / `FUN_08014E6C`):

```
0x2000B93C  USBD handle
0x2000B940  USBD core struct:
   +0x000  hw base (0x40040000, returned by the hw-id helper)
   +0x004  class-req callback table ptr  = 0x2000017C
   +0x008  descriptor callback table ptr = 0x200001A4
   +0x00C  EP records, 0x2C B each (EP0 first, then EP1 IN, EP2 IN, EP3 IN)
   +0x188  EP0 rx byte count
   +0x2CC  setup packet: +0x2CC bmRequestType, +0x2CD bRequest,
           +0x2CE wValue, +0x2D0 wIndex, +0x2D2 wLength
   +0x304  EP0 transfer state (2=tx, 3=rx, 4=tx-done, 5=rx-done)
   +0x306  pending wLength
   +0x308  device state (1 default / 2 addressed / 3 configured)
   +0x310  current configuration value
```

**[V]** Endpoint hardware access uses the DesignWare-style device layout:
`DIEPCTL(n)` at `base+0x900+n·0x20`, `DIEPTSIZ(n)` at `+0x10` from that
(XFRSIZE bits 0–18, PKTCNT bits 19–28).

## 3. The compressed `.data` section (where the descriptors hide)

### 3.1 How it is loaded [V]

Keil scatter-loading with a *compressed* region. The `Region$$Table` at flash
`0x0802598C` holds:

| src (flash) | dst (RAM) | size | handler |
|---|---|---|---|
| `0x080259AC` | `0x20000000` | `0x5B4` (1460 B) | `0x0800541C` = LZ decompressor |
| — | `0x200005B4` | `0x1213C` | `0x08005478` = zero-fill |

`0x200005B4 + 0x1213C = 0x200126F0` = the initial SP from the vector table —
the decompressed image is the whole `.data`+`.bss` of the app, and the
descriptors are simply initialised data inside it. The dispatcher is
`FUN_080053E8` (`__scatterload`).

### 3.2 The decompressor at `0x0800541C` [V — fully disassembled]

A minimal LZSS-with-zero-RLE, one control byte per token:

```
loop until out == dst+len:
  c  = *src++
  L  =  c & 7            ; literal-run length - 1  (0 ⇒ extended: L = *src++)
  N  =  c >> 4           ; match/zero count        (0 ⇒ extended: N = *src++)
  if (L != 0) copy (L-1) literal bytes src→dst          ; literal run
  if (c & 8):            ; match token
       off = *src++      ; 1..255, back-reference distance
       N  += 2
       copy N bytes from dst-off (overlapping allowed)
  else:                  ; no match token → N zero bytes
       zero-fill N bytes
```

Properties: no explicit end marker (stops exactly at the region length), 1-byte
offsets (≤255 back), max 255 literals per run (control `0x0F`), max 257-byte
match per token. This is Keil ARMCC's standard RW-compression format used by
scatter images.

### 3.3 Python reference implementation [V: reproduces the firmware byte-for-byte]

```python
def decompress(stream, outlen):
    """Faithful port of the decompressor at 0x0800541C.
    stream = flash bytes starting at the region's src (e.g. 0x080259AC for V501)."""
    out = bytearray(); pos = 0
    while len(out) < outlen:
        c = stream[pos]; pos += 1
        L = c & 7; M = (c >> 3) & 1; N = (c >> 4) & 15
        if L == 0: L = stream[pos]; pos += 1       # extended literal count
        if N == 0: N = stream[pos]; pos += 1       # extended match/zero count
        for _ in range(L - 1):                     # literal run (L-1 bytes)
            out.append(stream[pos]); pos += 1
        if M:                                      # match: back-reference
            off = stream[pos]; pos += 1
            for _ in range(N + 2):
                out.append(out[-off])
        else:                                      # zero fill
            out.extend(b'\x00' * N)
    return bytes(out)
```

Verification [V]: V501 consumes **exactly 683 bytes** (`0x080259AC`–
`0x08025C56`) and produces **exactly 1460** (`0x5B4`) — the loop terminates
precisely at the region end, which only happens if the algorithm matches
byte-for-byte. V402 uses the same scheme (scatter entry at flash `0x08022614`,
src `0x08022634`, size `0x484`, same handler address).

### 3.4 Map of the decompressed image (`0x20000000 + offset`) [V]

| Offset | Size | Contents |
|---|---|---|
| `0x0000`–`0x017B` | 380 B | misc initialised globals (lighting state `0x20000135`, vendor command header `0x20000176`) |
| `0x017C` | 40 B | **class-request callback table** (§6.4) |
| `0x01A4` | 44 B | **descriptor callback table** (§4.4) |
| `0x01D0` | 18 B | device descriptor |
| `0x01E4` | 84 B | configuration descriptor 1 (+interfaces/endpoints/HID class descs) |
| `0x0238` | 84 B | configuration descriptor 2 (byte-identical copy of 1) |
| `0x028C` | 84 B | other-speed configuration (`bDescriptorType=7`) |
| `0x02E0` | 10 B | device qualifier |
| `0x02EC` | 59 B | HID report descriptor 1 (boot keyboard) |
| `0x0328` | 498 B | HID report descriptor 2 (multimedia composite) |
| `0x051C` | 20 B | HID report descriptor 3 ("Keyboard Config" vendor) |
| `0x0530`/`0x053C`/`0x0548` | 9 B each | HID class descriptors for if0/if1/if2 |
| `0x0554` | 4 B | LANGID string (`04 03 09 04`) |
| `0x0558` | 32 B | `{len, ptr}` descriptor registry (7 entries + NULL) |
| `0x0598` | 26 B | serial-number string buffer (built at runtime) |
| `0x5B4`–`0x126F0` | 74036 B | zero-filled (.bss) — includes USB core `0x2000B93C`, HID state `0x2000E250`, config buffer `0x2000CED6`, LED array `0x2000D3A4` |

Practical consequences:

- **You cannot patch VID/PID or descriptors with a hex editor** on this
  firmware — they only exist decompressed in RAM.
- Searching the flash for `38ee 0040` finds nothing — don't let that confuse
  your analysis. (The compressed stream interleaves literal descriptor bytes
  with back-reference tokens, so fragments appear non-contiguous.)
- The eight "UTF-16-looking" strings in the app region are *not* strings: they
  are HID usage→character lookup tables (every other byte is the usage code) [V].

## 4. Standard descriptors (V501)

### 4.1 Device descriptor — `0x200001D0` [V, verbatim]

```
12 01 00 02 00 00 00 40  EE 38 40 00 01 05 01 02  00 01
```

| Field | Value |
|---|---|
| bcdUSB | `0x0200` |
| bDeviceClass/SubClass/Protocol | `0x00/0x00/0x00` (per-interface) |
| bMaxPacketSize0 | `0x40` (64) |
| idVendor / idProduct | **`0x38EE` / `0x0040`** |
| bcdDevice | **`0x0501`** |
| iManufacturer / iProduct / iSerialNumber | 1 / 2 / 0 |
| bNumConfigurations | 1 |

### 4.2 Configuration descriptor — `0x200001E4` [V, verbatim]

```
09 02 54 00 03 01 00 A0 F8                          config: 84 B, 3 ifaces, 496 mA
09 04 00 00 01 03 01 01 00                          if0: HID, subclass 1, proto 1 (boot kbd)
09 21 11 01 00 01 22 3B 00                          HID: bcdHID 1.11, country 0, 1 desc, 59 B
07 05 81 03 40 00 01                                EP1 IN, interrupt, 64 B, 1 ms
09 04 01 00 01 03 01 01 00                          if1: HID, subclass 1, proto 1  (sic!)
09 21 11 01 00 01 22 F2 01                          HID: report descriptor 498 B
07 05 82 03 40 00 01                                EP2 IN, interrupt, 64 B, 1 ms
09 04 02 00 01 03 00 00 00                          if2: HID, subclass 0, proto 0 (vendor)
09 21 11 01 00 01 22 14 00                          HID: report descriptor 20 B
07 05 83 03 40 00 01                                EP3 IN, interrupt, 64 B, 1 ms
```

Notes [V bytes]: interface 1 advertises subclass 1 / protocol 1 although its
report descriptor is not a boot keyboard — a firmware quirk worth knowing when
writing host filters (some BIOS/KVM stacks bind it as the boot keyboard; the
*real* boot interface is interface 0). All three interfaces have
`iInterface = 0`; the two custom strings (index 4/5) exist but are not wired
into the config. EP3 (vendor interface) is IN-only on the wire; all
host→device vendor traffic travels over **EP0 control transfers**.

### 4.3 Device qualifier & other-speed config [V]

```
qualifier:  0A 06 00 02 00 00 00 40 01 00
other-speed config: 09 07 54 00 ... (same body as config, bDescriptorType patched to 7 on the fly)
```

The type patch is done in code — GET_DESCRIPTOR(OTHER_SPEED) case 7 fetches
`descTab[+0xC]` and writes `7` over `bDescriptorType` [V].

### 4.4 Descriptor registry & string builders [V]

`GET_DESCRIPTOR` (device-recipient, `FUN_08002C42`) switches on `wValue>>8`
and calls through the descriptor callback table at `0x200001A4`:

| wValue>>8 | table slot | handler | returns |
|---|---|---|---|
| 1 device | `+0x00` | `0x08016631` | device desc `0x200001D0` |
| 2 config | `+0x28` (or `+8`) | `0x080167E1` / `0x08016629` | 84 B config |
| 3 string idx 0 | `+0x10` | `0x08016699` | LANGID `04 03 09 04` |
| 3 string idx 1 | `+0x14` | `0x080166A1` | `"      "` (six spaces!) |
| 3 string idx 2 | `+0x18` | `0x080166FD` | `"MonsGeek Keyboard"` |
| 3 string idx 3 | `+0x1C` | `0x08016765` | serial number (runtime) |
| 3 string idx 4 | `+0x24` | `0x080165CD` | `"Keyboard Config"` |
| 3 string idx 5 | `+0x20` | `0x08016639` | `"Keyboard Interface"` |
| 6 qualifier | `+0x04` | `0x0801675D` | device qualifier |
| 7 other-speed | `+0x0C` | `0x080166F5` | other-speed config (+type patch) |
| other string idx | — | forwarded to class handler `0x08015318` → STALL | — |
| `0xEE` (MS OS) | — | STALL | none |

String builders convert ASCII literals in flash into UTF-16LE in a shared
buffer at `0x2000E2A8` and register `{len, ptr}` at `0x20000590`. The serial
number (`0x08016764`) formats the chip UUID words at `0x1FFFF7E8`/`0x1FFFF7EC`
into the 26-byte buffer at `0x20000598` — the only runtime-built descriptor.

## 5. HID report descriptors

### 5.1 Report descriptor 1 — interface 0 (boot keyboard), 59 B [V]

Standard 6KRO boot keyboard **plus LED output report** (NumLock…Kana) —
supports boot-protocol hosts (BIOS).

### 5.2 Report descriptor 2 — interface 1 (multimedia composite), 498 B [V]

A composite of: **NKRO keyboard** (RID 1, 120 key bits 0x00–0x77), **system
control** (RID 2), **consumer control** (RID 3, 16-bit bitmap), **mouse +
AC Pan** (RID 6: 5 buttons, 16-bit X/Y, 8-bit wheel, pan), a 31-byte **vendor
input** (RID 5, page `0xFFFF`), and — notably — a full **Windows 11 "Dynamic
Lighting" LampArray topology** (usage page `0x59`), report IDs `0x0A`–`0x0F`
(attribute reports `0x0A`/`0x0C`, multi-update `0x0D`, range-update `0x0E`,
control `0x0F`).

### 5.3 Report descriptor 3 — interface 2 "Keyboard Config" (vendor), 20 B [V]

```
06 FF FF 09 02 A1 01          Vendor page 0xFFFF, usage 2, Collection Application
09 02 15 80 25 7F             logical −128..127
95 40 75 08                   64 fields × 8 bits
B1 02                         FEATURE (Data,Var,Abs)
C0
```

**No report ID.** One 64-byte feature buffer. Every host↔device vendor
exchange on this interface is a 64-byte control transfer on EP0
(`GET_REPORT`/`SET_REPORT`, feature type).

## 6. EP0 architecture

### 6.1 Setup dispatch tree [V]

```
OTG_HS IRQ (ext 77) → core reads 8B setup →
FUN_080024AC(core):  switch (bmRequestType & 0x1F):
   0 device     → FUN_08002590:
                    (bmRT & 0x60)==0 (standard): switch bRequest:
                       0 GET_STATUS          FUN_08002DB0
                       1 CLEAR_FEATURE       FUN_080020B0
                       3 SET_ADDRESS         FUN_08003428
                       5 SET_DESCRIPTOR      FUN_080032F2
                       6 GET_DESCRIPTOR      FUN_08002C42   (§4.4)
                       8 GET_CONFIGURATION   FUN_08002BEC
                       9 SET_CONFIGURATION   FUN_08003350   (§6.3)
                    class/vendor (0x20/0x40) → call class-cb table[+8]  (§7)
   1 interface  → FUN_08002F88: **all** requests (standard *and* class) → class-cb table[+8];
                  then if wLength==0 and rc==0 → send zero-length status
   2 endpoint   → FUN_0800261C (standard status/halt handling; class → table[+8])
   other        → STALL both directions
```

The indirection is a single call: every class/vendor request funnels into one
handler, `FUN_08015318` (§7). There is no per-interface filtering in the core.

### 6.2 EP0 data helpers [V]

| Role | App copy | IAP copy |
|---|---|---|
| EP0 send | `FUN_0801A4EA(core, buf, len)` | `FUN_08002542` |
| EP0 receive | `FUN_0801A4D2(core, buf, len)` | `FUN_08002506` |
| EP0 rx count | `FUN_0801AC9A(core, 0)` → `core+0x188` | inline |
| EP tx | `FUN_0801AA9E(core, ep, buf, len)` | — |

### 6.3 SET_CONFIGURATION [V]

`FUN_08003350`: stores the value at `core+0x310`, moves `core+0x308` 2↔3, then
calls callback-table slot `+0x00` on *config* and `+0x04` on *deconfig*.
`FUN_080152D0` arms the three interrupt-IN endpoints (EP1/2/3 IN, 64 B) and
sets the "endpoints armed" flags.

### 6.4 Class-request callback table `0x2000017C` [V]

| Slot | Function | Role |
|---|---|---|
| `+0x00` | `FUN_080152D0` | config-set: arm EP1/2/3 |
| `+0x04` | `FUN_080151D0` | config-clear: re-arm EP0 |
| `+0x08` | `FUN_08015318` | **HID class-request handler** (§7) |
| `+0x10` | `FUN_080151E0` | **EP0 OUT-data-received callback** (§7.3) |
| `+0x24` | `0x2000E250` | **HID class state struct** pointer |

HID state struct `0x2000E250`: `+0x00` protocol, `+0x04` idle,
`+0x54/+0x55` suspend/config flags, `+0x56` "SET_REPORT pending" (9 = armed),
`+0x0C` 64-byte SET_REPORT rx buffer (`0x2000E25C`).

## 7. The HID class-request handler `FUN_08015318` [V]

### 7.1 Standard-shaped requests

| bRequest | wValue>>8 | wIndex | Action |
|---|---|---|---|
| 6 GET_DESCRIPTOR | `0x22` | 0/1/2 | send report descriptor 1/2/3 (`0x200002EC`/`0x20000328`/`0x2000051C`) |
| 6 GET_DESCRIPTOR | `0x21` | 0/1/2 | send 9-B HID class desc |
| 10 SET_IDLE | — | — | send 1 B from `hid+8` |
| 11 SET_PROTOCOL | — | — | `hid+8 = wValue & 0xFF` |

### 7.2 Class-recipient requests (`bmRequestType & 0x60 == 0x20`)

| bRequest | Action [V] |
|---|---|
| 1 GET_REPORT | if `(wValue & 0xFF) >= 0x0A` → fill a LampArray report first (§9); send `wLength` (or 64) bytes from `0x2000CED6` |
| 2 GET_IDLE | send 1 byte (`hid+0x04`) |
| 3 GET_PROTOCOL | send 1 byte (`hid+0x00`) |
| 9 SET_REPORT | stage header `{u8 (wValue>>8), u8 (wValue&0xFF), u16 wIndex}` at `0x20000176`; set `hid+0x56=9`; **receive `wLength` bytes into `hid+0x0C`** |
| 10 SET_IDLE | `hid+0x04 = wValue>>8` |
| 11 SET_PROTOCOL | `hid+0x00 = wValue & 0xFF` |

Quirk [V]: the GET_REPORT selector tests the **low** byte of `wValue` (not the
HID-standard high byte) to decide whether to build a LampArray report — GET
and SET use the low byte for *different* purposes.

### 7.3 SET_REPORT data landing (`FUN_080151E0`) [V]

After EP0-OUT data arrives, the handler checks `hid+0x56 == 9` and routes by
`hdr[0]` (`0x20000176`):

| hdr[0] (wValue>>8) | Condition | Action |
|---|---|---|
| 2 | sub-id `hdr[1] < 10`, `wIndex == 0`, len == 1 | write the byte to `0x2000DED6` (inside the LED state block) [I: LED/brightness byte] |
| 3 | sub-id `hdr[1] < 10`, len == `0x40` | copy 64 B → `0x2000CED6`; set **config flag `0x2000CED4 = 1`** |
| 3 | sub-id `hdr[1] >= 10` | copy payload → lighting staging `0x2000D161`; set flag `0x2000D120 = 1`; run lighting processor `FUN_0800CFF4` (§8.2) |

The flag `0x2000CED4` is polled by the application's config task — fifteen
switch-case fragments reference it (a table-driven config dispatcher: key/HID
remap, macros, LED config, …). **[I]** The payload byte 0 is a sub-command
selector; the exact opcode map is [open] (§13).

## 8. The "Keyboard Config" vendor interface — interoperability guide

### 8.1 What is on the wire [V]

* Interface 2 of configuration 1: HID, no boot protocol, no report ID, one
  64-byte **feature**.
* The driver talks to it exclusively over **EP0 control requests**:
  * `SET_REPORT (HID class, interface 2)`, `wValue = (hdr0<<8) | hdr1`,
    `wIndex = 2`, 64-byte (or 1-byte) data stage.
  * `GET_REPORT (HID class, interface 2)` returns the 64-byte scratch buffer
    `0x2000CED6` (contents = last 64-byte SET_REPORT with `hdr0==3 && hdr1<10`) —
    useful as a liveness probe.
* `wIndex` is stored in the command header but the routing ignores it — the
  firmware does *not* actually discriminate the interface; identical reports
  sent on interface 0/1 reach the same code. **[I]** Drivers use interface 2
  because that is the one whose report descriptor advertises the feature.
* EP3 IN (`0x83`) exists for asynchronous device→host events; which payloads
  the app pushes there is [open].

### 8.2 Lighting command processor `FUN_0800CFF4` [V flow / I field map]

SET_REPORT with `hdr0==3` and `hdr1 >= 10` dispatches on **payload[0]**:

| payload[0] | Behaviour |
|---|---|
| `0x0B` | payload[1]\|payload[2] → u16 effect/brightness state at `0x20000135` |
| `0x0D` | per-key colour: payload[1] = count; positions as `(row<<4)\|col`, looked up through the **256-byte matrix→LED map at flash `0x080254E8`** (`0xFF` = no LED); RGBA → `0x2000D3A4 + 0xB4D + 4*ledIndex` |
| `0x0E` | range fill: start/end positions (u16 pair), RGBA at payload[6..9], same map |
| `0x0F` | brightness byte → `0x20000135+2`, triggers LED refresh |
| `0x0A`/`0x0C` | handled on the GET side (§9) |

### 8.3 Command summary for community tooling [partially inferred]

```
# read back current 64-byte config scratch (harmless liveness probe):
GET_REPORT(feature)  bmRequestType=0xA1 bRequest=0x01 wValue=0x0300 wIndex=2 wLength=0x40

# push a 64-byte config command (hdr0=3, hdr1<10):
SET_REPORT           bmRequestType=0x21 bRequest=0x09 wValue=0x03nn wIndex=2 wLength=0x40
                     64 bytes = payload (byte 0 = sub-command, semantics TBD)

# push a lighting command (hdr0=3, hdr1>=10):
SET_REPORT           wValue=0x03nn (nn>=10) wIndex=2 wLength=len
                     payload[0]=opcode (0x0B/0x0D/0x0E/0x0F …)
```

Caveat: `wValue & 0xFF >= 0x0A` on **GET_REPORT** instead builds a LampArray
attribute report (§9). The application-layer opcode table remains [open]
(§13).

## 9. LampArray attribute reports (RID `0x0A` / `0x0C`) [V]

`GET_REPORT` with `wValue & 0xFF == 0x0A` or `0x0C` (`FUN_0800CF38`) fills the
EP0 buffer from static flash templates:

* RID `0x0A` — 23-byte template at flash `0x08025907` [I: matches the HID
  LampArray *LampAttributesResponse* layout; `0xE8 0x03 = 1000` µs update
  interval].
* RID `0x0C` — 29-byte template at flash `0x0802591E`, with X/Y position
  fields **computed at request time**: `X = (n & 0xF) * 0x4A00 + 0x34DA`,
  `Y = (n >> 4) * 0x4A00 + 0x352A` (0x4A00 = 18 944 µm ≈ 19 mm key pitch,
  `n` = packed row/col) — per-key physical geometry [I].

These make the keyboard enumerable by Windows' Dynamic Lighting stack; colour
data still flows through the vendor channel (§8.2).

## 10. V402 vs V501 identity

All identity fields are initialised data inside the compressed blob — no
runtime patches (the serial number is the only runtime-built descriptor).
Decompressing the V402 blob (flash `0x08022634`, same algorithm) yields:

| Field | V402 | V501 |
|---|---|---|
| idVendor | `0x3151` | `0x38EE` |
| idProduct | `0x5030` | `0x0040` |
| bcdDevice | `0x0402` | `0x0501` |
| bcdUSB / EP0 / configs | `0x0200` / 64 B / 1 config, same 3-interface layout | same |
| vendor report desc | identical 20-byte feature | identical |

**Recovery tools must not hard-code one VID:PID pair** — the brand-specific
identity is a firmware-version thing ([I]: the pair changed between V402 and
V501; other versions may differ again).

## 11. The IAP boot interface (`3151:502A`)

When the app is absent/invalid, the vendor IAP exposes a HID-based boot
interface (its own twin USB stack on OTG_HS, §2). The vendor
`support_config.json` maps this USB ID to boot method **`RY5088`** [V].
Community tooling (heeen's `monsgeek-akko-linux`) speaks this protocol; the
Windows updater uses it for its `merge_upgrade` (boot+app+config) writes.

Structurally the IAP stack mirrors §6–7 exactly (EP0 dispatcher `0x080024AC`,
HID class handler `FUN_0800090C`, SET_REPORT completion `FUN_08000878`, config
flag at `0x200004F6`) [V]. Its own descriptor set is not reachable from the
app dump [open]. Enter it via the `0x55AA55AA` mailbox at flash `0x08004800`
(see [`02-boot-process.md`](02-boot-process.md) — and its warning about the
config/calibration wipe) or by erasing only the app region from ROM DFU.

## 12. Recovery notes (host side)

1. **Enumeration**: the keyboard part needs no special drivers; the vendor
   interface is a plain HID device (`VID 0x38EE PID 0x0040`, bcdDevice
   `0x0501` — use bcdDevice to detect firmware version).
2. **Reading state**: `GET_REPORT(feature)` on interface 2 is harmless and
   returns the last 64-byte command scratch — useful as a liveness probe.
3. **Writing config**: 64-byte `SET_REPORT`s as in §8.3. Unknown opcodes are
   simply consumed into the config buffer; nothing in the dispatch paths
   observed here writes to flash — but treat unknown commands as untested.
4. **Bootloader**: the IAP's HID channel is reachable after entering IAP
   (§11); full-flash writes go through ROM DFU
   ([`04-rom-dfu-recovery.md`](04-rom-dfu-recovery.md),
   [`05-dfuse-and-dfu-util.md`](05-dfuse-and-dfu-util.md)).
5. **Host quirks**: interface 1 claims boot-protocol subclass/protocol while
   not being a boot keyboard (§4.2) — some BIOS/KVM stacks will bind it as the
   boot keyboard; the *real* boot interface is interface 0.

## 13. Address quick-reference (V501)

```
-- flash --
0x080053E8  __scatterload dispatcher          0x0800541C  .data decompressor
0x08005478  zero-fill handler                 0x0802598C  Region$$Table (2 entries)
0x080259AC  compressed .data blob (683 B)     0x080254E8  256-B keypos→LED map
0x08025907  RID 0x0A template (23 B)          0x0802591E  RID 0x0C template (29 B)
0x08019F8C  USB hw-id helper (1→0x40040000)   0x0801271C  OTG_HS IRQ → 0x0801AE98
0x0801ADDC  usbd_core_init                    0x0801A4EA/0801A4D2  EP0 send/recv
0x080024AC  setup dispatcher                  0x08002590/08002F88/0800261C  recipient dispatchers
0x08002C42  GET_DESCRIPTOR                    0x08003350  SET_CONFIGURATION
0x08015318  HID class-request handler         0x080151E0  EP0-out completion
0x080152D0  config-set (arm EPs)              0x0800CFF4  lighting command processor
0x0800CF38  LampArray GET_REPORT filler       0x08005664  memcpy-like
0x08016610  "Keyboard Config"                 0x0801667C  "Keyboard Interface"
0x08016740  "MonsGeek Keyboard"               0x08018E5F  " M1 V5 HE BT1" (BT name)
-- RAM (decompressed image = 0x20000000 + offset) --
0x20000176  vendor command header {rid, sub, if}   0x2000017C  class-cb table
0x200001A4  desc-cb table                          0x200001D0  device descriptor
0x200002EC/0328/051C  report descs 1/2/3           0x20000530/53C/548  HID class descs
0x20000558  {len,ptr} registry                     0x20000598  serial buffer (runtime)
0x2000B93C  USBD handle → core 0x2000B940          0x2000E250  HID state
0x2000CED4  "config command ready" flag            0x2000CED6  64-B config scratch
0x2000D120  "lighting command ready" flag          0x2000D161  lighting command staging
0x2000D3A4  LED state block (+0xB4D RGBA array)    0x2000DED6  1-byte SET_REPORT target
0x20000135  current row/col + effect u16s          0x2000E2A8  string build buffer
-- peripheral --
0x40040000  OTG_HS (USB device, ACTIVE)            0x50000000  OTG_FS1 (mapped, unused)
0x40003C00  SPI3 (co-processor link — NOT USB)     0x40026000  DMA1
```

## 14. Open questions / explicitly unverified

1. **Application-layer opcode table** for the 64-byte config command (byte 0
   of the payload at `0x2000CED6`) — the config dispatcher could not be
   re-assembled into one function; only addresses and buffer behaviour are
   verified.
2. Exact meaning of the `hdr0==2` 1-byte SET_REPORT target `0x2000DED6`
   ([I] LED/brightness byte inside the LED block).
3. Which payloads the firmware pushes to EP3 IN (`0x83`) asynchronously.
4. The precise split of the USBD handle (`0x2000B93C`) vs core (`0x2000B940`)
   — the functional layout in §2 is verified by dereference, the naming is
   inferred.
5. LampArray attribute-report byte layout vs the HID LampArray spec
   (templates dumped; interpretation inferred from spec field sizes).
6. The IAP stack's own descriptor set (§11).
7. The role of the SPI3 co-processor link on this wired board (§1).
