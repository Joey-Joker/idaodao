import sys,re,contextlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'protocol'))
from inspect_native import m
with (Path(__file__).parent/'container52_reads.txt').open('w',encoding='utf8') as f,contextlib.redirect_stdout(f):
 for r in m.MAP['regions']:
  a=max(r['va'],0x2900000);b=min(r['va']+r['size'],0x2980000)
  if a>=b:continue
  code=m.rd(a,b-a)
  for h in re.finditer(rb'[\xb8-\xbf]\x34\0\0\0',code):
   va=a+h.start();print('TARGET',hex(va));m.dis(va-50,160)
