"""Print relevant original instructions from retained bytes, never execute them."""
from pathlib import Path
import contextlib,sys
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
with (HERE/'tooltip_original_native.txt').open('w',encoding='utf-8') as f,contextlib.redirect_stdout(f):
    for va,size in [(0x19738c0,0x200),(0x1e20580,0x630),(0x19abce0,0x150),(0x2126a30,0xb0),(0x2126c00,0xb0),(0x25c4240,0x65)]:n.dis(va,size)
print('Wrote tooltip_original_native.txt; original instructions only')
