"""Actual29-row group/rank catalog; no empty-expression effect invention."""
from pathlib import Path
import sys,json,hashlib,struct,math
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path.insert(0,str(CORE))
from identity_music_leaf_reader import LEAF_LITERALS
PATH=HERE/'activity_resources_20261101_150849.json'
def main():
 raw_source=PATH.read_bytes();doc=json.loads(raw_source);snapshot=doc['snapshot']['music_leaves'];skills=snapshot['skills'];expansion=snapshot['add_buff_expansion']
 if not doc['read_only']or doc['method']!='ReadProcessMemory'or skills['missing']or skills['expression_errors']:raise ValueError('actual music leaves capture incomplete')
 if tuple(snapshot['requested_literals'])!=LEAF_LITERALS:raise ValueError('music leaf request scope changed')
 enum_path=HERE.parent/'combat/combat_enums.json';enums=json.loads(enum_path.read_bytes());types={r['value']:r['name']for r in enums['life_damage_type']}
 rows={};groups={}
 for row in skills['rows']:
  raw=bytes.fromhex(row['raw']);sid=row['id'];group=row['group_at8'];rank=row['rank']
  if(len(raw)!=0x1a4 or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']or struct.unpack_from('<I',raw)[0]!=sid or
     struct.unpack_from('<I',raw,8)[0]!=group or struct.unpack_from('<I',raw,0x28)[0]!=rank):raise ValueError('actual music leaf identity/hash')
  if not set(LEAF_LITERALS).intersection((sid,group)):raise ValueError('unrequested actual music row')
  pointers={}
  for name,off in(('Add',0x180),('PreCast',0x188),('Logic',0x190)):
   ptr=struct.unpack_from('<Q',raw,off)[0];fn=row['functions'][name]
   if ptr or fn['pointer']!='0x0'or fn['frames']or fn.get('frame_count')!=0:raise ValueError('nonempty music leaf execution needs new audit')
   pointers[name]='0x0'
  def f32(off):
   result=struct.unpack_from('<f',raw,off)[0]
   if not math.isfinite(result):raise ValueError('nonfinite original reflected music field')
   return result
  fields=dict(m_nCategory1=struct.unpack_from('<i',raw,0x2c)[0],m_fCastLength=f32(0x5c),
   m_eLifeDamageType=struct.unpack_from('<i',raw,0x60)[0],m_nLifeDamageValue=struct.unpack_from('<i',raw,0x64)[0],
   m_fLifeDamageFactor=f32(0x68),m_fLifeDamageParam=f32(0x6c),m_fGongLiDamageFactor=f32(0x70),
   m_fSelectRange=f32(0xd0),m_nSelectHeight=struct.unpack_from('<i',raw,0xe8)[0],m_fCDLength=f32(0x12c))
  rows[str(sid)]=dict(id=sid,group=group,rank=rank,raw=row['raw'],raw_sha256=row['raw_sha256'],
   literal_match=row['literal_match'],group_match=row['group_match'],matched_literals=row['matched_original_literals'],
   fields=fields,life_damage_type_name=types[fields['m_eLifeDamageType']],functions=pointers,
   effect_add_buff_ids=[],buff_ttl_ms=None,healing_formula_recovered=False)
  groups.setdefault(str(group),[]).append(sid)
 for key in groups:groups[key].sort(key=lambda sid:rows[str(sid)]['rank'])
 if len(rows)!=29 or len(groups)!=5 or expansion['requested_buff_ids']or expansion['reference_origins']or expansion['rows']or expansion['unsupported_references']:raise ValueError('actual music leaf negative result changed')
 out=dict(schema='original-music-leaf29-catalog-v1',sources=[
   dict(file=str(PATH.relative_to(CORE)),sha256=hashlib.sha256(raw_source).hexdigest()),
   dict(file=str(enum_path.relative_to(CORE)),sha256=hashlib.sha256(enum_path.read_bytes()).hexdigest())],
   capture=dict(session=doc['session'],actor=doc['actor'],map_id=doc['request']['map_id'],exe_sha256=doc['exe_sha256']),
   requested_literals=list(LEAF_LITERALS),rows=rows,groups=groups,
   status=dict(all29_execution_expressions_empty=True,onehop_addbuff_ids=[],original_gain_activation_recovered=False,
    original_gain_ttl_recovered=False,healing_formula_recovered=False),
   field_evidence=dict(source_file='static/protocol/skill_resource_reflection_full.txt',
    category='49E9BAF/49E9BD1:+2C m_nCategory1, not execution type',
    life_damage='49EAEFB..49EB3C2:+60/+64/+68/+6C',
    range='+D0 m_fSelectRange, not lifetime',cooldown='+12C m_fCDLength, not lifetime',
    damage_type9='combat_enums.json:HTT_OTHER1, not a named healing arithmetic'),
   boundary='Exact metadata and negative Add/PreCast/Logic finding only. Do not infer BuffTTL from CD/range or restore HP by negating LifeDamageValue.')
 (HERE/'music_leaf_catalog.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
 print('actual rows',len(rows),'groups',{k:len(v)for k,v in groups.items()},'AddBuff/TTL unresolved')
if __name__=='__main__':main()
