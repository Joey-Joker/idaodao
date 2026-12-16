from pathlib import Path
import sys,re,struct,json
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import current_listen_static as m
start=0x4b4d000;code=m.rd(start,0x13000);rows=[]
for hit in re.finditer(rb'\x48\x8d\x15(....)',code,re.S):
 pos=hit.start();va=start+pos;name=m.string(va+7+struct.unpack('<i',hit[1])[0])
 if not name or not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*',name) or name.endswith('Template'):continue
 before=code[max(0,pos-100):pos]
 adds=list(re.finditer(rb'\x48\x81\xc2(.{4})|\x48\x83\xc2(.)',before,re.S));kind='direct'
 if not adds:
  adds=list(re.finditer(rb'\x48\x81[\xc0\xc1](.{4})|\x48\x83[\xc0\xc1](.)|\x48\x05(.{4})',before,re.S));kind='compound'
 if not adds:continue
 h=adds[-1];off=int.from_bytes(next(x for x in h.groups() if x is not None),'little')
 if off>=0x6e8:continue
 rows.append(dict(name=name,offset=off,offset_hex=hex(off),kind=kind,registration=hex(va)))
Path(__file__).with_name('item_fields.json').write_text(json.dumps(rows,indent=2),encoding='utf8')
print(json.dumps([r for r in rows if any(s.lower() in r['name'].lower() for s in ['pos','avatar','sex','job','career','limit','condition'])],indent=1))
