from pathlib import Path
import contextlib,struct,sys
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
with (HERE/'top_rating_property_native.txt').open('w',encoding='utf-8') as fp,contextlib.redirect_stdout(fp):
    for selector in (3,4):
        target=n.IB+struct.unpack('<I',n.rd(0x1eb0ef4+selector*4,4))[0]
        print('SELECTOR',selector,'NATIVE_BRANCH',hex(target));n.dis(target,0x190)
    n.dis(0x2ba16b0,0x200)
    n.dis(0x1eaf810,0xd0)
print((HERE/'top_rating_property_native.txt').read_text(encoding='utf-8')[:12000])
