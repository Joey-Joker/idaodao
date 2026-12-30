"""Independent read-only guard manifest for the inline RawSocket layout.

Writes evidence JSON, never patches an executable or a running process.
Apply only before constructing any connection object. Existing allocations
retain the old layout and cannot safely use the changed displacements.
"""
from pathlib import Path
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import current_listen_static as m
from capstone.x86 import X86_OP_IMM,X86_OP_MEM

ranges=[(0x37b1da0,0x37b20e3),(0x37b4b50,0x37b4bfe),
 (0x37b4c00,0x37b4c8a),(0x37b4c90,0x37b4de5),
 (0x37b7528,0x37b763a),(0x37b76f9,0x37b7822),
 (0x37b97d1,0x37b98f2),(0x37cd371,0x37cd492),
 (0x37cd527,0x37cd63a),(0x37cd6b8,0x37cd7e2),
 (0x37cdb7a,0x37cdca2),(0x37ce58f,0x37ce6b2),
 (0x38e7ce0,0x38e7d99),(0x38e7da0,0x38e7f40),
 (0x38e7f40,0x38e7fe2),(0x3d35150,0x3d35343),
 (0x3d35350,0x3d353aa),(0x4e1e120,0x4e1e13d),
 (0x4e1ecd0,0x4e1ecf0)]
changes=[];observed=[]
for begin,end in ranges:
 for ins in m.MD.disasm(m.rd(begin,end-begin),begin):
  raw=bytearray(ins.bytes);matched=[]
  for op in ins.operands:
   if op.type==X86_OP_MEM:
    value=op.mem.disp
    if value==0x20004:new=0x100004
    elif 0x40000<=value<=0x40048:new=value+0x1c0000
    else:continue
    offset,size=ins.disp_offset,ins.disp_size
   elif op.type==X86_OP_IMM:
    value=op.imm
    if value==0x20000:new=0x100000
    elif value in (0x40040,0x40048):new=0x200048
    else:continue
    offset,size=ins.imm_offset,ins.imm_size
   else:continue
   assert size==4,(hex(ins.address),offset,size)
   assert int.from_bytes(raw[offset:offset+size],'little')==value
   raw[offset:offset+size]=struct.pack('<I',new)
   matched.append({'operand_kind':'memory_displacement' if op.type==X86_OP_MEM else 'immediate','old':value,'new':new,'byte_offset':offset})
  if matched:
   changes.append({'va':ins.address,'expected_hex':ins.bytes.hex(),'replacement_hex':raw.hex(),
    'instruction':ins.mnemonic+' '+ins.op_str,'fields':matched})
doc={'schema':'raw-inline-capacity-guard-review','capacity_before':0x20000,'capacity_after':0x100000,
 'exe_sha256':hashlib.sha256(m.EXE_PATH.read_bytes()).hexdigest(),
 'capture_sha256':hashlib.sha256(m.DUMP).hexdigest(),
 'notes':['Review artifact only; performs no modifications.',
          'Use only at startup before any RawSocket object is allocated.',
          'Allocation sizeof immediates 40040/40048 both become200048, while memory field40040 becomes200040.',
          'Fixed network recv chunk1000 is independent and is intentionally unchanged.',
          'Unrelated generic class constructors7462C0/109EB00 are excluded.'],
 'patches':changes}
out=HERE/'raw_capacity_guard_review.json';out.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({'guards':len(changes),'output':str(out),'functions':len(ranges)}))
