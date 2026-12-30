from pathlib import Path
import re,struct,sys,contextlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'protocol'))
from inspect_native import m
wanted={0x1a03,0x1a05,0x1a07,0x1a09}
with (Path(__file__).parent/'chess_extra_senders.txt').open('w',encoding='utf8') as f,contextlib.redirect_stdout(f):
 for r in m.MAP['regions']:
  code=m.DUMP[r['off']:r['off']+r['size']]
  for mid in wanted:
   needle=struct.pack('<I',mid);at=0
   while (at:=code.find(needle,at))>=0:
    va=r['va']+at;at+=1
    if 0x3300000<=va<0x33c0000 and code[at-2] in range(0xb8,0xc0):
     print('MID',hex(mid),'AT',hex(va-1));m.dis(va-41,120)
