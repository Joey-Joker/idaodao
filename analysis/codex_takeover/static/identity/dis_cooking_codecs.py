import sys,contextlib
from pathlib import Path
H=Path('analysis/codex_takeover/static/identity');sys.path.insert(0,str(H.parent));import current_listen_static as s
with (H/'cooking_codecs_native.txt').open('w',encoding='utf8') as o,contextlib.redirect_stdout(o):
 for v,n in [(0x3cb2b00,0x2250),(0x3caaa70,0x120),(0x29defa0,0x160),(0x378cbd0,0x290)]:s.dis(v,n)
print(H/'cooking_codecs_native.txt')
