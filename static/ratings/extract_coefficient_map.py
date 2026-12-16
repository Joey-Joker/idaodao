"""Retain coefficient-to-native-key assignments from native map builder."""
import contextlib,json,sys,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as n
from capstone.x86 import X86_OP_MEM,X86_OP_IMM,X86_REG_RBP,X86_REG_R14,X86_REG_R15
HERE=Path(__file__).resolve().parent
START=0x1e634d0;SIZE=0x1e65a31-START
key=None;assignments=[];code=n.rd(START,SIZE)
for ins in n.MD.disasm(code,START):
    ops=ins.operands
    if ins.mnemonic=='mov' and len(ops)==2 and ops[0].type==X86_OP_MEM and ops[0].mem.base==X86_REG_RBP and ops[0].mem.disp==0x30 and ops[1].type==X86_OP_IMM:
        key=ops[1].imm;key_at=ins.address
    if ins.mnemonic=='mov' and len(ops)==2 and ops[1].type==X86_OP_MEM and ops[1].mem.base in (X86_REG_R14,X86_REG_R15):
        assignments.append(dict(key=key,key_at=hex(key_at) if key is not None else None,
          source='ZhanliTrans' if ops[1].mem.base==X86_REG_R14 else 'JianxinTrans',
          row_offset=hex(ops[1].mem.disp),at=hex(ins.address),instruction=ins.op_str,
          branch='flag2' if ins.address<0x1e64789 else 'other_flag'))
doc=dict(native_start=hex(START),native_end=hex(START+SIZE),code_sha256=hashlib.sha256(code).hexdigest(),assignments=assignments,
  caveat='Keys are native map keys, not automatically resource enum values. Tables feed an inverse equipment attribute-budget preview; no full-player score formula asserted.')
(HERE/'native_coefficient_map.json').write_text(json.dumps(doc,indent=2),encoding='utf-8')
with (HERE/'native_coefficient_map.txt').open('w',encoding='utf-8') as f,contextlib.redirect_stdout(f):n.dis(START,SIZE)
print([a for a in assignments if a['row_offset']=='0x1c'])
