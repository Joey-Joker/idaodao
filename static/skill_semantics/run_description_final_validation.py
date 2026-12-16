"""Stable cold release checks;all character/Store fixtures are temporary."""
from pathlib import Path
import hashlib,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.skill_semantics.audit_description_forms import source_snapshot

GROUPS={
 'continuous':[
  'static.skill_semantics.test_original_manual_groups',
  'static.skill_semantics.test_original_manual_chains',
  'static.skill_semantics.test_yihua_wuyun_charge',
  'static.skill_semantics.test_changsheng_shadow_owner',
  'static.skill_semantics.test_changsheng_shadow_chain'],
 'shared':[
  'static.skill_semantics.test_career_neixi_restore',
  'static.skill_semantics.test_career_neixi_production',
  'static.skill_semantics.test_career_cast_bridge',
  'static.skill_semantics.test_career_action_bianfu_precompose',
  'static.skill_semantics.test_bianfu_entry_integration',
  'static.combat.test_entry_world',
  'static.skill_semantics.test_yihua_dayin_owner',
  'static.skill_semantics.test_career_image_subject_rebind',
  'static.skill_semantics.test_career_incoming_runtime',
  'static.skill_semantics.test_description_normal_profile_gate'],
 'publication':[
  'static.skill_semantics.test_career_wire_publication',
  'static.skill_semantics.test_career_knack_text',
  'static.skill_semantics.test_career_knack_text_compile',
  'static.skills.test_knack_session',
  'static.test_gm_v3_session']
}

class Progress(unittest.TextTestResult):
 def addSuccess(self,test):
  super().addSuccess(test)
  if self.testsRun%10==0:print('completed',self.testsRun,flush=True)

def snapshot(modules):
 values=source_snapshot()
 for path in[Path(__file__).resolve(),*(ROOT/(m.replace('.','/')+'.py')for m in modules)]:
  values[path.relative_to(ROOT).as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
 return values

def run(name):
 from native_career_description_gate import ENABLED
 from native_career_description_wire import PUBLICATION_ENABLED
 before=snapshot(GROUPS[name]);suite=unittest.defaultTestLoader.loadTestsFromNames(GROUPS[name])
 started=time.monotonic();result=unittest.TextTestRunner(verbosity=1,resultclass=Progress).run(suite)
 after=snapshot(GROUPS[name]);changed={p:dict(before=before.get(p),after=after.get(p))for p in set(before)|set(after)if before.get(p)!=after.get(p)}
 out=dict(schema='stable-final-description-cold-validation-v1',group=name,modules=GROUPS[name],
  client_started=False,real_role_save_written=False,normal_profile_gate=ENABLED,physical_wire_gate=PUBLICATION_ENABLED,
  tests=result.testsRun,seconds=time.monotonic()-started,success=result.wasSuccessful(),source_stable=not changed,
  source_snapshot=before,source_changes=changed,
  failures=[dict(test=str(t),trace=trace)for t,trace in result.failures],
  errors=[dict(test=str(t),trace=trace)for t,trace in result.errors])
 path=Path(__file__).with_name('description_final_'+name+'_execution.json')
 path.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
 print(name,out['tests'],out['seconds'],'success',out['success'],'source_stable',out['source_stable'],flush=True)
 return out['success']and out['source_stable']

if __name__=='__main__':sys.exit(0 if run(sys.argv[1])else 1)
