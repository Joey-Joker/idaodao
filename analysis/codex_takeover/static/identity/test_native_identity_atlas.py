"""Real Atlas wire and PurchaseStore temporary-disk atomic integration tests."""
import copy,struct,sys,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_native_identity as fixtures
from native_identity_atlas import Atlas
from native_items import NormalItem
from native_purchase_store import PurchaseStore
from native_mall_catalog import MallCatalog
import identity_performance_atlas_runtime as runtime
from identity_performance_atlas_protocol import decode_snapshot
from achievement_catalog import catalog as achievement_catalog
from achievement_progress import Conditions

class NativeAtlasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.policies=MallCatalog().policies
    def setUp(self):
        fixtures.NativeIdentityTests.setUp(self)
        self.now=1000;self.identity.clock=lambda:self.now
        self.c.instance_id=0;self.c.npcs=SimpleNamespace(scene='owned-atlas-scene')
        self.c.travel=SimpleNamespace(location={'map_id':10011})
        self.c.movement=SimpleNamespace(sampled=True,position=(123400,567800,1000,0))
        # Real original choose/first-talent wire. This fake coordinator keeps
        # existing combat powers unchanged while testing activity transport.
        self.c.prepare_identity_profile=lambda proposed:({},copy.deepcopy(proposed.powers))
        self.c.sync_shenbing_profile=lambda prepared:[]
        self.identity.handle_request(0xc27,fixtures.request(0xc27,b'\x02\x01',100))
        self.identity.handle_request(0xc4f,fixtures.request(0xc4f,b'\x02\x46\x01',101))
        self.available=True
        def provider(scope):
            if not self.available:return None
            return dict(actor=scope['actor'],scene=scope['scene'],map_id=scope['map_id'],
                sample_position=scope['position'],sample_at=scope['now'],region_id=5,game_hour=9)
        self.adapter=Atlas(self.identity,provider)
        p=copy.deepcopy(self.mall.store.state)
        p.items=[NormalItem(40103052,999,3,0)]
        p.identity['craft']['skills']['1']=dict(level=1,exp=0,recipes=[])
        # Earned-proficiency fixture for Jiangnan requirement2. Initial
        # requirement1 Hangzhou progression is separately tested without seed.
        p.identity['craft']['proficiency']['1']=dict(level=2,exp=0)
        self.mall.store._commit(p)
    def create(self,flow=1):
        raw=fixtures.request(0x45c5,struct.pack('>I',254),flow)
        return raw,self.adapter.handle_request(0x45c5,raw)
    def finish(self):
        self.create();self.now=1032;return self.adapter.poll_replies()
    def use(self,book,flow=2):
        body=struct.pack('>BBHBIHHHi',3,2,book.position,0,0,1,0,0,77)
        raw=fixtures.request(0x3e80,body,flow)
        return raw,self.adapter.handle_request(0x3e80,raw)
    def test_real_wire_32s_cost_book_recipe_proficiency_and_reload(self):
        raw,reply=self.create();self.assertIsNotNone(self.adapter.state['pending'])
        self.assertEqual(sum(i.count for i in self.mall.store.state.items),3)
        saved=self.path.read_bytes();reply=self.adapter.handle_request(0x45c5,raw);self.assertEqual(self.path.read_bytes(),saved)
        self.now=1031;self.assertEqual(self.adapter.poll_replies(),[])
        self.now=1032;reply=self.adapter.poll_replies()
        ack=next(p for p in reply if int.from_bytes(p[4:8],'big')==0x45c6)
        self.assertEqual(decode_snapshot(ack),dict(atlas_id=254,item_id=40102126,error=0))
        st=self.mall.store.state
        self.assertEqual(next(i.count for i in st.items if i.template_id==40103052),2)
        self.assertEqual(next(i.count for i in st.items if i.template_id==40102126),1)
        self.assertEqual(st.identity['craft']['proficiency']['1'],dict(level=2,exp=80))
        self.assertEqual(st.identity['craft']['skills']['1']['recipes'],[1054])
        conditions=Conditions(st,dict(career=5,level=150))
        self.assertTrue(conditions.eligible(achievement_catalog()['definitions']['21064'],1032))
        self.assertFalse(conditions.eligible(achievement_catalog()['definitions']['358'],1032))
        self.assertEqual(conditions.value(achievement_catalog()['requirements']['21081']),1)
        loaded=PurchaseStore(self.path,fixtures.ACTOR,self.policies,wall_clock=lambda:1000,mono_clock=lambda:100)
        self.assertEqual(loaded.state,st)
        self.assertEqual(Conditions(loaded.state,dict(career=5,level=150)).value(
            achievement_catalog()['requirements']['21081']),1)
        saved=self.path.read_bytes();reply=self.adapter.handle_request(0x45c5,raw);self.assertEqual(self.path.read_bytes(),saved)
        self.assertIn(0x45c6,[int.from_bytes(p[4:8],'big')for p in reply])
        self.assertNotIn(0x15f,[int.from_bytes(p[4:8],'big')for p in reply])
    def test_failed_finish_disk_commit_leaves_everything_retryable(self):
        self.create();self.now=1032;before=copy.deepcopy(self.mall.store.state);saved=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):self.adapter.poll_replies()
        self.assertEqual(self.mall.store.state,before);self.assertEqual(self.path.read_bytes(),saved)
        self.adapter.poll_replies();self.assertIsNone(self.adapter.state['pending'])
    def test_async_context_wait_timeout_and_scope_fence(self):
        self.available=False;raw,reply=self.create();self.assertEqual(reply,[]);self.assertIsNone(self.adapter.state['pending'])
        self.now=1002;self.assertEqual(self.adapter.poll_replies(),[])
        self.available=True;self.adapter.poll_replies();self.assertEqual(self.adapter.state['pending']['finish_at'],1034)
        self.c.npcs.scene='changed-scene';reply=self.adapter.poll_replies()
        self.assertIsNone(self.adapter.state['pending']);self.assertEqual(self.mall.store.state.items,[NormalItem(40103052,999,3,0)])
        self.assertNotEqual(decode_snapshot(next(p for p in reply if int.from_bytes(p[4:8],'big')==0x45c6))['error'],0)
        replay=self.adapter.handle_request(0x45c5,raw)
        self.assertNotEqual(decode_snapshot(next(p for p in replay if int.from_bytes(p[4:8],'big')==0x45c6))['error'],0)
        self.available=False;self.create(flow=10);self.now+=5
        reply=self.adapter.poll_replies();self.assertNotEqual(decode_snapshot(reply[0])['error'],0)
    def test_material_change_death_close_cancel_without_consumption(self):
        self.create();p=copy.deepcopy(self.mall.store.state);p.items=[NormalItem(40103052,999,2,0)];self.mall.store._commit(p)
        self.now=1032;self.adapter.poll_replies();self.assertIsNone(self.adapter.state['pending'])
        self.assertEqual(self.mall.store.state.items,[NormalItem(40103052,999,2,0)])
        self.create(flow=2);self.adapter.close();self.assertIsNone(self.adapter.state['pending'])
    def test_book_collection_native_use_rewards_local_ledger_and_replay_once(self):
        self.finish();book=next(i for i in self.mall.store.state.items if i.template_id==40102126)
        before=copy.deepcopy(self.mall.store.state);manifest=runtime.collection_manifest(254)
        raw,reply=self.use(book)
        self.assertIn(0x45c9,[int.from_bytes(p[4:8],'big')for p in reply])
        st=self.mall.store.state
        self.assertEqual(st.wallets['bound_silver']-before.wallets.get('bound_silver',0),manifest['source_money'])
        self.assertEqual(st.identity['activities']['atlas']['collection_exp'],manifest['source_exp'])
        self.assertEqual(st.identity['core']['talent_exp'],before.identity['core']['talent_exp'])
        self.assertFalse(any(i.template_id==book.template_id for i in st.items))
        self.assertEqual(next(i.count for i in st.items if i.template_id==manifest['source_prize']),1)
        conditions=Conditions(st,dict(career=5,level=150))
        self.assertTrue(conditions.eligible(achievement_catalog()['definitions']['358'],1032))
        self.assertFalse(conditions.eligible(achievement_catalog()['definitions']['367'],1032))
        jiangnan=next(r for r in achievement_catalog()['requirements'].values()
            if r['eAchvReqType']==121 and r['iAchvReqParam1']==10011)
        self.assertEqual(conditions.value(jiangnan),1)
        saved=self.path.read_bytes();self.adapter.handle_request(0x3e80,raw);self.assertEqual(self.path.read_bytes(),saved)
        loaded=PurchaseStore(self.path,fixtures.ACTOR,self.policies,wall_clock=lambda:1000,mono_clock=lambda:100)
        self.assertEqual(loaded.state,st)
        times=decode_snapshot(self.adapter.handle_request(0x45c7,fixtures.request(0x45c7,bytes(4),100))[0])['times']
        self.assertEqual(times[253],1032)
    def test_collection_disk_failure_does_not_eat_book_or_pay(self):
        self.finish();book=next(i for i in self.mall.store.state.items if i.template_id==40102126)
        before=copy.deepcopy(self.mall.store.state);saved=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):self.use(book)
        self.assertEqual(self.mall.store.state,before);self.assertEqual(self.path.read_bytes(),saved)
        self.use(book);self.assertIn('254',self.adapter.state['collections'])
    def test_missing_atomic_wallet_support_fails_before_eating(self):
        self.finish();book=next(i for i in self.mall.store.state.items if i.template_id==40102126)
        before=copy.deepcopy(self.mall.store.state)
        with patch.object(self.identity.tx,'supports_wallet_grants',False):reply=self.use(book)[1]
        self.assertEqual(self.mall.store.state,before);self.assertEqual(int.from_bytes(reply[0][4:8],'big'),0x3e81)
        self.identity.role['level']=21
        self.use(book,3)
        self.assertEqual(self.mall.store.state,before)
    def test_same_quantity_material_guid_change_and_concurrent_create(self):
        self.create();p=copy.deepcopy(self.mall.store.state);p.items=[NormalItem(40103052,1000,3,0)];self.mall.store._commit(p)
        original=copy.deepcopy(self.adapter.state['pending'])
        reply=self.create(flow=2)[1]
        self.assertEqual(self.adapter.state['pending'],original)
        self.assertNotEqual(decode_snapshot(next(p for p in reply if int.from_bytes(p[4:8],'big')==0x45c6))['error'],0)
        self.now=1032;self.adapter.poll_replies()
        self.assertIsNone(self.adapter.state['pending'])
        self.assertEqual(self.mall.store.state.items,[NormalItem(40103052,1000,3,0)])
    def test_special_first_collectible_then_frozen_original_weight_repeat(self):
        self.c.travel.location['map_id']=10010
        # Synthetic provider-prefix fixture tests parsing/transport; it is not
        # evidence of an actual native condition11203 capture. Production uses
        # the guarded original context bridge, not this test callback.
        prefix=bytearray(28);struct.pack_into('<i',prefix,0,11203);struct.pack_into('<4i',prefix,12,56,10010,4,0)
        self.adapter.provider=lambda scope:dict(actor=scope['actor'],scene=scope['scene'],map_id=scope['map_id'],
            sample_position=scope['position'],sample_at=scope['now'],region_id=20,game_hour=18,
            condition_definitions={11203:{'raw':prefix.hex()}})
        p=copy.deepcopy(self.mall.store.state);p.identity['craft']['proficiency']['1']=dict(level=4,exp=0)
        p.items=[NormalItem(40103052,999,12,0)];self.mall.store._commit(p)
        raw=fixtures.request(0x45c5,struct.pack('>I',161),500)
        self.adapter.handle_request(0x45c5,raw)
        self.assertEqual(self.adapter.state['pending']['product']['template_id'],40102111)
        self.assertIsNone(self.adapter.state['pending']['product']['ticket'])
        self.now+=32;self.adapter.poll_replies()
        self.assertTrue(any(i.template_id==40102111 for i in self.mall.store.state.items))
        raw=next(raw for flow in range(501,701)
            if (raw:=fixtures.request(0x45c5,struct.pack('>I',161),flow))
            and runtime.creation_product(161,self.identity.tx.token('atlas_start',raw),first_creation=False)['template_id']==40102122)
        self.adapter.handle_request(0x45c5,raw);frozen=copy.deepcopy(self.adapter.state['pending']['product'])
        self.assertEqual(frozen['policy'],'repeat-original-recipe-weights')
        self.now+=32
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):self.adapter.poll_replies()
        self.assertEqual(self.adapter.state['pending']['product'],frozen)
        self.adapter.poll_replies();copied=next(i for i in self.mall.store.state.items if i.template_id==40102122)
        # Original ext0 copied books do not enter the collection handler.
        self.assertIsNone(self.use(copied,900)[1])

if __name__=='__main__':unittest.main()
