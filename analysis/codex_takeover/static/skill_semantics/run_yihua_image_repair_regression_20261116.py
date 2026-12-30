"""实际移花登录/装备/地形/群攻跟随补修的关联回归与来源记录。"""
from pathlib import Path
import hashlib,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
HERE=Path(__file__).parent;OUT=HERE/'yihua_image_repair_20261116'

def snapshot():
 paths=[*ROOT.glob('*.py'),*HERE.glob('test_career_image_*.py'),*HERE.glob('test_yihua_*.py')]
 return {p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}

def main():
 OUT.mkdir(exist_ok=True)
 paths=[*HERE.glob('test_career_image_*.py'),*(HERE/n for n in(
  'test_yihua_dayin_owner.py','test_yihua_initial_team_poll.py','test_yihua_missing_source.py'))]
 label='regression'
 if '--delta'in sys.argv:
  label='final_delta'
  paths=[HERE/n for n in('test_career_image_owner.py','test_career_image_subject_rebind.py',
   'test_yihua_follow_retirement.py','test_yihua_shuyu_multi_follow.py',
   'test_yihua_initial_team_poll.py','test_yihua_dayin_owner.py')]
 modules=sorted('static.skill_semantics.'+p.stem for p in paths)
 loader=unittest.TestLoader();cases={}
 def collect(suite):
  for test in suite:
   if isinstance(test,unittest.TestSuite):collect(test)
   else:cases[test.id()]=test
 for module in modules:collect(loader.loadTestsFromName(module))
 if loader.errors:raise ValueError('\n'.join(loader.errors))
 ids=list(cases);before=snapshot();start=time.perf_counter()
 class Progress(unittest.TextTestResult):
  def stopTest(self,test):
   super().stopTest(test)
   if self.testsRun%25==0:print('completed',self.testsRun,'/',len(ids),flush=True)
 with(OUT/(label+'.log')).open('w',encoding='utf8')as log:
  result=unittest.TextTestRunner(stream=log,verbosity=2,resultclass=Progress).run(unittest.TestSuite(cases.values()))
 after=snapshot();changed=[p for p in set(before)|set(after)if before.get(p)!=after.get(p)]
 related=[p for p in changed if p.startswith(('native_career_image_','native_yihua_','static/skill_semantics/test_career_image_','static/skill_semantics/test_yihua_'))]
 report=dict(schema='yihua-image-actual-entry-repair-regression-v1',modules=modules,test_ids=ids,tests=result.testsRun,
  successful=result.wasSuccessful(),seconds=time.perf_counter()-start,source_before=before,source_after=after,
  changed_sources=changed,related_changed_sources=related,related_source_stable=not related,
  failures=[dict(test=t.id(),traceback=e)for t,e in result.failures],errors=[dict(test=t.id(),traceback=e)for t,e in result.errors],
  skipped=[dict(test=t.id(),reason=e)for t,e in result.skipped],client_validated=False,
  scope='Temporary-role actual Coordinator and original public/private Entry/Store/ACK; terrain replies and pose are synthetic; no native client validation')
 (OUT/(label+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps({k:report[k]for k in('tests','successful','seconds','changed_sources','related_source_stable')},ensure_ascii=False),flush=True)
 raise SystemExit(0 if result.wasSuccessful()and not related else 1)

if __name__=='__main__':main()
