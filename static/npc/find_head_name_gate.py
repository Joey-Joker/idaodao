"""Read-only native byte-field consumers for NpcProperty.bShowNamePanel."""
from pathlib import Path
import sys,bisect,struct
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as m
from capstone.x86 import X86_OP_MEM
directory=m.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
functions=[(m.IB+a,m.IB+b) for a,b,_ in struct.iter_unpack('<III',m.rd(m.IB+directory.VirtualAddress,directory.Size)) if a and b>a]
starts=[x[0] for x in functions];candidates=set()
for region in m.MAP['regions']:
 data=m.DUMP[region['off']:region['off']+region['size']];pos=0
 while (off:=data.find(b'\xa4\x01\x00\x00',pos))>=0:
  pos=off+1;va=region['va']+off;n=bisect.bisect_right(starts,va)-1
  if n>=0 and functions[n][0]<=va<functions[n][1]:candidates.add(functions[n])
for start,end in sorted(candidates):
 instructions=list(m.MD.disasm(m.rd(start,end-start),start))
 selected=[i for i in instructions if any(o.type==X86_OP_MEM and o.mem.disp==0x1a4 and o.size==1 for o in i.operands)]
 if selected:
  print('FUNCTION',hex(start),hex(end))
  for i in selected:print(hex(i.address),i.bytes.hex(),i.mnemonic,i.op_str)
  print('calls',','.join(i.op_str for i in instructions if i.mnemonic=='call'))
