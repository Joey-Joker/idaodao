"""Real public preflight->Skills->owned phases, isolated Store and mobs."""
from pathlib import Path
import copy,struct,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.world_mobs import test_world_mob_runtime as fixture
from native_gameplay import Skills
from native_item_effects import ItemEffects
from native_movement_state import MovementState
from native_entry_world import authority

class WorldEntryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.RuntimeTests.setUpClass()
    def setUp(self):
        self.f=fixture.RuntimeTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.w=self.f.rt;self.c=self.f.c;self.f.spawn();self.events=self.f.events
        powers={i:(v,v)for i,v in enumerate(self.c.profile['powers'])if v>0 or i in(0,1,4)}
        powers.update(self.f.store.state.powers);powers[4]=(500,1000)
        self.effect=ItemEffects(fixture.ACTOR,powers,clock=self.f.clock)
        self.c.active[1].bag.effect_handler=self.effect
        s=Skills(CORE/'player_speed_candidate.dat',lambda e,**kw:self.events.append((e,kw)),
            profile=self.c.profile,actor=fixture.ACTOR,clock=self.f.clock,
            movement=MovementState(fixture.ACTOR,self.f.terrain.pos))
        s.skillbar.root=Path(self.f.tmp.name);s.skillbar.path=Path(self.f.tmp.name)/'qa.skillbar.json'
        s.bind_power_effect(self.effect);self.c.active[0]=s;self.skills=s
        s.entry_skills.bind_authority(lambda action,proposal:authority(self.w,action,proposal))
    def route(self,sid,flow):
        raw=fixture.request(sid,flow,self.f.target());pre=self.w.preflight(0x172,raw)
        return pre if pre is not None else self.w.accepted(self.skills.handle_request(0x172,raw)or[])
    def drain(self,seconds=10):
        packets=[]
        for _ in range(int(seconds*10)):
            self.f.clock.now+=.1;packets.extend(self.w.accepted(self.skills.poll_replies()))
        return packets
    def test_real_normal_entry_has_one_child_hit_and_no_parent_aggregate(self):
        self.route(17102001,71);packets=self.drain()
        hits=[v for e,v in self.events if e=='world_mob_hit']
        self.assertTrue(hits,self.skills.entry_skills.last_result)
        self.assertTrue(all(h['resolved']!=17102001 for h in hits))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x15f for p in packets))
        before=copy.deepcopy(self.w.state);self.assertEqual(self.route(17102001,71),[])
        self.assertEqual(self.w.state,before)
    def test_finished_public_hit_replay_without_position_keeps_followup(self):
        from static.combat.test_basic_attack_real_routes import positive_feedback

        e=self.skills.entry_skills
        target=self.f.target();mob=self.w.state['mobs'][target]
        mob['hp']=self.w.entries[mob['point_id']]['hp']=(700000,700000)
        mob['original_definition']=copy.deepcopy(mob['original_definition'])
        mob['original_definition']['attributes']['nMAX_HP']=700000
        self.route(17102001,76)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.f.clock.now=e.pending['next_at']+.00001
        raw,=e.poll()
        phase=e.authorize(raw)
        (_,hit),=positive_feedback(self.w.accepted([raw]))
        hp=self.w.state['mobs'][target]['hp'][0]
        self.assertEqual((hit['actor'],hit['amount'],hit['hp']),(target,700000-hp,hp))

        pending=e.pending
        self.f.terrain.have_sample=False
        self.assertEqual(self.w.accepted([raw]),[])
        self.assertIsNotNone(e.pending,'finished hit replay cancelled the follow-up')
        self.assertIs(e.pending,pending)
        self.assertIs(e.authorize(raw),phase)
        self.assertEqual(self.w.state['mobs'][target]['hp'][0],hp)

        self.f.terrain.have_sample=True
        followup=positive_feedback(self.drain(seconds=2))
        self.assertTrue(followup)
        self.assertTrue(all(hit['actor']==target for _,hit in followup))
        self.assertEqual(hp-self.w.state['mobs'][target]['hp'][0],
                         sum(hit['amount'] for _,hit in followup))
    def test_wudu_basic_steps_keep_order_during_fresh_small_motion(self):
        self.c.npcs.scene='1'*32
        self.f.spawn()
        self.c.profile['_description_semantics_enabled']=True
        self.skills.entry_skills.profile['_description_semantics_enabled']=True
        e=self.skills.entry_skills
        for mob in self.w.state['mobs'].values():
            mob['hp']=self.w.entries[mob['point_id']]['hp']=(700000,700000)
            mob['original_definition']=copy.deepcopy(mob['original_definition'])
            mob['original_definition']['attributes']['nMAX_HP']=700000
        original_sample=self.f.terrain.player_sample
        offset=0
        def moving_sample(*args):
            nonlocal offset
            result=original_sample(*args)
            offset=(offset+3)%24
            x,y,z=result['physical_position']
            return dict(result,physical_position=[x+offset,y,z],
                        position=[result['position'][0]+offset,*result['position'][1:]])
        self.f.terrain.player_sample=moving_sample
        for flow,skill in enumerate((17100101,17100201,17100301),1):
            with self.w.basic_attack_pose():self.route(17100001,flow)
            self.assertTrue(e.last_result['accepted'],e.last_result)
            self.f.clock.now+=.04
            self.w.accepted(e.poll())
            self.assertTrue(any(k=='career_world_entry_phase_committed' and v['skill']==skill
                                and v['flow']==flow and v['reason'] is None for k,v in self.events),
                            self.events[-8:])
        self.assertTrue(any(k=='world_mob_hit' for k,_ in self.events))
    def test_wudu_stationary_untargeted_basic_commits_and_replies(self):
        self.c.npcs.scene='2'*32
        self.f.spawn()
        self.c.profile['_description_semantics_enabled']=True
        self.skills.entry_skills.profile['_description_semantics_enabled']=True
        e=self.skills.entry_skills
        raw=fixture.request(17100001,7,0)
        self.assertIsNone(self.w.preflight(0x172,raw))
        with patch.object(self.f.store,'_commit',side_effect=OSError('unexpected empty-cast save')):
            with self.w.basic_attack_pose():self.skills.handle_request(0x172,raw)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        due=e.poll()
        with patch.object(self.f.store,'_commit',side_effect=OSError('unexpected empty-phase save')):
            packets=self.w.accepted(due)
        self.assertTrue(any(p[4:8]==b'\x00\x00\x01\x5f' and int.from_bytes(p[12:16],'big')==17100101 for p in packets))
    def test_wudu_untargeted_basic_replies_with_active_pursuit_speed(self):
        from native_jump_cleanup import START, BUFF, GROUP, STATUS_KEY
        from native_roles import Roles
        self.c.npcs.scene='3'*32
        self.f.spawn()
        e=self.skills.entry_skills
        e.profile['_description_semantics_enabled']=True
        e.update_profile(e.profile)
        self.c.role=dict(actor_id=e.actor)
        self.c.roles=Roles(CORE/'player_speed_candidate.dat',Path(self.f.tmp.name)/'roles.json',
                           e.emit,lambda *a:None,lambda *a:True,lambda *a:[])
        e.scope=(e.actor,self.w.map_id,self.w.scene,0)
        e.state=e.fresh_state(e.scope)
        e.state['status'][STATUS_KEY]=dict(source_skill=START,scope=e.scope,serial=1)
        e.state['buffs'][str(e.actor)]={str(BUFF):dict(id=BUFF,group=GROUP,source=e.actor,
            native=True,serial=1,until=e.clock()+5)}
        raw=fixture.request(17100001,8,0)
        self.assertIsNone(self.w.preflight(0x172,raw))
        with self.w.basic_attack_pose():self.skills.handle_request(0x172,raw)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        packets=self.w.accepted(e.poll())
        self.assertTrue(any(p[4:8]==b'\x00\x00\x01\x5f' and int.from_bytes(p[12:16],'big')==17100101 for p in packets))
        self.assertTrue(any(k=='career_description_cast_committed' and v['flow']==8 for k,v in self.events))
        self.assertTrue(any(k=='career_speed_committed' for k,_ in self.events))
        self.assertFalse([v for k,v in self.events if k=='career_description_phase_exception'])
    def test_foreign_service_or_missing_fresh_sample_never_charges_or_hits(self):
        raw=fixture.request(17102001,72,fixture.SERVICE)
        self.w.preflight(0x172,raw);old=self.f.store.path.read_bytes()
        self.assertTrue(self.skills.handle_request(0x172,raw))
        self.assertFalse(self.skills.entry_skills.last_result['accepted'])
        self.assertEqual(self.f.store.path.read_bytes(),old)
        self.f.terrain.have_sample=False
        self.route(17102001,73);self.assertFalse(self.skills.entry_skills.last_result['accepted'])
        self.assertEqual(self.f.store.path.read_bytes(),old)
    def test_scope_change_cancels_issued_child_without_mutation(self):
        self.route(17102001,74);before=copy.deepcopy(self.w.state)
        self.f.clock.now+=.01;packet=self.skills.entry_skills.poll()[0]
        self.c.scene_ready=False
        self.assertEqual(self.w.accepted([packet]),[packet])
        self.assertEqual(self.w.state,before)
        self.c.scene_ready=True;self.c.npcs.scene='different-scene'
        self.assertEqual(self.w.accepted([packet]),[packet]);self.assertEqual(self.w.state,before)
    def test_durable_cost_failure_does_not_accept_or_mutate_custom_state(self):
        # A test-only positiveMP operand exercises the actual Store boundary.
        sid=17102001;row=next(r for r in self.c.profile['resources']['rows']if r['id']==sid);row['costMP']=3
        before=self.f.store.path.read_bytes();powers=copy.deepcopy(self.effect.powers)
        with patch.object(self.f.store,'_commit',side_effect=OSError('temporary disk failure')):
            self.route(sid,75)
        self.assertFalse(self.skills.entry_skills.last_result['accepted'])
        self.assertEqual(self.effect.powers,powers);self.assertEqual(self.f.store.path.read_bytes(),before)
        self.assertFalse(self.w.casts[(sid,75)]['charged']);self.assertIsNone(self.skills.entry_skills.pending)

if __name__=='__main__':unittest.main()
