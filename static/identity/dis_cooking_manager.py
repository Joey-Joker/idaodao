import sys,contextlib,json
from pathlib import Path
H=Path('analysis/codex_takeover/static/identity');sys.path.insert(0,str(H.parent));import current_listen_static as s
s.PE.parse_data_directories(directories=[3]);fs=[]
for e in s.PE.DIRECTORY_ENTRY_EXCEPTION:
 a=e.struct.BeginAddress+s.IB;b=e.struct.EndAddress+s.IB
 if 0x30f5a00<=a<0x30f7f00:fs.append((a,b))
with (H/'cooking_manager_native.txt').open('w',encoding='utf8') as o,contextlib.redirect_stdout(o):
 for a,b in fs:s.dis(a,b-a)
print([(hex(a),b-a) for a,b in fs])
