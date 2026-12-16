"""串行执行计划内11项化龙夹具测试；每项独立进程，旧证据保持原样。

 主线程空闲且来源冻结后运行本文件。每次创建独有目录，保留逐项输出和诊断；
 全过且运行前后/发布前源码一致才写新schema、player5索引和mixed1报告。
 最后打印矩阵显式消费新路径的命令，不自动运行builder。
 """
from pathlib import Path
import argparse
import ast
import datetime
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import uuid

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
SELF=Path(__file__).resolve()
BUILDER=HERE/'build_conglong_feature_matrix.py'
PLAN=HERE/'conglong_generation_revalidation_plan_20261125.json'
SCHEMA='conglong-hualong-fixture-revalidation-v1'
GROUPS=('hualong_matrix_minimum_6','hualong_changed_shared_paths_supplement_5')


def write_json(path,value):
 with path.open('x',encoding='utf8')as stream:
  json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n')


def snapshot(paths):
 result={}
 for path in sorted(paths):
  with(ROOT/path).open('rb')as stream:result[path]=hashlib.file_digest(stream,'sha256').hexdigest()
 return result


def planned_tests():
 plan=json.loads(PLAN.read_text(encoding='utf8'))
 groups={row['id']:row for row in plan['test_groups']}
 tests=[row['test_id']for name in GROUPS for row in groups[name]['tests']]
 assert len(tests)==len(set(tests))==11
 return tests


def worker(test_id,scratch,manifest):
 """只在子进程安装文件边界，测试Store及所有写入限于本进程临时根。"""
 import unittest
 scratch=scratch.resolve();tempfile.tempdir=str(scratch)
 sys.path.insert(0,str(ROOT))
 paths=json.loads(manifest.read_text(encoding='utf8'))
 before={};blocked=[];store_paths=set();tracking=True
 local=threading.local();lock=threading.RLock()

 def guard(event,args):
  if event=='open'and isinstance(args[0],(str,bytes,os.PathLike)):
   path=Path(os.fsdecode(args[0])).resolve();name=path.name.lower()
   is_store=(name.startswith(('role_inventory_','role_skill_slots_','role_skillbar_',
     'role_client_settings_','offline_inventory','offline_roles','offline_skill_slots',
     'offline_family_','offline_league_'))
     or '.mall.json'in name or '.skillbar.json'in name)
   if path.is_relative_to(scratch):
    if is_store:store_paths.add(str(path))
    return
   mode,flags=args[1:3]
   writing=(isinstance(mode,str)and any(flag in mode for flag in 'wax+'))or bool(flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND))
   if is_store or writing:
    blocked.append(dict(event=event,path=str(path),reason='non_fixture_store'if is_store else'non_fixture_write'))
    raise PermissionError('化龙重验拒绝临时根外存档/写入: '+str(path))
   if tracking and path.is_relative_to(ROOT)and not local.__dict__.get('hashing',False):
    if path.suffix=='.pyc':path=Path(importlib.util.source_from_cache(str(path)))
    key=path.relative_to(ROOT).as_posix()
    with lock:
     if key not in before:
      local.hashing=True
      try:before.update(snapshot([key]))
      finally:local.hashing=False
  elif event in('os.rename','os.remove','os.rmdir','os.mkdir'):
   targets=args[:2]if event=='os.rename'else args[:1]
   for target in targets:
    path=Path(os.fsdecode(target)).resolve()
    if not path.is_relative_to(scratch):
     blocked.append(dict(event=event,path=str(path),reason='non_fixture_mutation'))
     raise PermissionError('化龙重验拒绝临时根外修改: '+str(path))

 sys.addaudithook(guard)
 data=dict(requested_test_id=test_id,started_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
  executed_test_ids=[],passed_test_ids=[],tests_run=0,failures=[],errors=[],skipped=[],
  expected_failures=[],unexpected_successes=[],observed={},fixture_only=True)
 timer=time.monotonic()
 try:
  before.update(snapshot(paths))
  assert test_id in planned_tests()
  loader=unittest.TestLoader();suite=loader.loadTestsFromName(test_id)
  if loader.errors or suite.countTestCases()!=1:
   raise ValueError('精确ID未解析为单项测试: '+repr(loader.errors))

  class Result(unittest.TextTestResult):
   def startTest(self,test):
    data['executed_test_ids'].append(test.id());super().startTest(test)
    write_json(scratch/'started.json',dict(executed_test_ids=list(data['executed_test_ids']),tests_run=self.testsRun))
   def addSuccess(self,test):
    data['passed_test_ids'].append(test.id())
    if test_id.startswith('static.skill_semantics.test_player_combat_conglong_mixed_area.'):
     data['observed']=test.observed
    super().addSuccess(test)

  result=unittest.TextTestRunner(stream=sys.stdout,verbosity=2,resultclass=Result).run(suite)
  data.update(tests_run=result.testsRun,
   failures=[dict(test=t.id(),traceback=text)for t,text in result.failures],
   errors=[dict(test=t.id(),traceback=text)for t,text in result.errors],
   skipped=[dict(test=t.id(),reason=text)for t,text in result.skipped],
   expected_failures=[dict(test=t.id(),traceback=text)for t,text in result.expectedFailures],
   unexpected_successes=[test.id()for test in result.unexpectedSuccesses])
 except Exception:
  message=traceback.format_exc();print(message,file=sys.stderr,flush=True)
  data['errors'].append(dict(test=test_id,stage='worker_setup_or_execution',traceback=message))
 tracking=False
 try:after=snapshot(before)
 except OSError:
  after={};data['errors'].append(dict(test=test_id,stage='source_after',traceback=traceback.format_exc()))
 data.update(source_hashes_before=before,source_hashes_after=after,source_stable=bool(before)and before==after,
  blocked_file_accesses=blocked,temporary_root_paths=[str(scratch)],temporary_store_paths=sorted(store_paths),
  real_character_store_access='not_accessed'if not blocked else'blocked_attempt',
  elapsed_seconds=round(time.monotonic()-timer,3),finished_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
 data['successful']=(data['executed_test_ids']==data['passed_test_ids']==[test_id]and data['tests_run']==1
  and not any(data[key]for key in('failures','errors','skipped','expected_failures','unexpected_successes','blocked_file_accesses'))
  and data['source_stable'])
 write_json(scratch/'result.json',data)
 return 0 if data['successful']else 1


def run(args):
 tests=planned_tests();minimum=tests[:6];mixed_id=minimum[5];player_id=minimum[3];qisha_id=minimum[4]
 tree=ast.parse(BUILDER.read_text(encoding='utf8'),filename=str(BUILDER))
 constants={node.targets[0].id:ast.literal_eval(node.value)for node in tree.body
  if isinstance(node,ast.Assign)and len(node.targets)==1 and isinstance(node.targets[0],ast.Name)
  and node.targets[0].id in('HUALONG_SOURCE_PATHS','HUALONG_REVALIDATION_SCHEMA')}
 assert constants['HUALONG_REVALIDATION_SCHEMA']==SCHEMA
 base_paths=set(constants['HUALONG_SOURCE_PATHS'])|{test.rsplit('.',2)[0].replace('.','/')+'.py'for test in tests}
 base_paths.update(path.relative_to(ROOT).as_posix()for path in(SELF,PLAN,BUILDER))
 run_id=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:12]
 output=(args.output_dir or HERE/'conglong_hualong_fixture_20261125_runs'/run_id).resolve()
 output.relative_to(ROOT)
 output.mkdir(parents=True,exist_ok=False)
 before=snapshot(base_paths);initial_before=dict(before);records=[];source_conflicts=[];source_errors=[]
 command=subprocess.list2cmdline([sys.executable,*sys.argv])
 started=datetime.datetime.now(datetime.timezone.utc).isoformat()
 environment=dict(os.environ,PYTHONUTF8='1',PYTHONIOENCODING='utf-8',PYTHONDONTWRITEBYTECODE='1')
 for ordinal,test_id in enumerate(tests,1):
  print(f'[{ordinal}/11] {test_id}',flush=True)
  with tempfile.TemporaryDirectory(prefix='conglong-hualong-fixture-')as folder:
   scratch=Path(folder);manifest=scratch/'sources.json';write_json(manifest,sorted(base_paths))
   child=[sys.executable,'-B','-u',str(SELF),'--worker-test-id',test_id,
    '--worker-root',str(scratch),'--source-manifest',str(manifest)]
   timer=time.monotonic();timed_out=False;launch_error=None
   try:
    with subprocess.Popen(child,cwd=ROOT,env=environment,stdout=subprocess.PIPE,stderr=subprocess.PIPE)as process:
     try:stdout,stderr=process.communicate(timeout=args.timeout_seconds)
     except subprocess.TimeoutExpired:
      timed_out=True;process.kill();stdout,stderr=process.communicate()
     returncode=process.returncode
   except OSError:
    launch_error=traceback.format_exc();stdout=b'';stderr=launch_error.encode('utf8');returncode=None
   result_path=scratch/'result.json';record=None;result_error=None
   if result_path.is_file():
    try:record=json.loads(result_path.read_text(encoding='utf8'))
    except(OSError,json.JSONDecodeError):result_error=traceback.format_exc()
   if record is None:
    record=dict(requested_test_id=test_id,executed_test_ids=[],passed_test_ids=[],tests_run=0,
     failures=[],errors=[dict(test=test_id,stage='subprocess',
      reason='launch_error'if launch_error else'timeout'if timed_out else'invalid_worker_result'if result_error else'missing_worker_result',
      traceback=result_error or launch_error or '')],
     skipped=[],successful=False,source_stable=False,source_hashes_before={},source_hashes_after={})
    started_path=scratch/'started.json'
    if started_path.is_file():
     try:record.update(json.loads(started_path.read_text(encoding='utf8')))
     except(OSError,json.JSONDecodeError):
      record['errors'].append(dict(test=test_id,stage='started_record',traceback=traceback.format_exc()))
   elif timed_out:record['errors'].append(dict(test=test_id,stage='subprocess',reason='timeout'))
   record.update(command=subprocess.list2cmdline(child),returncode=returncode,timed_out=timed_out,
    worker_result_received=result_path.is_file()and result_error is None,
    stdout=stdout.decode('utf8',errors='replace'),stderr=stderr.decode('utf8',errors='replace'),
    parent_elapsed_seconds=round(time.monotonic()-timer,3))
   record['output']=record['stdout']+record['stderr']
   record['successful']=record['successful']and returncode==0 and not timed_out
   record['record_path']=(output/f'{ordinal:02d}.json').relative_to(ROOT).as_posix()
   record['raw_output_reference']=dict(stdout=(output/f'{ordinal:02d}.stdout.log').relative_to(ROOT).as_posix(),
    stderr=(output/f'{ordinal:02d}.stderr.log').relative_to(ROOT).as_posix())
   write_json(ROOT/record['record_path'],record)
   (output/f'{ordinal:02d}.stdout.log').write_bytes(stdout)
   (output/f'{ordinal:02d}.stderr.log').write_bytes(stderr)
   records.append(record)
   for path,digest in record['source_hashes_before'].items():
    if path in before and before[path]!=digest:
     source_conflicts.append(dict(path=path,initial=before[path],test_id=test_id,observed=digest))
    before.setdefault(path,digest)
  print('PASS'if record['successful']else'FAILED',flush=True)
 try:after=snapshot(before)
 except OSError:
  after={};source_errors.append(dict(stage='source_after',traceback=traceback.format_exc()))
 stable=before==after and not source_conflicts and not source_errors and all(row['source_stable']for row in records)
 common=dict(run_id=run_id,command=command,started_at=started,
  finished_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
  fixture_only=True,real_character_store_access='not_accessed'if all(
   row.get('real_character_store_access')=='not_accessed'for row in records)else'not_verified',
  source_hashes_before=before,source_hashes_after=after,source_stable=stable,source_conflicts=source_conflicts,
  initial_source_hashes_before=initial_before,
  source_capture_scope='baseline_before_run_plus_each_observed_input_before_first_read',
  tracked_production_paths=sorted(path for path in before if path.endswith('.py')and not path.startswith('static/')and path not in {SELF.relative_to(ROOT).as_posix(),BUILDER.relative_to(ROOT).as_posix()}),
  tracked_test_paths=sorted(path for path in before if path.endswith('.py')and Path(path).name.startswith('test_')),
  tracked_original_binding_paths=sorted(path for path in before if not path.endswith('.py')and path!=PLAN.relative_to(ROOT).as_posix()),
  fixture_construction_source_refs=['static/test_career_session_integration.py:45',
   'static/test_career_session_integration.py:50','static/skill_semantics/test_player_combat_session.py:208',
   'static/skill_semantics/test_player_combat_session.py:215','static/dungeons/test_dungeon_runtime.py:64',
   'static/dungeons/test_dungeon_runtime.py:67'],
  temporary_root_paths=[path for row in records for path in row.get('temporary_root_paths',[])],
  temporary_store_paths=[path for row in records for path in row.get('temporary_store_paths',[])],
  client_validated=False,remaining_boundaries=[
   '原多斩回调/客户端输入、动画、低空及物理到达未验证；8刀/250ms沿明确LOCAL。',
   '破军同刀2NPC+2真人合并路由，以及整刀真命中但全零HP伤害仍无专用覆盖。',
   '61103/61104仍开放；本化龙重验不扩大其他技能长描述实现结论。'])

 def report(rows):
  return dict(common,executed_test_ids=[test for row in rows for test in row['executed_test_ids']],
   tests_run=sum(row['tests_run']for row in rows),successful=stable and all(row['successful']for row in rows),
   failures=[value for row in rows for value in row['failures']],
   errors=[value for row in rows for value in row['errors']]+source_errors,skipped=[value for row in rows for value in row['skipped']],
   expected_failures=[value for row in rows for value in row.get('expected_failures',[])],
   unexpected_successes=[value for row in rows for value in row.get('unexpected_successes',[])],
   raw_output_reference=[row['raw_output_reference']for row in rows],
   output='\n'.join(row['requested_test_id']+'\n'+row['output']for row in rows),test_results=rows)

 execution=report(records);execution['schema']='conglong-hualong-fixture-execution-v1'
 try:current=snapshot(before)
 except OSError:
  current={};execution['errors'].append(dict(stage='publication_sources',traceback=traceback.format_exc()))
 execution['publication_source_current']=current==after
 execution['successful']=execution['successful']and current==after
 write_json(output/'execution.json',execution)
 if not execution['successful']:
  print('未发布可消费证据；逐项诊断: '+str(output/'execution.json'),flush=True);return 1
 common['publication_source_current']=execution['publication_source_current']
 full=report(records);full['schema']=SCHEMA
 write_json(output/'revalidation.json',full)
 by_id={row['requested_test_id']:row for row in records}
 mixed=report([by_id[mixed_id]])
 mixed.update(schema=SCHEMA,test_id=mixed_id,observed=by_id[mixed_id]['observed'])
 mixed_path=output/'mixed1.json';write_json(mixed_path,mixed)
 player=report([by_id[test_id]for test_id in minimum[:5]])
 player.update(schema=SCHEMA,status='player_path_and_store_retry_verified',
  complete_revalidation_report=(output/'revalidation.json').relative_to(ROOT).as_posix(),
  production_path=dict(test=player_id,command=by_id[player_id]['command'],
   result=dict(tests=by_id[player_id]['tests_run'],failures=0,errors=0),execution_record=by_id[player_id]['record_path']),
  store_failure_retry=dict(test=player_id,result='PASS',execution_record=by_id[player_id]['record_path']),
  qisha_player_exclusion=dict(test=qisha_id,result='PASS',source_stability=after,execution_record=by_id[qisha_id]['record_path']),
  qisha_mixed_area=dict(test=mixed_id,result='PASS',report=mixed_path.relative_to(ROOT).as_posix(),
   observed=mixed['observed'],source_stability=after,client_validated=False),
  zero_damage_resource_source_regression=dict(test=tests[10],result='PASS',execution_record=by_id[tests[10]]['record_path']),
  implementation_sources=[dict(path=path,sha256=digest)for path,digest in sorted(after.items())])
 player_path=output/'player5.json';write_json(player_path,player)
 print('11项全过且来源一致；主线程可显式消费新路径:',flush=True)
 print(subprocess.list2cmdline([sys.executable,'-B',str(BUILDER),
  '--hualong-player-evidence',str(player_path),
  '--hualong-mixed-report',str(mixed_path)]),flush=True)
 return 0


if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--output-dir',type=Path,help='必须不存在的工作区内新目录；默认使用UTC时间及随机ID。')
 parser.add_argument('--timeout-seconds',type=float,default=600,help='每项独立子进程上限，默认600秒。')
 parser.add_argument('--worker-test-id',help=argparse.SUPPRESS)
 parser.add_argument('--worker-root',type=Path,help=argparse.SUPPRESS)
 parser.add_argument('--source-manifest',type=Path,help=argparse.SUPPRESS)
 args=parser.parse_args()
 if args.timeout_seconds<=0:parser.error('--timeout-seconds必须为正数')
 if args.worker_test_id:
  if args.worker_root is None or args.source_manifest is None:parser.error('worker缺少临时根/来源清单')
  raise SystemExit(worker(args.worker_test_id,args.worker_root,args.source_manifest))
 raise SystemExit(run(args))
