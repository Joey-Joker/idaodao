"""Isolated pure feature fixtures: record every unlearned incoming action source.

No live task/game or user Store. Does not claim uncovered branches are safe.
The emitted report records originating status sources, not a guessed repair.
"""
from pathlib import Path
import copy,importlib,json,sys,unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from native_career_mechanic_state import Draft
NAMES=('zhenwu','taibai','shenwei','gaibang','tangmen','wudu','shaolin','tianxiang',
 'shendao','yihua','conglong','xueyi','changsheng','wanxiang')
def run():
 rows=[];current={};finish=Draft.finish;replaying=False;replay_errors=[];status_violations=[]
 def wrapped(d):
  nonlocal replaying
  p=finish(d)
  if replaying:return p
  if d.event=='incoming'and not p.duplicate:
   before=json.loads(d.before).get(str(d.profile['id']),{}).get('statuses',{})
   # The production incoming adapter uses eventroot0,not a human skill root.
   # Reuse all actual test facts and original namespace, changing only that
   # event identity. A fixture passing its guardroot can hide source bugs.
   for event_root in(0,70001):
    replaying=True
    try:
     adapter=importlib.import_module('native_'+NAMES[d.profile['id']]+'_mechanics')
     p=adapter.evaluate('incoming',d.profile,{'career_semantics':json.loads(d.before)},dict(d.context,root=event_root))
    except Exception as exc:replay_errors.append(dict(career=d.profile['id'],test=current.get('test'),error=str(exc)));p=None
    finally:replaying=False
    if p:
     from native_career_incoming_sources import DERIVED
     statuses=json.loads(p.after_namespace).get(str(d.profile['id']),{}).get('statuses',{})
     for tag,root in DERIVED.get(d.profile['id'],{}).items():
      status=statuses.get(tag)
      if status is not None and status.get('source')!=root:
       status_violations.append(dict(career=d.profile['id'],tag=tag,expected=root,
        actual=status.get('source'),test=current.get('test'),event_root=event_root))
    for a in p.actions if p else():
     if a.get('source_root')not in d.profile.get('skills',()):
      rows.append(dict(career=d.profile['id'],module='native_'+NAMES[d.profile['id']]+'_mechanics',
       test=current.get('test'),event_root=event_root,action=a,
       active_before=[dict(tag=k,source=v.get('source'),until=v.get('until'))for k,v in before.items()],
       learned_roots=list(d.profile.get('skills',()))))
  return p
 Draft.finish=wrapped;result=unittest.TestResult();count=0
 try:
  for name in NAMES:
   m=importlib.import_module('static.skill_semantics.test_'+name+'_mechanics')
   for cls in vars(m).values():
    if not isinstance(cls,type)or not issubclass(cls,unittest.TestCase)or cls is unittest.TestCase:continue
    methods=[n for n in dir(cls)if n.startswith('test_')]
    if not methods:continue
    cls.setUpClass()
    try:
     for method in methods:
      current['test']=cls.__name__+'.'+method;cls(method).run(result);count+=1
    finally:cls.tearDownClass()
 finally:Draft.finish=finish
 # Unique branch/action provenance; retain all test evidence for each branch.
 unique={}
 for row in rows:
  key=json.dumps({k:row[k]for k in('career','action','active_before')},sort_keys=True,ensure_ascii=False)
  if key not in unique:unique[key]=dict(row,tests=[])
  unique[key]['tests'].append(row['test'])
 return dict(schema='incoming-action-source-dynamic-audit-v1',pure_feature_tests=count,
  failures=[str(x[0])+': '+x[1] for x in result.failures],errors=[str(x[0])+': '+x[1]for x in result.errors],
  root0_replay_errors=replay_errors,derived_status_violations=status_violations,source_violations=list(unique.values()),coverage_limit='Current pureunit incoming facts replayed withrealadapter eventroot0;not all possible server states.')
if __name__=='__main__':
 r=run();(ROOT/'static/skill_semantics/incoming_action_source_audit.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n','utf8')
 print(json.dumps(dict(tests=r['pure_feature_tests'],failures=len(r['failures']),errors=len(r['errors']),violations=len(r['source_violations']),derived_status_violations=len(r['derived_status_violations']),replay_errors=len(r['root0_replay_errors'])),ensure_ascii=False))
 for x in r['source_violations']:print(x['career'],x['action']['kind'],x['action'].get('feature'),x['action'].get('source_root'),[(a['tag'],a['source'])for a in x['active_before']])
