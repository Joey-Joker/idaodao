"""Guarded startup-only repair of this build's RawSocket receive loop and buffers.

No executable file changes. The reviewed manifest relocates the full inline
layout, including allocations and frees; changing only a length is unsafe.
"""
import hashlib,json
from pathlib import Path
MANIFEST=Path(__file__).resolve().parent/'static/mall/fashion_resources/raw_capacity_guard_review.json'
MANIFEST_SHA256='6bb59eb7df901b678b68ce78cfce3e499a9144bccb87751ce23e3bd3bf197c83'
EXE_SHA256='e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063'
# 原38E7DA0解析同次recv中的后续包头时，应使用尚未消费的r14d。
HEADER_REMAINDER_PATCH=dict(va=0x38e7e1f,expected_hex='443be6410f4cf4',replacement_hex='443bf6410f4cf6')
def load_manifest():
    raw=MANIFEST.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=MANIFEST_SHA256:raise RuntimeError('RawSocket patch review changed')
    doc=json.loads(raw)
    if doc['exe_sha256']!=EXE_SHA256 or doc['capacity_before']!=0x20000 or doc['capacity_after']!=0x100000:
        raise RuntimeError('Unsupported RawSocket review')
    if len(doc['patches'])!=117:raise RuntimeError('Incomplete RawSocket patch review')
    end=0
    for p in doc['patches']:
        before=bytes.fromhex(p['expected_hex']);after=bytes.fromhex(p['replacement_hex'])
        if p['va']<end or not 1<=len(before)==len(after)<=15:raise RuntimeError('Overlapping or resized instruction')
        end=p['va']+len(before)
    return doc

def build_hook():
    patches=sorted([*load_manifest()['patches'],HEADER_REMAINDER_PATCH],key=lambda p:p['va'])
    source=r'''(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
const patches=RAW_PATCHES,hex=s=>Uint8Array.from(s.match(/../g),v=>parseInt(v,16));
const equal=(p,s)=>{const a=new Uint8Array(p.readByteArray(s.length/2)),b=hex(s);return a.every((v,i)=>v===b[i]);};
let attempts=0,patched=false,oldObjectSeen=false,constructed=0;
const terminateSelf=new NativeFunction(Process.getModuleByName('kernel32.dll').getExportByName('TerminateProcess'),'int',['pointer','uint']);
function fail(reason){send({kind:'failed',error:'RawSocket startup repair: '+reason});terminateSelf(ptr(-1),0xc0de00b1);}
function applyBeforeConnect(){
 if(patched)return;
 if(oldObjectSeen){fail('Existing old-layout connection; refusing live relocation');return;}
 try{
  // Verify the entire reviewed layout before the first mutation.
  for(const p of patches)if(!equal(at(p.va),p.expected_hex))throw Error('Code guard mismatch at0x'+p.va.toString(16));
  for(const p of patches){const data=hex(p.replacement_hex);Memory.patchCode(at(p.va),data.length,q=>q.writeByteArray(data));}
  for(const p of patches)if(!equal(at(p.va),p.replacement_hex))throw Error('Patch readback mismatch at0x'+p.va.toString(16));
  patched=true;
  send({kind:'raw_capacity_repair_ready',capacity:0x100000,patches:patches.length,scope:'startup connection allocation, complete inline layout and fragmented receive header'});
 }catch(e){fail(String(e));}
}
function arm(){
 try{
  if(!equal(at(0x3d35150),'4c8bdc57415641574883ec7049c74398')||!equal(at(0x38e7ce0),'48894c2408534883ec3048c7442420fe')){
   if(++attempts<600){setTimeout(arm,100);return;}
   fail('Unpacked entry signatures did not become available');return;
  }
  // Holding the native client-connect entry keeps its allocation ahead of us.
  Interceptor.attach(at(0x3d35150),{onEnter(){applyBeforeConnect();}});
  Interceptor.attach(at(0x38e7ce0),{onEnter(){
   if(!patched)oldObjectSeen=true;
   else if(++constructed<=2)send({kind:'raw_capacity_connection_constructed',capacity:0x100000,object:String(this.context.rcx)});
  }});
  send({kind:'raw_capacity_repair_armed'});
 }catch(e){fail(String(e));}
}
arm();
})();'''
    return source.replace('RAW_PATCHES',json.dumps(patches,separators=(',',':')))
