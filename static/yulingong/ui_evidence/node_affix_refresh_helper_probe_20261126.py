from pathlib import Path
import hashlib, json
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_MEM, X86_REG_RIP

HERE=Path(__file__).resolve(); ROOT=HERE.parents[3]; REPO=ROOT.parents[1]
IMAGE_PATH=ROOT/'tmp/ylg_runtime_image.bin'; META_PATH=ROOT/'tmp/ylg_runtime_image.json'
DUMP_PATH=REPO/'analysis/protect/out/client_text_nr2.bin'; MAP_PATH=DUMP_PATH.with_suffix('.map.json')
EXE_PATH=REPO/'XVersion/WuXia_Client_dx12.exe'; OUT=HERE.with_name('node_affix_refresh_helpers_20261126.txt')
TARGETS=(0x0f29400,0x031ba560,0x018fa280)
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for block in iter(lambda:f.read(1<<20),b''):h.update(block)
 return h.hexdigest()
def dump_read(dump,mapping,pe,va,n):
 for r in mapping['regions']:
  d=va-int(r['va'])
  if 0<=d and d+n<=int(r['size']):
   o=int(r['off'])+d;return dump[o:o+n]
 rva=va-pe.OPTIONAL_HEADER.ImageBase
 for sec in pe.sections:
  d=rva-sec.VirtualAddress
  if 0<=d and d+n<=sec.SizeOfRawData:return pe.get_data(rva,n)
 return b''
def image_read(image,meta,va,n):
 for r in meta['regions']:
  d=va-int(r['va'],0) if isinstance(r['va'],str) else va-int(r['va'])
  span=int(r['size'],0) if isinstance(r['size'],str) else int(r['size'])
  off=int(r['off'],0) if isinstance(r['off'],str) else int(r['off'])
  if 0<=d and d+n<=span:return image[off+d:off+d+n]
 return b''
def text(ins,read,string_reader):
 out=[]
 for i in ins:
  note=''
  if i.mnemonic=='lea' and len(i.operands)==2 and i.operands[1].type==X86_OP_MEM and i.operands[1].mem.base==X86_REG_RIP:
   t=i.address+i.size+i.operands[1].mem.disp;s=string_reader(t)
   if s:note=' ; rip_target='+hex(t)+' '+repr(s)
  out.append(f'{i.address:#010x} {i.bytes.hex():24s} {i.mnemonic:8s} {i.op_str}{note}')
 return out
meta=json.loads(META_PATH.read_text(encoding='utf-8'));image=IMAGE_PATH.read_bytes()
assert len(image)==meta['length'] and hashlib.sha256(image).hexdigest()==meta['image_sha256']
dump=DUMP_PATH.read_bytes();mapping=json.loads(MAP_PATH.read_text(encoding='utf-8'));pe=pefile.PE(str(EXE_PATH));base=pe.OPTIONAL_HEADER.ImageBase
md=Cs(CS_ARCH_X86,CS_MODE_64);md.detail=True
lines=['费用数据流被调函数：离线静态对照。','当前 PE .pdata 仅用于界定当前版本函数；runtime image 按 tmp/ylg_runtime_image.json 的逐段 VA/off 映射读取，不使用全局 VA-base 换算。','镜像为 mixed-diagnostic-image；若历史字节与当前 dump 不同，不将当前 PE 函数边界/语义外推到历史版本。',f'current PE sha256={sha(EXE_PATH)}; dump sha256={sha(DUMP_PATH)}; image sha256={meta["image_sha256"]}']
summary=[]
for target in TARGETS:
 rva=target-base;matches=[e.struct for e in pe.DIRECTORY_ENTRY_EXCEPTION if e.struct.BeginAddress<=rva<e.struct.EndAddress]
 complete=len(matches)==1
 if complete:
  e=matches[0];start=base+e.BeginAddress;end=base+e.EndAddress
 else:start=target;end=target+0x100
 n=end-start;cur=dump_read(dump,mapping,pe,start,n);old=image_read(image,meta,start,n)
 assert len(cur)==n and len(old)==n,(hex(start),n,len(cur),len(old))
 same=cur==old;ci=list(md.disasm(cur,start));oi=list(md.disasm(old,start));assert ci and oi
 def oldstr(va):
  raw=image_read(image,meta,va,128).split(bytes([0]))[0]
  return raw.decode('ascii') if len(raw)>1 and all(32<=b<127 for b in raw) else ''
 def curstr(va):
  raw=dump_read(dump,mapping,pe,va,128).split(bytes([0]))[0]
  return raw.decode('ascii') if len(raw)>1 and all(32<=b<127 for b in raw) else ''
 summary.append({'target':hex(target),'range':[hex(start),hex(end)],'current_pdata_complete':complete,'bytes':n,'current_instructions':len(ci),'historical_instructions':len(oi),'whole_bytes_equal':same})
 lines.extend(['',f'===== call target {target:#x}; range {start:#x}..{end:#x}; source boundary={"current-PE .pdata" if complete else "bounded 0x100-byte window; no current .pdata entry"}; current-vs-history byte-identical={same} =====','-- historical mixed image bytes --'])
 lines.extend(text(oi,image,oldstr));lines.append('-- current PE mapped dump bytes --');lines.extend(text(ci,dump,curstr))
OUT.write_text(chr(10).join(lines)+chr(10),encoding='utf-8')
print(json.dumps({'targets':summary,'output':str(OUT),'image_region_map':meta['regions']},ensure_ascii=False,indent=2))
