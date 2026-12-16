"""One fixed offline QA return-point repair through the real atomic Store.

Only the named backup and --apply are accepted. All other role/save fields,
including saved_at and cooldown deadlines, must compare equal after encoding.
"""
from pathlib import Path
import argparse,copy,datetime,hashlib,json,sys,tempfile
from unittest.mock import patch

HERE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(HERE))
import offline_prototype as owned
from native_purchase_store import PurchaseStore,VERSION
from native_mall_catalog import MallCatalog

ACTOR=281475032260659
SESSION='d5b25e2b37fe497d9410e294a071417e'
ROLE=HERE/f'role_inventory_{ACTOR}.mall.json'
PROOF=HERE/'static/skills'/f'{SESSION}_da7a86d2fb544b37aa9d7e0adeecafae_live.json'
PROOF_SHA='4448a2e0586dcb799a20c61232005d01ffdde70b6416c78aa3b92d21d38cab20'
RECEIPT=HERE/'static/identity/return_location_restore_20261102.json'
TARGET=[240866,131841,7451,0]

def sha(raw):return hashlib.sha256(raw).hexdigest()

def native_evidence():
 raw=PROOF.read_bytes()
 if sha(raw)!=PROOF_SHA:raise ValueError('Pinned original QA evidence changed')
 doc=json.loads(raw)
 if doc['session']!=SESSION or doc['actor']!=ACTOR:raise ValueError('Foreign QA evidence')
 rows=[r['event']['payload']for r in doc['events']if r.get('source')=='hook'and r.get('fresh')is True
       and r.get('event',{}).get('payload',{}).get('kind')=='npc_player_sample']
 if len(rows)!=26:raise ValueError('Original native sample set changed')
 sample=rows[-1]
 if (sample['actor']!=str(ACTOR)or sample['map_id']!=10001 or sample['scene']!='3044119fdf924d21a853f03ecf7940dc'
     or sample['position']!=TARGET or sample['z_factor']!=2
     or abs(sample['physical_position'][0]-TARGET[0])>=1
     or abs(sample['physical_position'][1]-TARGET[1])>=1
     or abs(sample['physical_position'][2]/2-TARGET[2])>=1):
  raise ValueError('Fixed native observed point required, not an issued destination')
 server=HERE/'offline_sessions'/f'{SESSION}.server.jsonl'
 events=[json.loads(s)for s in server.read_text('utf8').splitlines()if s.strip()]
 enters=[e for e in events if e.get('kind')=='instance_enter_started'and e.get('actor')==ACTOR]
 if not enters or enters[0]['time']!=1793599546.6856968:raise ValueError('Original first instance entry changed')
 return sample,enters[0]

def propose(store):
 state=copy.deepcopy(store.state)
 location=state.travel['location']
 if state.travel.get('pending')is not None or state.travel.get('instance')is not None:
  raise ValueError('Only a completed public-map return may be restored')
 if {k:location[k]for k in('map_id','x','y','z','layer')}!={'map_id':10001,'x':0,'y':0,'z':0,'layer':0}:
  raise ValueError('Refuse to overwrite any other or newly changed location')
 state.travel['location']=dict(location,x=TARGET[0],y=TARGET[1],z=TARGET[2],layer=TARGET[3])
 return state

def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--backup',required=True)
 parser.add_argument('--apply',action='store_true')
 args=parser.parse_args()
 backup=(HERE/'deployment_backups'/args.backup).resolve()
 if not backup.is_relative_to((HERE/'deployment_backups').resolve())or not backup.is_dir():
  raise ValueError('Existing deployment backup inside this workspace required')
 sample,entry=native_evidence()
 if args.apply and RECEIPT.exists():raise FileExistsError('Repair receipt already exists; no repeat repair')
 with owned.lock_session():
  for path in owned.session_paths():
   record=owned.load_record(path)
   if record.get('state')!='complete'or record.get('cleanup_errors'):
    raise ValueError('Owned session or cleanup is still active')
  owned.powershell("if(Get-Process -Name WuXia_Client_dx12,WuXia_Client_x64 -ErrorAction SilentlyContinue){throw 'Game is still running'}")
  raw=ROLE.read_bytes();before=json.loads(raw)
  if (backup/ROLE.name).read_bytes()!=raw:raise ValueError('Backup is not the exact current role save')
  manifest=json.loads((backup/'manifest.json').read_text('utf8'))
  row=next(r for r in manifest['files']if r['path']==ROLE.name)
  if row['sha256']!=sha(raw)or before['actor_id']!=ACTOR or before['version']!=VERSION:
   raise ValueError('Current actor/version/backup SHA mismatch')
  policies=MallCatalog().policies
  stamp=before['saved_at']
  def load(path):return PurchaseStore(path,ACTOR,policies,wall_clock=lambda:stamp,mono_clock=lambda:stamp)
  expected=copy.deepcopy(before)
  expected['travel']['location']=dict(before['travel']['location'],x=TARGET[0],y=TARGET[1],z=TARGET[2],layer=TARGET[3])
  with tempfile.TemporaryDirectory()as folder:
   test=Path(folder)/ROLE.name;test.write_bytes(raw)
   store=load(test);proposal=propose(store);store._commit(proposal)
   if json.loads(test.read_bytes())!=expected:raise ValueError('Temporary Store changed fields beyond the location')
   test.write_bytes(raw);store=load(test);old=copy.deepcopy(store.state)
   with patch('native_purchase_store.legacy.atomic_replace',side_effect=OSError('synthetic temporary save failure')):
    try:store._commit(propose(store))
    except OSError:pass
    else:raise AssertionError('Expected the temporary atomic-write failure')
   if test.read_bytes()!=raw or store.state!=old:raise AssertionError('Failed temporary write changed old file/state')
  result=dict(schema='fixed-native-qa-return-location-restoration-v1',
   issued_at=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
   actor=ACTOR,session=SESSION,backup=backup.name,before_sha256=sha(raw),
   before_location=before['travel']['location'],after_location=expected['travel']['location'],
   native_evidence=dict(path=str(PROOF.relative_to(HERE)).replace('\\','/'),sha256=PROOF_SHA,last_sample=sample,first_entry=entry),
   temporary_exact_roundtrip=True,temporary_write_failure_atomic=True,
   changed_leaf_paths=['travel.location.x','travel.location.y','travel.location.z'],
   saved_at_preserved=True,cooldown_deadlines_preserved=True,all_other_fields_preserved=True,
   original_store_version=VERSION,item150246_count=sum(i.get('count',1)for i in before['items']if i['template_id']==150246),applied=False)
  if args.apply:
   store=load(ROLE);proposal=propose(store)
   if ROLE.read_bytes()!=raw:raise ValueError('Concurrent role update; no repair written')
   store._commit(proposal);after=ROLE.read_bytes()
   if json.loads(after)!=expected or load(ROLE).state!=proposal:
    raise AssertionError('Actual atomic writer did not preserve the exact expected document')
   result.update(applied=True,after_sha256=sha(after),actual_exact_roundtrip=True)
   with RECEIPT.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2);stream.write('\n')
  print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':main()
