from pathlib import Path
import sys,re,struct,json,io,contextlib
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as s
targets={0x5263a88:'BIND_NONE',0x5263a98:'BIND_NONE',0x5263d48:'BIND_USE',0x5263d58:'BIND_USE',0x5263d68:'BIND_GET',0x5263d78:'BIND_GET',0x54a52e0:'QS_EQUIP_WILL_BIND_QUESTION'}
rows=[]
pat=re.compile(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
for region in s.MAP['regions']:
    code=s.DUMP[region['off']:region['off']+region['size']]
    for m in pat.finditer(code):
        p=m.start()
        if p+7>len(code):continue
        va=region['va']+p;target=va+7+struct.unpack_from('<i',code,p+3)[0]
        if target not in targets:continue
        output=io.StringIO()
        with contextlib.redirect_stdout(output):s.dis(va,150)
        rows.append(dict(address=hex(va),target=targets[target],disassembly=output.getvalue()))
(HERE/'enum_xrefs.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
print(json.dumps(rows,indent=2))
