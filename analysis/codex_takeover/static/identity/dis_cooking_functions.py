import sys,contextlib,json
from pathlib import Path
H=Path('analysis/codex_takeover/static/identity');sys.path.insert(0,str(H.parent));import current_listen_static as s
s.PE.parse_data_directories(directories=[3]); functions=[]
for e in s.PE.DIRECTORY_ENTRY_EXCEPTION:
 a=e.struct.BeginAddress+s.IB;b=e.struct.EndAddress+s.IB
 if 0x3cb2e00<=a<=0x3cb4e00 or 0x3caa000<=a<=0x3caabf0:functions.append((a,b))
with (H/'cooking_codec_functions_native.txt').open('w',encoding='utf8') as o,contextlib.redirect_stdout(o):
 for a,b in functions:s.dis(a,b-a)
print([(hex(a),hex(b),b-a) for a,b in functions])
