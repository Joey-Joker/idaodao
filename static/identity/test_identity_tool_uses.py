"""Finite original tool charges: migration, native wire, atomic save and sorting."""
import copy,json,struct,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_mall_catalog import MallCatalog
from native_items import EquipmentItem,NormalItem,item_wire,response
from native_purchase_store import PurchaseStore,Offer
from identity_transaction import IdentityTransaction
from native_bag_sort import quote

class ToolUseTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.policies=MallCatalog().policies
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'role.json'
 def store(self,**kw):return PurchaseStore(self.path,123,self.policies,wall_clock=lambda:1000,mono_clock=lambda:100,**kw)
 def test_original_delivery_and_native_use_union(self):
  s=self.store()
  for tid in(4022001,4022005):s._deliver(s.state,Offer('test',tid,1,'points',0),1)
  self.assertEqual([i.use_count for i in s.state.items],[50,100])
  for i in s.state.items:self.assertEqual(struct.unpack_from('>H',item_wire(i),28)[0],i.use_count)
 def test_old15_once_migration_and_empty16_stays_empty(self):
  s=self.store(initial_equipped=[EquipmentItem(4022001,100,2,0,container=7)])
  s._commit(s.state);doc=json.loads(self.path.read_text());doc['version']=15;doc.pop('installed_bags');doc.pop('bag_expansion_history')
  legacy_fields={'schema','version','actor_id','bag_slots','saved_at','items','powers','cooldowns','wallets','receipts','next_guid','equipped','fashion_owned','fashion_sets','fashion_active','gm_history','shenbing','shenbing_history','cultivation','cultivation_history','travel','identity'}
  doc={k:v for k,v in doc.items()if k in legacy_fields}
  from cultivation_state import V18_SYSTEMS
  doc['cultivation']={k:doc['cultivation'][k]for k in V18_SYSTEMS}
  self.path.write_text(json.dumps(doc));old=self.path.read_bytes();loaded=self.store()
  self.assertEqual(loaded.state.equipped[0].use_count,50);self.assertEqual(self.path.read_bytes(),old)
  from dataclasses import replace
  loaded.state.equipped=[replace(loaded.state.equipped[0],use_count=0)];loaded._commit(loaded.state)
  self.assertEqual(self.store().state.equipped[0].use_count,0)
 def test_debit_io_retry_replay_and_reload_never_refill(self):
  s=self.store(initial_equipped=[EquipmentItem(4022001,100,2,0,container=7,use_count=2)])
  s._commit(s.state);mall=SimpleNamespace(store=s,_restore=lambda:None);tx=IdentityTransaction(mall,'session',schedule=())
  plan=dict(expected_identity=copy.deepcopy(s.state.identity),identity=copy.deepcopy(s.state.identity),response=[response(0x48e7,bytes(8))],
   equipment_uses=[dict(guid=100,template_id=4022001,container=7,position=2,expected_use_count=2,amount=1)])
  before=copy.deepcopy(s.state);raw=self.path.read_bytes()
  with patch('native_purchase_store.os.replace',side_effect=OSError('disk')):
   with self.assertRaises(OSError):tx.commit('shot',{},b'shot',plan,1000)
  self.assertEqual(s.state,before);self.assertEqual(self.path.read_bytes(),raw)
  packets,new=tx.commit('shot',{},b'shot',plan,1000);self.assertTrue(new)
  self.assertEqual(int.from_bytes(packets[0][4:8],'big'),0x3e82);self.assertEqual(s.state.equipped[0].use_count,1)
  self.assertFalse(tx.commit('shot',{},b'shot',plan,1000)[1]);self.assertEqual(self.store().state.equipped[0].use_count,1)
 def test_sort_cannot_merge_different_fish_weights(self):
  items=[NormalItem(88113,1,1,0,fish_weight=30),NormalItem(88113,2,1,1,fish_weight=40)]
  q=quote(dict(bag_slots=32,inventory=items,stack_limits={88113:9999}),{},dict(action=5,container=2,merges=[dict(source_slot=0,destination_slot=1,count=1)],swaps=[]),1000)
  self.assertNotEqual(q['error'],0);self.assertNotIn('bag_replacement',q)

if __name__=='__main__':unittest.main()
