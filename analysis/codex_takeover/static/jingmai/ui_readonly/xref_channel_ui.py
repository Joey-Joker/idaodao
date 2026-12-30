from pathlib import Path
import sys,struct,re,contextlib
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'protocol'))
from inspect_native import m
targets={0x5539e58,0x5539ed0,0x5539f18,0x553a818,0x5539e28}
with Path(__file__).with_name('native_cfg_refs.txt').open('w',encoding='utf-8') as out,contextlib.redirect_stdout(out):
 for region in m.MAP['regions']:
  code=m.DUMP[region['off']:region['off']+region['size']]
  for hit in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',code):
   p=hit.start()
   if p+7>len(code):continue
   va=region['va']+p;target=va+7+struct.unpack_from('<i',code,p+3)[0]
   if target in targets:m.dis(va,0x80)
