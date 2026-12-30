"""每项独立进程执行，保留当前来源快照与失败证据。"""
import argparse,datetime,hashlib,json,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
from description_validation_sources import source_file
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('label');p.add_argument('tests',nargs='*')
p.add_argument('--ids-file',type=Path);p.add_argument('--ids-key',default='test_ids')
p.add_argument('--sources-file',type=Path);p.add_argument('--sources-key',default='source_paths')
a=p.parse_args();report_path=HERE/(a.label+'.json');log_path=report_path.with_suffix('.log')
assert not report_path.exists() and not log_path.exists(),'请使用新标签，保留已有证据'
def field(path,key):
 value=json.loads(path.read_bytes())
 for part in key.split('.'):value=value[part]
 return value
ids=a.tests+(field(a.ids_file,a.ids_key)if a.ids_file else[])
assert ids and len(ids)==len(set(ids)),'精确ID须非空且无重复'
if a.sources_file:
 files=set(field(a.sources_file,a.sources_key))
else:
 plan=json.loads((HERE/'zhenwu_complete_revalidation_plan_20261125.json').read_bytes())
 files=set(plan['source_baseline']['files'])
 files.update(row['path']for row in plan['dependency_stabilization_audit']['confirmed_key_snapshot_files'])
 files.update(('native_player_combat_wudu_soul.py','native_player_combat_wudu.py',
 'native_wudu_mechanics.py','native_wudu_description_source.py','native_career_phase_guard.py',
 'native_conglong_mechanics.py','native_conglong_fusion.py','native_conglong_description_source.py',
 'native_conglong_team_source.py','native_conglong_targetability.py',
 'native_player_combat_conglong_taotie.py','native_player_combat_conglong_hualong.py',
 'static/skill_semantics/test_player_combat_session.py',
 'static/skill_semantics/test_wudu_player_vulnerability.py',
 str(Path(__file__).resolve().relative_to(ROOT)).replace('\\','/')))
 closure_path=HERE/'zhenwu_source_dependency_closure_20261126.json'
 files.update(json.loads(closure_path.read_bytes())['files'])
 files.add(closure_path.relative_to(ROOT).as_posix())
files.add(Path(__file__).resolve().relative_to(ROOT).as_posix())
files.update('/'.join(t.split('.')[:-2])+'.py'for t in ids)
files.add('static/skill_semantics/description_validation_sources.py')
files=sorted(name for name in files if source_file(name))
def hashes():return {f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest()for f in files}
child='''import json,sys,unittest
from pathlib import Path
tid,output=sys.argv[1:];loader=unittest.TestLoader();suite=loader.loadTestsFromName(tid)
assert not loader.errors,loader.errors
assert suite.countTestCases()==1,(tid,suite.countTestCases())
r=unittest.TextTestRunner(verbosity=2).run(suite)
data=dict(test_id=tid,testsRun=r.testsRun,successful=r.wasSuccessful(),
 failures=[dict(test=t.id(),traceback=s)for t,s in r.failures],
 errors=[dict(test=t.id(),traceback=s)for t,s in r.errors],
 skipped=[(t.id(),s)for t,s in r.skipped],expected_failures=[(t.id(),s)for t,s in r.expectedFailures])
Path(output).write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
raise SystemExit(0 if r.wasSuccessful()else 1)
'''
before=hashes();started=time.monotonic()
report=dict(started_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
 command=[sys.executable,'-B',*sys.argv],selected_test_ids=ids,selected_tests=len(ids),
 source_sha256_before=before,results=[],successful=False,goal_complete=False)
with log_path.open('x',encoding='utf8')as log:
 for index,tid in enumerate(ids,1):
  drift=[f for f,digest in hashes().items()if before[f]!=digest]
  if drift:report['interrupted_by_source_changes']=drift;break
  message=f'[{index}/{len(ids)}] {tid}';print(message,flush=True);print(message,file=log,flush=True)
  item_path=HERE/(a.label+'.item.json');tick=time.monotonic()
  run=subprocess.run([sys.executable,'-B','-c',child,tid,str(item_path)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
  if item_path.exists():item=json.loads(item_path.read_bytes());item_path.unlink()
  else:item=dict(test_id=tid,testsRun=0,successful=False,child_result_missing=True)
  after=hashes();item.update(seconds=time.monotonic()-tick,returncode=run.returncode,
   changed_sources=[f for f in files if before[f]!=after[f]])
  report['results'].append(item)
  report.update(seconds=time.monotonic()-started,source_sha256_after=after,
   testsRun=sum(row['testsRun']for row in report['results']),changed_during_run=item['changed_sources'])
  report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
  if not item['successful']or run.returncode or item.get('skipped')or item.get('expected_failures')or item['changed_sources']:break
after=hashes();report.update(seconds=time.monotonic()-started,source_sha256_after=after,
 changed_during_run=[f for f in files if before[f]!=after[f]])
report['successful']=len(report['results'])==len(ids)and not report['changed_during_run']and all(
 row['successful']and row['returncode']==0 and not row.get('skipped')and not row.get('expected_failures')for row in report['results'])
report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
print(json.dumps({k:report.get(k)for k in('testsRun','successful','seconds','changed_during_run')}))
raise SystemExit(0 if report['successful']else 1)

