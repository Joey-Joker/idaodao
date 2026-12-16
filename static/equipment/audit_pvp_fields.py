from pathlib import Path
import sys,re,struct,json,io,contextlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as s
raw=s.EXE_PATH.read_bytes();matches=[]
for m in re.finditer(rb'[A-Za-z_][A-Za-z_0-9:]{3,100}\x00',raw):
 text=m.group()[:-1].decode('ascii')
 if re.search(r'(Equip.*(Pvp|PVP|Pve|PVE|Current|Active|Container)|((Pvp|PVP|Pve|PVE).*[Ee]quip)|CONT.*(EQUIP|PVP)|EQUIP.*CONT|SCENE_MSGID_EQUIP_PAGE|EQUIP_TYPE_PVE|EQUIP_TYPE_PVP)',text):
  try:matches.append((s.IB+s.PE.get_rva_from_offset(m.start()),text))
  except:pass
print('STRINGS',len(matches));print('\n'.join(hex(a)+' '+t for a,t in matches))
targets=dict(matches);refs=[];fields=[]
pat=re.compile(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
for r in s.MAP['regions']:
 d=s.DUMP[r['off']:r['off']+r['size']]
 for m in pat.finditer(d):
  p=m.start();va=r['va']+p;t=va+7+struct.unpack_from('<i',d,p+3)[0]
  if t in targets:refs.append((va,targets[t]))
 for m in re.finditer(b'\x38\x12\x00\x00',d):
  p=m.start();va=r['va']+p
  out=io.StringIO()
  with contextlib.redirect_stdout(out):s.dis(va-8,55)
  fields.append(dict(address=hex(va),disassembly=out.getvalue()))
out={'strings':[(hex(a),t) for a,t in matches],'refs':[(hex(a),t) for a,t in refs],'field1238':fields}
(Path(__file__).parent/'pvp_field_candidates.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
print('REFS',len(refs));print('\n'.join(hex(a)+' '+t for a,t in refs));print('field1238 count',len(fields))
