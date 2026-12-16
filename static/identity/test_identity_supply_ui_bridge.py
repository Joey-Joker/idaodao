"""No readiness from a model alone: exact owned-script sender/scope/TTL proof."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from npc_terrain import TerrainBridge
from identity_supply_ui_bridge import SupplyUIBridge,SHELVES

class Tests(unittest.TestCase):
 def setUp(self):
  self.now=1000;self.t=TerrainBridge();self.messages=[];self.t.bind(self.messages.append)
  self.scene='a'*32;self.actor=(1<<48)+123;self.npc=(2<<48)+456;self.map=10009
  self.t.activate(self.scene,self.actor,self.map);self.messages.clear()
  self.b=SupplyUIBridge(self.t,clock=lambda:self.now)
 def publish(self):return self.b.publish(self.scene,self.actor,self.map,self.npc,notice_queued=True)
 def proof(self):return dict(self.messages[-1]['payload'],kind='identity_supply_ui_result',ok=True,shelf_ids=list(SHELVES),live_screen_verified=False)
 def ready(self):return self.b.ready(self.scene,self.actor,self.map,self.npc)
 def test_exact_proof_is_required_expires_and_does_not_claim_screen_acceptance(self):
  self.assertTrue(self.publish());self.assertFalse(self.ready());p=self.proof()
  self.assertTrue(self.b.receive(p));self.assertTrue(self.ready())
  self.assertTrue(self.b.receive(dict(p,reason='ready')))
  self.assertFalse(self.b.receive(dict(p,reason='x'*513)))
  self.assertFalse(self.b.receive(dict(p,revision={})))
  self.assertFalse(p['caption_verified']);self.assertFalse(p['live_screen_verified'])
  self.now+=2;self.assertFalse(self.ready());self.assertFalse(self.b.receive(p))
 def test_wrong_actor_scene_shop_shelves_notice_and_unissued_time_reject(self):
  self.publish();p=self.proof()
  for changed in (dict(actor=str(self.actor+1)),dict(scene='b'*32),dict(npc=str(self.npc+1)),dict(shop_id=4063),
                  dict(prepare_open=True),
                  dict(shelf_ids=[4156]),dict(notice_queued_verified=False),dict(caption_verified=True),
                  dict(issued_at_ms=p['issued_at_ms']+1,expires_at_ms=p['expires_at_ms']+1),dict(live_screen_verified=True)):
   self.assertFalse(self.b.receive(dict(p,**changed)));self.assertFalse(self.ready())
  with self.assertRaises(ValueError):self.b.publish(self.scene,self.actor,self.map,self.npc,notice_queued=False)
 def test_sender_rebind_map_change_revoke_and_clock_rollback_drop_readiness(self):
  self.publish();p=self.proof();self.b.receive(p);self.assertTrue(self.ready())
  self.t.bind(lambda x:None);self.assertFalse(self.ready());self.assertFalse(self.b.receive(p))
  self.publish();self.assertFalse(self.ready())
  self.b.revoke();self.assertFalse(self.ready())
  self.t.bind(self.messages.append);self.publish();p=self.proof();self.b.receive(p)
  self.now-=1;self.assertFalse(self.ready());self.assertFalse(self.publish());self.assertFalse(self.ready())
 def test_refresh_keeps_scope_revision_but_does_not_extend_old_native_proof(self):
  self.publish();p=self.proof();self.b.receive(p);self.now+=1;self.publish()
  self.assertEqual(self.messages[-1]['payload']['revision'],p['revision']);self.assertTrue(self.ready())
  self.now+=1.01;self.assertFalse(self.ready())
  new=self.proof();self.assertTrue(self.b.receive(new));self.assertTrue(self.ready())
  self.assertFalse(self.b.ready(self.scene,self.actor,self.map,self.npc+1))

if __name__=='__main__':unittest.main()
