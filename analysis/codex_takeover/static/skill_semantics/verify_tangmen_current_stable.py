"""共享结算文件并发改动后，只重跑唐门与直接结算消费者。"""
import datetime,io,json,time,unittest
from verify_tangmen_current import ROOT,hashes

names=['static.skill_semantics.'+name for name in(
 'test_tangmen_mechanics','test_career_tangmen_channels','test_career_tangmen_owned_channel',
 'test_tangmen_current_description_contract','test_tangmen_followups',
 'test_career_cast_bridge','test_career_drinking_owner','test_career_tick_owner','test_career_action_owner')]
before=hashes();started=datetime.datetime.now(datetime.timezone.utc).isoformat();timer=time.monotonic()
stream=io.StringIO();result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(names))
after=hashes()
out=dict(schema='tangmen-current-stable-followup-v1',started_at=started,seconds=time.monotonic()-timer,
 command='E:/Python315/python.exe -B static/skill_semantics/verify_tangmen_current_stable.py',modules=names,
 testsRun=result.testsRun,successful=result.wasSuccessful(),
 failures=[dict(test=t.id(),traceback=trace)for t,trace in result.failures],errors=[dict(test=t.id(),traceback=trace)for t,trace in result.errors],
 skipped=[(t.id(),why)for t,why in result.skipped],source_sha256_before=before,source_sha256_after=after,
 changed_during_run=[name for name in before if before[name]!=after[name]])
path=ROOT/'static/skill_semantics/tangmen_current_stable_regression.json'
path.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8');path.with_suffix('.log').write_text(stream.getvalue(),encoding='utf8')
print(json.dumps({k:out[k]for k in('testsRun','successful','seconds','changed_during_run')},ensure_ascii=False))
if not result.wasSuccessful():print(stream.getvalue()[-18000:])
raise SystemExit(0 if result.wasSuccessful()else 1)
