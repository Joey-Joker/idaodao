"""Modern4807, genuine shared transactions/skills, temporary role files only."""
import copy,struct,sys,tempfile,unittest,hashlib
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from native_identity import Identity
from native_identity_treasure import Treasure
from native_purchase_store import PurchaseError,PurchaseStore,Offer
from native_mall_catalog import MallCatalog
from native_items import NormalItem,response,build_update
from career_profiles import load_profiles
from skill_protocol import build_cast_visual_probe
from npc_protocol import build_npc_leave
from achievement_catalog import catalog as achievement_catalog
from achievement_progress import Conditions
from native_achievements import handle_completion
from identity_treasure_npcs import definition
from identity_contract_npcs import templates
from static.identity.test_native_identity_contracts import ACTOR,Clock,Terrain,Publishers,cast

def request(count=1,slot=0,flow=1,actor=ACTOR):
    body=struct.pack('>iB',slot,count);return struct.pack('>IIQQI',33,0x4807,flow,actor,0x4807)+body
class Draws:
    def __init__(self,values):self.values=list(values);self.calls=[]
    def randrange(self,stop):
        self.calls.append(stop)
        if not self.values:raise AssertionError('unexpected reward reroll')
        n=self.values.pop(0)
        if not 0<=n<stop:raise AssertionError('fixture draw bounds')
        return n
    def random(self):return .1

class ModernTreasureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.policies=MallCatalog().policies;cls.profile=load_profiles(130)[5]
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'role.json'
        self.clock=Clock();self.terrain=Terrain();self.profile=copy.deepcopy(type(self).profile);self.draws=Draws([0,0])
        self.store=PurchaseStore(self.path,ACTOR,self.policies,initial_powers={0:(self.profile['fight'][0],)*2,1:(10000,10000)},initial_wallets={'points':2000000},wall_clock=self.clock)
        self.effect=NS(powers={});self.mall=NS(actor=ACTOR,store=self.store,_restore=lambda:self.effect.powers.update(self.store.state.powers),
            snapshot=lambda:build_update(self.store.state.items),money=lambda:response(99,bytes(4)))
        self.c=NS(active=[NS(entry_skills=None),NS(bag=NS(effect_handler=self.effect)),self.mall],role=dict(career=5,level=130,model='00000000'),
            session_nonce='treasure-test',scene_ready=True,instance_id=0,travel=NS(location={'map_id':10001}),npcs=Publishers(),profile=self.profile)
        from native_mall import Mall
        from native_membership import Membership
        self.mall.consume=lambda:Mall.consume(self.mall)
        self.store.purchase(Offer('treasure.actual-member-spend',1002371,1,'points',2000000,flags=1),1,'treasure-member')
        self.c.membership=Membership(self.mall,self.c.session_nonce,lambda *a,**k:None,clock=self.clock)
        self.mall.snapshot_packets=lambda:[self.mall.snapshot()]
        self.events=[];self.h=Identity(self.c,lambda e,**k:self.events.append((e,k)),clock=self.clock,rng=self.draws)
        from native_weekly_calendar import WeeklyCalendar
        self.c.calendar=NS(weekly=WeeklyCalendar(self.mall,self.c.role,'e'*32,lambda *a,**k:None,clock=self.clock))
        p=copy.deepcopy(self.store.state);p.identity['core']['identities']=[dict(identity_index=1,identity_id=9,identity_state=2,level=0,consume_exp=0,talents=[])]
        p.items=[NormalItem(2100123,1234,30,0,flags=1)];self.store._commit(p)
        self.rt=Treasure(self.h,terrain=self.terrain,monotonic=self.clock)
    def set_draws(self,*v):self.h.rng=Draws(v);self.rt.combat.rng=self.h.rng
    def complete(self,*,ok=True,physical_z=1000.25):
        self.terrain.complete(ok)
        token,scene,points=self.terrain.calls[-1]
        for p in self.terrain.results[token]['points']:p['physical_z']=physical_z
        return self.rt.poll_replies()
    def count(self,tid):return sum(i.count for i in self.store.state.items if i.template_id==tid)
    def test_modern_bag_use_needs_no_legacy_point_or_learned900403(self):
        # Position100/100 is outside the old source treasure regions. Modern
        #4807 is still valid; no legacy900403 skill is silently granted.
        out=self.rt.handle_request(0x4807,request());self.assertEqual(out[0][12:],bytes(4))
        self.assertEqual(self.count(2100123),29);self.assertEqual(self.count(530023),1)
        self.assertEqual(self.store.state.identity['vitality']['current'],63700)
        self.assertEqual(self.store.state.identity['activities']['practice']['rows'][0]['practice_value'],300)
        self.assertEqual(self.rt.state['daily_count'],1);self.assertEqual(self.rt.state['cursor'],1)
        self.assertEqual(next(i.flags for i in self.store.state.items if i.template_id==530023),1)
        self.assertFalse(self.rt.state['active']);self.assertEqual(self.draws.calls,[100000000,3])
        legacy_state=copy.deepcopy(self.store.state)
        legacy_state.achievements['counters'].pop('269')
        legacy_state.achievements['counters'].pop('21034')
        conditions=Conditions(legacy_state,dict(career=5,level=130))
        requirements=achievement_catalog()['requirements']
        self.assertEqual(conditions.value(requirements['269']),1)
        loaded=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock)
        cold_conditions=Conditions(loaded.state,dict(career=5,level=130))
        self.assertEqual(cold_conditions.value(requirements['21034']),1)
        self.store._commit(legacy_state)
        self.assertNotIn('269',self.store.state.achievements['counters'])
        self.assertNotIn('21034',self.store.state.achievements['counters'])
        inner=struct.pack('>IIQQI',32,0x1d6d,1,ACTOR,0x1d6d)+struct.pack('>I',302)
        packets=handle_completion(self.mall,self.c.role,lambda *args,**kwargs:None,0x1d6d,inner)
        self.assertEqual(int.from_bytes(packets[0][16:20],'big',signed=True),0)
        self.assertIn('302',self.store.state.achievements['completed'])
        saved=self.path.read_bytes()
        replay=handle_completion(self.mall,self.c.role,lambda *args,**kwargs:None,0x1d6d,inner)
        self.assertEqual(int.from_bytes(replay[0][16:20],'big',signed=True),0)
        self.assertEqual(saved,self.path.read_bytes())
        cold=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock)
        self.assertIn('302',cold.state.achievements['completed'])
    def test_same_original_treasure_branch_advances_consecutive_achievement(self):
        from native_achievements import initial_packets

        self.set_draws(*(value for _ in range(10) for value in (0, 0)))
        out=self.rt.handle_request(0x4807,request(10))
        self.assertEqual(out[0][12:16],bytes(4))
        records=self.rt.state['completed'].values()
        outcomes=[outcome for record in records for outcome in record['outcomes']]
        self.assertEqual(len(outcomes),10)
        self.assertEqual(len({(row['selected_branch']['type'],row['selected_branch']['id']) for row in outcomes}),1)
        requirement=achievement_catalog()['requirements']['270']
        role=dict(career=5,level=130)
        conditions=Conditions(self.store.state,role)
        self.assertEqual(conditions.value(requirement),10)
        self.assertTrue(conditions.eligible(achievement_catalog()['definitions']['303'],self.clock.now))
        self.assertTrue(conditions.eligible(achievement_catalog()['definitions']['2219'],self.clock.now))
        initial=initial_packets(self.store.state,role,now=self.clock.now)
        state_packet=next(packet for packet in initial if int.from_bytes(packet[4:8],'big')==0x1d6b)
        self.assertIn(struct.pack('>IiI',270,0,10),state_packet)
        self.assertTrue(any(int.from_bytes(packet[4:8],'big')==0x1d79
                            and 270 in struct.unpack_from(f'>{struct.unpack_from(">i",packet,12)[0]}I',packet,16)
                            for packet in initial))

        self.mall.snapshot_packets=lambda *_:[]
        self.mall.money=lambda:[]
        inner=struct.pack('>IIQQI',32,0x1d6d,1,ACTOR,0x1d6d)+struct.pack('>I',2219)
        packets=handle_completion(self.mall,self.c.role,lambda *args,**kwargs:None,0x1d6d,inner)
        self.assertEqual(int.from_bytes(packets[0][16:20],'big',signed=True),0)
        self.assertIn('2219',self.store.state.achievements['completed'])
        cold=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock)
        self.assertEqual(Conditions(cold.state,role).value(requirement),10)
        self.assertIn('2219',cold.state.achievements['completed'])
    def test_success_replay_and_reload_do_not_grant_or_charge_twice(self):
        raw=request();self.rt.handle_request(0x4807,raw);saved=self.path.read_bytes()
        self.rt.handle_request(0x4807,raw);self.assertEqual(saved,self.path.read_bytes())
        loaded=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock);self.assertEqual(loaded.state,self.store.state)
    def test_fee_io_failure_keeps_both_tickets_then_new_flow_and_smaller_count_reuse(self):
        self.set_draws(0,0,1,1);commit=self.store._commit;calls=[]
        def fail_fee(proposed):
            calls.append(1)
            if len(calls)==2:raise OSError('fee disk failed after ticket freeze')
            return commit(proposed)
        with patch.object(self.store,'_commit',side_effect=fail_fee):
            with self.assertRaises(OSError):self.rt.handle_request(0x4807,request(2))
        frozen=copy.deepcopy(self.rt.state['tickets']);self.assertEqual(len(frozen),2)
        self.assertEqual(self.count(2100123),30);self.assertEqual(self.store.state.identity['vitality']['current'],64000)
        self.assertEqual(self.rt.state['cursor'],0);self.assertFalse(self.rt.state['completed'])
        self.rt.handle_request(0x4807,request(1,flow=2));self.assertEqual(self.count(530023),1)
        self.assertEqual(self.rt.state['tickets']['1'],frozen['1'])
        self.rt.handle_request(0x4807,request(1,flow=3));self.assertEqual(self.count(530013),1)
        self.assertEqual(self.h.rng.calls,[100000000,3]*2);self.assertEqual(self.count(2100123),28)
    def test_batch_mixed_original_npc_and_drop_preserves_six_branches_and_cost_once(self):
        self.set_draws(0,2,50_000_000,0);self.assertEqual(self.rt.handle_request(0x4807,request(2)),[])
        self.assertEqual(self.count(2100123),30);self.assertEqual(self.rt.state['daily_count'],0)
        out=self.complete();self.assertEqual(self.count(2100123),28);self.assertEqual(self.count(530003),1)
        self.assertEqual(len(self.rt.combat.visible),1);self.assertEqual(self.store.state.identity['vitality']['current'],63400)
        record=next(iter(self.rt.state['completed'].values()));self.assertEqual([r['kind']for r in record['outcomes']],['local-material','original-NPC'])
        event=next(k for e,k in self.events if e=='identity_treasure_committed')
        self.assertEqual([r['weight']for r in event['original_branches']],[49890000,30000000,20000000,100000,10000,0])
        self.assertFalse(event['original_drop_restored']);self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x58d for p in out))
    def test_npc_branches_real_damage_and_death_receipts_never_turn_into_items(self):
        self.set_draws(50_000_000,0,80_000_000,2);raw=request(2);self.rt.handle_request(0x4807,raw);self.complete()
        self.assertEqual(len(self.rt.combat.visible),2);self.assertFalse(any(self.count(i)for i in(530023,530013,530003)))
        for i in(2,3,7,8):self.c.profile['fight'][i]=10_000_000
        self.c.profile['fight'][37]=1_000_000
        for flow,target in enumerate(sorted(self.rt.combat.visible),1000):
            rawcast=cast(17121901,flow,target);self.assertTrue(self.rt.owns_request(0x172,rawcast));self.assertIsNone(self.rt.preflight(0x172,rawcast))
            packet=build_cast_visual_probe(17121901,ACTOR,flow,routine=0x101);self.assertTrue(self.rt.owns_feedback(packet))
            self.rt.accepted([packet]);self.assertFalse(self.rt.combat.state['mobs'][target]['alive']);self.clock.now+=10
        self.rt.poll_replies();self.assertFalse(self.rt.state['active']);record=next(iter(self.rt.state['completed'].values()))
        self.assertEqual(record['status'],'enemies-defeated');self.assertEqual(len(record['deaths']),2)
        self.assertEqual(self.count(2100123),28);self.assertFalse(any(self.count(i)for i in(530023,530013,530003)))
        self.assertEqual(self.store.state.identity['activities']['practice']['rows'][0]['practice_value'],600)
        saved=self.path.read_bytes();self.rt.handle_request(0x4807,raw);self.assertEqual(saved,self.path.read_bytes())
    def test_npc_preflight_failure_costs_zero_and_same_frozen_npc_retry(self):
        self.set_draws(50_000_000,1);self.rt.handle_request(0x4807,request());self.complete(ok=False)
        self.assertEqual(self.count(2100123),30);self.assertEqual(self.rt.state['cursor'],0);self.assertEqual(self.rt.state['tickets']['0']['main_ticket'],50_000_000)
        self.rt.handle_request(0x4807,request(flow=2));self.complete();self.assertEqual(self.count(2100123),29)
        self.assertEqual(next(iter(self.rt.combat.state['mobs'].values()))['template_id'],30103109)
    def test_ground_ready_but_fee_io_failure_has_no_spawn_then_new_flow_reuses_ticket(self):
        self.set_draws(50_000_000,2);self.rt.handle_request(0x4807,request());old=copy.deepcopy(self.store.state);saved=self.path.read_bytes()
        self.terrain.complete()
        with patch('native_purchase_store.os.replace',side_effect=OSError('fee save unavailable')):
            with self.assertRaises(OSError):self.rt.poll_replies()
        self.assertEqual(old,self.store.state);self.assertEqual(saved,self.path.read_bytes());self.assertFalse(self.rt.combat.visible)
        self.rt.handle_request(0x4807,request(flow=2));self.complete();self.assertEqual(self.count(2100123),29)
        self.assertEqual(next(iter(self.rt.combat.state['mobs'].values()))['template_id'],30103109)
    def test_npc_hit_io_failure_restores_hp_receipts_and_seven_mp_fixture(self):
        self.set_draws(50_000_000,0);self.rt.handle_request(0x4807,request());self.complete();target=next(iter(self.rt.combat.visible))
        from native_dungeon_damage import skill_metadata
        meta=skill_metadata(17121901,self.c.profile)|{'mp_cost':7};raw=cast(17121901,3000,target)
        packet=build_cast_visual_probe(17121901,ACTOR,3000,routine=0x101)
        with patch('native_world_mob_runtime.skill_metadata',return_value=meta),patch('native_identity_contracts.skill_metadata',return_value=meta):
            self.rt.preflight(0x172,raw);old=copy.deepcopy(self.store.state);registry=copy.deepcopy(self.rt.combat.state)
            with patch('native_purchase_store.os.replace',side_effect=OSError('combat save unavailable')):
                with self.assertRaises(OSError):self.rt.accepted([packet])
            self.assertEqual(old,self.store.state);self.assertEqual(registry,self.rt.combat.state)
            self.rt.accepted([packet]);self.assertEqual(self.store.state.powers[1][0],old.powers[1][0]-7)
            self.assertLess(self.rt.combat.state['mobs'][target]['hp'][0],registry['mobs'][target]['hp'][0])
            saved=self.path.read_bytes();self.rt.accepted([packet]);self.assertEqual(saved,self.path.read_bytes())
    def test_grant_delivery_failure_retains_ticket_but_no_partial_batch_fee(self):
        from native_purchase_store import PurchaseError
        self.set_draws(0,2,1,0)
        with patch.object(self.store,'_deliver',side_effect=PurchaseError('bag full')):
            out=self.rt.handle_request(0x4807,request(2))
        self.assertNotEqual(out[0][12:],bytes(4));self.assertEqual(self.count(2100123),30)
        self.assertEqual(self.store.state.identity['vitality']['current'],64000);self.assertEqual(self.rt.state['cursor'],0)
        self.rt.handle_request(0x4807,request(2,flow=2));self.assertEqual(self.count(530003),1);self.assertEqual(self.count(530023),1)
        self.assertEqual(self.count(2100123),28)
    def test_rare_uses_original_actor130_template_not_arrest80_and_keeps_defense(self):
        self.set_draws(99_900_000,0,99_995_000,1);self.rt.handle_request(0x4807,request(2));self.complete()
        mobs={r['template_id']:r for r in self.rt.combat.state['mobs'].values()};self.assertEqual(set(mobs),{1300171,1300172})
        for nid,tid,coef in((1300171,33,17),(1300172,27,149)):
            d=definition(nid,130);b=templates().row(tid,130)['attributes']
            self.assertEqual(d['hp'],b['nMAX_HP']*coef);self.assertEqual(d['level'],130)
            self.assertEqual(d['attributes']['nWAIGONG_DEF'],b['nWAIGONG_DEF']);self.assertFalse(d['official_formula_recovered'])
            self.assertEqual(mobs[nid]['hp'][1],d['hp'])
    def test_scene_change_while_preflight_no_fee_and_after_spawn_cancel_no_refill(self):
        self.set_draws(50_000_000,0);self.rt.handle_request(0x4807,request());self.c.npcs.scene='other';self.rt.poll_replies()
        self.assertEqual(self.count(2100123),30);self.assertIsNone(self.rt.pending)
        self.rt.handle_request(0x4807,request(flow=2));self.complete();self.assertTrue(self.rt.state['active'])
        self.c.instance_id=9;self.rt.poll_replies();self.assertFalse(self.rt.state['active'])
        self.assertEqual(self.count(2100123),29);self.assertEqual(self.store.state.identity['vitality']['current'],63700)
    def test_real_sample_float_height_accepted_but_moving_away_before_fee_rejects(self):
        self.set_draws(50_000_000,0);self.rt.handle_request(0x4807,request());self.terrain.pos=(5000,5000,1000.25,0)
        self.complete();self.assertFalse(self.rt.state['active']);self.assertEqual(self.count(2100123),30)
    def test_shovel_uid_or_count_changed_during_preflight_rejects_before_charge(self):
        self.set_draws(50_000_000,0);self.rt.handle_request(0x4807,request());p=copy.deepcopy(self.store.state)
        p.items=[NormalItem(2100123,5678,30,0,flags=1)];self.store._commit(p);self.complete()
        self.assertFalse(self.rt.state['active']);self.assertEqual(self.rt.state['cursor'],0)
        self.assertEqual(self.store.state.identity['vitality']['current'],64000);self.assertEqual(self.store.state.items[0].guid,5678)
        self.rt.handle_request(0x4807,request(flow=2));self.complete();self.assertEqual(self.count(2100123),29)
    def test_shovel_binding_changed_during_preflight_is_not_silently_accepted(self):
        from dataclasses import replace
        self.set_draws(50_000_000,0);self.rt.handle_request(0x4807,request());p=copy.deepcopy(self.store.state)
        p.items=[replace(p.items[0],flags=0)];self.store._commit(p);self.complete()
        self.assertFalse(self.rt.state['active']);self.assertEqual(self.rt.state['cursor'],0)
        self.assertEqual(self.count(2100123),30);self.assertEqual(self.store.state.identity['vitality']['current'],64000)
    def test_unrelated_packet_is_preserved_and_unknown_or_friendly_target_not_owned(self):
        self.set_draws(50_000_000,0);self.rt.handle_request(0x4807,request());self.complete()
        self.assertFalse(self.rt.owns_request(0x172,cast(17121901,9,ACTOR)))
        packet=response(99,bytes(4));self.assertEqual(self.rt.accepted([packet]),[packet])
    def test_exact_daily20_and_batch_grants_atomic(self):
        self.set_draws(*([0,0]*20));self.rt.handle_request(0x4807,request(10));self.rt.handle_request(0x4807,request(10,flow=2))
        self.assertEqual(self.count(530023),20);self.assertEqual(self.count(2100123),10);self.assertEqual(self.rt.state['daily_count'],20)
        self.assertEqual(self.store.state.identity['vitality']['current'],58000)
        self.assertEqual(self.store.state.identity['activities']['practice']['rows'][0]['practice_value'],6000)
        old=self.path.read_bytes();out=self.rt.handle_request(0x4807,request(1,flow=3));self.assertNotEqual(out[0][12:],bytes(4));self.assertEqual(old,self.path.read_bytes())
    def test_nonmember_multiple_is_rejected_before_any_ticket_or_fee(self):
        import membership_state
        proposed=copy.deepcopy(self.store.state);proposed.receipts={};proposed.membership=membership_state.initial();self.store._commit(proposed)
        saved=self.path.read_bytes();out=self.rt.handle_request(0x4807,request(2))
        self.assertNotEqual(out[0][12:],bytes(4));self.assertEqual(self.path.read_bytes(),saved)
        self.assertEqual(self.rt.state['tickets'],{});self.assertEqual(self.draws.calls,[])
    def test_wrong_identity_minlevel_actor_badslot_or_zero_count_no_free_result(self):
        old=self.path.read_bytes()
        for raw in(request(0),request(slot=2),request(actor=ACTOR+1)):
            self.rt.handle_request(0x4807,raw);self.assertEqual(old,self.path.read_bytes())
        p=copy.deepcopy(self.store.state);p.identity['core']['identities']=[];self.store._commit(p);old=self.path.read_bytes()
        self.rt.handle_request(0x4807,request());self.assertEqual(old,self.path.read_bytes())
    def test_restart_cancels_paid_npc_and_never_autogrants_drop_material(self):
        self.set_draws(50_000_000,1);self.rt.handle_request(0x4807,request());self.complete()
        loaded=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock);self.assertEqual(loaded.state,self.store.state)
        again=Treasure(self.h,terrain=self.terrain,monotonic=self.clock);again.poll_replies();self.assertFalse(again.state['active'])
        self.assertFalse(any(self.count(i)for i in(530023,530013,530003)));self.assertEqual(self.count(2100123),29)
    def test_expired_or_foreign_height_reply_cannot_authorize_batch(self):
        self.set_draws(50_000_000,0)
        for field,value in(('actor',str(ACTOR+1)),('map_id',10012),('scene','foreign')):
            self.rt.handle_request(0x4807,request(flow=10+len(field)));self.terrain.complete()
            token,_,_=self.terrain.calls[-1];self.terrain.results[token][field]=value;self.rt.poll_replies()
            self.assertFalse(self.rt.state['active']);self.assertEqual(self.count(2100123),30)
        self.rt.handle_request(0x4807,request(flow=22));self.clock.now+=16;self.rt.poll_replies()
        self.assertIsNone(self.rt.pending);self.assertEqual(self.rt.state['cursor'],0);self.assertEqual(self.h.rng.calls,[100000000,3])
    def _temporary_source_guard(self):
        p=Path(self.tmp.name)/'resource.json';p.write_bytes(b'original');stat=p.stat()
        self.rt._sources={p:dict(sha256=hashlib.sha256(b'original').hexdigest(),stat=(stat.st_size,stat.st_mtime_ns))}
        self.rt._source_stats={p:(stat.st_size,stat.st_mtime_ns)};return p
    def test_changed_source_before_fee_rejects_without_losing_frozen_tickets(self):
        source=self._temporary_source_guard();self.set_draws(50_000_000,1);self.rt.handle_request(0x4807,request())
        source.write_bytes(b'changed-resource');self.rt.poll_replies();self.assertEqual(self.count(2100123),30)
        self.assertIsNone(self.rt.pending);self.assertEqual(self.rt.state['cursor'],0)
        source.write_bytes(b'original');self.rt.handle_request(0x4807,request(flow=2));self.complete()
        self.assertEqual(self.count(2100123),29);self.assertEqual(self.h.rng.calls,[100000000,3])
    def test_changed_source_cancels_delayed_combat_before_new_damage(self):
        source=self._temporary_source_guard();self.set_draws(50_000_000,0);self.rt.handle_request(0x4807,request());self.complete()
        target=next(iter(self.rt.combat.visible));raw=cast(17121901,3333,target);self.rt.preflight(0x172,raw)
        source.write_bytes(b'changed-resource')
        self.rt.accepted([build_cast_visual_probe(17121901,ACTOR,3333,routine=0x101)])
        self.assertFalse(self.rt.state['active']);self.assertEqual(self.count(2100123),29)
        record=next(iter(self.rt.state['completed'].values()));self.assertEqual(record['deaths'],{});self.assertEqual(record['status'],'encounter-cancelled')
    def test_contract_and_treasure_navigation_are_exclusive_before_any_fees(self):
        self.h.contracts.pending={'test':'owned navigation'};old=self.path.read_bytes()
        self.rt.handle_request(0x4807,request());self.assertEqual(self.path.read_bytes(),old);self.assertIsNone(self.rt.pending)
        self.h.contracts.pending=None;self.h.treasure=self.rt;self.set_draws(50_000_000,0);self.rt.handle_request(0x4807,request())
        with self.assertRaises(ValueError):self.h.contracts._start_pending(dict(kind='unit',inner=b'unit'),[])
        self.assertEqual(self.count(2100123),30)
    def test_identity_close_old_store_rejects_then_current_owner_cancels_encounter(self):
        self.h.treasure=self.rt;self.set_draws(50_000_000,0);self.rt.handle_request(0x4807,request());self.complete()
        self.assertTrue(self.rt.state['active'])
        old_state=copy.deepcopy(self.store.state);old_saved=self.path.read_bytes()
        current=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock)
        changed=copy.deepcopy(current.state);changed.wallets['points']=7;current._commit(changed)
        current_state=copy.deepcopy(current.state);current_saved=self.path.read_bytes()
        self.assertNotEqual(old_saved,current_saved)

        expected=[build_npc_leave(rid)for rid in self.rt.combat.visible]
        self.assertEqual(self.h.close(),expected)
        self.assertEqual(self.store.state,old_state)
        self.assertEqual(self.path.read_bytes(),current_saved)
        self.assertEqual(current.state,current_state)
        self.assertTrue(current.state.identity['activities']['treasure']['active'])
        self.assertFalse(self.rt.combat.visible)

    def test_identity_close_current_owner_persists_cancellation_and_returns_cleanup(self):
        self.h.treasure=self.rt;self.set_draws(50_000_000,0);self.rt.handle_request(0x4807,request());self.complete()
        visible=set(self.rt.combat.visible);saved=self.path.read_bytes()
        expected=[build_npc_leave(rid)for rid in visible]
        self.assertEqual(self.h.close(),expected)
        self.assertNotEqual(self.path.read_bytes(),saved)
        state=self.store.state.identity['activities']['treasure']
        self.assertFalse(state['active'])
        record=next(reversed(state['completed'].values()))
        self.assertEqual(record['status'],'encounter-cancelled')
        self.assertFalse(self.rt.combat.visible)
        self.assertEqual(PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock).state,self.store.state)

    def test_identity_close_oserror_keeps_encounter_durable_and_retryable(self):
        self.h.treasure=self.rt;self.set_draws(50_000_000,0);self.rt.handle_request(0x4807,request());self.complete()
        before=copy.deepcopy(self.store.state);saved=self.path.read_bytes();visible=set(self.rt.combat.visible)
        with patch.object(self.store,'_commit',side_effect=PurchaseError('unrelated purchase failure')) as commit:
            with self.assertRaisesRegex(PurchaseError,'unrelated purchase failure'):
                self.h.close()
        commit.assert_called_once()
        self.assertEqual(self.store.state,before)
        self.assertEqual(self.path.read_bytes(),saved)
        self.assertTrue(self.rt.state['active'])
        self.assertEqual(self.rt.combat.visible,visible)

        with patch('native_purchase_store.os.replace',side_effect=OSError('treasure close disk failure')) as replace:
            with self.assertRaisesRegex(OSError,'treasure close disk failure'):
                self.h.close()
        replace.assert_called_once()
        self.assertEqual(self.store.state,before)
        self.assertEqual(self.path.read_bytes(),saved)
        self.assertTrue(self.rt.state['active'])
        self.assertEqual(self.rt.combat.visible,visible)

        self.h.close()
        self.assertFalse(self.rt.state['active'])
        self.assertEqual(next(reversed(self.rt.state['completed'].values()))['status'],'encounter-cancelled')
        self.assertEqual(PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock).state,self.store.state)

if __name__=='__main__':unittest.main()
