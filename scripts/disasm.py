#!/usr/bin/env python3
"""Thumb disassembly of a flat RP2040 image with literal-pool values and string hints.
Usage: disasm.py fw.bin out.asm   (needs: pip install capstone)"""
import capstone,struct,sys
d=open(sys.argv[1],'rb').read();B=0x10000000
md=capstone.Cs(capstone.CS_ARCH_ARM,capstone.CS_MODE_THUMB);md.skipdata=True
out=[]
for ins in md.disasm(d[0x100:],B+0x100):
    c=''
    if ins.mnemonic.startswith('ldr') and 'pc' in ins.op_str and '[' in ins.op_str:
        try:
            off=int(ins.op_str.split('#')[-1].rstrip(']'),0)
            a=((ins.address+4)&~3)+off
            v=struct.unpack('<I',d[a-B:a-B+4])[0]; c=f' ; ={v:#x}'
            o=v-B
            if 0<=o<len(d) and 32<=d[o]<127:
                e=d.find(b'\0',o); s=d[o:e]
                if 3<len(s)<40 and all(32<=x<127 for x in s): c+=f' "{s.decode()}"'
        except Exception: pass
    out.append(f'{ins.address:08x}: {ins.mnemonic} {ins.op_str}{c}')
open(sys.argv[2],'w').write('\n'.join(out))
