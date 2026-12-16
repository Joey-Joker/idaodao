"""Typed-script proof fixture; backend/event integration, NOT native UI QA."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from static.identity import test_native_identity_supplies as fixture
from npc_terrain import TerrainBridge,route_bridge_message
from identity_supply_ui_bridge import SHELVES
from native_purchase_store import PurchaseStore
from npc_protocol import build_npc_shop_open_response

class FrontendGateTests(unittest.TestCase):
 def setUp(self):
  self.f=fixture.SuppliesTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
  self.h=self.f.f.host;self.rt=self.f.rt;self.c=self.f.f.c;self.store=self.f.f.store
  self.t=TerrainBridge();self.sent=[];self.t.bind(self.sent.append)
  self.t.activate(self.c.npcs.scene,self.h.mall.actor,self.c.travel.location['map_id'])
  self.rt.ui=self.t.enable_supply_ui(wall_clock=self.h.clock)
  self.c.npc_shops.extra_stocks=self.rt.stocks
 def proof(self):
  context=next(m['payload']for m in reversed(self.sent)if m['type']=='identity_supply_ui_context'and m['payload'])
  return dict(context,kind='identity_supply_ui_result',ok=True,shelf_ids=list(SHELVES),live_screen_verified=False)
 def test_notice_precedes_trusted_context_and_native_ready_triggers_full_original_sync(self):
  self.f.open_shop()
  self.assertFalse(self.rt.local_ui_ready());self.assertNotIn(2225,[s.shelf_id for s in self.rt.stocks(3023)])
  out=self.rt.poll_replies();self.assertIn(0x1343,[int.from_bytes(p[4:8],'big')for p in out])
  p=self.proof();self.assertTrue(p['notice_queued_verified']);self.assertFalse(p['caption_verified'])
  self.assertTrue(route_bridge_message(self.t,dict(type='send',payload=p)))
  self.assertTrue(self.rt.local_ui_ready())
  out=self.rt.poll_replies()
  expected=build_npc_shop_open_response(self.f.npc,3023,self.c.npc_shops._stocks(3023),error=0)
  self.assertIn(expected,out)
  self.assertNotIn(0x1343,[int.from_bytes(p[4:8],'big')for p in out])
  flag=next(s for s in self.rt.stocks(3023)if s.shelf_id==2225)
  self.assertEqual((flag.current_stock,flag.price),(10,(5000,0,0)))
  self.assertNotIn(expected,self.rt.poll_replies())
 def test_atomic_flag_purchase_needs_fresh_native_proof_and_revoke_does_not_reset_quota(self):
  self.f.open_shop();self.rt.poll_replies()
  before=copy.deepcopy(self.store.state);packet=self.f.buy_packet(2225,2,flow=2000)
  self.rt.handle_request(0x37de,packet);self.assertEqual(self.store.state,before)
  self.rt.handle_request(0x37de,self.f.buy_packet(3623,1,flow=2002));self.assertEqual(self.store.state,before)
  route_bridge_message(self.t,dict(type='send',payload=self.proof()))
  self.rt.handle_request(0x37de,packet)
  self.assertEqual(self.store.state,before) # A prepared cache alone is not an opened shop.
  self.rt.poll_replies() # First native open is released only AFTER cache proof.
  self.rt.handle_request(0x37de,packet)
  self.assertEqual(self.store.state.wallets['silver'],before.wallets['silver']-10000)
  self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id==10301022),2)
  self.assertEqual(next(s for s in self.rt.stocks(3023)if s.shelf_id==2225).current_stock,8)
  self.assertEqual(PurchaseStore(self.f.f.path,self.h.mall.actor,self.f.f.policies,wall_clock=self.h.clock).state,self.store.state)
  saved=copy.deepcopy(self.store.state);self.f.f.clock.now+=3
  self.assertFalse(self.rt.local_ui_ready())
  self.rt.handle_request(0x37de,self.f.buy_packet(2225,1,flow=2001));self.assertEqual(self.store.state,saved)
  self.rt.close();self.assertFalse(self.rt.local_ui_ready());self.assertIsNone(self.sent[-1]['payload'])
  self.assertEqual(self.store.state,saved)

if __name__=='__main__':unittest.main()
