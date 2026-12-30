import struct,sys,contextlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'protocol'))
from inspect_native import m
with (Path(__file__).parent/'extract_sender_candidates.txt').open('w',encoding='utf8') as f,contextlib.redirect_stdout(f):
 for r in m.MAP['regions']:
  code=m.DUMP[r['off']:r['off']+r['size']];at=0;needle=struct.pack('<I',0x1a07)
  while (at:=code.find(needle,at))>=0:
   va=r['va']+at;at+=1
   if code[at-2] in range(0xb8,0xc0):print('TARGET',hex(va-1));m.dis(va-1,90)
