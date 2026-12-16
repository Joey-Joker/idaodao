import sys,contextlib
from pathlib import Path
H=Path('analysis/codex_takeover/static/identity');sys.path.insert(0,str(H.parent));import current_listen_static as s
with (H/'cooking_nested_native.txt').open('w',encoding='utf8') as o,contextlib.redirect_stdout(o):
 for v,n in [(0x3957130,0x2c0),(0x397bf90,0x100),(0x38ff3c0,0x140),(0x38f7610,0x100),(0x38efc00,0x180),(0x38f3320,0x140),(0x3cb4130,0x200),(0x2a4ee80,0x180),(0x378cce0,0x185),(0x30f5750,0x250)]:s.dis(v,n)
print(H/'cooking_nested_native.txt')
