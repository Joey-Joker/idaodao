"""Bounded immutable original-prefix findings;no live addresses are dereferenced."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parents[2]
def sha(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def build():
 path=HERE/'static/feature_resources/runtime_20261029_082307/skills.json';raw=path.read_bytes();data=json.loads(raw)
 resources=json.loads((HERE/'static/combat/career_enhancement_resources.json').read_text('utf8'))['knack']['definitions']
 ids=(20007001,20007002,20007003,20007004,20007101,20007102,20007103,20007104,11126001,11126007,11126008,11126009,11126010,11126011,11126012,11160301,11160303,11160304,11160308,11160902,11160903,11160907,11163501,11163601)
 rows=[]
 for sid in ids:
  found=[(i,r)for i,r in enumerate(data['rows'])if r.get('id')==sid]
  if len(found)!=1:raise ValueError('Expected exact original retained prefix '+str(sid))
  i,r=found[0];rows.append(dict(id=sid,row_index=i,definition_snapshot=r['definition'],row_sha256=sha(r),group=r['group_at8'],words24_29=r['words'][24:29]))
 bindings=[]
 for sid in(20007010,20007020,20007030,11111009,11111008,11111006,11413100,11413101,11413200,11413202,11413300):
  r=resources[str(sid)];bindings.append(dict(physical_id=sid,groups=r['level_group_ids'],tips=r['level_group_tip_ids'],fields=r['fields'],sources=r['sources']))
 return dict(schema='retained-global-original-damage-prefix-findings-v1',source=str(path.relative_to(HERE)),source_sha256=hashlib.sha256(raw).hexdigest(),rows_captured=len(data['rows']),rows=rows,bindings=bindings,
  proof_boundary='Serialized JSON retained original numeric prefixes only;definition values are historical snapshot addresses,not complete FullSkill nor callable pointers. No runtime memory/live operations.',
  findings=[
   dict(root=20007001,exact_positive_group=20007101,binding='Three original physical decorators group20007101/tip20007001;numeric-only LOCAL schedule projection replaces former Huasha donor;uncaptured Logic remains unrecovered'),
   dict(root=11126001,exact_positive_group=11126007,binding='Original three physical decorator group11126007/tip11126001;main numeric-only LOCAL projection supersedes former learned peer donor;uncaptured dispatch remains unrecovered'),
   dict(roots=[11160301,11163501],binding='Qisha physical11413101 binds positive11160902/03/07 to both root tips,not a universal unconditioned child. Wuqu group11160303 itself zero. Adjacent11160304/11163601 positive alone is not dispatch proof.',
        policy='Explicit approved LOCAL numeric-only current learned raw11160201,selected-only;original behavior/Knack/motion gate retained;no full-path AoE claim')])
if __name__=='__main__':
 result=build();out=HERE/'static/skill_semantics/missing_damage_prefix_findings.json';out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8');print(json.dumps(dict(source_rows=result['rows_captured'],prefixes=len(result['rows']),bindings=len(result['bindings']),sha256=hashlib.sha256(out.read_bytes()).hexdigest())))
