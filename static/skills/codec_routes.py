from pathlib import Path
import sys,re,struct
sys.path.insert(0,str(Path('analysis/codex_takeover/static').resolve()))
import current_listen_static as m
for target in [0x3bf2080]:
 for reg in m.MAP['regions']:
  code=m.DUMP[reg['off']:reg['off']+reg['size']]
  for hit in re.finditer(b'\xe9',code):
   at=hit.start();va=reg['va']+at
   if at+5<len(code) and va+5+struct.unpack_from('<i',code,at+1)[0]==target:print(hex(va),'jmp',hex(target))
for mid in [0x187,0x172,0x15f]:
 idx=m.rd(0x3bf24b0+mid-0x15f,1)[0];dest=m.IB+int.from_bytes(m.rd(0x3bf2424+idx*4,4),'little');print(hex(mid),idx,hex(dest));m.dis(dest,27)
