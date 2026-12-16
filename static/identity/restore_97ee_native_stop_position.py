"""One fixed stopped-session XYZ synchronization; no gameplay or role changes."""
from pathlib import Path
import argparse,copy,datetime,hashlib,json,sys,tempfile
HERE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(HERE))
import offline_prototype as owned
from native_purchase_store import PurchaseStore,VERSION
from native_mall_catalog import MallCatalog
ACTOR=281475032260659
SESSION='97ee5dbdee424130bfc03c0e3d2b8a7d'
ROLE=HERE/f'role_inventory_{ACTOR}.mall.json'
HOOK=HERE/'offline_sessions'/f'{SESSION}.hook.jsonl'
RECEIPT=HERE/'static/identity/native_stop_location_restore_97ee_20261102.json'
TARGET=[267667,143750,7132,0]
SCENE='11cf18a4968b45229a8b4e600a7cbb0c'
def sha(raw):return hashlib.sha256(raw).hexdigest()

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--backup',required=True);parser.add_argument('--apply',action='store_true');args=parser.parse_args()
 backup=(HERE/'deployment_backups'/args.backup).resolve()
 if not backup.is_relative_to((HERE/'deployment_backups').resolve()):raise ValueError('Workspace backup required')
 if args.apply and RECEIPT.exists():raise FileExistsError('Fixed-session receipt exists; refuse repeat')
 with owned.lock_session():
  for path in owned.session_paths():
   record=owned.load_record(path)
   if record['state']!='complete'or record.get('cleanup_errors'):raise ValueError('Live owned session or incomplete cleanup')
  record=owned.load_record(HERE/'offline_sessions'/f'{SESSION}.json')
  if(record['game']['pid']!=72500 or record['game']['created']!=134380912899819916
     or record['game_sha256']!=owned.EXPECTED_EXE):raise ValueError('Fixed native source identity mismatch')
  hook_raw=HOOK.read_bytes();tail=hook_raw[-4*1024*1024:];lines=tail.splitlines()[1:]if len(tail)<len(hook_raw)else tail.splitlines();samples=[]
  for line in lines:
   row=json.loads(line);p=row.get('payload',{})
   if p.get('kind')=='npc_player_sample'and str(p.get('actor'))==str(ACTOR):samples.append(p)
  if len(samples)<3:raise ValueError('Three native samples required')
  last=samples[-3:]
  for sample in last:
   if(sample['map_id']!=10001 or sample['scene']!=SCENE or sample['position']!=TARGET or sample['z_factor']!=2
      or sample['native_transport']['pending']!=0 or sample['native_transport']['mode']!=0
      or sample['native_status']['water']['known']is not True or sample['native_status']['water']['value']is not False
      or abs(sample['physical_position'][0]-TARGET[0])>=1 or abs(sample['physical_position'][1]-TARGET[1])>=1
      or abs(sample['physical_position'][2]/2-TARGET[2])>=1):raise ValueError('Actual final stable native point changed')
  raw=ROLE.read_bytes();before=json.loads(raw)
  if(backup/ROLE.name).read_bytes()!=raw or before['actor_id']!=ACTOR or before['version']!=VERSION:raise ValueError('Exact latest backup/role/version required')
  location=before['travel']['location']
  if(location['map_id']!=10001 or[location[k]for k in('x','y','z','layer')]!=[270114,131925,7473,0]
     or before['travel'].get('pending')is not None or before['travel'].get('instance')is not None):raise ValueError('Only the documented stale completed public location may change')
  expected=copy.deepcopy(before);expected['travel']['location']=dict(location,x=TARGET[0],y=TARGET[1],z=TARGET[2],layer=0)
  policies=MallCatalog().policies;stamp=before['saved_at']
  def load(path):return PurchaseStore(path,ACTOR,policies,wall_clock=lambda:stamp,mono_clock=lambda:stamp)
  def proposal(store):
   state=copy.deepcopy(store.state);state.travel['location']=copy.deepcopy(expected['travel']['location']);return state
  with tempfile.TemporaryDirectory()as folder:
   test=Path(folder)/ROLE.name;test.write_bytes(raw);store=load(test);store._commit(proposal(store))
   if json.loads(test.read_bytes())!=expected:raise AssertionError('Temporary exact writer changed other fields')
  receipt=dict(schema='fixed-last-native-position-synchronization-v1',issued_at=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
   session=SESSION,actor=ACTOR,backup=backup.name,before_sha256=sha(raw),before_location=location,after_location=expected['travel']['location'],
   native_evidence=dict(path=str(HOOK.relative_to(HERE)).replace('\\','/'),sha256=sha(hook_raw),tail_bytes_read=len(tail),last_three_samples=last),
   temporary_exact_roundtrip=True,changed_leaf_paths=['travel.location.x','travel.location.y','travel.location.z'],all_other_fields_preserved=True,
   saved_at_and_cooldowns_preserved=True,applied=False)
  if args.apply:
   store=load(ROLE)
   if ROLE.read_bytes()!=raw or sha(HOOK.read_bytes())!=sha(hook_raw):raise ValueError('Save/source changed during preflight')
   store._commit(proposal(store));after=ROLE.read_bytes()
   if json.loads(after)!=expected:raise AssertionError('Actual writer differs from exact expected document')
   receipt.update(applied=True,after_sha256=sha(after),actual_exact_roundtrip=True)
   with RECEIPT.open('x',encoding='utf8')as stream:json.dump(receipt,stream,ensure_ascii=False,indent=2);stream.write('\n')
  print(json.dumps({k:v for k,v in receipt.items()if k!='native_evidence'},ensure_ascii=False))
if __name__=='__main__':main()
