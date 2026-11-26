import struct, random
from unicorn import *
from unicorn.arm_const import *
class EE:
    def __init__(s,size,seed=1):
        r=random.Random(seed); s.size=size; s.mem=bytearray(r.randbytes(size)); s.sr=0; s.wel=False; s.busy=0; s.reset(); s.held=1
    def reset(s): s.bits=0; s.byte=0; s.state='cmd'; s.addr=0; s.out=0xff; s.page=[]
    def cs(s,low):
        if not low:
            if s.state=='wdata' and s.page:
                base=s.addr
                assert len(s.page)<=16
                for i,v in enumerate(s.page): s.mem[(base & ~15)|((base+i)&15)]=v
                s.busy=3; s.wel=False
            s.reset()
    def miso(s): return (s.out>>(7-s.bits))&1
    def pin(s,sck): return s.held if sck else s.miso()
    def clk(s,mosi):
        s.held=s.miso(); s.byte=((s.byte<<1)|mosi)&0xff; s.bits+=1
        if s.bits==8: s.bits=0; b=s.byte; s.byte=0; s.handle(b)
    def handle(s,b):
        st=s.state
        if st=='cmd':
            if b==0x06: s.wel=True; s.state='done'
            elif b==0x05:
                if s.busy: s.busy-=1
                s.state='rdsr'; s.out=s.sr|(1 if s.busy else 0)|(2 if s.wel else 0)
            elif b in (0x03,0x02):
                if b==0x02 and (not s.wel or s.busy): s.state='done'; return
                s.op=b; s.state='a1'
            else: s.state='done'
        elif st=='rdsr': s.out=s.sr|(1 if s.busy else 0)
        elif st=='a1': s.addr=b<<8; s.state='a2'
        elif st=='a2':
            s.addr=(s.addr|b)%s.size
            if s.op==0x03: s.state='rdata'; s.out=s.mem[s.addr]
            else: s.state='wdata'
        elif st=='rdata': s.addr=(s.addr+1)%s.size; s.out=s.mem[s.addr]
        elif st=='wdata': s.page.append(b)

def run_stub(ee, ram):
    """ram: bytearray of 0x42000 bytes for 0x20000000. Runs code at 0x20030000."""
    st={'out':0}
    def w(uc,acc,addr,size,value,ud):
        prev=st['out']
        if addr==0xd0000014: st['out']|=value
        elif addr==0xd0000018: st['out']&=~value
        else: return
        out=st['out']
        assert (out>>17)&1, "expander CS low"
        if ((prev>>22)&1)!=((out>>22)&1): ee.cs(((out>>22)&1)==0)
        if not (out>>22)&1 and not (prev>>18)&1 and (out>>18)&1: ee.clk((out>>19)&1)
    def r(uc,acc,addr,size,value,ud):
        if addr==0xd0000004: uc.mem_write(addr,struct.pack('<I',ee.pin((st['out']>>18)&1)<<16))
        if addr==0x4000c008: uc.mem_write(addr,struct.pack('<I',0xffffffff))
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x20000000,0x42000); uc.mem_map(0x40000000,0x100000); uc.mem_map(0xd0000000,0x1000)
    uc.mem_write(0x20000000,bytes(ram))
    uc.hook_add(UC_HOOK_MEM_WRITE,w,begin=0xd0000000,end=0xd0000fff)
    uc.hook_add(UC_HOOK_MEM_READ,r,begin=0xd0000000,end=0xd0000fff)
    uc.hook_add(UC_HOOK_MEM_READ,r,begin=0x4000c000,end=0x4000c010)
    uc.reg_write(UC_ARM_REG_SP,0x20041000); uc.reg_write(UC_ARM_REG_LR,0x20040001)
    uc.emu_start(0x20030001,0x20040000,count=500_000_000)
    ram[:]=uc.mem_read(0x20000000,0x42000)
