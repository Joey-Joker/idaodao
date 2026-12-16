from pathlib import Path
import sys,re,struct,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));import current_listen_static as m
HERE=Path(__file__).resolve().parent;raw=m.EXE_PATH.read_bytes();targets={}
for needle in [b'BindTypeTemplate',b'BIND_NONE',b'BIND_GET']:
 p=0
 while (p:=raw.find(needle,p))>=0:
  try:va=m.IB+m.PE.get_rva_from_offset(p)
  except:p+=len(needle);continue
  context=raw[max(0,p-40):p+100].split(b'\0')
  print('STRING',hex(va),context);targets[va]=needle.decode();p+=len(needle)
for region in m.MAP['regions']:
 code=m.DUMP[region['off']:region['off']+region['size']]
 for h in re.finditer(rb'[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d](....)',code,re.S):
  va=region['va']+h.start();t=va+7+struct.unpack('<i',h[1])[0]
  if t in targets:
   print('REF',hex(va),hex(t),targets[t]);m.dis(va-40,130)
