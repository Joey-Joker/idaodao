import sys,struct,re,contextlib
from pathlib import Path
H=Path('analysis/codex_takeover/static/identity');sys.path.insert(0,str(H.parent));import current_listen_static as s
with (H/'treasure_single_entry_refs.txt').open('w',encoding='utf8')as o,contextlib.redirect_stdout(o):
 for reg in s.MAP['regions']:
  b=s.DUMP[reg['off']:reg['off']+reg['size']]
  for m in re.finditer(rb'\xe8....',b,re.S):
   a=reg['va']+m.start()
   if a+5+struct.unpack_from('<i',m[0],1)[0]==0x3502c50:print('CALLER',hex(a));s.dis(a-0x50,0x75)
print(H/'treasure_single_entry_refs.txt')
