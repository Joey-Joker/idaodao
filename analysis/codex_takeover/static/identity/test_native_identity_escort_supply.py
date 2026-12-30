"""Mock-readiness BACKEND tests, NOT native UI readiness/acceptance.

Uses original source WorldNpcs/NpcShops native3m binding and temporary Store;
only the frontend readiness callable is a test injection. Default stays off.
"""
import copy,struct,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from static.identity import test_native_identity_supplies as old
from static.identity.test_native_identity_contracts import ACTOR,request
from native_identity_escort_supply import EscortSupply,KEY
from native_identity_supplies import RULES
from native_purchase_store import PurchaseStore
from native_items import NormalItem,build_update

def result(out):
 packet=next(p for p in out if int.from_bytes(p[4:8],'big')==0x37dd and p[12]==2)
 return dict(zip(('action','npc','shop','shelf','count','stock','next_buy','error'),struct.unpack_from('>BQIiIiii',packet,12)))

class Backend(unittest.TestCase):
 def setUp(self):
  self.fixture=old.SuppliesTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
  self.f=self.fixture.f;self.parent=self.fixture.rt
  self.adapter=EscortSupply(self.parent,ui_ready=lambda:True) # Backend-only test injection, never live UI proof.
 def raw(self,count=1,flow=9802,**kwargs):return self.fixture.buy_packet(shelf=2225,count=count,flow=flow,**kwargs)
 def buy(self,raw=None):return self.adapter.handle_request(0x37de,self.raw()if raw is None else raw)
 def state(self):return self.f.host.state['activities'].get(KEY)
 def flags(self):return sum(i.count for i in self.f.store.state.items if i.template_id==10301022)
 def test_default_disabled_and_nonboolean_frontend_providers_fail_closed(self):
  before=self.f.path.read_bytes();disabled=EscortSupply(self.parent)
  self.assertEqual(disabled.stocks(3023),[]);self.assertNotEqual(result(disabled.handle_request(0x37de,self.raw()))['error'],0)
  self.assertEqual(before,self.f.path.read_bytes());self.assertEqual(self.flags(),0);self.assertIsNone(self.state())
  for provider in(lambda:False,lambda:1,lambda:'ready'):
   self.assertEqual(EscortSupply(self.parent,ui_ready=provider).stocks(3023),[])
  with self.assertRaises(ValueError):EscortSupply(self.parent,ui_ready=True)
 def test_exact_stock5000_and_daily10_no_original_rules_or_quota_packet_change(self):
  self.assertEqual(self.adapter.stocks(4063),[]);row=self.adapter.stocks(3023)[0]
  self.assertEqual((row.shelf_id,row.current_stock,row.next_refresh),(2225,10,57600))
  self.assertEqual(row.price,(5000,0,0));self.assertEqual(row.original_price,(5000,0,0));self.assertEqual((row.limited,row.stock_mode),(1,1))
  self.assertNotIn(2225,RULES);self.assertNotIn(2225,[r.shelf_id for r in self.parent.stocks(3023)])
  self.fixture.open_shop();out=self.buy()
  self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x37dd and p[12]==7 for p in out))
 def test_real_bound_vendor_fee_grant_quota_receipt_one_temp_store_commit(self):
  self.fixture.open_shop();before=copy.deepcopy(self.f.store.state);raw=self.raw(count=3);out=self.buy(raw)
  self.assertEqual(result(out)['error'],0);self.assertEqual(result(out)['stock'],7);self.assertEqual(self.flags(),3)
  self.assertEqual(self.f.store.state.wallets['silver'],before.wallets['silver']-15000)
  self.assertEqual(self.f.store.state.wallets['bound_silver'],before.wallets['bound_silver'])
  self.assertTrue(all(i.flags==1 for i in self.f.store.state.items if i.template_id==10301022))
  self.assertEqual(self.state()['purchased'],3);self.assertEqual(self.f.store.state.identity['vitality']['current'],before.identity['vitality']['current'])
  self.assertEqual(PurchaseStore(self.f.path,ACTOR,self.f.policies,wall_clock=self.f.clock).state,self.f.store.state)
 def test_old_receipt_fresh_absolute_stock_and_plural_snapshots_no_delivery(self):
  self.fixture.open_shop();first=self.raw(count=3);self.buy(first);self.buy(self.raw(count=2,flow=9803))
  plural=[build_update([]),build_update(self.f.store.state.items)];self.f.host.mall.snapshot_packets=lambda:list(plural)
  saved=self.f.path.read_bytes();out=self.buy(first)
  self.assertEqual(result(out)['stock'],5);self.assertEqual(result(out)['error'],0);self.assertTrue(all(p in out for p in plural))
  self.assertEqual(saved,self.f.path.read_bytes());self.assertEqual(self.flags(),5)
 def test_original_open_scope_range_shop_owner_and_alive_level_gates(self):
  before=self.f.path.read_bytes();self.assertNotEqual(result(self.buy())['error'],0);self.assertEqual(before,self.f.path.read_bytes())
  self.fixture.open_shop();self.assertNotEqual(result(self.buy(self.raw(shop=4063)))['error'],0)
  self.f.terrain.pos=(self.f.terrain.pos[0]+300,self.f.terrain.pos[1],1000,0)
  self.assertNotEqual(result(self.buy())['error'],0);self.f.terrain.pos=(self.f.terrain.pos[0]-300,self.f.terrain.pos[1],1000,0)
  self.f.c.npcs.scene='new-scene';self.assertNotEqual(result(self.buy())['error'],0)
  self.assertEqual(before,self.f.path.read_bytes())
  raw=self.raw();foreign=raw[:16]+(ACTOR+1).to_bytes(8,'big')+raw[24:];self.assertEqual(self.buy(foreign),[])
 def test_level61_and_dead_actor_do_not_spend_or_create_quota(self):
  self.fixture.open_shop();self.f.c.role['level']=60;before=self.f.path.read_bytes()
  self.assertNotEqual(result(self.buy())['error'],0);self.assertEqual(before,self.f.path.read_bytes());self.assertIsNone(self.state())
  self.f.c.role['level']=61;p=copy.deepcopy(self.f.store.state);p.powers[0]=(0,p.powers[0][1]);self.f.store._commit(p);before=self.f.path.read_bytes()
  self.assertNotEqual(result(self.buy())['error'],0);self.assertEqual(before,self.f.path.read_bytes())
 def test_disk_failure_atomic_retry_once_and_no_bound_silver_fallback(self):
  self.fixture.open_shop();raw=self.raw();old=copy.deepcopy(self.f.store.state)
  with patch.object(self.f.store,'_commit',side_effect=OSError('temp disk failure')):out=self.buy(raw)
  self.assertNotEqual(result(out)['error'],0);self.assertEqual(self.f.store.state,old);self.assertIsNone(self.state())
  self.assertEqual(result(self.buy(raw))['error'],0);self.assertEqual(self.flags(),1);saved=self.f.path.read_bytes();self.buy(raw);self.assertEqual(saved,self.f.path.read_bytes())
  p=copy.deepcopy(self.f.store.state);p.wallets.update(silver=4999,bound_silver=999999);self.f.store._commit(p);saved=self.f.path.read_bytes()
  self.assertNotEqual(result(self.buy(self.raw(flow=9803)))['error'],0);self.assertEqual(saved,self.f.path.read_bytes());self.assertEqual(self.state()['purchased'],1)
 def test_daily10_midnight_old_receipt_does_not_grant_reset_stock_current(self):
  self.fixture.open_shop();self.f.clock.now=57599;raw=self.raw(count=10);self.assertEqual(result(self.buy(raw))['stock'],0)
  saved=self.f.path.read_bytes();self.assertNotEqual(result(self.buy(self.raw(flow=9803)))['error'],0);self.assertEqual(saved,self.f.path.read_bytes())
  self.f.clock.now=57600;out=self.buy(raw);self.assertEqual(result(out)['stock'],10);self.assertEqual(result(out)['next_buy'],144000)
  self.assertEqual(saved,self.f.path.read_bytes());self.assertEqual(self.flags(),10)
  out=self.buy(self.raw(count=2,flow=9803));self.assertEqual(result(out)['stock'],8);self.assertEqual(self.flags(),12)
  out=self.buy(raw);self.assertEqual(result(out)['stock'],8);self.assertEqual(self.flags(),12)
 def test_replay_clock_rollback_and_disabled_after_open_never_reactivate(self):
  self.fixture.open_shop();raw=self.raw();self.buy(raw);saved=self.f.path.read_bytes();self.f.clock.now-=1
  self.assertNotEqual(result(self.buy(raw))['error'],0);self.assertEqual(saved,self.f.path.read_bytes())
  self.f.clock.now+=1;self.adapter.ui_ready=lambda:False
  self.assertNotEqual(result(self.buy(raw))['error'],0);self.assertEqual(saved,self.f.path.read_bytes());self.assertEqual(self.adapter.stocks(3023),[])
 def test_inventory_full_blocks_cost_and_quota_and_non2225_is_unowned(self):
  self.fixture.open_shop();p=copy.deepcopy(self.f.store.state);p.items=[NormalItem(30101001,800000+i,1,i,flags=1)for i in range(p.bag_slots)];self.f.store._commit(p)
  saved=self.f.path.read_bytes();self.assertNotEqual(result(self.buy())['error'],0);self.assertEqual(saved,self.f.path.read_bytes());self.assertIsNone(self.state())
  self.assertIsNone(self.adapter.handle_request(0x37de,self.fixture.buy_packet(shelf=3623)))
  self.assertIsNone(self.adapter.handle_request(0x37de,self.fixture.open));self.assertIsNone(self.adapter.handle_request(0x123,self.raw()))
  self.assertEqual(self.buy(self.raw()+b'\0'),[]);self.assertEqual(saved,self.f.path.read_bytes())

if __name__=='__main__':unittest.main()
