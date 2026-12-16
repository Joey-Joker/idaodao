"""Real Coordinator -> Skills -> identity Contracts, temporary Store only.

Role files use the temporary fixture directory. Typed172, original contract
NPCs, Skills, permanent Dungeon authority and owned feedback are genuine.
The helper is also checked before the production two-hook integration lands.
No process/UI operations or user's character files are used.
"""
import copy,sys,threading,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.identity import test_native_identity_contracts as fixture
from native_gameplay import Skills
from native_roles import Roles
from native_item_effects import ItemEffects
from native_movement_state import MovementState
from native_dungeon_runtime import DungeonRuntime
from native_world_mob_runtime import WorldMobRuntime
from native_entry_owned_authority import owned_entry_request,dispatch_owned_entry_authority,OwnedEntryRejected,NOT_OWNED
from career_session import create_career_handlers

class OwnedEntryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.ContractRuntimeTests.setUpClass()
    def setUp(self):
        f=self.f=fixture.ContractRuntimeTests();self.addCleanup(f.doCleanups);f.setUp()
        f.c.npcs.scene='e'*32
        f.start_arrest();f.enter();self.owner=f.rt;self.w=f.rt.combat
        self.target=next(iter(self.w.visible));mob=self.w.state['mobs'][self.target]
        # Explicit mocked native position near the actual original spawned NPC.
        f.terrain.pos=(mob['physical_position'][0]-100,*mob['physical_position'][1:])
        def temporary_roles(candidate,_store,*args,**kwargs):
            return Roles(candidate,Path(f.tmp.name)/'roles.json',*args,**kwargs)
        with patch('career_session.Roles',side_effect=temporary_roles):
            self.c=create_career_handlers(CORE/'player_speed_candidate.dat',self.emit,terrain=f.terrain)[0]
        self.c.__dict__.update(f.c.__dict__);self.c.skill_facts=None
        self.c.advance_ranking=lambda:None
        from native_activity_calendar import ActivityCalendar
        self.c.calendar=ActivityCalendar(f.tmp.name,fixture.ACTOR,self.emit,weekly=f.c.calendar.weekly)
        from housing_furniture import HousingFurniture,SUMERU_ROOM_MAP
        self.c.housing=HousingFurniture(self.c.active[2],self.c.session_nonce,self.emit,
            is_sumeru=lambda:self.c.travel.location['map_id']==SUMERU_ROOM_MAP)
        f.c=self.c;f.host.c=self.c;f.rt.c=self.c;self.w.c=self.c
        self.c.identity=f.host;f.host.contracts=f.rt
        self.c.role['actor_id']=fixture.ACTOR
        self.c.npcs.map_id=10001;self.c.npcs.clock=f.clock;self.c.npcs.handle_request=lambda *a:None
        from native_achievements import Achievements
        from achievement_entities import ExplorationEntities
        self.c.achievements=Achievements(self.c,self.emit)
        self.c.npcs.achievement_talk=self.c.achievements.observe_talk
        self.c.achievements.entities=ExplorationEntities(self.c,self.emit)
        self.c.travel.handle_request=lambda *a:None
        powers={i:(v,v)for i,v in enumerate(f.profile['powers'])if i in(0,1,4)or v>0};powers.update(f.store.state.powers)
        f.effect=ItemEffects(fixture.ACTOR,powers,clock=f.clock);self.c.active[1].bag.effect_handler=f.effect
        s=self.skills=Skills(CORE/'player_speed_candidate.dat',self.emit,profile=f.profile,actor=fixture.ACTOR,
            clock=f.clock,movement=MovementState(fixture.ACTOR,f.terrain.pos))
        s.skillbar.root=Path(f.tmp.name);s.skillbar.path=Path(f.tmp.name)/'owned.skillbar.json'
        s.bind_power_effect(f.effect);self.c.active[0]=s
        p=copy.deepcopy(f.store.state);p.travel['location']=dict(map_id=10001,x=f.terrain.pos[0],y=f.terrain.pos[1],z=500,layer=0,direction=0)
        f.store._commit(p)
        self.c.world_mobs=WorldMobRuntime(self.c,f.terrain,self.emit,catalog=object(),clock=f.clock)
        self.c.dungeon=DungeonRuntime(self.c,f.terrain,self.emit,clock=f.clock)
        self.permanent=self.skills.entry_skills.authority
    def emit(self,event,**kw):
        if hasattr(self,'f'):self.f.events.append((event,kw))
    def preflight(self,sid=17100001,flow=71,target=None):
        raw=fixture.cast(sid,flow,self.target if target is None else target)
        self.assertIs(self.c.identity.owned_combat(0x172,raw),self.owner)
        self.assertIsNone(self.owner.preflight(0x172,raw));return raw
    def snapshot(self,sid=17100001,flow=71):
        return dispatch_owned_entry_authority(self.c,'snapshot',dict(spell=sid,flow=flow,target=self.target))
    def test_scoped_snapshot_uses_exact_preflight_owner_then_restores(self):
        raw=self.preflight();before=self.f.path.read_bytes()
        self.assertIs(dispatch_owned_entry_authority(self.c,'snapshot',{}),NOT_OWNED)
        with owned_entry_request(self.c,self.owner,raw):
            q=self.snapshot();self.assertEqual(q['scope'],(fixture.ACTOR,10001,'e'*32,0));self.assertEqual(q['target'],self.target)
            self.assertIs(self.skills.entry_skills.authority,self.permanent)
        self.assertFalse(hasattr(self.c,'_entry_request_world'));self.assertEqual(before,self.f.path.read_bytes())
    def test_scope_context_restored_even_exception_nested_or_context_removed(self):
        raw=self.preflight();self.c._entry_request_world=None
        with self.assertRaisesRegex(RuntimeError,'fixture'):
            with owned_entry_request(self.c,self.owner,raw):
                with self.assertRaises(OwnedEntryRejected):
                    with owned_entry_request(self.c,self.owner,raw):pass
                del self.c._entry_request_world
                raise RuntimeError('fixture')
        self.assertIsNone(self.c._entry_request_world)
    def test_unpreflighted_or_changed_request_has_no_owner_authority(self):
        raw=fixture.cast(17100001,72,self.target)
        with self.assertRaises(OwnedEntryRejected):
            with owned_entry_request(self.c,self.owner,raw):pass
        raw=self.preflight()
        altered=fixture.cast(17100001,71,self.target+1)
        with self.assertRaises(OwnedEntryRejected):
            with owned_entry_request(self.c,self.owner,altered):pass
        self.assertFalse(hasattr(self.c,'_entry_request_world'))
    def test_changed_scope_actor_owner_generation_and_private_fail_closed(self):
        raw=self.preflight()
        mutations=[(self.c,'scene_ready',False),(self.c,'instance_id',9),(self.owner,'c',NS()),
            (self.skills,'actor',fixture.ACTOR+1),(self.c,'role',dict(self.c.role,actor_id=fixture.ACTOR+1)),
            (self.c,'role',dict(self.c.role,career=0)),(self.c.npcs,'scene','other-scene'),
            (self.c.travel,'location',dict(map_id=10002))]
        for obj,key,value in mutations:
            with self.subTest(key=key):
                old=getattr(obj,key)
                with owned_entry_request(self.c,self.owner,raw):
                    setattr(obj,key,value)
                    try:
                        with self.assertRaises(OwnedEntryRejected):self.snapshot()
                    finally:setattr(obj,key,old)
        with owned_entry_request(self.c,self.owner,raw):
            mob=self.w.state['mobs'][self.target];mob['generation']+=1
            try:
                with self.assertRaises(OwnedEntryRejected):self.snapshot()
            finally:mob['generation']-=1
        with owned_entry_request(self.c,self.owner,raw):
            travel=self.f.store.state.travel;old=travel.get('instance');travel['instance']={'id':9}
            try:
                with self.assertRaises(OwnedEntryRejected):self.snapshot()
            finally:travel['instance']=old
        with owned_entry_request(self.c,self.owner,raw):
            powers=self.f.store.state.powers;old=powers[0];powers[0]=(0,old[1])
            try:
                with self.assertRaises(OwnedEntryRejected):self.snapshot()
            finally:powers[0]=old
    def test_proposal_foreign_flow_target_spell_and_unsealed_context_fail_closed(self):
        raw=self.preflight()
        with owned_entry_request(self.c,self.owner,raw):
            for change in(dict(flow=999),dict(spell=17102001),dict(target=self.target+1)):
                with self.subTest(change=change),self.assertRaises(OwnedEntryRejected):
                    dispatch_owned_entry_authority(self.c,'snapshot',dict(spell=17100001,flow=71,target=self.target)|change)
        self.c._entry_request_world=NS(combat=self.w)
        with self.assertRaises(OwnedEntryRejected):self.snapshot()
        del self.c._entry_request_world
    def test_lease_rejects_another_thread_and_malformed_owner_without_context_leak(self):
        raw=self.preflight();errors=[]
        def foreign_thread():
            try:self.snapshot()
            except Exception as exc:errors.append(exc)
        with owned_entry_request(self.c,self.owner,raw):
            thread=threading.Thread(target=foreign_thread);thread.start();thread.join()
            self.assertEqual(len(errors),1);self.assertIsInstance(errors[0],OwnedEntryRejected)
            self.assertEqual(self.snapshot()['target'],self.target)
        with self.assertRaises(OwnedEntryRejected):
            with owned_entry_request(NS(active=[]),self.owner,raw):pass
        self.assertFalse(hasattr(self.c,'_entry_request_world'))
    def test_real_coordinator_basic_child_routes_back_to_same_owned_registry(self):
        before=self.w.state['mobs'][self.target]['hp'][0];global_before=copy.deepcopy(self.c.world_mobs.state)
        raw=fixture.cast(17100001,81,self.target)
        packets=self.c.handle_request(0x172,raw)
        self.assertTrue(self.skills.entry_skills.last_result['accepted'],self.skills.entry_skills.last_result)
        self.assertFalse(hasattr(self.c,'_entry_request_world'))
        for _ in range(10):
            if self.w.state['mobs'][self.target]['hp'][0]<before:break
            pending=self.skills.entry_skills.pending
            self.assertIsNotNone(pending)
            self.f.clock.now=max(self.f.clock.now,pending['next_at'])+.00001
            actual=self.skills.poll_replies();owner=self.c.identity.owned_feedback(actual)
            self.assertIs(owner,self.owner)
            packets.extend(self.c.accepted_combat(actual))
        after=self.w.state['mobs'][self.target]['hp'][0]
        self.assertLess(after,before)
        from static.combat.test_basic_attack_real_routes import positive_feedback,decode_visual
        hits=positive_feedback(packets);self.assertEqual(len(hits),1)
        visual,hit=hits[0]
        self.assertEqual(visual['skill'],17100101);self.assertEqual(visual['flow'],81)
        self.assertEqual(hit['actor'],self.target);self.assertEqual(hit['amount'],before-after);self.assertEqual(hit['hp'],after)
        self.assertTrue(all(not d['hits']for p in packets if(d:=decode_visual(p))and d['skill']==17100001))
        self.assertEqual(self.c.world_mobs.state,global_before)
        self.assertIs(self.skills.entry_skills.authority,self.permanent)
        saved=self.f.path.read_bytes()
        self.assertEqual(self.c.handle_request(0x172,raw),[])
        self.assertEqual(saved,self.f.path.read_bytes())
        from native_purchase_store import PurchaseStore
        loaded=PurchaseStore(self.f.path,fixture.ACTOR,self.f.policies,wall_clock=self.f.clock)
        self.assertEqual(loaded.state,self.f.store.state)

if __name__=='__main__':unittest.main()
