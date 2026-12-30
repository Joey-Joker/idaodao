"""Owned sender/scene fences and finite server pet-capacity permission."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from npc_terrain import TerrainBridge
from identity_ui_predicate_bridge import IdentityPredicateBridge

class PredicateTests(unittest.TestCase):
 def setUp(self):
  self.t=TerrainBridge();self.sent=[];self.t.bind(self.sent.append);self.scope=dict(scene='owned',actor=0x1000000034433,map_id=10011)
  self.t.activate(**self.scope);self.sent.clear();self.b=IdentityPredicateBridge(self.t,clock=lambda:1000)
  self.cap=dict(can_add_pet=True,capacity=16,owned_count=0,cage_guids=['123'])
 def test_scoped_two_second_capacity_not_a_permanent_permission(self):
  self.assertTrue(self.b.publish(self.scope,self.cap));v=self.sent[-1]
  self.assertEqual(v['type'],'identity_ui_predicates');v=v['payload']
  self.assertEqual(v['issued_at_ms'],1000000);self.assertEqual(v['expires_at_ms'],1002000)
  self.assertEqual(v['actor'],str(self.scope['actor']));self.assertEqual(len(v['revision']),64)
  self.b.revoke();self.assertIsNone(self.sent[-1]['payload'])
 def test_wrong_scene_unbound_and_false_capacity_cannot_publish_true(self):
  self.assertFalse(self.b.publish(dict(self.scope,scene='old'),self.cap));self.assertEqual(self.sent,[])
  with self.assertRaises(ValueError):self.b.publish(self.scope,dict(self.cap,owned_count=16))
  self.t.bind(None);self.assertFalse(self.b.publish(self.scope,self.cap))
 def test_full_capacity_is_real_false_and_bad_guid_rejected(self):
  self.assertTrue(self.b.publish(self.scope,dict(self.cap,can_add_pet=False,owned_count=16)))
  self.assertFalse(self.sent[-1]['payload']['can_add_pet'])
  for bad in(['0'],['123','123'],[123]):
   with self.assertRaises(ValueError):self.b.publish(self.scope,dict(self.cap,cage_guids=bad))
 def test_expanded_ordinary_bag_can_publish464_distinct_cages_but_not_special_slots(self):
  guids=[str(i+1) for i in range(464)]
  self.assertTrue(self.b.publish(self.scope,dict(self.cap,cage_guids=guids)))
  self.assertEqual(len(self.sent[-1]['payload']['cage_guids']),464)
  with self.assertRaises(ValueError):self.b.publish(self.scope,dict(self.cap,cage_guids=guids+['465']))

if __name__=='__main__':unittest.main()
