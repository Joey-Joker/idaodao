from pathlib import Path
import sys,struct,re
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as m
raw=m.EXE_PATH.read_bytes();targets={}
for term in [b'GetGameFunBtnData',b'QSUIGameFunBtnPanel',b'SHANGCHENG',b'GameFunBtnTable',b'GameFunBtn',b'OnGameFunBtn',b'QUICK_OPEN_MALL']:
 start=0
 while (off:=raw.find(term+b'\0',start))>=0:
  start=off+1;va=m.IB+m.PE.get_rva_from_offset(off);targets[va]=term.decode();print('STR',hex(va),term.decode())
for reg in m.MAP['regions']:
 code=m.DUMP[reg['off']:reg['off']+reg['size']]
 for h in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d](....)',code,re.S):
  va=reg['va']+h.start();t=va+7+struct.unpack('<i',h[1])[0]
  if t in targets:print('REF',hex(va),targets[t]);m.dis(va-12,65)
