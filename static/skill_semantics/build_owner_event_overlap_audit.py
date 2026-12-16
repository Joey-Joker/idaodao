"""Exactly16 retained selected event statements;no gameplay operation."""
from pathlib import Path
import hashlib,json,sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from native_knack_semantics import resources
STATUS={
 13102121:('native_event_crit_groups','Exact current-description override filters original conditional+.2;Gaibang current+.5 owns replacement.'),
 14113201:('native_event_crit_groups','Original+.5;current Explosion pure only adds single-target damage,not duplicate crit.'),
 14114101:('already_applied_features:fenghua.wuqu_crit','Same+.25 pure feature consumed by Tangmen._mod guard.'),
 15305300:('native_event_crit_groups:15305300','Same+.5 pure Tiger/Cross guard consumes actual original operand owner.'),
 16122300:('native_event_reading_groups','Nine original condition-selected ReadingTime replacements;Taibai pure controls finite sequence count,no second reading numeric.'),
 19003200:('native_event_damage_groups:19003200','Same LOCAL original event x2/pure x2;new exact Wudu guard prevents x4,not merely selected.'),
 19113201:('native_event_reading_groups','Original1000ms suppressed by exact current-description override;current ShenDao300ms policy owns replacement.'),
}
def main():
 r=resources();out=[]
 for key,tail in r['tails'].items():
  for frame in tail['functions']['PreCastFunc'].get('frames',[]):
   for n,op in enumerate(frame['operations']):
    if op['operation_name']!='ModifyEventSkill':continue
    did=int(key);definition=r['catalog']['definitions'][key];field,note=STATUS[did]
    out.append(dict(row=did,group=definition['group_id'],frame=frame['index'],operation=n,
     original_conditions=frame['conditions'],original_operation=op,ownership_field=field,
     interpretation=note,only_actual_filtered_operand_claims_owner=True,original_sources=definition['sources']))
 assert len(out)==16
 files=['native_career_owner_facts.py','native_wudu_mechanics.py','native_skill_event_modifiers.py','native_career_description_overrides.py',
  'native_tangmen_mechanics.py','native_shenwei_mechanics.py','native_gaibang_mechanics.py','native_taibai_mechanics.py','native_shendao_mechanics.py']
 data=dict(schema='actual-original-sixteen-event-overlap-audit-v1',live=False,rows=out,
  source_hashes={s:hashlib.sha256((ROOT/s).read_bytes()).hexdigest()for s in files},
  limits=['Numeric overlap audit only;not full career/Knack completion.',
   'Filtered-out/inactive conditions do not claim ownership;actual callback producer remains authoritative.'])
 p=Path(__file__).with_name('owner_event_overlap_audit.json');p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps(dict(path=str(p),operations=len(out),physical_rows=len(STATUS)),ensure_ascii=False))
if __name__=='__main__':main()
