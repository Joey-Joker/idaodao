"""Owned native identity initialization and real selection requests, temp saves."""
import copy,sys,struct,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from native_identity import Identity
from native_purchase_store import PurchaseStore
from native_mall_catalog import MallCatalog
from native_items import NormalItem,EquipmentItem,response,build_update
from identity_protocol import decode_snapshot
from vitality_protocol import decode_sync
ACTOR=281475032260659
def request(mid,body,flow=1,actor=ACTOR):return struct.pack('>IIQQI',28+len(body),mid,flow,actor,mid)+body

class NativeIdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.policies=MallCatalog().policies
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'role.json'
        store=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=lambda:1000,mono_clock=lambda:100)
        self.mall=SimpleNamespace(actor=ACTOR,store=store,_restore=lambda:None,money=lambda:response(99,bytes(4)),snapshot=lambda:build_update(store.state.items))
        self.mall.snapshot_packets=lambda:[self.mall.snapshot()]
        self.c=SimpleNamespace(active=[None,None,self.mall],role={'career':5,'level':130,'model':'00000000'},session_nonce='identity-session',scene_ready=True)
        from native_weekly_calendar import WeeklyCalendar
        self.c.calendar=SimpleNamespace(weekly=WeeklyCalendar(self.mall,self.c.role,'a'*32,lambda *a,**k:None,clock=lambda:1000))
        self.events=[];self.identity=Identity(self.c,lambda *a,**k:self.events.append((a,k)),clock=lambda:1000)
    def test_original_cap_before_identity_cache_and_no_full_tree_grant(self):
        packets=self.identity.initial();self.assertEqual(decode_sync(packets[0])['maximum'],64000)
        core=next(p for p in packets if int.from_bytes(p[4:8],'big')==0xc3c)
        self.assertEqual(decode_snapshot(core)['identities'],[])
        self.assertEqual(self.identity.state['core']['talent_exp']['exp'],0)
        self.assertEqual(self.identity.state['cooking'],{'recipes':{}})
        for p in packets:self.assertEqual(int.from_bytes(p[:4],'big'),len(p))
    def test_choose_native_job_then_same_request_replay_and_reload(self):
        raw=request(0xc27,b'\x09\x01');packets=self.identity.handle_request(0xc27,raw)
        self.assertEqual(next(p for p in packets if int.from_bytes(p[4:8],'big')==0xc28)[12:],bytes(4))
        selected=self.identity.state['core']['identities'][0]
        self.assertEqual((selected['identity_id'],selected['identity_index'],selected['identity_state']),(9,1,2))
        saved=self.path.read_bytes();self.identity.handle_request(0xc27,raw)
        self.assertEqual(self.path.read_bytes(),saved)
        loaded=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=lambda:1000,mono_clock=lambda:100)
        self.assertEqual(loaded.state.identity,self.identity.state)
    def test_native_reset_actual_paid_refund_original_fee_and_atomic_failure(self):
        self.c.prepare_identity_profile=lambda state:({},copy.deepcopy(state.powers))
        self.c.sync_shenbing_profile=lambda prepared:[]
        self.identity.handle_request(0xc27,request(0xc27,b'\x08\x01',31))
        p=copy.deepcopy(self.mall.store.state);p.identity['core']['talent_exp']['exp']=60000;p.wallets['bound_silver']=200000
        self.mall.store._commit(p)
        self.identity.handle_request(0xc4f,request(0xc4f,bytes((8,16,1)),32))
        paid=self.identity.state['core']['identities'][0]['consume_exp'];self.assertGreater(paid,0)
        reset=request(0xc29,b'\x08',33);before=copy.deepcopy(self.mall.store.state);raw=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('unavailable')):
            with self.assertRaises(OSError):self.identity.handle_request(0xc29,reset)
        self.assertEqual(self.mall.store.state,before);self.assertEqual(self.path.read_bytes(),raw)
        packets=self.identity.handle_request(0xc29,reset)
        self.assertEqual(next(p for p in packets if int.from_bytes(p[4:8],'big')==0xc2a)[-4:],bytes(4))
        core=self.identity.state['core'];self.assertEqual(core['identities'][0]['identity_id'],0)
        self.assertEqual(core['talent_exp']['exp'],60000);self.assertEqual(core['reset_times'],1)
        self.assertEqual(self.mall.store.state.wallets['bound_silver'],100000)
        self.assertTrue(all(r['status']=='refunded' for r in self.identity.state['activities']['identity_credits']['credits'].values()))
        saved=self.path.read_bytes();self.identity.handle_request(0xc29,reset);self.assertEqual(self.path.read_bytes(),saved)
    def test_reentry_never_refills_persisted_vitality(self):
        p=copy.deepcopy(self.mall.store.state);p.identity['vitality']['current']=60000;self.mall.store._commit(p)
        again=Identity(self.c,lambda *a,**k:None,clock=lambda:1000)
        self.assertEqual(decode_sync(again.initial()[0])['current'],60000)
    def test_region_reply_is_saved_before_slow_identity_poll(self):
        from identity_atlas_context import AtlasContextProvider
        from native_achievements import Achievements
        answers={};sent=[]
        def request(scene,actor,map_id):
            token='sample-'+str(len(sent));sent.append(token);return token
        bridge=SimpleNamespace(request=request,take=lambda token:answers.pop(token,None),revoke=lambda:None)
        self.identity.atlas_context=AtlasContextProvider(SimpleNamespace(enable_identity_context=lambda:bridge),clock=lambda:100)
        self.c.npcs=SimpleNamespace(scene='taibai')
        self.c.travel=SimpleNamespace(location=dict(map_id=10009))
        self.c.achievements=Achievements(self.c,lambda *a,**k:None)
        self.identity._next_poll=1001
        self.assertEqual(self.identity.poll_replies(),[])
        answers[sent[0]]=dict(ok=True,scene='taibai',actor=str(ACTOR),map_id=10009,
                            region_id=1,game_hour=12.0,sampled_at_ms=1_000_000)
        self.assertEqual(self.identity.poll_replies(),[])
        loaded=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=lambda:1000)
        self.assertEqual(loaded.state.achievements['counters']['22'],1)
        saved=self.path.read_bytes();self.identity.poll_replies()
        self.assertEqual(self.path.read_bytes(),saved);self.assertEqual(len(sent),1)
    def test_locked_second_identity_and_sex_level_gate_no_partial_state(self):
        old=copy.deepcopy(self.mall.store.state)
        packets=self.identity.handle_request(0xc27,request(0xc27,b'\x09\x02'))
        self.assertNotEqual(packets[0][12:],bytes(4));self.assertEqual(self.mall.store.state,old)
        self.identity.handle_request(0xc27,request(0xc27,b'\x01\x01',flow=2))
        self.assertEqual(self.mall.store.state,old)
    def test_disk_failure_emits_no_success_and_retry_works(self):
        old=copy.deepcopy(self.mall.store.state);raw=self.path.read_bytes();command=request(0xc27,b'\x09\x01')
        with patch('native_purchase_store.os.replace',side_effect=OSError('unavailable')):
            with self.assertRaises(OSError):self.identity.handle_request(0xc27,command)
        self.assertEqual(self.mall.store.state,old);self.assertEqual(self.path.read_bytes(),raw)
        self.identity.handle_request(0xc27,command)
        self.assertEqual(self.identity.state['core']['identities'][0]['identity_id'],9)
    def test_learned_life_skill_needs_activity_context_and_never_enters_combat_visuals(self):
        self.c.profile={'_identity_active_skills':[{'skill_id':900009}]}
        raw=request(0x172,struct.pack('>IIHBffQB',900009,900009,7,3,0.,0.,0,0))
        before=copy.deepcopy(self.mall.store.state)
        reply=self.identity.handle_request(0x172,raw)
        self.assertEqual([int.from_bytes(p[4:8],'big') for p in reply],[0x17d])
        self.assertEqual(self.mall.store.state,before)
        ordinary=request(0x172,struct.pack('>IIHBffQB',17107001,17107001,8,3,0.,0.,0,0))
        self.assertIsNone(self.identity.handle_request(0x172,ordinary))
    def test_native_first_cook_saves_cost_product_three_progress_domains_and_replay(self):
        from identity_cooking import recommended_materials
        rows=recommended_materials(2);p=copy.deepcopy(self.mall.store.state)
        p.items=[NormalItem(r['template_id'],100+i,r['amount']*3,32+i,flags=1) for i,r in enumerate(rows)]
        p.wallets['bound_silver']=30000;self.mall.store._commit(p)
        body=struct.pack('>iii',0,0,len(rows))+b''.join(struct.pack('>iii',2,32+i,r['amount']) for i,r in enumerate(rows))+bytes(8)
        raw=request(0x7dcb,body);packets=self.identity.handle_request(0x7dcb,raw)
        ack=next(x for x in packets if int.from_bytes(x[4:8],'big')==0x7dcc)
        self.assertEqual(ack[12:16],bytes(4))
        st=self.mall.store.state;self.assertEqual(st.wallets['bound_silver'],20000)
        self.assertEqual(st.identity['vitality']['current'],63880)
        self.assertEqual(st.identity['cooking'],{'recipes':{'2':1}})
        self.assertEqual(st.identity['activities']['practice']['rows'][9]['practice_value'],120)
        self.assertEqual(st.identity['core']['talent_exp']['exp'],720)
        self.assertEqual(sum(i.count for i in st.items if i.template_id==2220002),1)
        saved=self.path.read_bytes();self.identity.handle_request(0x7dcb,raw)
        self.assertEqual(self.path.read_bytes(),saved)
        loaded=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=lambda:1000,mono_clock=lambda:100)
        self.assertEqual(loaded.state,self.mall.store.state)
        # Real consumed balance survives disk reload and subminute login. The
        # user's one-percent tick then recovers only the actual deficit.
        self.mall.store=loaded
        entered=Identity(self.c,lambda *a,**k:None,clock=lambda:1059)
        self.assertEqual(decode_sync(entered.initial()[0])['current'],63880)
        self.assertEqual(entered.state['vitality']['next_restore'],1060)
        self.assertEqual(entered.state['vitality']['restore_count'],640)
        resumed=Identity(self.c,lambda *a,**k:None,clock=lambda:1060)
        self.assertEqual(decode_sync(resumed.initial()[0])['current'],64000)
        final=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=lambda:1060,mono_clock=lambda:160)
        self.assertEqual(final.state.identity['vitality'],resumed.state['vitality'])
    def test_native_manufacture_consumes_original_materials_and_currency_atomically(self):
        from identity_craft_catalog import catalog
        rows=catalog().material_requirements(16000);p=copy.deepcopy(self.mall.store.state)
        p.items=[NormalItem(r['template_id'],200+i,r['amount']*2,i) for i,r in enumerate(rows)]
        p.wallets['silver']=1000;self.mall.store._commit(p)
        body=struct.pack('>ii',16000,len(rows))+b''.join(struct.pack('>iii',1,i,r['amount']) for i,r in enumerate(rows))+bytes(8)
        raw=request(0x45cf,body);old=copy.deepcopy(self.mall.store.state);saved=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):self.identity.handle_request(0x45cf,raw)
        self.assertEqual(self.mall.store.state,old);self.assertEqual(self.path.read_bytes(),saved)
        packets=self.identity.handle_request(0x45cf,raw)
        ack=next(x for x in packets if int.from_bytes(x[4:8],'big')==0x45d0)
        self.assertEqual(ack[-4:],bytes(4));st=self.mall.store.state
        self.assertEqual(st.wallets['silver'],900)
        self.assertEqual(st.identity['craft']['proficiency']['16'],{'level':1,'exp':20})
        self.assertEqual(sum(i.count for i in st.items if i.template_id in (520051,9002038)),1)
        from achievement_catalog import catalog as achievement_catalog
        from achievement_progress import Conditions
        self.assertEqual(Conditions(st,self.c.role).value(
            achievement_catalog()['requirements']['21084']),0)
        self.assertNotIn('21084',st.achievements.get('counters',{}))
        self.assertEqual(st.identity['vitality'],old.identity['vitality'])
        saved=self.path.read_bytes();self.identity.handle_request(0x45cf,raw)
        self.assertEqual(self.path.read_bytes(),saved)
    def test_native_manufacture_consumes_equipment_material_and_inherits_binding(self):
        from identity_craft_catalog import catalog
        recipe_id = 13007
        materials = catalog().material_requirements(recipe_id)
        material = NormalItem(materials[0]['template_id'],200,2,0)
        bracelet = EquipmentItem(materials[1]['template_id'],201,1,1800,flags=1)
        store = self.mall.store
        draft = copy.deepcopy(store.state)
        draft.items = [material,bracelet]
        draft.identity['craft']['skills']['13']['level'] = 2
        draft.wallets['silver'] = 30000
        store._commit(draft)
        saved = self.path.read_bytes()
        body = struct.pack('>ii',recipe_id,2)+b''.join(
            struct.pack('>iii',1,i,row['amount']) for i,row in enumerate(materials))
        rejected = request(0x45cf,body+bytes(8),10)
        packets = self.identity.handle_request(0x45cf,rejected)
        ack = next(p for p in packets if int.from_bytes(p[4:8],'big')==0x45d0)
        self.assertNotEqual(ack[-4:],bytes(4))
        self.assertEqual(self.path.read_bytes(),saved)

        raw = request(0x45cf,body+struct.pack('>ii',0,1),11)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):
                self.identity.handle_request(0x45cf,raw)
        self.assertEqual(self.path.read_bytes(),saved)
        self.assertEqual(store.state.items,[material,bracelet])
        packets = self.identity.handle_request(0x45cf,raw)
        ack = next(p for p in packets if int.from_bytes(p[4:8],'big')==0x45d0)
        self.assertEqual(ack[-4:],bytes(4))
        self.assertEqual(store.state.wallets['silver'],15000)
        self.assertFalse(any(i.guid==bracelet.guid for i in store.state.items))
        self.assertEqual(next(i for i in store.state.items if i.guid==material.guid).count,1)
        result, = [i for i in store.state.items if type(i)is EquipmentItem]
        self.assertEqual((result.template_id,result.flags),(6014116,1))
        self.assertEqual(store.state.achievements['counters']['21084'],1)
        from achievement_catalog import catalog as achievement_catalog
        from achievement_progress import Conditions
        requirement=achievement_catalog()['requirements']['21084']
        legacy=copy.deepcopy(store.state)
        legacy.achievements['counters'].pop('21084')
        self.assertEqual(Conditions(legacy,self.c.role).value(requirement),1)
        self.assertTrue(Conditions(legacy,self.c.role).eligible(
            achievement_catalog()['definitions']['21067'],0))
        saved = self.path.read_bytes()
        self.identity.handle_request(0x45cf,raw)
        self.assertEqual(self.path.read_bytes(),saved)
        self.assertEqual(store.state.achievements['counters']['21084'],1)
        restored = PurchaseStore(self.path,ACTOR,self.policies,wall_clock=lambda:1000,mono_clock=lambda:100)
        self.assertEqual(restored.state.items,store.state.items)
        restored_legacy=copy.deepcopy(restored.state)
        restored_legacy.achievements['counters'].pop('21084')
        self.assertEqual(Conditions(restored_legacy,self.c.role).value(requirement),1)

    def test_original_rod_wear_uses_tool_seven_and_survives_restart_and_unequip(self):
        p=copy.deepcopy(self.mall.store.state);p.items=[EquipmentItem(4024004,300,0,0)];self.mall.store._commit(p)
        def transfer(src,ss,dst,ds,flow):
            return request(0x3e80,struct.pack('>BBHBHHi',1,src,ss,dst,ds,0,33),flow)
        raw=transfer(2,0,7,4,10);before=copy.deepcopy(self.mall.store.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):self.identity.handle_request(0x3e80,raw)
        self.assertEqual(self.mall.store.state,before)
        packets=self.identity.handle_request(0x3e80,raw)
        self.assertEqual(next(x for x in packets if int.from_bytes(x[4:8],'big')==0x3e81)[13:17],bytes(4))
        self.assertEqual(self.mall.store.state.equipped,[EquipmentItem(4024004,300,4,0,container=7)])
        loaded=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=lambda:1000,mono_clock=lambda:100)
        self.assertEqual(loaded.state,self.mall.store.state);saved=self.path.read_bytes()
        self.identity.handle_request(0x3e80,raw);self.assertEqual(self.path.read_bytes(),saved)
        self.identity.handle_request(0x3e80,transfer(7,4,2,3,11))
        self.assertEqual(self.mall.store.state.items,[EquipmentItem(4024004,300,3,0)])
        self.assertEqual(self.mall.store.state.equipped,[])
    def test_identity_tool_wrong_slot_no_debit_and_binding_follows_original(self):
        p=copy.deepcopy(self.mall.store.state);p.items=[EquipmentItem(4021001,300,0,0)];self.mall.store._commit(p)
        wrong=request(0x3e80,struct.pack('>BBHBHHi',1,2,0,7,4,0,33))
        old=copy.deepcopy(self.mall.store.state);self.identity.handle_request(0x3e80,wrong)
        self.assertEqual(self.mall.store.state,old)
        right=request(0x3e80,struct.pack('>BBHBHHi',1,2,0,7,1,0,33),2)
        self.identity.handle_request(0x3e80,right)
        self.assertEqual(self.mall.store.state.equipped[0].flags,1)

if __name__=='__main__':unittest.main()
