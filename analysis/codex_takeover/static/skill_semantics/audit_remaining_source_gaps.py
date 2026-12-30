"""Unstable-source cold triage,real original forms;no live source or final freeze.

Reuses actual typed172/learned Skills/DEFAULT/tempStore audit.one. Existing
context-bound cases are listed separately,never counted as combat completion.
"""
from pathlib import Path
import sys,json,hashlib,collections,argparse,time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.skill_semantics import audit_description_forms as original
from static.combat import audit_normal_skill_routes as fixture

BAD=frozenset(('exception','cold_phase_failure','cold_phase_unexecuted'))
def key(spec):return(spec['career'],spec['root'],spec.get('group'))
def sources():
 paths=sorted([*ROOT.glob('native_*.py'),ROOT/'career_profiles.py',Path(original.__file__),Path(fixture.__file__)])
 rows={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
 return dict(sha256=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest(),files=rows)
def old_rows():
 out={}
 for path in sorted(Path(__file__).parent.glob('description_forms_cold_*.json')):
  for row in json.loads(path.read_text(encoding='utf-8'))['rows']:out[key(row)]=row
 return out

def reasons(row):
 out=[]
 for collection in('phase_exceptions','phase_skips','rejections'):
  for r in row.get(collection,()):
   for k in('error','reason'):
    if r.get(k):out.append(r[k])
 if row.get('error'):out.append(row['error'])
 if row.get('accepted',{}).get('reason'):out.append(row['accepted']['reason'])
 return list(dict.fromkeys(out))
def context_required(row):
 rs=reasons(row)
 needles=('Actual original sister identity/state/pose proof required','Fresh original owned puppet identity/pose proof required',
  'Actual initialized puppet placement owner required','Actual scoped team roster required','Actual exhausted party member required',
  'Actual living party HOT target required','Owned living party Rain target required','No actual empowered channel/window',
  'Combat rush requires committed Sushou Wuqu','Actual nonboss required for non-Qisha Rumeng;no unknown admission',
  'Wuji needs actual airborne or owned Qisha eligibility','Qisha Fenghua forbids moving or unknown movement state')
 for reason in rs:
  if any(n in reason for n in needles):return reason
 if row['career']==0 and row['root']==18102001:return 'Dedicated driver requires original paid positive parent window;neutral standalone is not eligible'
 if row['career']==12 and row['root']==11152104:return 'Actual learned passive consumed by growth/Tick;no passive active C2S cast granted'
 return None

def classify(row):
 if row.get('state')=='exception':return 'runtime_exception'
 if row.get('phase_exceptions'):return 'actual_phase_exception'
 if row.get('phase_skips'):
  if context_required(row):return 'observed_context_required'
  return 'actual_phase_unexecuted'
 if row.get('paid_cast')or row.get('primary_hits'):
  return 'cast_committed_with_positive_primary'if row.get('hp_loss',0)>0 else'cast_committed_utility_or_waiting'
 return 'observed_context_required'if context_required(row)else'unreviewed_admission_or_owner'

def run(careers,mode):
 fixture.fixture.RuntimeTests.setUpClass();profiles=fixture.load_profiles(130);old=old_rows();specs=original.cases(careers)
 if mode=='priority':specs=[s for s in specs if old.get(key(s),{}).get('state')in BAD]
 specs.sort(key=lambda s:(old.get(key(s),{}).get('state')not in BAD,s['career'],s['group']is not None,s['root'],s.get('group')or 0))
 path=Path(__file__).with_name('remaining_source_gaps_'+mode+'_'+('-'.join(map(str,careers)))+'.json');started=sources();rows=[];excluded=[];begin=time.monotonic()
 def save():
  end=sources();changed=[p for p,sha in started['files'].items()if end['files'].get(p)!=sha]
  doc=dict(schema='unstable-source-real-cold-remaining-triage-v1',client_started=False,real_store_changed=False,publication_enabled=False,final_freeze=False,
   source_unstable=True,reason='Shared source is under active parallel development;even equal before/after hashes are not final freeze',careers=careers,mode=mode,
   fixture=dict(actual_original_typed172=True,actual_learned_entry=True,actual_original_DEFAULT=True,temporary_Store=True,synthetic_ground_answers_only=True,native_arrival=False,fake_PVP=False),
   source_before=started,source_after=end,changed_paths=changed,elapsed_seconds=round(time.monotonic()-begin,3),
   counts=dict(collections.Counter(r['triage']for r in rows)),replayed=len(rows),context_excluded=len(excluded),rows=rows,excluded=excluded)
  path.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8');return doc
 for i,spec in enumerate(specs,1):
  previous=old.get(key(spec));known=context_required(previous)if previous else None
  if known:
   excluded.append(dict(**spec,triage='not_replayed_known_context_required',reason=known,prior_state=previous['state'],status='NOT claimed complete'));continue
  row=original.one(profiles,spec);row['triage']=classify(row);row['exact_reasons']=reasons(row);row['prior_state']=previous.get('state')if previous else None;rows.append(row)
  if row['triage']in('runtime_exception','actual_phase_exception','actual_phase_unexecuted','unreviewed_admission_or_owner'):
   print(json.dumps(dict(career=row['career'],root=row['root'],group=row.get('group'),triage=row['triage'],reasons=row['exact_reasons']),ensure_ascii=False),flush=True)
  if len(rows)%10==0:save();print('PROGRESS '+str(len(rows))+' '+json.dumps(dict(collections.Counter(r['triage']for r in rows))),flush=True)
 doc=save();print('DONE '+str(path)+' '+json.dumps(doc['counts'])+' excluded='+str(len(excluded)),flush=True)
 return doc
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--mode',choices=('priority','all'),default='priority');p.add_argument('--careers',nargs='+',type=int,default=list(range(13)));a=p.parse_args()
 if any(c not in range(13)for c in a.careers):raise SystemExit('Only non-Wanxiang0..12 careers permitted')
 run(a.careers,a.mode)

