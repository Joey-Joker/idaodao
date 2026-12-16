"""Recover direct fields from stItemInfo's native reflection registration."""
import re, json, struct, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as s

start,end=0x4b4d0b9,0x4b60000
code=s.rd(start,end-start)
out=[]
for m in re.finditer(rb'\x48\x8d\x15',code):
    at=m.start(); va=start+at
    target=va+7+struct.unpack_from('<i',code,at+3)[0]
    name=s.string(target)
    if not name or not re.match(r'^[a-zA-Z_][\w]*$',name):continue
    before=code[max(0,at-90):at]
    # Direct primitive registration computes member-base with rdx.
    adds=list(re.finditer(rb'\x48\x81\xc2(.{4})|\x48\x83\xc2(.)',before,re.S))
    if not adds:continue
    a=adds[-1]; off=int.from_bytes(a.group(1) or a.group(2),'little')
    if b'\x48\x2b\x54\x24\x38' not in before[a.end():]:continue
    after=code[at:at+100]
    size=re.search(rb'\x41\xb8(.{4})',after,re.S)
    out.append(dict(name=name,offset=off,size=int.from_bytes(size.group(1),'little') if size else None,
                    registration=hex(va),name_va=hex(target)))
Path(__file__).with_name('item_resource_fields.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
print(json.dumps(out,indent=2))
