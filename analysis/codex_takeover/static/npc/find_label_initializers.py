"""Bounded static label initialization and NPC inline-label call evidence."""
from pathlib import Path
import sys,struct,re,bisect
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as m
from capstone.x86 import X86_OP_MEM
directory=m.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
functions=[(m.IB+a,m.IB+b) for a,b,_ in struct.iter_unpack('<III',m.rd(m.IB+directory.VirtualAddress,directory.Size)) if a and b>a]
for start,end in functions:
 if not (0x24c0000<=start<0x24f0000 or 0x1a00000<=start<0x1ab0000):continue
 instructions=list(m.MD.disasm(m.rd(start,end-start),start))
 matches=[]
 for j,i in enumerate(instructions):
  if 0x24c0000<=start<0x24f0000:
   matched=i.mnemonic=='mov' and i.operands and i.operands[0].type==X86_OP_MEM and i.operands[0].mem.disp==9 and i.operands[0].size==1
  else:matched=i.mnemonic=='lea' and any(o.type==X86_OP_MEM and o.mem.disp==0x600 for o in i.operands)
  if matched:matches.append(j)
 if matches:
  print('FUNCTION',hex(start),hex(end))
  for j in matches:
   for i in instructions[max(0,j-4):j+9]:print(hex(i.address),i.mnemonic,i.op_str)
