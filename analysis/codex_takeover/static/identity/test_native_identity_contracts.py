"""Real PurchaseStore/IdentityTransaction replay, no real role or process."""
import copy,json,random,struct,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from native_identity import Identity
from native_identity_contracts import Contracts,initial_state
from native_purchase_store import PurchaseStore
from native_mall_catalog import MallCatalog
from native_items import response,NormalItem,build_update
from career_profiles import load_profiles
from skill_protocol import build_cast_visual_probe
from identity_escort_catalog import catalog as escorts
import identity_contract_npcs as npcs

ACTOR=0x10000034fa033;SERVICE=0x2000000000123
def request(mid,body,flow=1):return struct.pack('>IIQQI',28+len(body),mid,flow,ACTOR,mid)+body
def cast(spell,flow,target):return request(0x172,struct.pack('>IIHBffQB',spell,spell,flow,3,0.,0.,target,0))
class Clock:
    now=1000.
    def __call__(self):return self.now
class Terrain:
    def __init__(self):self.pos=(100,100,1000,0);self.calls=[];self.results={}
    def activate(self,*a):pass
    def player_sample(self,*a):return dict(physical_position=self.pos[:3],position=(*self.pos[:2],500,self.pos[3]),z_factor=2)
    def request(self,scene,owner,mid,points,z):
        token=str(len(self.calls)+1);self.calls.append((token,scene,list(points)));return token
    def take(self,key):return self.results.pop(key,None)
    def complete(self,ok=True):
        token,scene,points=self.calls[-1];self.results[token]=dict(scene=scene,points=[dict(p,ok=ok,physical_z=1000,wire_z=500,z_factor=2)for p in points])
class Publishers:
    scene='owned-scene';ready=True
    def __init__(self):self.by_actor={SERVICE:{}};self.template=20104718;self.allowed=True
    def interaction_point(self,rid):return dict(template_id=self.template)if self.allowed and rid==SERVICE else None

class ContractRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.policies=MallCatalog().policies;cls.profile=load_profiles(130)[5]
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'role.json'
        self.clock=Clock();self.terrain=Terrain();self.profile=copy.deepcopy(type(self).profile);self.flow=1000
        self.store=PurchaseStore(self.path,ACTOR,self.policies,initial_powers={0:(self.profile['fight'][0],)*2,1:(10000,10000)},wall_clock=self.clock)
        self.effect=NS(powers={});self.mall=NS(actor=ACTOR,store=self.store,_restore=lambda:self.effect.powers.update(self.store.state.powers),
            snapshot=lambda:build_update(self.store.state.items),money=lambda:response(99,bytes(4)))
        self.c=NS(active=[NS(entry_skills=None),NS(bag=NS(effect_handler=self.effect)),self.mall],role=dict(career=5,level=130,model='00000000'),
            session_nonce='contract-test',scene_ready=True,instance_id=0,travel=NS(location={'map_id':10001}),npcs=Publishers(),profile=self.profile)
        from native_mall import Mall
        from native_membership import Membership
        self.mall.consume=lambda:Mall.consume(self.mall)
        self.c.membership=Membership(self.mall,self.c.session_nonce,lambda *a,**k:None,clock=self.clock)
        self.mall.snapshot_packets=lambda:[self.mall.snapshot()]
        self.events=[];self.host=Identity(self.c,lambda e,**k:self.events.append((e,k)),clock=self.clock,rng=random.Random(0))
        from native_weekly_calendar import WeeklyCalendar
        self.c.calendar=NS(weekly=WeeklyCalendar(self.mall,self.c.role,'e'*32,lambda *a,**k:None,clock=self.clock))
        self.choose(4);self.rt=Contracts(self.host,terrain=self.terrain,monotonic=self.clock)
    def choose(self,iid):
        p=copy.deepcopy(self.store.state);p.identity['core']['identities']=[dict(identity_index=1,identity_id=iid,identity_state=2,level=0,consume_exp=0,talents=[])];self.store._commit(p)
    def start_arrest(self,physical_z=None):
        self.raw=request(0x515f,struct.pack('>BBBQB',0,3,0,SERVICE,1),flow=len(self.host.state['history'])+1)
        result=self.rt.handle_request(0x515f,self.raw);self.assertEqual(result,[])
        while self.rt.pending:
            self.terrain.complete()
            if physical_z is not None:
                token,_,_=self.terrain.calls[-1]
                for row in self.terrain.results[token]['points']:row['physical_z']=physical_z
            self.rt.poll_replies()
        return self.rt.state
    def enter(self):
        a=self.rt.state;stage=a['arrest']['active']['stages'][a['runtime']['stage']]
        self.terrain.pos=(stage['x'],stage['y'],1000,0);return self.rt.poll_replies()
    def kill_current(self):
        # Explicit fixture combat stats; actual native skill/damage pipeline.
        for i in(2,3,7,8):self.c.profile['fight'][i]=10_000_000
        self.c.profile['fight'][37]=1_000_000
        for n,target in enumerate(sorted(self.rt.combat.visible)):
            if not self.rt.combat.state['mobs'][target]['alive']:continue
            flow=self.flow;self.flow+=1
            self.assertTrue(self.rt.owns_request(0x172,cast(17121901,flow,target)))
            pre=self.rt.preflight(0x172,cast(17121901,flow,target));self.assertIsNone(pre)
            out=self.rt.accepted([build_cast_visual_probe(17121901,ACTOR,flow,routine=0x101)])
            self.assertTrue(any(int.from_bytes(p[4:8],'big')==0xda3 for p in out))
            self.assertFalse(self.rt.combat.state['mobs'][target]['alive'])
            self.clock.now+=10
    def test_all_preflight_before_charge_and_original_five_stages(self):
        self.start_arrest();a=self.rt.state
        self.assertEqual(self.store.state.identity['vitality']['current'],63200)
        self.assertEqual(len(a['arrest']['active']['stages']),5);self.assertEqual(a['runtime']['stage'],0)
        self.assertFalse(self.rt.combat.visible);self.assertEqual(self.store.state.identity['activities']['practice']['rows'][6]['practice_value'],0)
        saved=self.path.read_bytes();self.rt.handle_request(0x515f,self.raw);self.assertEqual(saved,self.path.read_bytes())
        out=self.enter();self.assertTrue(self.rt.combat.visible);self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x58d for p in out))
    def test_preflight_missing_ground_never_bills_and_can_retry(self):
        self.raw=request(0x515f,struct.pack('>BBBQB',0,3,0,SERVICE,1));old=self.path.read_bytes()
        self.rt.handle_request(0x515f,self.raw);self.terrain.complete(False);self.rt.poll_replies()
        self.assertEqual(self.path.read_bytes(),old);self.assertFalse(self.rt.state['arrest']['active'])
        self.start_arrest();self.assertEqual(self.rt.state['arrest']['daily_used'],1)
    def test_real_bridge_finite_float_physical_height_survives_spawn_and_save(self):
        self.start_arrest(physical_z=1000.25);self.enter()
        self.assertTrue(self.rt.combat.visible)
        for mob in self.rt.combat.state['mobs'].values():
            self.assertEqual(mob['physical_position'][2],1000.25);self.assertEqual(mob['wire_position'][2],500)
        loaded=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock)
        self.assertEqual(loaded.state,self.store.state);self.assertEqual(self.store.state.identity['vitality']['current'],63200)
    def test_invalid_bool_nan_or_infinite_physical_height_never_charges(self):
        raw=request(0x515f,struct.pack('>BBBQB',0,3,0,SERVICE,1));before=self.path.read_bytes()
        for height in(True,float('nan'),float('inf')):
            self.rt.handle_request(0x515f,raw);self.terrain.complete();token,_,_=self.terrain.calls[-1]
            for row in self.terrain.results[token]['points']:row['physical_z']=height
            self.rt.poll_replies();self.assertEqual(before,self.path.read_bytes());self.assertFalse(self.rt.state['arrest']['active'])
    def test_full_native_combat_chain_ordinary_reward_and_temp_save_reload(self):
        from types import SimpleNamespace
        from achievement_catalog import catalog
        from achievement_progress import Conditions
        self.host.tx.team=SimpleNamespace(tongxin_partner_distance=lambda:99999999)
        self.start_arrest()
        contract_id=self.rt.state['arrest']['active']['id']
        for i in range(5):
            self.enter();self.assertEqual(self.rt.state['runtime']['stage'],i+1);self.kill_current()
            self.assertTrue(self.rt.state['runtime']['progress'][-1]['completed_at'])
        self.rt.poll_replies();self.assertFalse(self.rt.state['arrest']['active'])
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id==1000049),1)
        self.assertEqual(self.store.state.identity['activities']['practice']['rows'][6]['practice_value'],1200)
        # Five real combat stages exceed two user-approved one-percent ticks.
        self.assertGreaterEqual(self.clock.now,1120)
        self.assertEqual(self.store.state.identity['vitality']['current'],64000)
        self.assertEqual(self.store.state.achievements['counters']['819'],1)
        self.assertEqual(self.store.state.achievements['counters']['21041'],1)
        arrest=self.store.state.identity['activities']['contracts']['arrest']
        self.assertIn(contract_id,arrest['completed'])
        finish_receipts=[row for row in self.store.state.identity['history'].values()
                         if row['operation']=='arrest_finish' and row['command']['id']==contract_id]
        self.assertEqual(len(finish_receipts),1)
        requirement=catalog()['requirements']['819']
        self.assertEqual(Conditions(self.store.state,dict(career=5,level=130)).value(requirement),1)
        saved=self.path.read_bytes();self.rt.poll_replies();self.assertEqual(saved,self.path.read_bytes())
        loaded=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock);self.assertEqual(loaded.state,self.store.state)
        self.assertEqual(next(i.flags for i in loaded.state.items if i.template_id==1000049),1)
        self.assertEqual(Conditions(loaded.state,dict(career=5,level=130)).value(requirement),1)
        legacy=copy.deepcopy(loaded.state)
        legacy.achievements['counters'].pop('819')
        legacy.achievements['counters'].pop('21041')
        loaded._commit(legacy)
        conditions=Conditions(loaded.state,dict(career=5,level=130))
        self.assertEqual(conditions.value(requirement),1)
        self.assertIn(819,conditions.ready(self.clock.now))
        from native_achievements import handle_completion
        from achievement_protocol import COMPLETE_REQ
        mall=NS(actor=ACTOR,store=loaded,_restore=lambda:None,snapshot_packets=lambda:[],money=lambda:b'')
        packets=handle_completion(mall,dict(career=5,level=130),lambda *a,**k:None,
            COMPLETE_REQ,request(COMPLETE_REQ,struct.pack('>I',378)))
        self.assertEqual(struct.unpack_from('>Ii',packets[0],12),(378,0))
        self.assertIn('378',loaded.state.achievements['completed'])
        self.assertEqual(Conditions(loaded.state,dict(career=5,level=130)).value(requirement),1)
        saved=loaded.path.read_bytes()
        handle_completion(mall,dict(career=5,level=130),lambda *a,**k:None,
            COMPLETE_REQ,request(COMPLETE_REQ,struct.pack('>I',378)))
        self.assertEqual(loaded.path.read_bytes(),saved)
        cold=PurchaseStore(loaded.path,ACTOR,self.policies,wall_clock=self.clock)
        self.assertIn(378,cold.state.achievements['completed'] and {int(aid) for aid in cold.state.achievements['completed']})
    def test_native_finish_bytes_cannot_complete_a_stage(self):
        self.start_arrest();self.enter();a=self.rt.state;raw=self.path.read_bytes()
        self.rt.handle_request(0x5166,request(0x5166,struct.pack('>i',1)))
        self.assertEqual(a,self.rt.state);self.assertEqual(raw,self.path.read_bytes());self.assertEqual(self.store.state.items,[])
        from achievement_catalog import catalog
        from achievement_progress import Conditions
        self.assertEqual(Conditions(self.store.state,dict(career=5,level=130)).value(catalog()['requirements']['819']),0)
    def test_hit_io_failure_rolls_back_hp_mp_receipts_then_same_flow_retry(self):
        self.start_arrest();self.enter();target=next(iter(self.rt.combat.visible));raw=cast(17121901,70,target)
        # Original Wudu fixture has zero MP cost. An explicit7-MP metadata
        # fixture exercises the same atomic path without misreporting its cost.
        from native_dungeon_damage import skill_metadata
        meta=skill_metadata(17121901,self.c.profile)|{'mp_cost':7}
        with patch('native_world_mob_runtime.skill_metadata',return_value=meta),patch('native_identity_contracts.skill_metadata',return_value=meta):
            self.rt.preflight(0x172,raw);old=copy.deepcopy(self.store.state);registry=copy.deepcopy(self.rt.combat.state)
            with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
                with self.assertRaises(OSError):self.rt.accepted([build_cast_visual_probe(17121901,ACTOR,70,routine=0x101)])
            self.assertEqual(old,self.store.state);self.assertEqual(registry,self.rt.combat.state)
            self.rt.accepted([build_cast_visual_probe(17121901,ACTOR,70,routine=0x101)])
            self.assertEqual(self.store.state.powers[1][0],old.powers[1][0]-7)
        self.assertLess(self.rt.combat.state['mobs'][target]['hp'][0],registry['mobs'][target]['hp'][0])
        saved=self.path.read_bytes();self.rt.accepted([build_cast_visual_probe(17121901,ACTOR,70,routine=0x101)]);self.assertEqual(saved,self.path.read_bytes())
    def test_original_five_field_local_composition_does_not_scale_defenses(self):
        x=npcs.compose(10104901,130,'AT_HIGH');b=npcs.templates().row(7,80)['attributes']
        self.assertEqual(x['hp'],6477*23);self.assertEqual(x['attributes']['nWAIGONG_ATK_MIN'],389*2)
        self.assertEqual(x['attributes']['nWAIGONG_DEF'],b['nWAIGONG_DEF']);self.assertFalse(x['official_formula_recovered'])
        for nid in npcs._npcs():
            d=npcs.compose(nid,130,'AT_HIGH');self.assertGreater(d['hp'],0);self.assertEqual(d['attributes']['nTmplID'],0)
    def test_native_member_check_reports_one_actual_actor_and_does_not_charge(self):
        old=self.path.read_bytes();out=self.rt.handle_request(0x5161,request(0x5161,struct.pack('>BBBQ',0,3,0,SERVICE)))
        self.assertEqual(int.from_bytes(out[0][4:8],'big'),0x5162);self.assertEqual(struct.unpack('>iiQ4B',out[0][12:]),(0,1,ACTOR,1,0,1,1))
        self.assertEqual(old,self.path.read_bytes())
    def test_start_io_error_no_partial_debit_and_same_request_retries(self):
        self.raw=request(0x515f,struct.pack('>BBBQB',0,3,0,SERVICE,1));self.rt.handle_request(0x515f,self.raw)
        self.terrain.complete();old=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):self.rt.poll_replies()
        self.assertEqual(self.path.read_bytes(),old);self.assertFalse(self.rt.state['arrest']['active'])
        self.start_arrest();self.assertEqual(self.rt.state['arrest']['daily_used'],1)
    def test_reconstructed_publisher_manifest_is_own_original_point(self):
        from identity_contract_services import merge_world_catalog
        worlds=merge_world_catalog({});m,f=worlds[10001]
        rows=[r for r in m['npcs']if r['template_id']==20104718];self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['bound_designer']['status'],'exact_original_path_hash_match')
        self.assertEqual(f['npcs']['20104718']['unconditional_roots'],[2010471800])
        self.assertTrue(m['definitions']['20104718']['native_verified'])
        self.assertEqual(m['definitions']['20104718']['native_verification']['method'],'ReadProcessMemory')
        self.assertTrue(any(r['template_id']==1000015 for r in worlds[10012][0]['npcs']))
    def test_scene_instance_death_disconnect_cancel_without_rewards_or_refill(self):
        for mode in('scene','instance','death','disconnect'):
            if self.rt.state['arrest']['active']:self.rt.close()
            self.c.npcs.scene='owned-scene';self.c.instance_id=0
            p=copy.deepcopy(self.store.state);p.powers[0]=(self.profile['fight'][0],)*2;self.store._commit(p)
            self.start_arrest();before=self.store.state.identity['vitality']['current']
            if mode=='scene':self.c.npcs.scene='new-scene'
            elif mode=='instance':self.c.instance_id=3
            elif mode=='death':
                p=copy.deepcopy(self.store.state);p.powers[0]=(0,self.profile['fight'][0]);self.store._commit(p)
            if mode=='disconnect':self.rt.close()
            else:self.rt.poll_replies()
            self.assertFalse(self.rt.state['arrest']['active']);self.assertEqual(self.store.state.identity['vitality']['current'],before)
            self.assertFalse(any(i.template_id==1000049 for i in self.store.state.items))
    def start_escort(self,publisher=1000013,flag=10301007,*,multiple=1):
        self.choose(8);self.c.travel.location['map_id']=10012;self.c.npcs.template=publisher
        p=copy.deepcopy(self.store.state);p.items=[NormalItem(flag,1234,multiple+1,0,flags=1)];self.store._commit(p)
        self.eraw=request(0x48fa,struct.pack('>QiiBB',SERVICE,90115,1,multiple,0))
        self.rt.handle_request(0x48fa,self.eraw)
        while self.rt.pending:self.terrain.complete();self.rt.poll_replies()
    def test_member_escort_triple_and_cash_coupon_settlement_are_frozen_once(self):
        from native_purchase_store import Offer
        from identity_member_benefits import state as member_state
        proposed=copy.deepcopy(self.store.state);proposed.wallets['points']=200000;self.store._commit(proposed)
        self.store.purchase(Offer('member.actual-spend',1002371,1,'points',200000,flags=1),1,'member-spend')
        with patch.object(self.host.rng,'randrange',return_value=9):self.start_escort(multiple=3)
        active=self.rt.state['escort']['active'];self.assertTrue(active['is_cash']);self.assertEqual(active['cash_coupons_reward'],30)
        self.assertEqual(self.store.state.identity['vitality']['current'],62800);self.assertEqual(self.store.state.items[0].count,1)
        sync=self.rt._escort_sync(active,escorts().route(active['route_key']))
        self.assertEqual(struct.unpack_from('>Biqi',sync,52),(1,1,30,3))
        route=escorts().route(active['route_key']);before=self.store.state.wallets.get('bound_silver',0)
        failed=False
        while self.rt.state['escort']['active']:
            self.terrain.pos=(*self.rt.escort_visual['physical'],0);self.clock.now+=1
            if self.rt.state['escort']['active']['index']==len(route['points'])-1 and not failed:
                before_failure=self.path.read_bytes();old=copy.deepcopy(self.store.state)
                try:
                    with patch('native_purchase_store.os.replace',side_effect=OSError('cash save failed')):self.rt.poll_replies()
                except OSError:
                    failed=True;self.assertEqual(self.store.state,old);self.assertEqual(self.path.read_bytes(),before_failure)
                continue
            packets=self.rt.poll_replies()
            if not self.rt.state['escort']['active']:
                from cash_dart_protocol import balance
                self.assertIn(balance(30),packets)
        self.assertTrue(failed)
        self.assertEqual(self.store.state.wallets['bound_silver']-before,90000)
        self.assertEqual(self.store.state.weekly_calendar['statistics'],{'4276':1,'4177':1,'4294':90000})
        self.assertEqual(member_state(self.store.state.identity)['cash_coupons'],30)
        saved=self.path.read_bytes();reply=self.rt.handle_request(0x48fa,self.eraw)
        self.assertEqual(saved,self.path.read_bytes());self.assertNotIn(0x490a,[int.from_bytes(packet[4:8],'big')for packet in reply])
        loaded=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock)
        self.assertEqual(member_state(loaded.state.identity)['cash_coupons'],30)
    def test_cash_participation_option_requires_member_and_valid_publisher(self):
        from native_purchase_store import Offer
        from cash_dart_protocol import OPTION,option_result
        self.choose(8);self.c.travel.location['map_id']=10012;self.c.npcs.template=1000013
        def select(enabled,npc=SERVICE):return self.rt.handle_request(OPTION,request(OPTION,struct.pack('>BQii',enabled,npc,90115,1)))
        before=self.path.read_bytes();self.assertEqual(select(1)[0],option_result(ACTOR,0,-120008));self.assertEqual(self.path.read_bytes(),before)
        proposed=copy.deepcopy(self.store.state);proposed.wallets['points']=200000;self.store._commit(proposed)
        self.store.purchase(Offer('member.actual-spend',1002371,1,'points',200000,flags=1),1,'member-spend')
        before=self.path.read_bytes();self.assertEqual(select(0),[option_result(ACTOR,0)]);self.assertEqual(self.path.read_bytes(),before)
        with patch.object(self.host.rng,'randrange',return_value=9):self.start_escort(multiple=3)
        self.assertFalse(self.rt.state['escort']['active']['is_cash'])
        self.assertEqual(select(1)[0],option_result(ACTOR,0,-120008))
    def test_escort_full_original_numbered_route_and_exact_once_bound_reward(self):
        self.start_escort();e=self.rt.state['escort']['active'];self.assertTrue(e)
        self.assertEqual(self.store.state.items[0].count,1);self.assertEqual(self.store.state.identity['vitality']['current'],63600)
        route=escorts().route(e['route_key']);before=self.store.state.wallets.get('bound_silver',0)
        packets=[]
        for index,row in enumerate(route['points']):
            # The test follows the actual simulated cart, never sends finish.
            for step in range(500):
                if not self.rt.state['escort']['active']or self.rt.state['escort']['active']['index']>index:break
                self.terrain.pos=(*self.rt.escort_visual['physical'],0);self.clock.now+=1;packets=self.rt.poll_replies()
            else:self.fail('cart did not reach original point')
        self.assertFalse(self.rt.state['escort']['active']);self.assertEqual(self.store.state.wallets['bound_silver']-before,30000)
        self.assertEqual(self.store.state.weekly_calendar['statistics'],{'4276':1,'4177':1,'4294':30000})
        counters=[struct.unpack('>IiI',p[12:])for p in packets if int.from_bytes(p[4:8],'big')==0x1d6c]
        self.assertIn((4177,0,1),counters);self.assertIn((4176,0,0),counters);self.assertIn((4178,0,0),counters)
        self.assertEqual(self.store.state.identity['activities']['practice']['rows'][2]['practice_value'],800)
        saved=self.path.read_bytes();self.rt.handle_request(0x48fa,self.eraw);self.rt.poll_replies();self.assertEqual(saved,self.path.read_bytes())
        self.c.calendar.weekly.handle_request(0x2012,request(0x2012,struct.pack('>i',20181)))
        self.assertEqual(self.store.state.weekly_calendar['claimed'],[20181])
        self.assertEqual(self.store.state.weekly_calendar['experience'],30)
        packets=self.c.calendar.weekly.handle_request(0x2012,request(0x2012,struct.pack('>i',20811)))
        self.assertEqual(self.store.state.weekly_calendar['claimed'],[20181,20811])
        self.assertEqual(self.store.state.weekly_calendar['experience'],110)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id==2460056 and i.flags&1),1)
        saved=self.path.read_bytes();self.c.calendar.weekly.handle_request(0x2012,request(0x2012,struct.pack('>i',20811)));self.assertEqual(saved,self.path.read_bytes())
        loaded=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock);self.assertEqual(loaded.state,self.store.state)
    def test_escort_wrong_publisher_no_free_daily_variant_no_material_no_fee(self):
        self.choose(8);self.c.travel.location['map_id']=10012;self.c.npcs.template=1000013;self.c.npcs.allowed=False
        before=self.path.read_bytes();raw=request(0x48fa,struct.pack('>QiiBB',SERVICE,90115,1,1,0))
        self.rt.handle_request(0x48fa,raw);self.assertEqual(before,self.path.read_bytes());self.assertIsNone(self.rt.pending)
        self.c.npcs.allowed=True;self.rt.handle_request(0x48fa,raw)
        while self.rt.pending:self.terrain.complete();self.rt.poll_replies()
        self.assertEqual(before,self.path.read_bytes());self.assertFalse(self.rt.state['escort']['active'])
    def test_escort_no_follow_no_advance_and_stop_continue_session_bound(self):
        self.start_escort();e=self.rt.state['escort']['active'];self.clock.now+=100;old=self.rt.state
        self.rt.poll_replies();self.assertEqual(old,self.rt.state)
        self.rt.handle_request(0x48fd,request(0x48fd,struct.pack('>Q',e['session_id'])))
        self.terrain.pos=(*self.rt.escort_visual['physical'],0);self.clock.now+=10;self.rt.poll_replies()
        self.assertEqual(self.rt.state['escort']['active']['index'],0)
        self.rt.handle_request(0x48fe,request(0x48fe,struct.pack('>Q',e['session_id']+1)));self.assertTrue(self.rt.state['escort']['active']['stopped'])
        self.rt.handle_request(0x48fe,request(0x48fe,struct.pack('>Q',e['session_id'])));self.assertFalse(self.rt.state['escort']['active']['stopped'])
    def test_actual_current_high_publisher_entire_road_finish_io_retry_once(self):
        self.start_escort(1000015,10301022);e=self.rt.state['escort']['active'];self.assertEqual(e['reward_bound_silver'],87500)
        self.assertEqual(self.rt._escort_plan['cart']['id'],20104597);self.assertEqual(self.rt._escort_plan['wagon']['id'],20104596)
        route=escorts().route(e['route_key']);before=self.store.state.wallets.get('bound_silver',0)
        failed=False
        while self.rt.state['escort']['active']:
            self.terrain.pos=(*self.rt.escort_visual['physical'],0);self.clock.now+=1
            if self.rt.state['escort']['active']['index']==len(route['points'])-1 and not failed:
                # Run genuine final leg under injected durable-write failure.
                raw=self.path.read_bytes();old=copy.deepcopy(self.store.state)
                try:
                    with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):self.rt.poll_replies()
                except OSError:
                    failed=True;self.assertEqual(old,self.store.state);self.assertEqual(raw,self.path.read_bytes())
                continue
            self.rt.poll_replies()
        self.assertTrue(failed);self.assertEqual(self.store.state.wallets['bound_silver']-before,87500)
        self.assertEqual(self.store.state.weekly_calendar['statistics'],{'4294':87500})
        self.assertEqual(self.store.state.items[0].count,1);self.assertEqual(self.store.state.identity['vitality']['current'],64000)
        saved=self.path.read_bytes();self.rt.poll_replies();self.assertEqual(saved,self.path.read_bytes())
    def test_safe_escort_finish_disk_failure_retries_weekly_reward_once(self):
        from types import SimpleNamespace
        self.host.tx.team=SimpleNamespace(tongxin_partner_distance=lambda:999)
        self.start_escort();route=self.rt._escort_plan['route'];failed=False
        while self.rt.state['escort']['active']:
            self.terrain.pos=(*self.rt.escort_visual['physical'],0);self.clock.now+=1
            if self.rt.state['escort']['active']['index']==len(route['points'])-1 and not failed:
                raw=self.path.read_bytes();old=copy.deepcopy(self.store.state)
                try:
                    with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):self.rt.poll_replies()
                except OSError:
                    failed=True;self.assertEqual(old,self.store.state);self.assertEqual(raw,self.path.read_bytes())
                continue
            self.rt.poll_replies()
        self.assertTrue(failed)
        self.assertEqual(self.store.state.weekly_calendar['statistics'],{'4276':1,'4177':1,'4294':30000})
        self.assertNotIn('6613',self.store.state.achievements['counters'])
        saved=self.path.read_bytes();self.rt.poll_replies();self.assertEqual(saved,self.path.read_bytes())
    def test_old_flow_cannot_be_retargeted_after_station_registry_reset(self):
        self.start_arrest();self.enter();self.kill_current();oldflow=1000;self.enter()
        target=next(iter(self.rt.combat.visible));old=copy.deepcopy(self.store.state)
        self.assertEqual(self.rt.preflight(0x172,cast(17121901,oldflow,target)),[])
        self.assertEqual(old,self.store.state)
    def test_new_component_cancels_stale_process_activity_without_rewards(self):
        self.start_arrest();before=self.store.state.identity['vitality']['current']
        again=Contracts(self.host,terrain=self.terrain,monotonic=self.clock);again.poll_replies()
        self.assertFalse(again.state['arrest']['active']);self.assertEqual(self.store.state.identity['vitality']['current'],before)
        self.assertFalse(self.store.state.items)

if __name__=='__main__':unittest.main()
