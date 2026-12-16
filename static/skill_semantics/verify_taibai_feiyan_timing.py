"""飞燕时序补充回归；342项历史基线保留，不冒充全量重跑。"""
from pathlib import Path
import datetime,hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.skill_semantics import verify_taibai_current as baseline
MODULES=[
 'test_taibai_feiyan_timing','test_taibai_current_description','test_taibai_longzhu_support_contract',
 'test_career_sequence_immunity','test_career_description_selection','test_career_sequence',
 'test_career_effects','test_career_owner_facts','test_career_sequence_hits']
FILES=sorted(set(baseline.FILES+[
 'native_career_sequence_hits.py','native_skill_event_modifiers.py','native_knack_effects.py',
 'static/skill_semantics/verify_taibai_feiyan_timing.py','static/skill_semantics/build_taibai_current_contract.py']+
 ['static/skill_semantics/'+m+'.py'for m in MODULES]))
def hashes():return {name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in FILES}

if __name__=='__main__':
 before=hashes();started=datetime.datetime.now(datetime.timezone.utc).isoformat();timer=time.monotonic()
 names=['static.skill_semantics.'+m for m in MODULES];suite=unittest.defaultTestLoader.loadTestsFromNames(names);tests=baseline.ids(suite)
 assert len(tests)==len(set(tests)),'重复测试ID不得充当新增证据'
 stream=io.StringIO();result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite);after=hashes()
 from static.skill_semantics.test_taibai_feiyan_timing import FeiyanTimingTests
 out=dict(schema='taibai-feiyan-timing-regression-v1',started_at=started,seconds=time.monotonic()-timer,
  command='E:/Python315/python.exe -B static/skill_semantics/verify_taibai_feiyan_timing.py',modules=names,
  testsRun=result.testsRun,unique_tests=len(set(tests)),tests=tests,successful=result.wasSuccessful(),
  failures=[dict(test=t.id(),traceback=trace)for t,trace in result.failures],
  errors=[dict(test=t.id(),traceback=trace)for t,trace in result.errors],skipped=[(t.id(),why)for t,why in result.skipped],
  source_sha256_before=before,source_sha256_after=after,changed_during_run=[p for p in FILES if before[p]!=after[p]],
  actual_timing_measurements=FeiyanTimingTests.measurements,
  environment='actual production Entry/phase/tick;temporary Stores;public/private NPC fixtures;no live client or real save',
  scope='本次仅重跑飞燕时序及受影响序列/免控/状态消费者，342项完整太白回归保留为历史基线')
 path=ROOT/'static/skill_semantics/taibai_feiyan_timing_regression.json';path.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 path.with_suffix('.log').write_text(stream.getvalue(),encoding='utf8')
 print(json.dumps({k:out[k]for k in('testsRun','unique_tests','successful','seconds','changed_during_run','actual_timing_measurements')},ensure_ascii=False))
 if not result.wasSuccessful():print(stream.getvalue()[-24000:])
 raise SystemExit(0 if result.wasSuccessful()and not out['changed_during_run']and not out['skipped']else 1)
