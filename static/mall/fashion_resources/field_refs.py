from pathlib import Path
import sys,struct,re
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import current_listen_static as m
targets={0x543b708:'mFashionTable',0x543b8a8:'Data.Table.Fashion.FashionTable',0x54fce38:'m_pFashionTable',0x52599b0:'FashionTable',0x52599c0:'FashionTable'}
for reg in m.MAP['regions']:
 data=m.DUMP[reg['off']:reg['off']+reg['size']]
 for h in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d](....)',data,re.S):
  va=reg['va']+h.start();t=va+7+struct.unpack('<i',h[1])[0]
  if t in targets:print(hex(va),targets[t]);m.dis(va,90)
