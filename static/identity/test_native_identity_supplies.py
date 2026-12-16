"""Actual source-bound vendor and temporary Store-only supply purchases."""
import copy,struct,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from static.identity import test_native_identity_hunting_adapter as fixtures
from static.identity.test_native_identity_contracts import request,ACTOR
from native_identity_supplies import Supplies,resources,day_key
from native_npc_shops import NpcShops
from native_world_npcs import WorldNpcs,npc_actor_id
from native_purchase_store import PurchaseStore
from native_items import NormalItem

class SuppliesTests(unittest.TestCase):
    def setUp(self):
        fixtures.HuntingAdapter.setUpClass();self.f=fixtures.HuntingAdapter();self.f.setUp();self.addCleanup(self.f.doCleanups)
        f=self.f;self.world=WorldNpcs(dict(actor_id=ACTOR),f.terrain,lambda *a,**k:None,clock=f.clock)
        self.world.scene_ready(10001);self.npc=npc_actor_id(10001,684);p=self.world.by_actor[self.npc]
        self.assertEqual((p['template_id'],p['name']),(10108085,'商蓉'))
        self.world.visible.add(self.npc);self.world.height_details['684']=dict(physical_z=1000,wire_z=500,z_factor=2)
        f.terrain.pos=(p['x'],p['y'],1000,0);f.c.npcs=self.world;f.c.travel.location['map_id']=10001
        s=copy.deepcopy(f.store.state);s.wallets.update(silver=200000,bound_silver=100000);f.store._commit(s)
        f.c.npc_shops=NpcShops(self.world,f.host.mall,'supplies-fixture',lambda *a,**k:None)
        self.rt=Supplies(f.host)
        self.open=request(0x37de,struct.pack('>BQI',1,self.npc,3023),801)
    def buy_packet(self,shelf=3623,count=1,flow=802,shop=3023,npc=None):
        return request(0x37de,struct.pack('>BQIiI',2,self.npc if npc is None else npc,shop,shelf,count),flow)
    def open_shop(self):
        out=self.rt.handle_request(0x37de,self.open)
        if self.rt.ui is None:self.assertIsNone(out)
        else:self.assertEqual([p[12]for p in out],[9]);self.assertIsNotNone(self.rt.pending_open)
        self.assertIsNotNone(self.rt.opened)
    def test_original_three_prices_native_money1_and_local_stocks(self):
        self.assertEqual({k:(v['template_id'],v['price'],v['daily'])for k,v in resources().items()},
            {3623:(4022002,1455,8),4022:(4024004,5000,1),3654:(2100123,5819,20)})
        self.assertEqual(self.rt.stocks(999),[]);stocks=self.rt.stocks(3023)
        self.assertEqual({s.shelf_id:s.current_stock for s in stocks},{3623:8,4022:1,3654:20})
        self.assertTrue(all(s.limited==1 and s.stock_mode==1 for s in stocks))
    def test_captured_login_query_before_vendor_open_is_safe_own_snapshot(self):
        raw=bytes.fromhex('00000021000037de000000000000036500010000034fa033000037de0700000000')
        old=copy.deepcopy(self.f.store.state);out=self.rt.handle_request(0x37de,raw)
        self.assertEqual([int.from_bytes(p[4:8],'big')for p in out],[0x37dd]);self.assertEqual(out[0][12],7)
        self.assertEqual(old,self.f.store.state);self.assertIsNone(self.rt.opened)
        self.assertEqual(self.rt.handle_request(0x37de,raw[:-1]+b'\x01'),out)
    def test_login_query_repeats_opaque_reserved_and_malformed_do_not_escape_or_write(self):
        actual=bytes.fromhex('00000021000037de000000000000036500010000034fa033000037de0700000000')
        before=self.f.path.read_bytes();expected=self.rt.handle_request(0x37de,actual)
        for flow in(869,870,871):
            duplicate=actual[:8]+flow.to_bytes(8,'big')+actual[16:]
            self.assertEqual(self.rt.handle_request(0x37de,duplicate),expected)
        # Truncations include the native-required reserved word. The legacy
        # bare tag is accepted deliberately; lengths2/3/4 are not. Original
        # shop UI uses nonzero iReserved too; its value never grants anything.
        for body in(b'',b'\x07',b'\x07\0',b'\x07\0\0',b'\x07\0\0\0',b'\x07\0\0\0\x01',b'\x07\xff\xff\xff\xff',b'\x07\0\0\0\0\0'):
            raw=request(0x37de,body,872);out=self.rt.handle_request(0x37de,raw)
            self.assertEqual(out,expected if len(body)in(1,5)else(None if not body else[]))
        broken=[actual[:-1],actual+b'\0',b'\0\0\0\x22'+actual[4:],actual[:24]+(0x48db).to_bytes(4,'big')+actual[28:],actual[:16]+(ACTOR+1).to_bytes(8,'big')+actual[24:]]
        for raw in broken:self.assertEqual(self.rt.handle_request(0x37de,raw),[])
        self.assertEqual(before,self.f.path.read_bytes());self.assertIsNone(self.rt.opened)
        # Full-snapshot resource conflict is reported, not a recv-thread exception.
        self.f.c.npc_shops.catalog=copy.deepcopy(self.f.c.npc_shops.catalog)
        next(iter(self.f.c.npc_shops.catalog['shelves'].values()))['source']['personal_limit']=1
        self.assertEqual(self.rt.handle_request(0x37de,actual),[])
        self.assertEqual(before,self.f.path.read_bytes())
    def test_plural_schema17_snapshot_packets_on_purchase_and_replay(self):
        from native_items import build_update
        self.open_shop();plural=[build_update([]),build_update(self.f.store.state.items)]
        self.f.host.mall.snapshot_packets=lambda:list(plural)
        self.f.host.mall.snapshot=lambda:(_ for _ in()).throw(AssertionError('legacy singular snapshot called'))
        raw=self.buy_packet();out=self.rt.handle_request(0x37de,raw)
        self.assertTrue(all(p in out for p in plural));before=self.f.path.read_bytes()
        out=self.rt.handle_request(0x37de,raw)
        self.assertTrue(all(p in out for p in plural));self.assertEqual(before,self.f.path.read_bytes())
    def test_real_vendor_original_binding_atomic_arrows50_and_replay_reload(self):
        self.open_shop();before=self.f.store.state.wallets.copy();raw=self.buy_packet(count=2);out=self.rt.handle_request(0x37de,raw)
        self.assertTrue(out);self.assertEqual(self.f.store.state.wallets['silver'],before['silver']-2910)
        self.assertEqual(self.f.store.state.wallets['bound_silver'],before['bound_silver'])
        arrows=[i for i in self.f.store.state.items if i.template_id==4022002];self.assertEqual(len(arrows),2)
        self.assertEqual({i.use_count for i in arrows},{50});self.assertEqual(len({i.guid for i in arrows}),2)
        self.assertEqual(self.rt.remaining(3623),6)
        done=self.f.path.read_bytes();self.rt.handle_request(0x37de,raw);self.assertEqual(done,self.f.path.read_bytes())
        loaded=PurchaseStore(self.f.path,ACTOR,self.f.policies,wall_clock=self.f.clock);self.assertEqual(loaded.state,self.f.store.state)
    def test_no_open_wrong_shop_range_scene_and_owner_do_not_spend(self):
        before=self.f.path.read_bytes();self.rt.handle_request(0x37de,self.buy_packet());self.assertEqual(before,self.f.path.read_bytes())
        self.open_shop();self.rt.handle_request(0x37de,self.buy_packet(shop=4042));self.assertEqual(before,self.f.path.read_bytes())
        self.f.terrain.pos=(self.f.terrain.pos[0]+300,self.f.terrain.pos[1],1000,0)
        self.rt.handle_request(0x37de,self.buy_packet(flow=803));self.assertEqual(before,self.f.path.read_bytes())
        self.world.scene='changed';self.rt.handle_request(0x37de,self.buy_packet(flow=804));self.assertEqual(before,self.f.path.read_bytes())
        raw=bytearray(self.buy_packet());raw[16:24]=(ACTOR+1).to_bytes(8,'big')
        with self.assertRaises(ValueError):self.rt.handle_request(0x37de,bytes(raw))
        self.assertEqual(before,self.f.path.read_bytes())
    def test_local_day_limits_and_utc8_midnight(self):
        self.open_shop();self.f.clock.now=57599;self.rt.handle_request(0x37de,self.buy_packet(count=8))
        self.assertEqual(self.rt.remaining(3623),0);before=self.f.path.read_bytes()
        self.rt.handle_request(0x37de,self.buy_packet(flow=803));self.assertEqual(before,self.f.path.read_bytes())
        self.f.clock.now=57600;self.assertNotEqual(day_key(57599),day_key(57600));self.assertEqual(self.rt.remaining(3623),8)
        self.rt.handle_request(0x37de,self.buy_packet(flow=804));self.assertEqual(self.rt.remaining(3623),7)
        self.rt.handle_request(0x37de,self.buy_packet(4022,1,805));self.assertEqual(self.rt.remaining(4022),0)
        self.rt.handle_request(0x37de,self.buy_packet(3654,20,806));self.assertEqual(self.rt.remaining(3654),0)
    def test_io_failure_and_insufficient_silver_rollback_everything(self):
        self.open_shop();raw=self.buy_packet();before=copy.deepcopy(self.f.store.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('fixture disk')):
            with self.assertRaises(OSError):self.rt.handle_request(0x37de,raw)
        self.assertEqual(before,self.f.store.state);self.assertEqual(self.rt.remaining(3623),8)
        self.rt.handle_request(0x37de,raw);self.assertEqual(self.rt.remaining(3623),7)
        s=copy.deepcopy(self.f.store.state);s.wallets['silver']=0;self.f.store._commit(s);before=self.f.path.read_bytes()
        self.rt.handle_request(0x37de,self.buy_packet(flow=803));self.assertEqual(before,self.f.path.read_bytes())
        self.assertEqual(self.rt.remaining(3623),7)
    def test_native_personal_limit_request_purchase_replay_and_day_rollover(self):
        self.open_shop();raw=request(0x37de,b'\x07',900)
        def values(packet):
            self.assertEqual(packet[12],7);count=struct.unpack_from('>i',packet,13)[0]
            return [struct.unpack_from('>iIiii',packet,17+i*20)for i in range(count)]
        before=self.f.path.read_bytes();self.assertEqual(values(self.rt.handle_request(0x37de,raw)[0]),[(3623,0,0,0,7),(3654,0,0,0,19)])
        self.assertEqual(before,self.f.path.read_bytes())
        first=self.buy_packet(count=2);self.rt.handle_request(0x37de,first)
        self.rt.handle_request(0x37de,self.buy_packet(count=1,flow=803))
        # Old receipt's original absolute stock must be followed by CURRENT quota.
        self.assertEqual(values(self.rt.handle_request(0x37de,first)[-1])[0],(3623,3,0,0,7))
        self.f.clock.now=57600;self.assertEqual(values(self.rt.poll_replies()[0])[0],(3623,0,0,0,7))
        self.assertEqual(self.rt.poll_replies(),[])
        self.world.owner=ACTOR+1;before=self.f.path.read_bytes()
        self.rt.handle_request(0x37de,self.buy_packet(flow=804));self.assertEqual(before,self.f.path.read_bytes())
        self.assertEqual(self.rt.poll_replies(),[]);self.assertIsNone(self.rt.opened)
    def test_full_bag_and_foreign_quota_cannot_commit_or_erase(self):
        self.open_shop();s=copy.deepcopy(self.f.store.state)
        s.items=[NormalItem(2002018,0x7000000000200000+i,1,i)for i in range(s.bag_slots)]
        self.f.store._commit(s);before=self.f.path.read_bytes()
        self.rt.handle_request(0x37de,self.buy_packet());self.assertEqual(before,self.f.path.read_bytes())
        self.assertEqual(self.rt.remaining(3623),8)
        shops=self.f.c.npc_shops;shops.catalog=copy.deepcopy(shops.catalog)
        next(iter(shops.catalog['shelves'].values()))['source']['personal_limit']=1
        with self.assertRaisesRegex(ValueError,'unified'):self.rt.limit_packets()
        self.rt.handle_request(0x37de,self.buy_packet(flow=803));self.assertEqual(before,self.f.path.read_bytes())

if __name__=='__main__':unittest.main()
