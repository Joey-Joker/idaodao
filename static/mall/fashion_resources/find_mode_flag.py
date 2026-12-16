"""Bounded read-only xrefs of the appearance-reset mode byte."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import current_listen_static as m
import struct

for region in m.MAP['regions']:
 data=m.DUMP[region['off']:region['off']+region['size']]
 for encoded in ('0fb681d8210000','8a81d8210000','8881d8210000','c681d8210000'):
  pattern=bytes.fromhex(encoded);start=0
  while (off:=data.find(pattern,start))>=0:
   print(hex(region['va']+off),encoded)
   start=off+1
 start=0
 while (off:=data.find(bytes.fromhex('d8210000'),start))>=0:
  start=off+1
  for begin in range(max(0,off-5),off):
   ins=next(m.MD.disasm(data[begin:off+6],region['va']+begin),None)
   if ins and ins.address+ins.size==region['va']+off+4 and ins.mnemonic in ('mov','movzx','cmp','test'):
    print('disp access',hex(ins.address),ins.mnemonic,ins.op_str)
 for off in range(len(data)-5):
  if data[off]==0xe8 and region['va']+off+5+struct.unpack_from('<i',data,off+1)[0]==0x1b7e3b0:
   print('getter call',hex(region['va']+off))
 for off in range(len(data)-7):
  if data[off:off+2] in (b'\x48\x8d',b'\x4c\x8d') and data[off+2]&0xc7==5:
   if region['va']+off+7+struct.unpack_from('<i',data,off+3)[0]==0x1b7e3b0:
    print('getter lea',hex(region['va']+off))
