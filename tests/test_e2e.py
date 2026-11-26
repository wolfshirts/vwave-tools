#!/usr/bin/env python3
"""End-to-end test of editor/index.html in headless Chrome.
A mock navigator.usb implements the RP2040 bootrom's PICOBOOT protocol strictly; every EXEC runs the real
stub/stub.bin in unicorn against a simulated EEPROM. Needs: pip install unicorn playwright; a Chrome/Chromium."""
import sys, base64, asyncio, json, random, os, pathlib, shutil
HERE=pathlib.Path(__file__).resolve().parent; ROOT=HERE.parent
sys.path.insert(0,str(HERE))
from eesim import EE, run_stub
from playwright.async_api import async_playwright
SIZE=32768
ee=EE(SIZE,seed=7)
for s in (9,10,11): ee.mem[s*256:s*256+256]=b'\xff'*256      # some blank slots
orig=bytes(ee.mem)
fwbin=ROOT/'firmware/vwave.bin'
if fwbin.exists(): flash=fwbin.read_bytes()
else:  # stand-in image carrying the strings the editor's firmware check looks for
    flash=bytearray(b'\xff'*0xF000); marker=b'XPTUNE\x00VEC1\x00V1.25   \x00'; flash[0xC620:0xC620+len(marker)]=marker; flash=bytes(flash)
MOCK=r"""
(()=>{
 const RAM=new Uint8Array(0x42000), FLASH=Uint8Array.from(atob(window.__FLASH),c=>c.charCodeAt(0));
 const log=window.__usblog=[]; let st={phase:'idle'}, lastTok=0;
 const fail=m=>{log.push('PROTOCOL ERROR: '+m); throw new Error('mock: '+m)};
 const rd=(a,n)=>{ if(a>=0x20000000&&a+n<=0x20042000) return RAM.slice(a-0x20000000,a-0x20000000+n);
   if(a>=0x10000000){const o=new Uint8Array(n).fill(0xff); o.set(FLASH.slice(a-0x10000000,a-0x10000000+n)); return o} fail('read addr '+a.toString(16)) };
 const dev={vendorId:0x2e8a,productId:0x0003,opened:false,configuration:null,
  async open(){this.opened=true},
  async selectConfiguration(){this.configuration={interfaces:[
     {interfaceNumber:0,alternates:[{interfaceClass:8,endpoints:[]}]},
     {interfaceNumber:1,alternates:[{interfaceClass:0xff,endpoints:[{direction:'out',endpointNumber:3},{direction:'in',endpointNumber:4}]}]}]}},
  async claimInterface(i){ if(i!==1)fail('claimed '+i) },
  async controlTransferOut(s){ if(s.request!==0x41||s.index!==1)fail('bad ctrl'); st={phase:'idle'} },
  async close(){},
  async transferOut(ep,data){
   const u=new Uint8Array(data.buffer?data.buffer:data, data.byteOffset||0, data.byteLength);
   if(ep!==3)fail('out ep '+ep);
   if(st.phase==='idle'){
     if(u.length!==32)fail('cmd len '+u.length);
     const v=new DataView(u.buffer,u.byteOffset,32);
     if(v.getUint32(0,true)!==0x431fd10b)fail('magic'); const tok=v.getUint32(4,true); if(tok<=lastTok)fail('token'); lastTok=tok;
     const id=v.getUint8(8), sz=v.getUint8(9), len=v.getUint32(12,true), a0=v.getUint32(16,true), a1=v.getUint32(20,true);
     const need={0x84:8,0x05:8,0x08:4,0x06:0,0x02:12}[id]; if(need!==sz)fail(`cmd ${id} size ${sz}`);
     if((id===0x84||id===0x05)&&a1!==len)fail('range/len mismatch');
     st={phase:len?(id&0x80?'datain':'dataout'):'ack',id,len,a0,a1,buf:[]};
     log.push(`cmd ${id.toString(16)} ${a0.toString(16)} ${len}`); return {status:'ok'};
   }
   if(st.phase==='dataout'){ st.buf.push(u.slice()); const got=st.buf.reduce((s,b)=>s+b.length,0);
     if(got>st.len)fail('too much data'); if(got===st.len){ const all=new Uint8Array(got);let o=0;for(const b of st.buf){all.set(b,o);o+=b.length}
       if(st.a0<0x20000000||st.a0+got>0x20042000)fail('write outside RAM '+st.a0.toString(16)); RAM.set(all,st.a0-0x20000000); st.phase='ack'} return {status:'ok'} }
   if(st.phase==='ack' && (st.id&0x80)){ if(u.length!==0)fail('ack must be zero length'); st={phase:'idle'}; return {status:'ok'} }
   fail('unexpected OUT in phase '+st.phase+' id '+st.id);
  },
  async transferIn(ep,n){
   if(ep!==4)fail('in ep');
   if(st.phase==='datain'){ const d=rd(st.a0,st.len); st.phase='ack'; if(n<st.len)fail('short in request'); return {status:'ok',data:new DataView(d.buffer)} }
   if(st.phase==='ack' && !(st.id&0x80)){
     if(st.id===0x08){ if((st.a0|1)!==0x20030001)fail('exec addr'); 
        let s='';for(let i=0;i<RAM.length;i+=8192)s+=String.fromCharCode(...RAM.subarray(i,i+8192));
        const r=await window.pyExec(btoa(s)); RAM.set(Uint8Array.from(atob(r),c=>c.charCodeAt(0))) }
     if(st.id===0x02) window.__rebooted=true;
     st={phase:'idle'}; return {status:'ok',data:new DataView(new ArrayBuffer(0))} }
   fail('unexpected IN in phase '+st.phase);
  }};
 const usb=new EventTarget(); usb.requestDevice=async()=>dev; usb.getDevices=async()=>[];
 Object.defineProperty(navigator,'usb',{value:usb});
})();
"""
async def main():
    async with async_playwright() as p:
        exe=os.environ.get('CHROME') or shutil.which('google-chrome') or shutil.which('chromium')
        b=await p.chromium.launch(executable_path=exe,args=['--no-sandbox']) if exe else await p.chromium.launch()
        ctx=await b.new_context(accept_downloads=True,viewport={'width':1280,'height':900})
        page=await ctx.new_page()
        errs=[]; page.on('pageerror',lambda e:errs.append(str(e)))
        async def pyexec(b64):
            ram=bytearray(base64.b64decode(b64)); run_stub(ee,ram); return base64.b64encode(bytes(ram)).decode()
        await page.expose_function('pyExec',pyexec)
        await page.add_init_script(f"window.__FLASH='{base64.b64encode(flash).decode()}';"+MOCK)
        await page.goto((ROOT/'editor/index.html').as_uri())
        await page.click('#bConnect')
        await page.wait_for_function("document.getElementById('pillt').textContent.includes('KB EEPROM')",timeout=600000)
        S=await page.evaluate("({size:__vw.S.size, same:Array.from(__vw.S.base).join()==Array.from(__vw.S.img).join(), log:document.getElementById('log').innerText})")
        base=await page.evaluate("btoa(String.fromCharCode(...__vw.S.base))")
        print('size',S['size'],'dump matches chip:',base64.b64decode(base)==orig)
        # edit slot 3 osc param 1 A1 -> 17 ; slot 3 vector 1.1 -> 99
        await page.click('.key[data-k=slot][data-n="3"]')
        await page.fill('input[data-p="0"][data-i="5"]','17'); await page.press('input[data-p="0"][data-i="5"]','Tab')
        await page.fill('input[data-p="1"][data-i="0"]','99'); await page.press('input[data-p="1"][data-i="0"]','Tab')
        # signed field -5 at per-bank A
        await page.fill('input[data-p="0"][data-i="0"]','-5'); await page.press('input[data-p="0"][data-i="0"]','Tab')
        # copy slot 1 -> 20
        await page.click('.key[data-k=slot][data-n="1"]'); await page.click('[data-a=copy]')
        await page.select_option('#dSel','20'); await page.click('#dR button.primary')
        # system edit should be held back
        await page.click('#bSys'); await page.fill('input[data-p="0"][data-i="0"]','1'); await page.press('input[data-p="0"][data-i="0"]','Tab')
        # --- randomizer: 3 modes x 150 runs on slot 4, check every value against loader limits ---
        res=await page.evaluate("""()=>{const V=__vw,bad=[];V.RS.parts={osc:1,bank:1,blocks:1,misc:1,vec:1,mod:1};
          const out={};
          for(const m of ['wild','mutate','breed']){V.RS.mode=m;V.RS.amt=70;let changedAny=0;
            for(let k=0;k<150;k++){const before=V.getBytes('slot',4).map(p=>Array.from(p).join());V.randomize(4);
              const [mb,vb]=V.getBytes('slot',4); if(V.getBytes('slot',4).map(p=>Array.from(p).join()).join()!==before.join())changedAny++;
              out[m]=out[m]||[]; out[m].push([Array.from(mb),Array.from(vb)]);}
            out[m+'_changed']=changedAny;}
          return out}""")
        def sg(b): return b-256 if b>127 else b
        lim={}
        for i in range(4): lim[i]=(-128,126,True)
        for i in range(0x05,0x15): lim[i]=(0,32,False)
        for i in range(0x25,0x35): lim[i]=(0,50,False)
        for i in range(0x35,0x45): lim[i]=(0,3,False)
        for i in range(0x45,0x77): lim[i]=((0,127,True) if (i-0x45)%5<3 else (-128,127,True))
        for i in range(0x7F,0x83): lim[i]=(0,99,False)
        for i in range(0x83,0x8B): lim[i]=(0,140,False)
        for o,(lo,hi) in {0x8B:(0,99),0x8C:(0,99),0x8F:(0,60),0x91:(1,127),0x94:(0,247),0x95:(0,201),0x96:(0,99),0x97:(0,98),0x98:(0,254),0x99:(0,5)}.items(): lim[o]=(lo,hi,o in (0x91,0x99))
        viol=0; kept_mode=True; start=bytes(ee.mem[4*256:5*256])
        for m in ('wild','mutate','breed'):
            for mb,vb in res[m]:
                for o,(lo,hi,sgn) in lim.items():
                    v=sg(mb[o]) if sgn else mb[o]
                    if not lo<=v<=hi: viol+=1
                for o in (0x8D,0x8E):
                    v=mb[o]
                    if (v&7)==7 or ((v>>3)&7)>5 or v>64: viol+=1
                if any(x>140 for x in vb): viol+=1
                if mb[0x92]!=start[0x92] or mb[0x90]!=start[0x90] or mb[0x9A]!=start[0x9A] or mb[4]!=start[4] or mb[0xFF]!=start[0xFF]: kept_mode=False
        print('randomizer: range violations =',viol,'| untouched bytes kept =',kept_mode,'| runs that changed slot:',{m:res[m+'_changed'] for m in ('wild','mutate','breed')})
        # breed values must come from donors (osc params group-wise)
        await page.click('.key[data-k=slot][data-n="4"]')
        await page.click('#bUndo')
        await page.click('#bWrite')
        async with page.expect_download() as dl:
            await page.click('#dR button:has-text("Save backup first")')
        d=await dl.value; bk=open(await d.path(),'rb').read(); print('backup file == original chip:',bk==orig)
        await page.wait_for_selector('#dR button.primary:has-text("Write to module")')
        await page.click('#dR button.primary')
        await page.wait_for_function("/verified|failed|mock/.test(document.getElementById('log').innerText)",timeout=900000)
        img=base64.b64decode(await page.evaluate("btoa(String.fromCharCode(...__vw.S.img))"))
        chip=bytes(ee.mem)
        exp=bytearray(img); exp[:256]=orig[:256]
        print('chip == editor (minus held-back system edit):',bytes(exp)==chip,'| system untouched:',chip[:256]==orig[:256],'| bytes changed on chip:',sum(1 for i in range(SIZE) if chip[i]!=orig[i]))
        e3=bytearray(orig); e3[3*256+5]=17; e3[3*256]=251; v=((3*256-1)*24+0x5000)&0xffff; e3[v%SIZE]=99
        e3[20*256:21*256]=orig[256:512]; v1=((256-1)*24+0x5000)&0xffff; v20=((20*256-1)*24+0x5000)&0xffff
        for i in range(24): e3[(v20+i)%SIZE]=orig[(v1+i)%SIZE]
        print('slots 3/20 exactly as hand-computed:', chip[3*256:4*256]==bytes(e3[3*256:4*256]) and chip[20*256:21*256]==bytes(e3[20*256:21*256]))
        print('dirty after write:', await page.evaluate("__vw.dirtyRuns().length"))
        await page.click('#bReboot'); await page.wait_for_timeout(300)
        print('rebooted:',await page.evaluate('!!window.__rebooted'))
        print('usb protocol errors:',[l for l in await page.evaluate('__usblog') if 'ERROR' in l])
        print('page errors:',errs)
        await b.close()
asyncio.run(main())
