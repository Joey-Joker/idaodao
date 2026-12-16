import sys,struct,re,contextlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'protocol'))
from inspect_native import m
addresses={int(x,0) for x in sys.argv[2:]}
with (Path(__file__).parent/sys.argv[1]).open('w',encoding='utf-8') as f,contextlib.redirect_stdout(f):
 for r in m.MAP['regions']:
  code=m.DUMP[r['off']:r['off']+r['size']]
  for q in re.finditer(b'\xe8',code):
   at=q.start()
   if at+5<=len(code):
    va=r['va']+at;target=va+5+struct.unpack_from('<i',code,at+1)[0]
    if target in addresses:print('CALL',hex(va),'->',hex(target));m.dis(va-60,160)
  for q in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',code):
   at=q.start()
   if at+7<=len(code):
    va=r['va']+at;target=va+7+struct.unpack_from('<i',code,at+3)[0]
    if target in addresses:print('REF',hex(va),'->',hex(target));m.dis(va-60,160)
