# Storage layout: user data & Hall calibration

Reverse-engineered from the V501 image (disassembly of the loaders/writers)
and cross-checked against a byte-level diff of two real dumps (pre-brick
v402-era state vs post-recovery V501 + owner recalibration). Labels:
**[V]** verified by disassembly and/or byte-exact comparison, **[I]** inferred,
**[O]** observed (data read, semantics guessed). File offset = flash address −
`0x08000000`.

## TL;DR for the impatient

- There are **126 logical key positions** (a 21×6 grid); **84** are
  RGB-addressable on this model. Many arrays are 126 entries with trailing
  zeros for unpopulated positions.
- **Validity is marker-only — there is no CRC.** V501 expects marker `66 99`
  (`0x9966` LE) on its structures; the v402-era firmware used `55 aa`.
  Structures with the wrong marker are treated as *absent* and the firmware
  silently substitutes defaults at the next boot.
- Consequence we observed: the **v402-era calibration in the old dump is
  rejected by V501** (marker `55 aa`) — the live configuration after the
  recovery came from V501 defaults + the owner's new settings. If you restore
  an old dump's calibration onto V501, check the markers first.
- Your **keymap** lives in "profile pages", your **per-key Hall settings** in
  4 KiB "parameter blocks" (one per profile), your **per-key RGB** in its own
  page.

## Region map [V]

| Flash range | Content | Loader |
|---|---|---|
| `0x08028000` | user-data **header** (240 B used) | `0x08012CDC` |
| `0x08028800 + n·0x800` (n=0..3) | **profile pages** = keymap (4×512 B chunks) | selected by header byte 0 |
| `0x0802A800`, `0x0802B000` | **slot pages** (4×512 B records each) | two selected via header byte 5 bits |
| `0x0802B800–0x0802F7FF` | sub-slot pool: 64 × 256 B (unused on our unit) | RMW writer `0x0800D930` |
| `0x0802F800` | **per-key RGB table** (3 B/key, groups of 128 keys × 384 B) | writer `0x08014478` |
| `0x08030000–0x08031FFF` | empty (`FF`) | — |
| `0x08032000` / `0x08032800` | **ADC tables**: rest / pressed positions (126 × u16) | loader `0x0801001C` |
| `0x08033000` | **key-class page**: 2 × 126 B + marker | loader `0x0801001C` |
| `0x08033800 + n·0x1000` (n=0..3) | **per-key Hall parameter blocks** (4 KiB; 32 segments × 128 B), one per profile | loader `0x08010358` |
| `0x08037800+` | empty (`FF`) | — |

## Header page `0x08028000` [V]

240 B; loaded to shadow `0x2000C064`. Validity: **u32 magic `0x55AA55AA` at
`+0xEC`** (v402 used `+0xE8` — a 4-byte-shorter header; wrong magic ⇒ the
loader factory-resets the whole user region at boot).

| Offset | Meaning | |
|---|---|---|
| `+0x00` (u8) | **profile index** — selects keymap page `0x08028800+idx·0x800` *and* parameter block `0x08033800+idx·0x1000` | [V] |
| `+0x05` (u8) | bits select which 512 B slot records are loaded | [V] |
| `+0x08` (u8) | index into three 32-entry per-position arrays (`+0x22`, `+0x42`, `+0x62`) | [V usage] |
| `+0x18/+0x1C` (u16) | `780/780` after V501 (v402: `1380/480`) — units unknown | [O] |
| `+0x22..+0x81` | three 32-byte per-position arrays (values `{0,2,4}` / `{0,3,4}` / `{0,7}`) | [O] |
| `+0x82..+0xE0` | `FF` in V501 template (v402: `0x96`-fill) | [O] |
| `+0xE5` (u8) | loader computes `20 + 10·x` (timing/polling-ish value) | [V usage, I semantics] |
| `+0xEC` (u32) | validity magic | [V] |

## Profile pages = keymap [V]

Each 2 KiB page = 4 × 512 B chunks. **Chunk 0 = the keymap**: from `+2`, **126
u32 LE entries = HID usage ID per position** (`0x29` Esc, `0x35` backtick,
`0x2B` Tab, `0x39` Caps, `0xE1/0xE0` modifiers, `0x1E` '1', …; a few 24-bit
special encodings near index 89–93, media/rotary [I]; positions without a
physical key are `0`). Chunks 1–3 were zero in both dumps ("layers" [I]).

After our recovery the keymap was byte-identical to the V501 factory template —
the recovery did not lose the keymap; only 4 bytes differ vs v402 (template
deltas at positions 10, 11, 74, 80).

## Parameter blocks (per-key Hall settings) [V]

4 KiB at `0x08033800 + n·0x1000`, **block n pairs with profile n**. Valid iff
u16 at `block+0xFFE == 0x9966` (`66 99`). Structure: **32 segments × 128 B**;
each segment holds ≤126 per-position u8 values with `FF FF` tail padding;
segment 31's tail carries the marker. The loader also packs segment pairs into
u16 runtime arrays — consistent with *(value_low, value_high)* per-key settings
actuation / rapid-trigger / dead-zone style [I].

| Block | State on our unit after recovery |
|---|---|
| n=0 (`0x08033800`, active) | owner's values (calibration session) |
| n=1 (`0x08034800`) | byte-exact V501 default block (created by the install; **erased/absent before**) |
| n=2, n=3 | erased; loader falls back to defaults |

Writer `0x0800FF54`: erase **both** pages of the 4 KiB block, program 4 KiB from
the RAM image, re-load. Save dispatcher `0x08007254`.

## ADC tables & key-class page

- `0x08032000` (rest) / `0x08032800` (pressed): 126 × u16 ADC counts, gen byte
  at `+0x7FD`, marker u16 at `+0x7FE`. **Our unit still carries the v402-era
  `55 aa` tables, which V501's loader rejects** — the firmware runs on built-in
  defaults for these and keeps the live per-key parameters in the parameter
  block instead. (Quirk: V501's *own* writer for these pages emits the old
  `55 aa` marker — an apparent firmware inconsistency. Treat both pages as a
  factory snapshot, not live state.) [V loader, V data]
- `0x08033000` key-class page: 2 × 126 B + `66 99` at `+0xFE`. Loader derives a
  per-position group via a 21×6 mapping loop (`0x3F`→group 0, `0..3`/`0x09`→1,
  …). Old dump: all `0x18`; new dump: all `0x3F` — i.e. everything maps to
  group 0 except positions {23,29,35}. [V, semantics I]

## RGB page `0x0802F800` [V]

Array of 3-byte RGB entries in groups of **128 keys × 384 B**; the loader reads
the first group; the writer (`0x08014478`) can patch a single key
(`[0x2000CED4+0x245]` = key index, `0xFF` = bulk) or a whole 384 B group.
Our unit: an 84-key gradient (owner data, +195 B vs the all-zero template).

## Factory reset & the erase-all path [V]

- Power-on factory reset `0x08016380` and software restore-defaults
  `0x08013008` program the header/profile/slot/RGB templates (RODATA templates
  at `0x08023608…`) — the header magic gate is `u32 @0x080280EC`.
- `0x080142D4…` — **erase-all-calibration**: erases all four parameter blocks
  (pages `0x08033800…0x08037000`) and then writes the IAP mailbox
  (`0x55AA55AA` @ `0x08004800`) and reboots into the bootloader. This is the
  wipe that accompanies the vendor's "fresh start after flash" flow — see the
  warning in [`07-firmware-internals.md`](07-firmware-internals.md).

## Flash driver (used by all writers) [V]

`unlock 0x08016558` (keys to `0x40023C04`) · `page_erase 0x0801652C` (CTRL
`0x40023C10`) · `program_bytes 0x08016594` (byte granularity) · `lock
0x0801630C` · `status_wait 0x0801631C`. Erase granularity = 2 KiB page.

## Safe read/write recipe (another unit)

**Read** (always safe): full dump → validate markers in order:
header magic `55 AA 55 AA` @ file `0x280EC`; `hdr[0] ≤ 3`;
`66 99` at `0x33800+hdr[0]·0x1000+0xFFE`; `66 99` at `0x330FE`;
ADC-table markers at `0x327FE`/`0x32FFE`. If a marker fails, the firmware
silently runs defaults — the on-disk bytes are then *not* what the keyboard
uses.

**Write** (risky; see [`DISCLAIMER.md`](../DISCLAIMER.md)): only with the
firmware halted (or through its own config interface). Preserve markers and
`FF` padding exactly; erase **both** pages of any 4 KiB parameter block; never
touch IAP/app/mailbox; re-read and verify afterwards. Prefer the firmware's own
save paths — a raw flash poke while running risks being overwritten from the
RAM shadows.

## Function index

| Address | Role |
|---|---|
| `0x08012CDC` | load user data → RAM shadows |
| `0x08010358` | load/validate 4 KiB parameter block |
| `0x0801001C` | load ADC tables + key-class page; group derivation |
| `0x08007254` | save dispatcher |
| `0x0800FF54` / `0x08010880` / `0x0800D930` / `0x08014478` / `0x0800DBE0` / `0x0800DC60` | writers (param block / key-class / sub-slots / RGB / rest ADC / pressed ADC) |
| `0x08013008` / `0x08016380` | software restore-defaults / power-on factory reset |
| `0x080142D4…` | erase-all-calibration + mailbox + reboot |
