# RYK Vector Wave firmware notes (V1.25, `_XRA` build)

Everything here was worked out from `VWave_V1.25_XRA.uf2`. Addresses are flash addresses in that image.
These notes are what the editor is built on, so update them as more is learned.

## The binary

| | |
|---|---|
| UF2 family | `0xE48BFF56` (RP2040) |
| Load address | `0x10000000`–`0x1000EF00` (61 KB), boot2 in the first 256 bytes, vector table at `0x10000100` |
| Initial SP / reset | `0x20042000` / `0x100001F7` |
| Toolchain | Pico SDK 1.2.0, `MinSizeRel`, built Jan 10 2023, program name left as `hello` |
| Clock | `vreg_set_voltage(1.30 V)` then `set_sys_clock_khz(400000)` at `0x10007156`: **400 MHz** |
| Version strings | `1.25 KIT` at `+0xC624`, `V1.25` at `+0xC62D` |
| USB | never initialised (no TinyUSB). The USB port only works in BOOTSEL mode. |

`_XRA` vs `_MCP`: RYK ships one build per PCB revision (XRA for V1.48–V1.491, MCP for V1.44). The XRA build drives an
SPI I/O expander through `0x10000428` (opcode byte at `0x1000C9FB`, reset on GPIO27); the name suggests an Exar XRA14xx.
Not confirmed on hardware.

## Pins (from `gpio_init` / `gpio_set_function` calls)

| GPIO | Use |
|---|---|
| 9 | UART1 RX, MIDI in, 31250 baud (`0x10007068`). No TX pin is configured: **no MIDI out**. |
| 16 / 18 / 19 | SPI0 MISO / SCK / MOSI, 10 MHz (`0x10007526`) |
| 17 | chip-select, idle high (I/O expander) |
| 22 | chip-select, idle high (preset EEPROM) |
| 27 | expander reset (driven high at `0x100004F8`) |
| 11, 12, 23, 24, 25 | outputs (purpose not traced) |
| 7, 20, 21, 26 | inputs |
| 28, 29 | `adc_gpio_init` (`0x1000037C` sets function NULL): analog inputs (CV / joystick) |

The audio output path is not traced yet. `pio_gpio_init` lives at `0x10000368`, and PIO0, PIO1 and DMA are all
referenced, so a PIO-driven DAC is the likely candidate.

## Preset EEPROM

25xx-series SPI EEPROM with 16-bit addresses. Accessed one byte at a time:

* write `0x10001C18`: `WREN (06)`, `WRITE (02) addrH addrL data`, 4 ms wait
* read `0x10001CAC`: `READ (03) addrH addrL`, 1 byte
* 16-bit helpers: read `0x10001D08`, write `0x10001D22` (big-endian)
* If the global at `0x20006C30` equals 100, both functions redirect to a RAM buffer at `0x2000F6F2` (addr − 0x6400).
  Slot 100 is a RAM scratch slot.

Chip size is not stated anywhere in the firmware. The editor detects it from address mirroring
(a 32 KB part ignores A15, so the upper half of a 64 KB read repeats the lower half).

### Memory map

| Range | Contents |
|---|---|
| `0x0000–0x00FF` | System: calibration words and global settings (load `0x10002228`, save `0x100023E0`-ish) |
| `0x0100–0x1FFF` | Preset slots 1–31, 256 bytes each at `slot × 0x100` |
| `0x2000–0x20EF` | Bank library, 15 records × 16 bytes at `0x2000 + n × 16` (bank number clamped 0–14) |
| `((slot×0x100 − 1) × 24 + 0x5000) & 0xFFFF` | 24-byte "vector" block per slot |

The vector-block address is the firmware's own formula (identical in save `0x10001D3C` and load `0x1000324C`). It
multiplies the slot's *byte address*, not the slot number, by 24, so the blocks are spread across the chip and wrap.
On a 32 KB part, slot 3's vector block lands at `0x17E8`, inside slot 23. Saving slot 3 on the module therefore
overwrites the tail of slot 23 (its modulation table). This looks like a firmware bug. The editor reproduces it exactly
and flags every overlap. It would be worth confirming on hardware by saving one slot and diffing two dumps.

### System block (`0x0000–0x00FF`)

| Offset | Meaning |
|---|---|
| `0x00–0x17` | 12 × 16-bit calibration words |
| `0x18` | bit 7: MIDI flag; bits 0–4: MIDI channel |
| `0x19` | global value, valid 2–200 |
| `0x1A` | last-used slot (reset to 1 if > 30) |
| `0x1B…` | more 16-bit calibration words |

### Slot block (256 bytes), with the loader's checks

The loader (`0x1000324C`) checks most bytes and substitutes a default when a check fails. These ranges are what the
randomizer stays inside.

| Offset | n | Stored | Valid range | RAM |
|---|---|---|---|---|
| `0x00` | 4 | per bank A–D, RAM ÷ 2 | signed, < 127 | `0x2000D51C` |
| `0x04` | 1 | not written | — | |
| `0x05` | 16 | osc param 1, A1…D4 | 0–32 | `0x20001EAA` |
| `0x15` | 16 | osc param 2 | signed, unchecked | `0x2000F6A0` |
| `0x25` | 16 | osc param 3, RAM ÷ 5 | 0–50 | `0x20001EBC` |
| `0x35` | 16 | osc param 4 | 0–3 | `0x20001EFD` |
| `0x45` | 50 | 10 blocks × 5, signed | values 1–3 ≥ 0 | `0x2000F5FF` |
| `0x77` | 8 | 4 pairs, RAM >> 4 | — | `0x2000F5DA` |
| `0x7F` | 4 | RAM ÷ 100 | 0–99 | `0x20001FA2` |
| `0x83` | 8 | 4 pairs | 0–140 | `0x20006FEC` |
| `0x8B`, `0x8C` | 2 | | 0–99 | `0x20001B7A` |
| `0x8D`, `0x8E` | 2 | packed: bits 0–2 (≠ 7), bits 3–5 (≤ 5) | ≤ 64 | `0x2000F5FD`, `0x2000B1A8` |
| `0x8F` | 1 | | 0–60 | `0x20001F9C` |
| `0x90` | 1 | written, not read by slot load | — | `0x20001EA4` |
| `0x91` | 1 | signed | > 0 | `0x2000F637` |
| `0x92` | 1 | bit 7 flag, bits 0–2 voice mode | — | `0x2000F85D`, `0x2000F6EB/EC` |
| `0x93` | 1 | RAM >> 4 | — | `0x20001EA8` |
| `0x94` | 1 | | ≤ 247 | `0x2000F5EE` |
| `0x95` | 1 | RAM ÷ 42 | ≤ 201 | `0x2000D45E` |
| `0x96` | 1 | | ≤ 99 | `0x2000D474` |
| `0x97` | 1 | RAM ÷ 51 | ≤ 98 | `0x2000D45A` |
| `0x98` | 1 | RAM ÷ 42 | ≤ 254 | `0x2000F5EC` |
| `0x99`, `0x9A` | 2 | | `0x99` ≤ 5 | `0x2000F69D` |
| `0x9B` | 100 | modulation table, 50 pairs | partly checked | `0x2000F7F7` |
| `0xFF` | 1 | not written | — | |

The 16 oscillators are bank-major (A1–A4, B1–B4, …). A bank-library record is the same four params for one bank's
four oscillators: 4 × P1, 4 × P2, 4 × P3 (÷ 5), 4 × P4. The menu strings `VEC1 VEC2 POLY MULT` are the voice modes.
Naming the remaining fields means matching them to the menu pages (strings at `0x1000E8xx`) or to the RYK manual.

## MIDI (UART1 IRQ handler `0x1000298C`)

* Status `0xF0` and above: parser reset. **SysEx is ignored.**
* Note on / off: voice allocation depends on the voice mode (`0x2000F6EB`: 0, 1, 2).
* Program change: `value + 1`, clamped to 31, stored at `0x2000F6D7` (recall slot).
* CC 1–49: stored as modulation *sources* at `0x2000B2B0 + (cc + 14) × 2`. They don't set parameters directly.
* CC 120 / 123: all notes off. Channel pressure and pitch bend are modulation sources too.

## How the editor reaches the EEPROM without changing the firmware

In BOOTSEL mode the RP2040 boot ROM exposes the PICOBOOT USB interface (VID `2E8A`, PID `0003`, vendor class
interface). Its commands can read and write RAM and execute code there (`PC_EXEC`). The editor:

1. claims the interface over WebUSB and sends `IF_RESET`
2. `EXIT_XIP`, reads 64 KB of flash, checks for the Vector Wave version string
3. writes `stub/stub.bin` to `0x20030000`
4. for each operation, writes a parameter block to `0x20020000`, `EXEC 0x20030001`, reads the result back
5. data moves through `0x20000000` (≤ 64 KB read, ≤ 4 KB write per call)
6. `PC_REBOOT` with pc = 0 starts the normal firmware

The stub bit-bangs SPI0's pins through SIO, so it only needs IO_BANK0 and PADS_BANK0 out of reset. It doesn't depend
on the boot ROM's clock setup. It holds the expander's chip-select (GPIO17) high throughout, page-writes in
16-byte aligned chunks (the smallest page size in the 25xx family), polls WIP, verifies every byte, and refuses to
write if the status register's block-protect bits are set. Parameter block:

```
0x20020000  magic   0x56574545 ("VWEE")
0x20020004  cmd     1 = status, 2 = read, 3 = write
0x20020008  addr
0x2002000C  len
0x20020010  status  0x600D000n ok · 0xBAD0B000 write-protected · 0xBAD00004 write failed
0x20020014  result  status register, or failing address | 0x40000000 (verify) | 0x80000000 (busy timeout)
```
