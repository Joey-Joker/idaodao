from pathlib import Path
import sys,re,struct
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));import current_listen_static as m
targets={0x54f7020,0x54f7040,0x5503248,0x5503278,0x535a688,0x535a6a0,0x535a318}
for region in m.MAP['regions']:
 code=m.DUMP[region['off']:region['off']+region['size']]
 for h in re.finditer(rb'[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d](....)',code,re.S):
  va=region['va']+h.start();t=va+7+struct.unpack('<i',h[1])[0]
  if t in targets:
   print('REF',hex(va),hex(t));m.dis(va-45,110)
