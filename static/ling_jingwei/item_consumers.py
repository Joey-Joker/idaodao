import sys,contextlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'protocol'))
from inspect_native import m
from capstone.x86 import X86_OP_MEM
with (Path(__file__).parent/'lingshi_item_consumers.txt').open('w',encoding='utf8') as f,contextlib.redirect_stdout(f):
 for i in m.MD.disasm(m.rd(0x2900000,0x90000),0x2900000):
  if any(o.type==X86_OP_MEM and o.mem.disp in (0x1e4,0x1e5,0x1de,0x1e2,0x1ea) for o in i.operands):
   print('TARGET',hex(i.address),i.mnemonic,i.op_str);m.dis(i.address-25,100)
