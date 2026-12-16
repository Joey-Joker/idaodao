from pathlib import Path
import sys,re,struct,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as m
start=0x4a6a000;code=m.rd(start,0x3c00);rows=[]
for hit in re.finditer(rb'\x48\x8d\x15(....)',code,re.S):
    pos=hit.start();va=start+pos;name=m.string(va+7+struct.unpack('<i',hit[1])[0])
    if not name or not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*',name) or name.endswith('Template'):continue
    before=code[max(0,pos-100):pos]
    adds=list(re.finditer(rb'\x48\x81\xc2(.{4})|\x48\x83\xc2(.)',before,re.S))
    if adds:
        h=adds[-1];off=int.from_bytes(h[1] or h[2],'little')
        kind='direct'
    else:
        adds=list(re.finditer(rb'\x48\x81\xc0(.{4})|\x48\x83\xc0(.)',before,re.S))
        if not adds:continue
        h=adds[-1];off=int.from_bytes(h[1] or h[2],'little');kind='vector_or_nonprimitive'
    if off>=0x1e0:continue
    after=code[pos:pos+100];size=re.search(rb'\x41\xb8(.{4})',after,re.S)
    rows.append(dict(name=name,offset=off,size=int.from_bytes(size[1],'little') if size else None,kind=kind,registration=hex(va)))
Path(__file__).with_name('commodity_fields.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
print(json.dumps(rows,indent=2))
