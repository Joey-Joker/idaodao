"""Actual cold tests produce a source-bound, narrower physical1B8 policy.

Never enables publication,starts a client,changes a selected Knack or writes
a real role. Partial owners cannot enter this policy by caller-name claims.
"""
from pathlib import Path
import hashlib,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from native_career_description_overrides import _evidence,_sha
from native_career_wire_replacements import SCHEMA,CONTRACT

AUDIT=ROOT/'static/skill_semantics/description_wire_closure_audit_current.json'
VERIFIED='verified_actual_offline_contract_in_declared_supported_context'

def digest(path):
 path=path.resolve()
 if not path.is_relative_to(ROOT)or not path.is_file():raise ValueError('Retained local source required')
 return hashlib.sha256(path.read_bytes()).hexdigest()

def candidates():
 audit=json.loads(AUDIT.read_bytes())
 proof=audit['current_execution']
 if digest(ROOT/proof['path'])!=proof['sha256']:raise ValueError('当前实际物理替换回归证明已变化')
 execution=json.loads((ROOT/proof['path']).read_bytes())
 if not(execution['success']and execution['source_stable']):raise ValueError('当前实际物理替换回归未通过')
 owners={r['owner']:r for r in audit['owners']if r['offline_closure']==VERIFIED}
 chosen=[r for r in audit['physical_matrix']if set(r['required_owners'])<=set(owners)]
 rules={r['row_id']:r for r in _evidence()['rules']}
 modules=set();refs={}
 for owner in owners.values():
  module=owner.get('current_module')
  if module and digest(ROOT/module['path'])!=module['sha256']:
   raise ValueError('Reviewed replacement implementation changed: '+module['path'])
  for ref in owner['actual_test_references']:
   if digest(ROOT/ref['path'])!=ref['sha256']:
    raise ValueError('Reviewed actual test source changed: '+ref['path'])
   refs[ref['path']]=ref['sha256']
   modules.add(Path(ref['path']).with_suffix('').as_posix().replace('/','.'))
 rows=[]
 for item in chosen:
  rule=rules[item['row_id']]
  if(rule['required_owners']!=item['required_owners']or rule['group_id']!=item['group']
   or rule['root']!=item['root']or rule['career']!=item['career']):
   raise ValueError('Reviewed physical source no longer matches exact override')
  rows.append(dict(row_id=rule['row_id'],group_id=rule['group_id'],career=rule['career'],
   rule_sha256=_sha(rule),required_owners=rule['required_owners']))
 return rows,sorted(modules),refs

def snapshot(refs):
 from native_career_release import FAMILIES,EXPLICIT,DATA
 from static.combat.audit_normal_skill_routes import SOURCES
 # Include shared route/Store codecs as well as lazy career helpers. The
 # stable before/after requirement rejects a test run during source edits.
 paths={p for pattern in(*FAMILIES,'native_entry_*.py')for p in ROOT.glob(pattern)}
 paths.update(ROOT/(name+'.py')for name in EXPLICIT)
 paths.update(ROOT/name for name in SOURCES)
 paths.update(ROOT/name for name in('career_session.py','gm_online_level.py','deco_protocol.py',
  'native_career_wire_replacements.py','native_career_description_wire.py'))
 paths.update(ROOT/name for name in DATA)
 paths.update(ROOT/name for name in refs)
 paths.update(ROOT/ref['path']for ref in _evidence()['source_files'])
 current=json.loads(AUDIT.read_bytes())
 paths.update((AUDIT,ROOT/current['current_execution']['path'],ROOT/current['historical_audit']['path'],Path(__file__).resolve()))
 return {p.relative_to(ROOT).as_posix():digest(p)for p in sorted(paths)}

def build():
 rows,modules,refs=candidates()
 before=snapshot(refs)
 suite=unittest.defaultTestLoader.loadTestsFromNames(modules)
 started=time.monotonic();result=unittest.TextTestRunner(verbosity=1).run(suite)
 elapsed=time.monotonic()-started;after=snapshot(refs)
 changed=[p for p in set(before)|set(after)if before.get(p)!=after.get(p)]
 if not result.wasSuccessful()or changed:
  raise ValueError('No physical publication contract written: actual tests failed or source changed '+repr(sorted(changed)))
 data=dict(schema=SCHEMA,native_client_verified=False,client_started=False,
  scope='Actual single-player offline NPC contracts;unproved native/PVP clauses remain held',
  rows=rows,source_sha256=before,
  execution=dict(success=True,source_stable=True,tests_run=result.testsRun,seconds=elapsed,modules=modules),
  unfinished_physical_rows=[r['row_id']for r in _evidence()['rules']if r['row_id']not in{v['row_id']for v in rows}])
 CONTRACT.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
 print('Source-bound physical replacement rows:',len(rows),'held:',len(data['unfinished_physical_rows']))
 return data

if __name__=='__main__':build()
