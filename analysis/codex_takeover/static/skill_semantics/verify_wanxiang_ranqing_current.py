"""染青等级修复的受影响回归；保留此前全门派整合结果。"""
from pathlib import Path
import datetime,hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).parent;sys.path.insert(0,str(ROOT))
from static.skill_semantics.audit_wanxiang_description_contract import FILES
MODULES=['test_wanxiang_description_contract','test_wanxiang_mechanics','test_wanxiang_liuyun',
 'test_wanxiang_guard_counter_production','test_wanxiang_original_core_knacks','test_wanxiang_original_attack_knacks',
 'test_wanxiang_missing_source','test_wanxiang_path_selection','test_career_team_effects',
 'test_tianxiang_team_source','test_career_tick_owner']
FILES=sorted(set(FILES+['static/skill_semantics/'+m+'.py'for m in MODULES]+[
 'static/skill_semantics/verify_wanxiang_ranqing_current.py','static/skill_semantics/audit_wanxiang_description_contract.py',
 'static/skill_semantics/build_school_description_current.py']))

def hashes():return {p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest()for p in FILES}

if __name__=='__main__':
 cases={};loader=unittest.TestLoader()
 def collect(suite):
  for item in suite:
   if isinstance(item,unittest.TestSuite):collect(item)
   else:cases[item.id()]=item
 for name in MODULES:collect(loader.loadTestsFromName('static.skill_semantics.'+name))
 if loader.errors:raise ValueError('\n'.join(loader.errors))
 before=hashes();saves={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
 stream=io.StringIO();started=datetime.datetime.now(datetime.timezone.utc).isoformat();timer=time.monotonic()
 class Result(unittest.TextTestResult):
  def stopTest(self,test):
   super().stopTest(test)
   if self.testsRun%50==0:print('完成',self.testsRun,'/',len(cases),'失败',len(self.failures),'错误',len(self.errors),flush=True)
 result=unittest.TextTestRunner(stream=stream,verbosity=2,resultclass=Result).run(unittest.TestSuite(cases.values()))
 after=hashes();same_saves=saves=={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
 report=dict(schema='wanxiang-ranqing-current-regression-v1',started_at=started,seconds=round(time.monotonic()-timer,3),
  modules=['static.skill_semantics.'+m for m in MODULES],tests=result.testsRun,test_ids=list(cases),successful=result.wasSuccessful(),
  failures=[dict(test=t.id(),traceback=trace)for t,trace in result.failures],errors=[dict(test=t.id(),traceback=trace)for t,trace in result.errors],
  skipped=[dict(test=t.id(),reason=why)for t,why in result.skipped],source_before=before,source_after=after,
  source_stable=before==after,real_character_before=saves,real_character_unchanged=same_saves,client_validated=False,
  original_native_rank_recovered=False,local_rank_rule='基础1级+当前已支付赴心0..4神韵点；保留更高等级1秒/1次治疗，同级或更高重置20秒',
  reproduction='修复前实际赴心消耗1/2/3/4点神韵后的染青等级均为1，四组断言失败；另复现原效果到期后100ms仍保留rank3/21次的错误续期，现按实际end_at截止；原始全量回归保持历史记录',
  historical_full_regression='static/skill_semantics/school_description_current_regression_20261108.json')
 path=HERE/'wanxiang_ranqing_current_regression_20261108.json';path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 path.with_suffix('.log').write_text(stream.getvalue(),encoding='utf8')
 print(json.dumps({k:report[k]for k in('tests','seconds','successful','source_stable','real_character_unchanged')},ensure_ascii=False),flush=True)
 if not result.wasSuccessful():print(stream.getvalue()[-14000:])
 if not(result.wasSuccessful()and report['source_stable']and same_saves and not result.skipped):raise SystemExit(1)
