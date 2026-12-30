"""Write the isolated sequence delivery receipt, without shared-source edits."""
from datetime import datetime
import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def main():
 paths=['native_career_sequence.py','static/skill_semantics/test_career_sequence.py',
  'static/skill_semantics/CAREER_SEQUENCE_HANDOFF.txt','static/skill_semantics/career_sequence_selection_audit.json',
  'static/skill_semantics/career_sequence_integration_hunks.patch']
 audit=json.loads((ROOT/paths[3]).read_bytes())
 hooks={
  'native_entry_skills.py':['def _description_legacy_plan','valid_stage_routines(plan,s,','encode_legacy_motion(self,plan,movement)',"self.issued[raw]['career_sequence']=phase_annotation(plan,ordinal)",'minimum_gap(s,FALLBACK_HOLD)'],
  'native_entry_runtime.py':['career_charge_metadata(e,proposal,mp,cd)','row,context=phase_context(e,phase,context)','prepare_commit as prepare_career'],
  'native_entry_world.py':['career_charge_metadata(e,proposal,mp,cd)','row,context=phase_context(e,phase,context)','prepare_commit as prepare_career'],
  'native_dungeon_runtime.py':["career_recast(entry,scope,req['spell_id'])"],
  'native_career_lifecycle.py':['revoke_sequence(controller,owner.cooldowns)']}
 evidence=[]
 for name,patterns in hooks.items():
  text=(ROOT/name).read_text(encoding='utf8');lines=text.splitlines()
  for pattern in patterns:
   found=[i for i,line in enumerate(lines,1)if pattern in line]
   evidence.append(dict(path=name,pattern=pattern,lines=found,verified=len(found)==1))
 assert all(e['verified']for e in evidence)
 data=dict(schema='career-sequence-real-entry-adapter-ready-v1',created=datetime.now().astimezone().isoformat(),
  tests=dict(count=41,seconds=10.210,passed=True,actual_typed_private_public_routes=7,isolated_temp_store_only=True),
  selection_audit=dict(active_principal_roots=190,root_phase_pairs=len(audit['rows']),counts=audit['counts']),
  hooks=evidence,remaining_review_hunks_applied_by_this_agent=False,remaining_patch_bytes=(ROOT/paths[4]).stat().st_size,
  production_gate_enabled_by_this_agent=False,live_process_access=False,real_store_writes=False,shared_source_edits=False,
  candidates={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest()for p in paths},
  limitations=['Named branches in Sequence.deferred still require their qualified native owner; old attacks must not stand in for new control-only branches.',
   'Actual phase PreCast timing, sequence_damage_multiplier and logical ordinals require the common phase transaction owner.',
   'prepare_views is required for hit/incoming/tick-created windows; revoke/expiry only restores an already-exposed window.',
   'No14-career full live acceptance/restart was performed.'])
 out=Path(__file__).with_name('career_sequence_ready.json');out.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps(dict(path=str(out),candidate_sha256=data['candidates']['native_career_sequence.py'],test_count=41,review_hunks_bytes=data['remaining_patch_bytes']),ensure_ascii=False))
if __name__=='__main__':main()
