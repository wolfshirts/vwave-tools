#!/usr/bin/env python3
"""Runs stub/stub.bin on an emulated Cortex-M0+ (unicorn) wired to a simulated 25xx SPI EEPROM.
Checks status read, full read, address wrap, unaligned multi-page write + verify, write-protect refusal."""
import pathlib, random, struct, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from eesim import EE, run_stub
ROOT = pathlib.Path(__file__).resolve().parent.parent
code = (ROOT / "stub/stub.bin").read_bytes()
ee = EE(0x8000, seed=1)
def run(cmd, addr=0, ln=0, data=b""):
    ram = bytearray(0x42000); ram[0x30000:0x30000 + len(code)] = code; ram[:len(data)] = data
    ram[0x20000:0x20018] = struct.pack("<6I", 0x56574545, cmd, addr, ln, 0, 0)
    run_stub(ee, ram)
    st, res = struct.unpack("<2I", ram[0x20010:0x20018])
    return st, res, ram
fails = 0
def check(name, ok):
    global fails; print(("PASS " if ok else "FAIL ") + name); fails += (not ok)
st, sr, _ = run(1); check("status read", st == 0x600D0001 and sr == 0)
st, _, ram = run(2, 0, 0x8000); check("read 32 KB", st == 0x600D0002 and ram[:0x8000] == ee.mem)
st, _, ram = run(2, 0x6000, 0x4000); check("read wraps at chip size", ram[:0x4000] == ee.mem[0x6000:] + ee.mem[:0x2000])
new = random.Random(2).randbytes(300); st, r, _ = run(3, 0x0123, 300, new)
check("unaligned 300-byte write + verify", st == 0x600D0003 and r == 0 and ee.mem[0x123:0x123 + 300] == new)
ee.sr = 0x0C; before = bytes(ee.mem); st, r, _ = run(3, 0x200, 4, b"abcd"); ee.sr = 0
check("refuses write when block-protect bits set", st == 0xBAD0B000 and bytes(ee.mem) == before)
st, _, _ = run(9); check("rejects unknown command", st == 0xBAD000FF)
sys.exit(1 if fails else 0)
