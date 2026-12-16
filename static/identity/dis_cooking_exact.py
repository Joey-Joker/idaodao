import sys,contextlib
from pathlib import Path
H=Path('analysis/codex_takeover/static/identity');sys.path.insert(0,str(H.parent));import current_listen_static as s
s.PE.parse_data_directories(directories=[3])
want=[0x1929582,0x2a4ef3d,0x30f5380,0x4acab00,0x4acbb00]
with (H/'cooking_exact_functions_native.txt').open('w',encoding='utf8') as o,contextlib.redirect_stdout(o):
 for e in s.PE.DIRECTORY_ENTRY_EXCEPTION:
  a=e.struct.BeginAddress+s.IB;b=e.struct.EndAddress+s.IB
  if any(a<=v<b for v in want):s.dis(a,b-a)
print(H/'cooking_exact_functions_native.txt')
