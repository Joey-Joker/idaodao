from pathlib import Path
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import parse_cylinder_serialized_behaviors as base
from parse_peach_original_behaviors import PeachReader
for key,data in json.loads((HERE/'peach_original_buff_behaviors_20261112.json').read_text('utf-8'))['reflection'].items():base.SCHEMAS[key]=base.normalize(key,data['fields'])
base.ATOM_TYPES.update(m_kToNPCModelBehaviorSet='to_npc_model',m_kBehaviorStateSet='behavior_state',m_kDynamicSkillBehaviorSet='dynamic_skill')
rows=[];errors=[]
for name,kind,ids,nexttag in [('cylinder_Data_Table_SkillBehavior_SkillBehavior_Fashion.decrypted.bin','skill',[20201402,20201405],b'\x02\x00'),('cylinder_Data_Table_BuffBehavior_BuffBehaviorWaiZhuang.decrypted.bin','buff_element',[401645,401646,401648,401649],b'\x05\x00')]:
 raw=(HERE/name).read_bytes()
 for bid in ids:
  offsets=[];at=0;needle=struct.pack('<I',bid)
  while(at:=raw.find(needle,at))>=0:offsets.append(at);at+=4
  if not offsets:errors.append(dict(id=bid,kind=kind,error='no u32 occurrence in fixed carrier'));continue
  valid=[]
  for at in offsets:
   reader=PeachReader(raw,at-2)
   try:
    row=reader.record(kind);valid.append(dict(id=bid,row=row,source=dict(file=name,sha256=hashlib.sha256(raw).hexdigest()),next_bytes=raw[reader.offset:reader.offset+8].hex()))
   except(ValueError,UnicodeError,struct.error)as ex:errors.append(dict(id=bid,at=at,kind=kind,error=str(ex),last=[(k,a,b)for k,a,b,r in reader.trace[-2:]]))
  rows.extend(valid)
 out=HERE/'prologue_behavior_parse_probe_20261112.json';out.write_text(json.dumps(dict(rows=rows,errors=errors),ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(rows=[dict(id=r['id'],offset=r['row']['_serialized_offset'],bytes=r['row']['_serialized_bytes'],next_bytes=r['next_bytes'])for r in rows],errors=errors),ensure_ascii=False,indent=2))
