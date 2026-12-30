"""收束暗器镜像补丁：原持续预算、三输入、受方提交和邻域回归。"""
from pathlib import Path
import hashlib,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
HERE=Path(__file__).parent

def main():
 label=sys.argv[1]
 modules=['static.skill_semantics.'+name for name in (
  ('test_tangmen_dark_image',)if label=='dark'else
  ('test_tangmen_owned_image','test_manual_image_receipt','test_original_manual_groups',
   'test_career_tangmen_owned_channel','test_career_tangmen_channels','test_tangmen_dark_image'))]
 out=HERE/'tangmen_dark_final_20261117';out.mkdir(exist_ok=True)
 report=out/(label+'.json');log=report.with_suffix('.log')
 if report.exists()or log.exists():raise FileExistsError('保留已有证据：'+str(report))
 loader=unittest.TestLoader();cases={}
 def collect(suite):
  for case in suite:
   if isinstance(case,unittest.TestSuite):collect(case)
   else:cases[case.id()]=case
 for module in modules:collect(loader.loadTestsFromName(module))
 if loader.errors:raise ValueError('\n'.join(loader.errors))
 paths=sorted({*ROOT.glob('*.py'),*HERE.glob('test_*.py')})
 def snapshot():return {p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
 before=snapshot();started=time.perf_counter();ids=list(cases)
 class Progress(unittest.TextTestResult):
  def stopTest(self,test):
   super().stopTest(test)
   print(f'{self.testsRun}/{len(ids)} {test.id()} failures={len(self.failures)} errors={len(self.errors)}',flush=True)
 with log.open('x',encoding='utf8')as stream:
  result=unittest.TextTestRunner(stream=stream,verbosity=2,resultclass=Progress).run(unittest.TestSuite(cases.values()))
 after=snapshot();changed=[p for p in before if before[p]!=after[p]]
 data=dict(modules=modules,test_ids=ids,tests=result.testsRun,successful=result.wasSuccessful(),seconds=time.perf_counter()-started,
  failures=[dict(test=t.id(),traceback=e)for t,e in result.failures],errors=[dict(test=t.id(),traceback=e)for t,e in result.errors],
  skipped=[dict(test=t.id(),reason=e)for t,e in result.skipped],source_before=before,source_after=after,changed_sources=changed,
  source_stable=not changed,scope='原业务入口、临时Store、真实socket；合成地形与时钟，无游戏客户端验收',client_validated=False)
 report.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps({k:data[k]for k in('tests','successful','seconds','changed_sources')},ensure_ascii=False),flush=True)
 raise SystemExit(0 if result.wasSuccessful()else 1)

if __name__=='__main__':main()
