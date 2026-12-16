"""Read-only targeted native resource symbol and RIP-reference evidence."""
from pathlib import Path
import sys,re,struct
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as m
raw=m.EXE_PATH.read_bytes();targets={}
terms=[x.encode() for x in sys.argv[1:]] or [b'GameMapClient',b'MapClient',b'GameMap',b'NpcTable',b'm_spNpcTable',b'm_pNpcTable',b'QSMapInfo',b'NpcInstance',b'NpcPoint',b'NpcPos']
for term in terms:
 pos=0;count=0
 while (off:=raw.find(term,pos))>=0 and count<30:
  pos=off+len(term);start=raw.rfind(b'\0',max(0,off-150),off)+1;end=raw.find(b'\0',off,off+250)
  if end<0:continue
  try:va=m.IB+m.PE.get_rva_from_offset(start)
  except Exception:continue
  text=raw[start:end].decode('ascii','replace');targets[va]=text;print('STRING',hex(va),text);count+=1
for region in m.MAP['regions']:
 data=m.DUMP[region['off']:region['off']+region['size']]
 for hit in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]....',data,re.DOTALL):
  va=region['va']+hit.start();target=va+7+struct.unpack_from('<i',hit.group(),3)[0]
  if target in targets:print('XREF',hex(va),hex(target),targets[target])
