"""VERSION18 ->19 compatibility using a retained snapshot and temp stores only.

The real role path is never opened. All writes, synthetic XP/cage data, fusion
commands and failure injection target TemporaryDirectory copies of the backup.
"""
import copy,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
from native_purchase_store import PurchaseStore,VERSION
from native_mall_catalog import MallCatalog
import native_fusion as fusion
from identity_pet_cage_catalog import for_pet

SNAPSHOT=CORE/'deployment_backups/identity_before_first_load_20261102_091435_989f9ac3/role_inventory_281475032260659.mall.json'


class FusionV19IdentityCompatibility(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.raw=SNAPSHOT.read_bytes();cls.original=json.loads(cls.raw)
  cls.policies=MallCatalog().policies
  assert cls.original['version']==18
 def setUp(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
  self.path=Path(tmp.name)/'role.mall.json';self.path.write_bytes(self.raw)
 def load(self):
  return PurchaseStore(self.path,self.original['actor_id'],self.policies,
   wall_clock=lambda:self.original['saved_at'],mono_clock=lambda:100.)
 def write(self,doc):self.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
 def expected(self,old,version=VERSION):
  doc=copy.deepcopy(old);doc['version']=version;doc['cultivation']['fusion']={}
  if version>=20:doc['skill_books']={}
  if version>=21:doc['shenbing_runtime']={}
  return doc
 def augmented(self,xp=437):
  doc=copy.deepcopy(self.original)
  if xp is not None:doc['powers']['4']=[xp,1000]
  else:doc['powers'].pop('4',None)
  cage=for_pet(30101001);used={i['position']for i in doc['items']}
  pos=next(p for p in range(doc['bag_slots'])if p not in used)
  doc['items'].append(dict(kind='normal',template_id=cage['template_id'],
   guid=doc['next_guid'],count=1,position=pos,container=2,flags=1,subtype=17,
   pet_pro=dict(invitor_actor=doc['actor_id'],acceptor_actor=doc['actor_id'],purity_value=700)))
  doc['next_guid']+=1;doc['items'].sort(key=lambda i:i['position']);return doc
 def assert_preserved(self,before,after):
  self.assertEqual(set(vars(before)),set(vars(after)))
  for field in vars(before):
   if field=='cultivation':
    self.assertEqual({k:v for k,v in after.cultivation.items()if k!='fusion'},
                     {k:v for k,v in before.cultivation.items()if k!='fusion'})
   elif field=='cultivation_history':
    for key,value in before.cultivation_history.items():self.assertEqual(after.cultivation_history[key],value)
    self.assertTrue(all(row['system']=='fusion'for key,row in after.cultivation_history.items()if key not in before.cultivation_history))
   else:self.assertEqual(getattr(after,field),getattr(before,field),field)
 def test_retained_real_v18_readonly_then_exact_roundtrip(self):
  self.assertGreaterEqual(VERSION,20);store=self.load();self.assertEqual(self.path.read_bytes(),self.raw)
  self.assertEqual(store.state.bag_slots,50)
  self.assertEqual(sum(i.count for i in store.state.items if i.template_id==45002601),8)
  self.assertEqual(sum(i.count for i in store.state.items if i.template_id==10301022),1)
  self.assertEqual(store.state.wallets['silver'],989181)
  self.assertEqual(store.state.cultivation['fusion'],{})
  before=copy.deepcopy(store.state);store._commit(copy.deepcopy(before))
  self.assertEqual(json.loads(self.path.read_bytes()),self.expected(self.original))
  self.assertEqual(self.load().state,before)
 def test_optional_xp_nonzero_zero_and_pet_extension_all_fields_roundtrip(self):
  for xp in(None,0,437):
   with self.subTest(xp=xp):
    doc=self.augmented(xp);self.write(doc);saved=self.path.read_bytes();store=self.load()
    self.assertEqual(self.path.read_bytes(),saved)
    self.assertEqual(store.state.powers.get(4),None if xp is None else(xp,1000))
    self.assertEqual(len([i for i in store.state.items if getattr(i,'pet_pro',None)]),1)
    store._commit(copy.deepcopy(store.state));self.assertEqual(json.loads(self.path.read_bytes()),self.expected(doc))
    self.assertEqual(self.load().state,store.state)
 def test_v18_future_fusion_or_unknown_system_is_rejected_without_write(self):
  for future in({},dict(version=1,selected_serial=1,backup=[])):
   with self.subTest(fusion=future):
    doc=copy.deepcopy(self.original);doc['cultivation']['fusion']=future;self.write(doc)
    old=self.path.read_bytes()
    with self.assertRaises(ValueError):self.load()
    self.assertEqual(self.path.read_bytes(),old)
  doc=copy.deepcopy(self.original);doc['cultivation']['future']={};self.write(doc);old=self.path.read_bytes()
  with self.assertRaises(ValueError):self.load()
  self.assertEqual(self.path.read_bytes(),old)
 def test_v19_missing_unknown_or_invalid_fusion_is_rejected_without_write(self):
  valid=self.expected(self.original,version=19)
  bad=[];doc=copy.deepcopy(valid);doc['cultivation'].pop('fusion');bad.append(doc)
  doc=copy.deepcopy(valid);doc['cultivation']['future']={};bad.append(doc)
  for progress in({'version':True,'selected_serial':0,'backup':[]},
                   {'version':1,'selected_serial':29,'backup':[]},
                   {'version':1,'selected_serial':1,'backup':[dict(bar=0,slot=0,skill_id=1,kind=3)]}):
   doc=copy.deepcopy(valid);doc['cultivation']['fusion']=progress;bad.append(doc)
  for doc in bad:
   self.write(doc);saved=self.path.read_bytes()
   with self.assertRaises(ValueError):self.load()
   self.assertEqual(self.path.read_bytes(),saved)
 def test_failed_first_v19_save_keeps_v18_file_and_every_state_field(self):
  doc=self.augmented(0);self.write(doc);store=self.load();old=copy.deepcopy(store.state)
  saved=self.path.read_bytes()
  with patch('native_purchase_store.os.replace',side_effect=OSError('synthetic blocked migration')):
   with self.assertRaises(OSError):store._commit(copy.deepcopy(old))
  self.assertEqual(store.state,old);self.assertEqual(self.path.read_bytes(),saved)
  store._commit(copy.deepcopy(old));self.assertEqual(json.loads(self.path.read_bytes()),self.expected(doc))
 def test_hpmp_inventory_save_preserves_explicit_zero_xp_and_saved_fusion(self):
  self.write(self.augmented(0));store=self.load();state=copy.deepcopy(store.state)
  row=fusion.options(5)[0]
  state.cultivation['fusion']=dict(version=1,selected_serial=row['serial'],backup=[
   dict(bar=0,slot=0,skill_id=row['source_skills'][0],kind=3)])
  store._commit(state);before=copy.deepcopy(store.state)
  store.commit_inventory(store.state.items,{k:store.state.powers[k]for k in(0,1)},store.state.ready_at)
  self.assertEqual(store.state,before);self.assertEqual(self.load().state,before)
 def test_real_fusion_executor_keeps_snapshot_state_and_replay_receipts(self):
  from static.learning import test_fusion_atomic as fixture
  case=fixture.FusionAtomicTests();case.setUp();self.addCleanup(case.tearDown)
  self.path=case.mall.store.path;self.write(self.augmented(437));case.mall.store=self.load()
  case.mall._restore();case.before=copy.deepcopy(case.mall.store.state)
  out=case.send(0,seq=1);self.assertEqual(int.from_bytes(out[-1][4:8],'big'),0x1b3c)
  merged=copy.deepcopy(case.mall.store.state);self.assert_preserved(case.before,merged)
  self.assertEqual(merged.cultivation['fusion']['selected_serial'],case.row['serial'])
  saved=self.path.read_bytes();case.send(0,seq=1);self.assertEqual(self.path.read_bytes(),saved)
  case.send(1,seq=2);self.assert_preserved(case.before,case.mall.store.state)
  saved=self.path.read_bytes();case.send(0,seq=1);self.assertEqual(self.path.read_bytes(),saved)
  self.assertEqual(self.load().state,case.mall.store.state)


if __name__=='__main__':unittest.main()
