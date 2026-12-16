"""Retain original causal evidence and refresh the applied verification report."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[2]
def expected(row):
 c=row['career'];a=row['action'];feature=a.get('feature','');tags={x['tag']for x in row['active_before']}
 explicit=a.get('cause_skill',a.get('original_source_root'))
 if explicit in row['learned_roots']:return explicit,'explicit existing cause_skill/original_source_root'
 if c==0:return (18106001,'liyuan_area original creator')if feature.startswith('liyuan.')else(18110001,'shangshan_guard original creator;not shouzhong enhancement area')
 if c==1:return 16102001,'wuhen original guard creator'
 if c==3:
  if a['kind']=='control_immunity_request':return 13106001,'retreat_immunity/sprint original root'
  if a['kind']=='superarmor_request':return 13108001,'nusao_channel original root'
  return 13110001,'drinking_parry original Zuiyin root'
 if c==4:return(14111001,'self_substitute original root')if feature.startswith('substitute.')else(14103001,'baoyu original root')
 if c==8:
  if a.get('cast_key'):
   root=int(a['cast_key'].split(':')[0])
   if root in row['learned_roots']:return root,'explicit existing cast_key authorizing ended immunity'
  return 19191001,'parry original Tianjiang root'
 if c==9:
  if feature.startswith('guiqu.'):return 20006001,'guiqu_motion original root'
  if feature.startswith('huajian.'):return 20012001,'huajian original root'
  return 20009001,'tiandi original root'
 if c==11:return(11141076,'cleanse_motion original root')if feature.startswith('cleanse.')else(11141022,'weiman_channel original root')
 if c==12:return 11151301,'guard original root;not concurrent Fengling CORE'
 raise ValueError('Unreviewed incoming source family '+str((c,a,tags)))
def build():
 audit=json.loads((ROOT/'static/skill_semantics/incoming_action_source_audit.json').read_text('utf8'))
 if not audit['source_violations']:
  existing=ROOT/'static/skill_semantics/incoming_action_source_repairs.json'
  if existing.exists():
   report=json.loads(existing.read_text('utf8'))
   if report.get('status')=='APPLIED_CAUSAL_METADATA_ONLY':
    report['post_apply_verification']=audit
    return report
 rows=[]
 for row in audit['source_violations']:
  root,reason=expected(row)
  if root not in row['learned_roots']:raise ValueError('Repair source is not learned')
  rows.append(dict(career=row['career'],module=row['module'],action=row['action'],
   trigger_event_root=row['event_root'],trigger_statuses=row['active_before'],
   expected_source_root=root,source_reason=reason,expected_trigger_root=row['event_root'],
   test_evidence=row['tests'],status='REVIEW_MAP_NOT_APPLIED',
   repair='At causal action/helper set explicit source_root and retain trigger_root. Do not replace incoming event root or mint a learned child.'))
 unique={}
 for row in rows:
  key=(row['career'],row['expected_source_root'],row['action']['kind'],row['action'].get('feature'))
  unique.setdefault(key,dict(career=key[0],expected_source_root=key[1],action_kind=key[2],feature=key[3]))
 return dict(schema='incoming-source-causal-review-map-v1',status='REVIEW_ONLY_NO_PRODUCTION_EDITS',
  audited_tests=audit['pure_feature_tests'],failures=len(audit['failures']),errors=len(audit['errors']),
  trigger_variants=[0,70001],violation_combinations=len(rows),causal_action_families=list(unique.values()),rows=rows,
  additional_derived_status_repairs=[
   dict(career=0,status='counter_damage/shangshan_pursuit',expected_source_root=18110001,
    evidence='source0 orNPC70001 appears in active_before after incoming;original owner_cast isShangshan'),
   dict(career=3,status='drunken_counter_pending',expected_source_root=13110001,evidence='creation in incoming after drinking_parry;must preserve root,not NPCtrigger'),
   dict(career=8,status='counter_pending',expected_source_root=19191001,evidence='creation in incoming after Tianjiangparry'),
   dict(career=12,status='guard_retreat',expected_source_root=11151301,evidence='source0/NPC70001 in replay active_before after guard event'),
   dict(career=12,status='fengling',expected_source_root=11151101,evidence='CORE pending activation from incoming/tick gives source0;preserve original CORE root')],
  guardrails=[
   'Do not blanketassign event NPCskill as career source or treat positive as proof of learned source.',
   'Do not globallyset d.root to a guardroot:keep actualincoming event identity/dedup and explicit trigger_root.',
   'Use currentlearned causalroot listed,not collateral activebuff root:Shouzhong/Fengling cancoexist butarenot sourceofguardcounter.',
   'Sourcefixes do not imply missing actionkind/coefficient/nativecontrol animation isimplemented. Runtime sourceRoot0diagnostics remainunexecuted until fixed.',
   'Audit only currentpureunit incomingbranches. Additional productionstates require their own proof.'])
if __name__=='__main__':
 r=build();(ROOT/'static/skill_semantics/incoming_action_source_repairs.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n','utf8')
 print(json.dumps(dict(combinations=r['violation_combinations'],causal_families=len(r['causal_action_families']),tests=r['audited_tests']),ensure_ascii=False))
