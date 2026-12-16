"""Real PurchaseStore/IdentityTransaction/WorldNpcs replay; temporary files only."""
from pathlib import Path
from unittest.mock import patch
import copy,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]));sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_native_identity_contracts as f
from native_identity_merchant import Merchant
from native_world_npcs import WorldNpcs
from native_purchase_store import PurchaseStore
from identity_merchant_services import merge_world_catalog
import identity_merchant as rules
import identity_merchant_protocol as wire

class MerchantRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):f.ContractRuntimeTests.setUpClass();cls.policies=f.ContractRuntimeTests.policies;cls.profile=f.ContractRuntimeTests.profile
    choose=f.ContractRuntimeTests.choose
    def setUp(self):
        f.ContractRuntimeTests.setUp(self);self.choose(6);self.c.role['level']=155
        self.clock.now=rules.midnight(rules.day(1793502000))+12*3600
        self.c.profile['_ratings']={'gongli':19000}
        p=copy.deepcopy(self.store.state);p.wallets.update(silver=100000000,bound_silver=100000000);self.store._commit(p)
        manifest,functions=merge_world_catalog({})[10010]
        self.c.npcs=WorldNpcs(dict(actor_id=f.ACTOR),self.terrain,lambda *a,**k:None,manifest=manifest,functions=functions,clock=self.clock)
        self.c.npcs.scene_ready(10010);self.c.travel.location['map_id']=10010
        self.point=next(iter(self.c.npcs.points.values()));self.rid=self.point['actor'];self.c.npcs.talking=self.rid
        self.terrain.pos=(self.point['x'],self.point['y'],1000,0)
        self.c.npcs.heights[str(self.point['instance_id'])]=500
        self.c.npcs.height_details[str(self.point['instance_id'])]=dict(physical_z=1000,z_factor=2)
        self.c.npcs.visible.add(self.rid);self.rt=Merchant(self.host,terrain=self.terrain)
    def raw(self,mid,body,flow=1):return f.request(mid,body,flow)
    def buy(self,counts=(10,0,0),flow=1):
        raw=self.raw(0x80eb,struct.pack('>3i',*counts),flow);out=self.rt.handle_request(0x80eb,raw);return raw,out
    def allocate(self,rows=None,flow=2):
        rows=rows or[[10,0,0],[],[]];raw=self.raw(0x80ed,b''.join(wire.sale_row(r)for r in rows),flow)
        return raw,self.rt.handle_request(0x80ed,raw)
    def reload(self):return PurchaseStore(self.path,f.ACTOR,self.policies,wall_clock=self.clock)
    def test_real_native_menu_and_empty_first_history_and_atomic_buy_replay(self):
        self.assertEqual(self.c.npcs.functions['npcs']['168003']['unconditional_roots'],[16800300,16800301,16800302])
        raw,out=self.buy((20,0,0));self.assertEqual(int.from_bytes(out[0][4:8],'big'),0x80ec)
        self.assertEqual(struct.unpack('>i',out[0][12:])[0],0);self.assertEqual(self.store.state.wallets['silver'],98000000)
        self.assertEqual(self.rt.state['last_ranks'],[]);self.assertEqual(self.rt.state['batch']['counts'],[20,0,0])
        saved=self.path.read_bytes();self.rt.handle_request(0x80eb,raw);self.assertEqual(saved,self.path.read_bytes())
        self.assertEqual(self.reload().state,self.store.state)
    def test_real_native_300cm_layer_and_current_talk_are_required(self):
        for mode in('talk','distance','layer','height','instance','level','identity'):
            self.c.npcs.talking=self.rid;self.c.instance_id=0;self.c.role['level']=155;self.choose(6)
            self.terrain.pos=(self.point['x'],self.point['y'],1000,0)
            if mode=='talk':self.c.npcs.talking=None
            elif mode=='distance':self.terrain.pos=(self.point['x']+301,self.point['y'],1000,0)
            elif mode=='layer':self.terrain.pos=(self.point['x'],self.point['y'],1000,1)
            elif mode=='height':self.terrain.pos=(self.point['x'],self.point['y'],1301,0)
            elif mode=='instance':self.c.instance_id=123
            elif mode=='level':self.c.role['level']=130
            else:self.choose(4)
            old=self.path.read_bytes();_,out=self.buy(flow=100+len(mode));self.assertEqual(old,self.path.read_bytes(),mode)
            self.assertLess(struct.unpack('>i',out[0][12:])[0],0,mode)
    def test_remote_jiangnan_allocation_original_native_fullsnapshot(self):
        self.buy((20,0,0));raw,out=self.allocate([[],[],[10,0,0]])
        self.assertEqual(self.rt.state['batch']['allocation'],[[0,0,0],[0,0,0],[10,0,0]])
        # Original CPU full-family decoder confirms current independent state.
        from test_identity_merchant_protocol import MerchantCodecTests
        MerchantCodecTests().native(rules.snapshot(self.rt.state,f.ACTOR,int(self.clock())))
        saved=self.path.read_bytes();self.rt.handle_request(0x80ed,raw);self.assertEqual(saved,self.path.read_bytes())
    def test_expiry_then_low_gongli_night_sale_once_and_real_reload(self):
        self.buy((20,0,0));self.allocate();start=self.store.state.wallets.copy();d=self.rt.state['batch']['day']
        self.c.profile['_ratings']['gongli']=17999;self.clock.now=rules.midnight(d)+82800
        self.rt.poll_replies();self.assertEqual(self.store.state.wallets['silver'],start['silver']+900000)
        saved=self.path.read_bytes();self.rt.poll_replies();self.assertEqual(saved,self.path.read_bytes())
        self.clock.now+=60;self.rt.poll_replies();self.assertEqual(self.store.state.wallets['bound_silver'],start['bound_silver']+1300000)
        self.assertEqual(self.rt.state['batch'],{});self.assertEqual(self.reload().state,self.store.state)
        saved=self.path.read_bytes();self.clock.now+=500;self.rt.poll_replies();self.assertEqual(saved,self.path.read_bytes())
    def test_buy_and_night_save_failure_no_partial_wallet_receipts_then_retry(self):
        before=copy.deepcopy(self.store.state);saved=self.path.read_bytes();raw=self.raw(0x80eb,struct.pack('>3i',10,0,0),50)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk')):
            with self.assertRaises(OSError):self.rt.handle_request(0x80eb,raw)
        self.assertEqual(self.store.state,before);self.assertEqual(saved,self.path.read_bytes())
        self.rt.handle_request(0x80eb,raw);self.allocate();d=self.rt.state['batch']['day'];self.clock.now=rules.midnight(d)+82860
        before=copy.deepcopy(self.store.state);saved=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk')):
            with self.assertRaises(OSError):self.rt.initial()
        self.assertEqual(self.store.state,before);self.assertEqual(saved,self.path.read_bytes())
        Merchant(self.host).initial();self.assertEqual(self.store.state.wallets['silver'],100300000)
        saved=self.path.read_bytes();Merchant(self.host).initial();self.assertEqual(saved,self.path.read_bytes())
    def test_overnight_restart_combined_refund_and_frozen_sale_once(self):
        self.buy((20,0,0));self.allocate();self.clock.now=rules.midnight(self.rt.state['batch']['day'])+90000
        reloaded=self.reload();self.store.state=reloaded.state;new=Merchant(self.host);new.initial()
        self.assertEqual(self.store.state.wallets['silver'],100200000)
        self.assertEqual(new.state['last_settlement']['refund'],900000);self.assertEqual(new.state['last_settlement']['sale_money'],1300000)
        self.assertEqual(new.state['last_ranks'][-1],dict(city_id=0,item_type=0))
        before=self.path.read_bytes();new.initial();self.assertEqual(before,self.path.read_bytes())
    def test_original_report_window_actual_quantities_and_insufficient_silver(self):
        p=copy.deepcopy(self.store.state);p.wallets['silver']=0;self.store._commit(p);before=self.path.read_bytes()
        _,out=self.buy();self.assertEqual(before,self.path.read_bytes());self.assertLess(struct.unpack('>i',out[0][12:])[0],0)
        p=copy.deepcopy(self.store.state);p.wallets['silver']=100000000;self.store._commit(p);self.buy();self.allocate([[],[10,0,0],[]])
        outside=rules.current_prices(self.rt.state,int(self.clock()));self.assertEqual(struct.unpack_from('>i',outside,16)[0],0)
        self.clock.now=rules.midnight(self.rt.state['batch']['day'])+75600
        inside=rules.current_prices(self.rt.state,int(self.clock()));self.assertEqual(struct.unpack_from('>i',inside,16)[0],9)
        rows=[struct.unpack_from('>3i',inside,20+i*12)for i in range(9)]
        self.assertEqual(rows[3],(0,1,10));self.assertEqual(sum(r[2]for r in rows),10)
    def test_old_allocation_replay_keeps_new_current_plan_and_no_xiashang_fake_success(self):
        self.buy((10,10,0));raw,_=self.allocate([[10,0,0],[],[]]);self.allocate([[],[0,10,0],[]],flow=3)
        saved=self.path.read_bytes();self.rt.handle_request(0x80ed,raw);self.assertEqual(saved,self.path.read_bytes())
        self.assertEqual(self.rt.state['batch']['allocation'],[[0,0,0],[0,10,0],[0,0,0]])
        out=self.rt.handle_request(0x80f1,self.raw(0x80f1,struct.pack('>i',1),4));self.assertLess(struct.unpack('>i',out[0][12:])[0],0)
        self.assertEqual(saved,self.path.read_bytes())
    def test_original_menu_close_keeps_verified_nearby_context_but_scene_revokes(self):
        self.assertTrue(self.rt.remember_interaction(self.rid));self.c.npcs.talking=None
        self.buy();self.assertTrue(self.rt.state['batch'])
        self.c.npcs.scene='new-native-scene';saved=self.path.read_bytes();_,out=self.allocate()
        self.assertLess(struct.unpack('>i',out[0][12:])[0],0);self.assertEqual(saved,self.path.read_bytes())
if __name__=='__main__':unittest.main()
