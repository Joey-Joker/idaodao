"""Build strict physical decorator expansion; no client/server mutations."""
from pathlib import Path
import json,hashlib,collections
HERE=Path(__file__).resolve().parent
def main():
 source=HERE/'DECO_GROUP_AUDIT.json';audit=json.loads(source.read_text(encoding='utf-8'));cat=json.loads((HERE/'catalog.json').read_text(encoding='utf-8'))
 opts={r['iSkillDecoID']:r for r in cat['tables']['KnackCfgTable'] if r['iSkillDecoID']}
 allrows=collections.defaultdict(list)
 for r in audit['rows']:allrows[r['id']].append(r)
 keys=('id','group_id','categories','priority','fields','type','scope','level_group_ids','level_group_tip_ids','skill_categories','numeric_prefix')
 definitions={};groups=collections.defaultdict(list)
 for did,copies in sorted(allrows.items()):
  normalized=[{k:r[k] for k in keys} for r in copies]
  if any(r!=normalized[0] for r in normalized):raise ValueError('physical-row prefixes disagree '+str(did))
  row=next(r for r in copies if r['source_resource'].endswith('Retail'))
  definitions[str(did)]={**normalized[0],'field_names':row['field_names'],'sources':[{k:r[k] for k in ('source_resource','source_offset','slice','slice_offset','prefix_length','row_length','row_sha256')} for r in copies]}
  groups[str(row['group_id'])].append(did)
 groups={str(k):sorted(v) for k,v in sorted(groups.items(),key=lambda x:int(x[0]))}
 if set(map(int,groups))!=set(opts) or len(definitions)!=369:raise ValueError('group/row coverage')
 meta={}
 for gid,ids in groups.items():
  rs=[definitions[str(i)] for i in ids];option=opts[int(gid)]
  meta[gid]=dict(knack_option_id=option['iKnackID'],career=option['eCareer'],name=option['szKnackName'],target_skill_groups=sorted({s for r in rs for s in r['level_group_ids']}),fields=sorted({f for r in rs for f in r['field_names']}),cast_length_rows=[dict(id=r['id'],type=r['type'],value=r['numeric_prefix']['cast_length']) for r in rs if 1 in r['fields']],has_precast=any(68 in r['fields'] for r in rs),has_logic=any(71 in r['fields'] for r in rs),has_cd_fields=any(set(r['fields'])&{63,64,65,66,67} for r in rs))
 meta['19001200']['behavior_override']=dict(source_row_id=19001200,function='ChangeSkillBehavior',behavior_id=171120,strike_type_symbol='ST_DEFAULT',evidence='Exact original embedded binary statement arguments',motion_verified=False,do_not_reuse_base_630_path=True)
 meta['19001300']['behavior_override']=dict(source_row_id=19001301,function='ChangeSkillBehavior',behavior_id=171051,strike_type_symbol='ST_TYPE_1',evidence='Exact original embedded binary statement arguments',motion_verified=False,do_not_reuse_base_630_path=True)
 out=dict(schema='original-knack-deco-group-expansion',version=1,groups=groups,definitions=definitions,server_meta=meta,coverage=dict(group_count=len(groups),physical_row_count=len(definitions),source_record_count=len(audit['rows']),base_option_count=len(opts)),sources=dict(catalog_sha256=hashlib.sha256((HERE/'catalog.json').read_bytes()).hexdigest(),audit_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),original_slice_inventory_sha256=hashlib.sha256((HERE.parent/'shenbing/deco_binary_inventory.json').read_bytes()).hexdigest()),policy='groups maps an exact selected iSkillDecoID to all physical native row IDs sharing m_nSkillDecoGroupID. Unknown groups must fail; never synthesize numeric siblings. Recompute absolute1B8 union with other earned decorator sources, deduplicate, enforce256 cap. Prefix values do not establish complete gameplay effects. Behavior variants require a separate timing/motion audit.')
 (HERE/'deco_groups.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
 print(out['coverage'])
if __name__=='__main__':main()
