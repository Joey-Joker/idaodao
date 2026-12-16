import sys,contextlib
from pathlib import Path
H=Path('analysis/codex_takeover/static/identity');sys.path.insert(0,str(H.parent));import current_listen_static as s
with (H/'cooking_handlers_native.txt').open('w',encoding='utf8') as o,contextlib.redirect_stdout(o):
 for va,n in [(0x29decb0,0x500),(0x378cbd0,0x390),(0x2a4eeb0,0x130),(0x2a51210,0x140),(0x1d4f150,0x190),(0x1d57800,0x90)]:s.dis(va,n)
print(H/'cooking_handlers_native.txt')
