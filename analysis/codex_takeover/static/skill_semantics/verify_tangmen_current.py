"""保存唐门当前描述回归的真实结果及执行前后源码指纹。"""
from pathlib import Path
import argparse,datetime,hashlib,io,json,sys,time,unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
MODULES=[
 'test_tangmen_mechanics','test_career_tangmen_channels','test_career_tangmen_owned_channel',
 'test_tangmen_current_description_contract','test_tangmen_followups',
 'test_career_action_owner','test_career_tick_owner','test_career_effects','test_career_self_conditions',
 'test_career_puppet_owner','test_career_puppet_bridge','test_career_puppet_runtime','test_career_puppet_request',
 'test_career_sequence','test_career_sequence_hits','test_career_cast_bridge','test_career_drinking_owner',
 'test_career_incoming_runtime','test_original_manual_groups','test_original_manual_chains']
NAMES=['static.skill_semantics.'+name for name in MODULES]+['static.test_native_movement_state']
PRODUCTION=[
 'native_tangmen_mechanics.py','native_career_tangmen_channels.py','native_career_tangmen_owned_channel.py',
 'native_tangmen_followups.py','native_career_puppet_bridge.py','native_career_puppet_request.py',
 'native_career_puppet_owner.py','native_career_puppet_runtime.py','native_career_phase_bridge.py',
 'native_career_tick_owner.py','native_career_action_owner.py','native_career_effects.py',
 'native_career_self_conditions.py','native_movement_state.py','native_career_sequence.py',
 'native_career_sequence_hits.py','native_career_cast_bridge.py','native_career_mechanic_facts.py',
 'native_career_owner_facts.py','native_career_damage_modifiers.py','native_career_internal_injury.py',
 'native_career_drinking_owner.py','native_career_incoming.py','native_career_phase_sources.py',
 'native_career_target_registry.py','native_career_area_owner.py','native_career_mechanic_state.py',
 'native_career_mechanic_dispatch.py','native_entry_world.py','native_entry_runtime.py',
 'native_entry_skills.py','native_dungeon_damage.py','world_mob_combat.py','native_career_manual_groups.py']
FILES=PRODUCTION+['static/skill_semantics/'+name+'.py'for name in MODULES]+[
 'static/test_native_movement_state.py','static/skill_semantics/verify_tangmen_current.py',
 'static/skill_semantics/school_description_audit_20261107.json']

def hashes():return {name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in FILES}
def cases(items):
 for item in items:
  if isinstance(item,unittest.TestCase):yield item
  else:yield from cases(item)
def ids(items):return [test.id()for test in cases(items)]
def unique_suite(suite):
 found={}
 for test in cases(suite):found.setdefault(test.id(),test)
 return unittest.TestSuite(found.values()),list(found)

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--plan',type=Path)
 parser.add_argument('--output',type=Path,default=ROOT/'static/skill_semantics/tangmen_current_regression.json')
 args=parser.parse_args()
 target=args.output.resolve()
 if args.output!=parser.get_default('output')and(target.exists()or target.with_suffix('.log').exists()):
  parser.error('保留已有回归证据；请指定新的输出路径')
 if args.plan:
  plan=json.loads(args.plan.read_bytes())['regression']
  NAMES=plan['selectors'];FILES=sorted(set(FILES+plan['source_paths']))
 before=hashes();started=datetime.datetime.now(datetime.timezone.utc).isoformat();timer=time.monotonic()
 suite=unittest.defaultTestLoader.loadTestsFromNames(NAMES)
 assert not unittest.defaultTestLoader.errors,unittest.defaultTestLoader.errors
 assert len(NAMES)==len(set(NAMES))
 suite,tests=unique_suite(suite)
 if args.plan:assert set(tests)==set(plan['test_ids']),'重验计划与当前测试选择集不一致'
 stream=io.StringIO();result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
 after=hashes();elapsed=time.monotonic()-timer
 out=dict(schema='tangmen-current-description-regression-v1',started_at=started,seconds=elapsed,
  command=[sys.executable,'-B',*sys.argv],modules=NAMES,
  testsRun=result.testsRun,unique_tests=len(tests),tests=tests,successful=result.wasSuccessful(),
  failures=[dict(test=t.id(),traceback=trace)for t,trace in result.failures],
  errors=[dict(test=t.id(),traceback=trace)for t,trace in result.errors],skipped=[(t.id(),why)for t,why in result.skipped],
  unexpected_successes=[t.id()for t in result.unexpectedSuccesses],source_sha256_before=before,source_sha256_after=after,
  changed_during_run=[name for name in FILES if before[name]!=after[name]],
  test_environment='actual production routing fixtures,temporary Stores,socketpair;no live client or real save')
 target.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 target.with_suffix('.log').write_text(stream.getvalue(),encoding='utf8')
 print(json.dumps({k:out[k]for k in('testsRun','unique_tests','successful','seconds','changed_during_run')},ensure_ascii=False))
 if not result.wasSuccessful():print(stream.getvalue()[-18000:])
 raise SystemExit(0 if result.wasSuccessful()else 1)
