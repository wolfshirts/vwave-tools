# vwave-tools

A preset editor for the **RYK Modular Vector Wave**, built by reverse-engineering its V1.25 firmware.

Plug the module in over USB, and the editor reads every preset straight off its EEPROM. You can edit, copy, swap,
randomize, back up and restore them, then write back only the bytes that changed. **Nothing is flashed:** the module
keeps its own firmware the whole time.

> Unofficial and not affiliated with RYK Modular. Built from firmware V1.25 (`_XRA` build). Other versions may lay
> presets out differently; the editor warns before writing if it finds a different version.

## Use it

1. Open `editor/index.html` in **Chrome or Edge** on a desktop (WebUSB). If opening the file directly doesn't
   offer the USB prompt, serve the folder: `python3 -m http.server -d editor` and visit `http://localhost:8000`,
   or enable GitHub Pages on this repo.
2. Put the Vector Wave into firmware-update (BOOTSEL) mode, the same way you would for a RYK update, and connect USB.
3. Click **Connect module**. The editor checks the installed firmware version, reads the EEPROM and shows slots 1–31,
   the bank library (B0–B14) and the system and calibration block. After the first time, it reads automatically
   when the module is plugged in.
4. Edit. **Randomize** (Breed, Mutate or Wild) only produces values the firmware's own loader accepts, and keeps
   the voice mode. Undo with the button or Ctrl/Cmd-Z.
5. **Write changes.** You're offered a backup download first. Only changed bytes are written, and each one is read
   back and checked. Calibration is held back unless you unlock it.
6. **Reboot module** to return to the normal Vector Wave firmware with the new presets.

**Save backup** downloads the module's contents as a `.bin`. **Open .bin** loads one. While connected, that
stages a full restore. Slots and banks export and import as small `.vwslot` / `.vwbank` JSON files.

### Platform notes

* **Windows:** the boot interface needs the WinUSB driver once. Use [Zadig](https://zadig.akeo.ie/) and select
  "RP2 Boot (Interface 1)" → WinUSB. This is the same step `picotool` needs.
* **Linux:** allow access with a udev rule, then replug:
  `SUBSYSTEM=="usb", ATTRS{idVendor}=="2e8a", ATTRS{idProduct}=="0003", TAG+="uaccess"`
  in `/etc/udev/rules.d/60-rp2-boot.rules`.
* **macOS:** works as is.

## How it works

In BOOTSEL mode the RP2040's boot ROM speaks PICOBOOT over USB, which can write RAM and run code from it. The
editor loads an 812-byte routine (`stub/`) into RAM, which bit-bangs the module's SPI bus to the preset EEPROM.
Data moves through RAM, and a reboot discards the routine. Full details, the preset memory map and every field's
valid range are in [`docs/firmware-notes.md`](docs/firmware-notes.md).

Known quirk: the firmware places each slot's 24-byte vector block with a formula that makes some blocks overlap
other slots. For example, saving slot 3 on the module also rewrites the end of slot 23. The editor reproduces this
exactly and marks affected slots with a red dot.

## Repo layout

```
editor/index.html            built editor (single file, open in Chrome/Edge)
editor/src/…template.html    editor source; the RAM routine is embedded at build time
stub/                        RAM routine: stub.c, linker script, Makefile, prebuilt stub.bin
scripts/build_editor.py      stub.bin + template → editor/index.html
scripts/uf2_to_bin.py        unpack a UF2, report chip family and build info
scripts/disasm.py            annotated Thumb disassembly (capstone)
tests/test_stub.py           runs stub.bin on an emulated M0+ against a simulated 25xx EEPROM
tests/test_e2e.py            drives the editor in headless Chrome against a strict mock of the boot ROM
docs/firmware-notes.md       everything learned from the firmware
emulator/                    next step: render presets to audio with the real firmware in an emulator
firmware/                    your RYK .uf2 goes here (git-ignored, not ours to publish)
```

## Build and test

```sh
make -C stub                       # needs arm-none-eabi-gcc
python3 scripts/build_editor.py
pip install -r tests/requirements.txt && python3 -m playwright install chromium
python3 tests/test_stub.py
python3 tests/test_e2e.py          # ~30 s
```

## Status

Tested against an emulated chip and a strict boot-ROM mock, **not yet on a real module**. Before the first write:
read, save a backup, read again, and check the two backups are identical. Then write a single edited slot and
confirm it on the module.

Next: [emulator](emulator/README.md) so Randomize can be auditioned without the hardware, and naming the remaining
fields.
