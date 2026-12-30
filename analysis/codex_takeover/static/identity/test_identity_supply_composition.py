"""Production Identity constructor must connect original vendor to UI bridge."""
import copy,struct,sys,unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from static.identity import test_native_identity as fixture
from native_identity import Identity
from native_npc_shops import NpcShops
from native_world_npcs import WorldNpcs,npc_actor_id
from npc_terrain import TerrainBridge,route_bridge_message
from identity_supply_ui_bridge import SHELVES
ACTOR=fixture.ACTOR
request=fixture.request

class SupplyCompositionTests(unittest.TestCase):
 def setUp(self):
  fixture.NativeIdentityTests.setUpClass();f=fixture.NativeIdentityTests();f.setUp();self.addCleanup(f.doCleanups)
  self.f=f;self.sent=[];t=TerrainBridge();t.bind(self.sent.append);self.t=t
  c=f.c;c.role['actor_id']=ACTOR;c.travel=SimpleNamespace(location={'map_id':10001})
  w=WorldNpcs(c.role,t,lambda *a,**k:None);w.scene_ready(10001);c.npcs=w
  rid=npc_actor_id(10001,684);p=w.by_actor[rid];w.visible.add(rid)
  w.height_details['684']=dict(physical_z=1000,wire_z=500,z_factor=2)
  t.receive(dict(kind='npc_player_sample',scene=w.scene,actor=str(ACTOR),map_id=10001,
   position=[p['x'],p['y'],500,0],physical_position=[p['x'],p['y'],1000],z_factor=2))
  c.npc_shops=NpcShops(w,f.mall,'composition',lambda *a,**k:None)
  self.h=Identity(c,lambda *a,**k:None,clock=lambda:1000,terrain=t)
  c.npc_shops.extra_stocks=self.h.supplies.stocks;self.rid=rid
 def test_constructor_original_vendor_open_publishes_native_context_without_replacing_bridge(self):
  h=self.h;self.assertIs(h.terrain,self.t);self.assertIs(h.supplies.ui,self.t.supply_ui)
  raw=request(0x37de,struct.pack('>BQI',1,self.rid,3023),801)
  seed=h.supplies.handle_request(0x37de,raw)
  self.assertEqual([p[12]for p in seed],[9]);self.assertFalse(h.supplies.open_sent)
  before=copy.deepcopy(h.mall.store.state);out=h.supplies.poll_replies()
  self.assertIn(0x1343,[int.from_bytes(p[4:8],'big')for p in out])
  context=next(m['payload']for m in reversed(self.sent)if m['type']=='identity_supply_ui_context'and m['payload'])
  self.assertIs(context['prepare_open'],True)
  proof=dict(context,kind='identity_supply_ui_result',ok=True,shelf_ids=list(SHELVES),live_screen_verified=False)
  self.assertTrue(route_bridge_message(self.t,dict(type='send',payload=proof)))
  self.assertTrue(h.supplies.local_ui_ready())
  self.assertTrue(set(SHELVES)<={s.shelf_id for s in h.c.npc_shops._stocks(3023)})
  refresh=h.supplies.poll_replies()
  self.assertEqual([p[12]for p in refresh if int.from_bytes(p[4:8],'big')==0x37dd],[1,7])
  self.assertTrue(h.supplies.open_sent)
  self.assertFalse(any(p[12]==1 for p in h.supplies.poll_replies()if int.from_bytes(p[4:8],'big')==0x37dd))
  query=request(0x37de,b'\x09'+struct.pack('>iI',1,3023),803)
  reply=h.supplies.handle_request(0x37de,query)
  self.assertEqual(len(reply),1);self.assertEqual(reply[0][12],9)
  self.assertEqual(before,h.mall.store.state)
 def test_actual_shop_reserved_queries_return_current_snapshot_without_spending_or_changing_scope(self):
  h=self.h;before=copy.deepcopy(h.mall.store.state)
  expected=h.supplies.limit_packets()
  for reserved in(0,0x000cf627,2,1,-1,-2**31,2**31-1):
   raw=request(0x37de,b'\x07'+struct.pack('>i',reserved),802)
   self.assertEqual(h.supplies.handle_request(0x37de,raw),expected)
  self.assertEqual(before,h.mall.store.state);self.assertIsNone(h.supplies.opened)
 def test_preparation_timeout_does_not_open_original_page_or_spend_anything(self):
  h=self.h;raw=request(0x37de,struct.pack('>BQI',1,self.rid,3023),810)
  before=copy.deepcopy(h.mall.store.state);h.supplies.handle_request(0x37de,raw)
  out=h.supplies.poll_replies()
  self.assertFalse(any(p[12]==1 for p in out if int.from_bytes(p[4:8],'big')==0x37dd))
  h.clock=lambda:1011
  out=h.supplies.poll_replies();open_reply=next(p for p in out if int.from_bytes(p[4:8],'big')==0x37dd and p[12]==1)
  self.assertEqual(int.from_bytes(open_reply[25:29],'big',signed=True),-1)
  self.assertIsNone(h.supplies.opened);self.assertIsNone(h.c.npc_shops.opened)
  self.assertEqual(before,h.mall.store.state)
 def test_stale_pending_open_is_cancelled_when_another_shop_request_arrives(self):
  h=self.h;before=copy.deepcopy(h.mall.store.state)
  h.supplies.handle_request(0x37de,request(0x37de,struct.pack('>BQI',1,self.rid,3023),811))
  h.supplies.poll_replies()
  self.assertIsNone(h.supplies.handle_request(0x37de,request(0x37de,struct.pack('>BQI',1,self.rid,3024),812)))
  self.assertIsNone(h.supplies.pending_open);self.assertEqual(h.supplies.poll_replies(),[])
  self.assertEqual(before,h.mall.store.state)

if __name__=='__main__':unittest.main()
