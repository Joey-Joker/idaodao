"""Cold original client command route,with property-specific arithmetic bound."""
from pathlib import Path
import hashlib,json,struct
import capstone,pefile
ROOT=Path(__file__).resolve().parents[2];TEXT=ROOT.parent/'protect/out/client_text_nr2.bin';MAP=TEXT.with_suffix('.map.json');EXE=ROOT.parents[1]/'XVersion/WuXia_Client_dx12.exe'
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
 raw=TEXT.read_bytes();meta=json.loads(MAP.read_bytes());exe=EXE.read_bytes();pe=pefile.PE(data=exe,fast_load=True)
 def segment(va,size):
  r=next(r for r in meta['regions']if r['va']<=va and va+size<=r['va']+r['size']);off=r['off']+va-r['va'];return raw[off:off+size]
 def disasm(va,size):return[f'{i.address:08x} {i.bytes.hex():24} {i.mnemonic:9} {i.op_str}'for i in capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_64).disasm(segment(va,size),va)]
 def string_at(va):
  off=pe.get_offset_from_rva(va-meta['base']);return exe[off:exe.index(b'\0',off)].decode('ascii')
 props=[]
 for kind,init,global_va,name_va in [('property',0x5cac50,0x6896bc8,0x54c3390),('property',0x5cac80,0x6896bd0,0x54c3380),('property',0x5cacb0,0x6896bd8,0x54c33a0),('mode',0x5cace0,0x6896be0,0x54c339c),('mode',0x5cad10,0x6896be8,0x54c3348),('mode',0x5cad40,0x6896bf0,0x54c3340)]:
  props.append(dict(kind=kind,initializer=hex(init),global_slot=hex(global_va),name_va=hex(name_va),name=string_at(name_va),original_bytes=segment(init,0x20).hex(),disassembly=disasm(init,0x20)))
 if [p['name']for p in props]!=['RangeMax','RangeMin','ReadingTime','Add','Mul','Replace']:raise ValueError('Exact original command property/mode initializers changed')
 handler=segment(0x1b21310,0x175)
 guards={0x1b213e3:'f30f58c2',0x1b213f5:'f30f59c2',0x1b21404:'0f28c2',0x1b21484:'c3'}
 for va,h in guards.items():
  if segment(va,len(bytes.fromhex(h))).hex()!=h:raise ValueError('Original command arithmetic bytes changed')
 path=ROOT/'static/skill_semantics/yihua_modifyeventskill_handler_candidate.txt';path.write_text('\n'.join(disasm(0x1b21310,len(handler)))+'\n',encoding='utf8')
 evidence=dict(schema='original-client-ModifyEventSkill-property-bound-cpu-v1',client_started=False,native_calls_executed=False,
  sources=[dict(path=str(p),sha256=digest(p))for p in(TEXT,MAP,EXE)],
  registration=dict(name_va='0x54c3b28',name=string_at(0x54c3b28),routine='0x1b1ce60',name_xref='0x1b1ce78',handler_store='0x1b1cea8',handler='0x1b21310',bytes=segment(0x1b1ce60,0x53).hex(),disassembly=disasm(0x1b1ce60,0x53)),
  initializers=props,handler=dict(start='0x1b21310',end_inclusive='0x1b21484',sha256=hashlib.sha256(handler).hexdigest(),byte_guards={hex(k):v for k,v in guards.items()},disassembly_file=str(path.relative_to(ROOT)).replace('\\','/')),
  observed=dict(first_argument_flags=[1,1,0],argument_minimum=3,source_context_type=1,
   baseline_fields={'RangeMax':'event+0x10c int','RangeMin':'event+0x108 int','ReadingTime':'event+0x5c float'},
   modes={'Add':'baseline+literal','Mul':'baseline*literal','Replace':'literal'},write='Known property only;clamp0 then cvttss2si and native event setter1a80670',
   TotalDamage_recognized_by_this_handler=False),
  interpretation='Exact client command interprets modes for RangeMin/RangeMax/ReadingTime only.It has no TotalDamage branch.This is not evidence for original server TotalDamage arithmetic or baseline.Wudu local1+literal exception cannot be generalized to Yihua.',
  remaining=['Original server TotalDamage/Mul arithmetic and its baseline','Original Yihua charge producer/rate/consumption','Real accepted third/fourth C2S elapsed proxy before any LOCAL tier materialization'])
 out=ROOT/'static/skill_semantics/yihua_modifyeventskill_cpu_evidence.json';out.write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n',encoding='utf8');print(digest(out))
if __name__=='__main__':main()
