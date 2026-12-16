import sys,struct,re,contextlib
from pathlib import Path
H=Path('analysis/codex_takeover/static/identity');sys.path.insert(0,str(H.parent));import current_listen_static as s
with (H/'cooking_discovery_native.txt').open('w',encoding='utf8') as out,contextlib.redirect_stdout(out):
 for mid in range(0x7dc9,0x7dd0):
  b=struct.pack('<I',mid)
  for reg in s.MAP['regions']:
   d=s.DUMP[reg['off']:reg['off']+reg['size']];p=0
   while (p:=d.find(b,p))>=0:
    va=reg['va']+p;p+=4;print('MID',hex(mid),hex(va));s.dis(va-20,65)
 raw=s.EXE_PATH.read_bytes()
 for term in [b'COOK',b'CookBookInfo',b'nRecipeId',b'nCookBook']:
  p=0;c=0
  while (p:=raw.find(term,p))>=0:
   try:va=s.IB+s.PE.get_rva_from_offset(p)
   except:va=0
   print('STR',hex(va),raw[max(0,p-25):p+110]);p+=len(term);c+=1
   if c>=80:break
print(H/'cooking_discovery_native.txt')
