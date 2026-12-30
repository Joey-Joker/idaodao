from pathlib import Path
import sys,re,struct,json,io,contextlib
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent));import current_listen_static as s
targets={0x535a438:'EquipSetTable',0x54ef938:'Data.Table.EquipmentTable.EquipSetTable',0x55cd800:'stEquipSetInfo',0x55cd810:'m_vEquipSet',0x54fabd8:'m_spEquipSetTable'}
pat=re.compile(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]');out=[]
for r in s.MAP['regions']:
 data=s.DUMP[r['off']:r['off']+r['size']]
 for m in pat.finditer(data):
  p=m.start()
  if p+7>len(data):continue
  va=r['va']+p;t=va+7+struct.unpack_from('<i',data,p+3)[0]
  if t not in targets:continue
  capture=io.StringIO()
  with contextlib.redirect_stdout(capture):s.dis(va,200)
  out.append({'address':hex(va),'target':targets[t],'disassembly':capture.getvalue()})
(HERE/'set_semantics_xrefs.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
print(json.dumps(out,indent=2))
