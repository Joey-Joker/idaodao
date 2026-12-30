"""RIP-relative LEA/MOV references to supplied original VAs."""
import sys,struct,re
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'protocol'))
from inspect_native import m
targets={int(x,0) for x in sys.argv[1:]}
for region in m.MAP['regions']:
 code=m.DUMP[region['off']:region['off']+region['size']]
 for match in re.finditer(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',code):
  p=match.start()
  if p+7>len(code):continue
  va=region['va']+p;t=va+7+struct.unpack_from('<i',code,p+3)[0]
  if t in targets:print(hex(va),hex(t));m.dis(va,0x45)
