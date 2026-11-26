#!/usr/bin/env python3
"""Unpack a UF2 file into a flat binary and report family, address range and build info.
Usage: uf2_to_bin.py firmware.uf2 [out.bin]"""
import struct, sys
FAMILIES = {0xE48BFF56: "RP2040", 0xE48BFF59: "RP2350-ARM-S", 0xADA52840: "nRF52840", 0x68ED2B88: "SAMD21", 0x55114460: "SAMD51"}
src = sys.argv[1]; dst = sys.argv[2] if len(sys.argv) > 2 else src.rsplit(".", 1)[0] + ".bin"
d = open(src, "rb").read(); blocks = {}; fams = set()
for i in range(0, len(d), 512):
    m0, m1, flags, addr, size, bno, nb, fam = struct.unpack("<8I", d[i:i + 32])
    if m0 != 0x0A324655 or m1 != 0x9E5D5157: raise SystemExit(f"bad UF2 block at {i}")
    if flags & 0x2000: fams.add(fam)
    blocks[addr] = d[i + 32:i + 32 + size]
lo = min(blocks); hi = max(a + len(v) for a, v in blocks.items())
img = bytearray(b"\xff" * (hi - lo))
for a, v in blocks.items(): img[a - lo:a - lo + len(v)] = v
open(dst, "wb").write(img)
print(f"{len(blocks)} blocks, family {', '.join(FAMILIES.get(f, hex(f)) for f in fams)}, 0x{lo:08X}-0x{hi:08X} -> {dst}")
# Pico SDK binary_info (program name, SDK version, build date)
B = lo; i = img.find(struct.pack("<I", 0x7188EBF2))
if 0 <= i < 0x400:
    s, e = struct.unpack("<2I", img[i + 4:i + 12])
    def cstr(a):
        o = a - B; return img[o:img.index(0, o)].decode(errors="replace") if 0 <= o < len(img) else "?"
    names = {0x02031C86: "program name", 0x5360B3AB: "SDK version", 0x9DA22254: "build date", 0x4275F0D3: "build type"}
    for p in range(s, e, 4):
        o = struct.unpack("<I", img[p - B:p - B + 4])[0] - B
        t, _ = struct.unpack("<HH", img[o:o + 4])
        if t == 6:
            k, v = struct.unpack("<II", img[o + 4:o + 12])
            if k in names: print(f"  {names[k]}: {cstr(v)}")
