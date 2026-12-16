"""Read-only static research, no production imports or live process access."""
from pathlib import Path
import sys,struct,contextlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'protocol'))
from inspect_native import m
with (Path(__file__).parent/'gold_refine_senders.txt').open('w',encoding='utf8') as f,contextlib.redirect_stdout(f):
 for mid in (0x2070,0x2076,0x2078):
  for r in m.MAP['regions']:
   code=m.DUMP[r['off']:r['off']+r['size']];start=0
   while (start:=code.find(struct.pack('<I',mid),start))>=0:
    va=r['va']+start;start+=1
    if 0x2900000<=va<0x2940000:
     print('CANDIDATE',hex(mid),hex(va));m.dis(va-33,0x150)
