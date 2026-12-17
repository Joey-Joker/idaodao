"""Fresh supplied facts only; no process access or real scene execution."""
from pathlib import Path
from functools import partial
from types import SimpleNamespace
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_air_fact import project,predicate,POLICY
from native_entry_skills import EntrySkills
from career_profiles import load_profiles


class AirFactTests(unittest.TestCase):
    def setUp(self):
        self.scope=(281475032260659,10001,'a'*32,0)
        self.context=dict(scope=self.scope,target=None)
        self.sample=dict(actor=str(self.scope[0]),map_id=10001,scene=self.scope[2],
            native_air=dict(policy=POLICY,known=True,value=False,flags=0,forced=0,extra=0))
    def test_three_original_fields_and_copy(self):
        for key,value in(('flags',0x40000),('forced',1),('extra',-1)):
            sample=copy.deepcopy(self.sample);sample['native_air'].update({key:value,'value':True})
            ctx=project(self.context,sample)
            self.assertTrue(predicate(ctx,'EventSource',self.scope[0]))
            self.assertNotIn('original_native_is_air',self.context)
    def test_unknown_is_not_false_and_foreign_target_never_uses_source_air(self):
        self.assertIsNone(predicate(project(self.context,{}),'EventSource',self.scope[0]))
        with self.assertRaisesRegex(ValueError,'target Air'):
            predicate(dict(project(self.context,self.sample),target=123),'EventTarget',self.scope[0])
    def test_malformed_or_foreign_sample_rejected(self):
        for update in(dict(actor='12'),dict(map_id=10002),dict(scene='b'*32)):
            with self.assertRaises(ValueError):project(self.context,dict(self.sample,**update))
        self.sample['native_air']['value']=True
        with self.assertRaisesRegex(ValueError,'predicate'):project(self.context,self.sample)
    def test_actual_entry_condition_known_false_overrides_motion_lease(self):
        e=EntrySkills(self.scope[0],load_profiles(130)[5],clock=lambda:100.)
        state=e.fresh_state(self.scope);state['air_until']=200
        state['status']['owned_air_geometry']=True
        ctx=dict(project(self.context,self.sample),native_height=500)
        cells=[dict(operation_name='IsAir',arguments=[dict(value='EventSource',flag=0)])]
        self.assertFalse(e.condition(cells,state,ctx))
        self.assertTrue(e.condition(cells,state,dict(self.context,native_height=500)))


class GroundProofTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.taibai = load_profiles(130)[1]

    def setUp(self):
        from native_skill_facts import SkillFacts
        from npc_terrain import TerrainBridge
        self.now = 100.
        self.scope = (281475032260659, 10001, 'a'*32, 0)
        self.actor, self.map_id, self.scene, _ = self.scope
        active = dict(actor=self.actor, map_id=self.map_id, scene=self.scene, instance=0)
        profile = dict(self.taibai, _description_semantics_enabled=True)
        self.entry = EntrySkills(self.actor, profile, clock=lambda: self.now)
        coordinator = SimpleNamespace(power4_scope=lambda: active, world_mobs=None,
                                      active=[SimpleNamespace(entry_skills=self.entry)], _request_boundary=None)
        self.commands = []
        self.terrain = TerrainBridge(clock=lambda: self.now)
        self.terrain.bind(self.commands.append)
        self.terrain.activate(self.scene, self.actor, self.map_id)
        self.facts = SkillFacts(coordinator, self.terrain, lambda *args, **kw: None, clock=lambda: self.now)
        self.sample(0)

    def sample(self, layer, x=1000):
        self.assertTrue(self.terrain.receive(dict(kind='npc_player_sample', scene=self.scene,
            actor=str(self.actor), map_id=self.map_id, position=[x, 2000, 625, layer],
            physical_position=[x, 2000, 1250], z_factor=2,
            native_air=dict(policy=POLICY, known=True, value=True, flags=0x40000, forced=0, extra=0))))

    def queries(self):
        return [cmd['payload'] for cmd in self.commands if cmd['type'] == 'npc_height_query']

    def answer(self, query, ground):
        return self.terrain.receive(dict(query, kind='npc_height_result', points=[
            dict(point, ok=True, physical_z=ground, wire_z=ground//2, z_factor=2) for point in query['points']]))

    def defer(self):
        from native_taibai_mechanics import FENGLEI
        from static.world_mobs.test_world_mob_runtime import request
        raw = request(FENGLEI, 5170, 0, actor=self.actor, direction=0.)
        self.assertEqual(self.facts.defer_cloud_body(raw), [])
        return raw

    def test_answer_on_previous_floor_cannot_supply_current_height(self):
        self.facts.poll(observe_only=True)
        previous, = self.queries()
        self.sample(1)
        self.assertTrue(self.answer(previous, 1000))
        self.facts.poll(observe_only=True)
        current = self.terrain.player_sample(self.scene, self.actor, self.map_id)
        self.assertIsNone(self.facts.height(self.scope, current))
        self.assertFalse(self.facts.grounded(self.scope, current))

    def test_waiting_cast_queries_height_during_background_cooldown(self):
        self.facts.poll(observe_only=True)
        previous, = self.queries()
        self.assertTrue(self.answer(previous, 1000))
        self.facts.poll(observe_only=True)
        self.assertGreater(self.facts.next_at, self.now)
        self.sample(1)
        self.defer()
        self.facts.poll(observe_only=True)
        self.assertEqual([q['points'][0]['layer'] for q in self.queries()], [0, 1])

    def test_waiting_cast_replaces_query_for_previous_floor(self):
        self.facts.poll(observe_only=True)
        previous, = self.queries()
        self.sample(1)
        raw = self.defer()
        self.assertFalse(self.answer(previous, 1000))
        self.facts.poll(observe_only=True)
        _, current = self.queries()
        self.assertEqual(current['points'][0]['layer'], 1)
        self.assertTrue(self.answer(current, 1100))
        self.facts.poll(observe_only=True)
        sample = self.terrain.player_sample(self.scene, self.actor, self.map_id)
        self.assertEqual(self.facts.height(self.scope, sample), 150)
        resumed = []
        self.facts.resume_cloud_body(lambda mid, packet: resumed.append((mid, packet)))
        self.facts.resume_cloud_body(lambda mid, packet: resumed.append((mid, packet)))
        self.assertEqual(resumed, [(0x172, raw)])

    def test_waiting_cast_reuses_current_query(self):
        self.facts.poll(observe_only=True)
        current, = self.queries()
        self.sample(0, x=1040)
        self.defer()
        self.defer()
        self.facts.poll(observe_only=True)
        self.assertEqual(self.queries(), [current])
        self.assertTrue(self.answer(current, 1000))
        self.facts.poll(observe_only=True)
        self.assertEqual(self.queries(), [current])
        sample = self.terrain.player_sample(self.scene, self.actor, self.map_id)
        self.assertEqual(self.facts.height(self.scope, sample), 250)

    def test_floor_change_replaces_inherited_query_after_input(self):
        self.facts.poll(observe_only=True)
        previous, = self.queries()
        raw = self.defer()
        self.now += .2
        self.sample(1)
        self.facts.poll(observe_only=True)
        self.assertEqual([q['points'][0]['layer'] for q in self.queries()], [0, 1])
        self.assertFalse(self.answer(previous, 1000))
        resumed = []
        self.assertEqual(self.facts.resume_cloud_body(lambda mid, packet: resumed.append((mid, packet))), [])
        self.assertEqual(resumed, [])
        self.assertTrue(self.answer(self.queries()[-1], 1100))
        self.facts.poll(observe_only=True)
        self.facts.resume_cloud_body(lambda mid, packet: resumed.append((mid, packet)))
        self.assertEqual(resumed, [(0x172, raw)])

    def test_movement_after_priority_query_keeps_background_cadence(self):
        self.defer()
        self.facts.poll(observe_only=True)
        previous, = self.queries()
        self.now += .1
        self.sample(0, x=1041)
        self.facts.poll(observe_only=True)
        self.assertFalse(self.answer(previous, 1000))
        self.assertEqual(self.queries(), [previous])

        self.now = 100.6
        self.facts.poll(observe_only=True)
        self.assertEqual([q['points'][0]['x'] for q in self.queries()], [1000, 1041])

    def test_ground_reply_after_probe_deadline_leaves_cast_waiting(self):
        self.defer()
        self.facts.poll(observe_only=True)
        query, = self.queries()
        self.now += 1.05
        self.sample(0)
        self.assertFalse(self.answer(query, 1000))
        self.facts.poll(observe_only=True)
        self.assertIsNone(self.facts.proof)
        self.assertEqual(len(self.queries()), 2)
        self.assertEqual(self.facts.resume_cloud_body(lambda *args: self.fail('超时取高恢复了技能')), [])
        self.assertIsNotNone(self.facts.cloud_body_request)

    def test_ontime_ground_reply_survives_delayed_poll_and_late_duplicate(self):
        raw = self.defer()
        self.facts.poll(observe_only=True)
        query, = self.queries()
        self.assertNotIn('reply_deadline', query)
        self.now += .95
        self.assertTrue(self.answer(query, 1000))

        self.now = 101.15
        self.sample(0)
        self.assertFalse(self.answer(query, 1100))
        self.terrain.request(self.scene, self.actor, self.map_id, [dict(key='other', x=1000, y=2000, layer=0)], 625)
        self.facts.poll(observe_only=True)
        sample = self.terrain.player_sample(self.scene, self.actor, self.map_id)
        self.assertEqual(self.facts.height(self.scope, sample), 250)
        resumed = []
        self.facts.resume_cloud_body(lambda mid, packet: resumed.append((mid, packet)))
        self.assertEqual(resumed, [(0x172, raw)])

    def test_probe_timeout_cancels_unanswered_bridge_ticket(self):
        self.facts.poll(observe_only=True)
        previous, = self.queries()
        self.now += 1.05
        self.sample(0)
        self.facts.poll(observe_only=True)
        self.assertEqual(len(self.queries()), 2)
        self.assertNotIn(previous['request_id'], self.terrain.waiting)
        cancellations = [cmd['payload']['request_ids'] for cmd in self.commands if cmd['type'] == 'npc_height_cancel']
        self.assertEqual(cancellations, [[previous['request_id']]])


class ZhenwuCloudBodyTests(unittest.TestCase):
    def prove_height(self,duel,root,height):
        from native_entry_world import snapshot
        owner=duel.a
        owner.sample=partial(type(owner).sample,owner,height=height,air=True)

        def ground_proof():
            for token,(_,query) in list(owner.terrain.waiting.items()):
                if token not in owner.terrain.results and any(p['key']=='skill-ground-proof'for p in query['points']):
                    points=[dict(p,ok=True,physical_z=3000,wire_z=1500,z_factor=2)for p in query['points']]
                    self.assertTrue(owner.terrain.receive(dict(query,kind='npc_height_result',points=points)))

        for _ in range(16):
            duel.advance(.12);owner.call(ground_proof);duel.flush(2)
            context=owner.call(lambda:snapshot(owner.c.world_mobs,dict(spell=root,flow=0,target=0,observe_only=True)))
            if context.get('original_native_is_air') is True and context['native_height']==height:return
        self.fail(f'原 Air 与地形查询未能确认离地 {height} 厘米')

    def test_duel_weiming_and_daosheng_commit_from_verified_100_cm_low_air(self):
        from static.skill_semantics.test_player_combat_weiming import PlayerWeimingTests
        from static.skill_semantics.player_daosheng_20261117.test_main import PlayerDaoshengTests

        for root, fixture in ((18103001,PlayerWeimingTests),(18105001,PlayerDaoshengTests)):
            with self.subTest(root=root):
                duel=fixture()
                try:
                    duel.setUp();duel.duel()
                    self.prove_height(duel,root,100)
                    hp=duel.b.state()['hp'][0]
                    duel.cast(2400);duel.settle()
                    job,=[j for j in duel.service.transfers.jobs.values()if j.request.payload['source']['facts']['flow']==2400]
                    self.assertTrue(job.target_committed,job.ack)
                    self.assertLess(duel.b.state()['hp'][0],hp)
                    issued=duel.a.state()['entry']['status']['career_motion_issued']
                    self.assertEqual(issued['low_airborne_height_cm'],100)
                    self.assertEqual(issued['endpoint'][2],1500)
                finally:duel.doCleanups()

    def test_duel_daosheng_above_low_air_keeps_chongying_for_same_request_at_boundary(self):
        from native_player_combat_skills import DAOSHENG
        from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
        from static.skill_semantics.player_daosheng_20261117.test_main import PlayerDaoshengTests
        from static.world_mobs.test_world_mob_runtime import request

        duel=PlayerDaoshengTests();duel.setUp();self.addCleanup(duel.doCleanups);duel.duel()
        owner=duel.a
        owner.dispatch(arm_request(2399,0,owner.e.actor));duel.flush(2)
        self.assertIn('chongying_armed',owner.state()['entry']['career_semantics']['0']['statuses'])
        self.prove_height(duel,DAOSHENG,251)
        before=owner.state();hp=duel.b.state()['hp'][0]
        generation=owner.call(lambda:owner.e.generation)
        raw=request(DAOSHENG,2400,duel.b.e.actor,actor=owner.e.actor,direction=0.)
        replies=owner.dispatch(raw)
        self.assertEqual([int.from_bytes(p[4:8],'big')for p in replies],[0x17d])
        self.assertEqual(owner.call(lambda:owner.e.last_result['reason']),'zhenwu_cloud_body_height')
        rejected=owner.state()
        for key in ('entry','powers','cooldowns','file'):self.assertEqual(rejected[key],before[key],key)
        self.assertEqual(owner.call(lambda:owner.e.generation),generation)
        self.assertFalse(duel.service.transfers.jobs)
        self.assertEqual(duel.b.state()['hp'][0],hp)

        self.prove_height(duel,DAOSHENG,250)
        owner.dispatch(raw)
        job=duel.settle(2400)
        self.assertTrue(job.target_committed,job.ack)
        self.assertLess(duel.b.state()['hp'][0],hp)
        after=owner.state()
        self.assertEqual(after['powers'][10][0],before['powers'][10][0]-3)
        self.assertIn(DAOSHENG,after['cooldowns'])
        issued=after['entry']['status']['career_motion_issued']
        self.assertEqual((issued['low_airborne_height_cm'],issued['endpoint'][2]),(250,1500))


    def test_first_air_sample_waits_for_ground_proof_before_chongying_payment(self):
        from native_entry_world import snapshot
        from native_player_combat_skills import DAOSHENG
        from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
        from static.skill_semantics.player_daosheng_20261117.test_main import PlayerDaoshengTests
        from static.world_mobs.test_world_mob_runtime import request

        for height in (251,250):
            with self.subTest(height=height):
                duel=PlayerDaoshengTests()
                try:
                    duel.setUp();duel.duel()
                    owner=duel.a
                    owner.dispatch(arm_request(2499,0,owner.e.actor));duel.flush(2)
                    ready=owner.call(lambda:owner.c.fashion_summons.cooldowns[(owner.e.actor,0)])
                    self.assertAlmostEqual(ready-duel.now,.2)
                    duel.advance(ready-duel.now)
                    owner.sample=partial(type(owner).sample,owner,height=height,air=True)
                    owner.call(owner.sample)
                    facts=owner.call(lambda:snapshot(owner.c.world_mobs,
                        dict(spell=DAOSHENG,flow=0,target=0,observe_only=True)))
                    self.assertIs(facts['original_native_is_air'],True)
                    self.assertIsNone(facts['native_height'])
                    before=owner.state();hp=duel.b.state()['hp'][0]
                    raw=request(DAOSHENG,2500,duel.b.e.actor,actor=owner.e.actor,direction=0.)
                    self.assertEqual(owner.dispatch(raw),[])
                    self.assertEqual(owner.dispatch(raw),[])
                    waiting=owner.state()
                    for key in ('entry','powers','cooldowns','file'):self.assertEqual(waiting[key],before[key],key)
                    self.assertFalse(duel.service.transfers.jobs)

                    self.prove_height(duel,DAOSHENG,height)
                    if height==251:
                        self.assertEqual(owner.call(lambda:owner.e.last_result['reason']),'zhenwu_cloud_body_height')
                        self.assertIsNone(owner.state()['cooldowns'].get(DAOSHENG))
                        self.assertEqual(owner.state()['powers'][10],before['powers'][10])
                        self.assertEqual(duel.b.state()['hp'][0],hp)
                        self.assertFalse(duel.service.transfers.jobs)
                    else:
                        job=duel.settle(2500)
                        self.assertTrue(job.target_committed,job.ack)
                        self.assertEqual(len(duel.service.transfers.jobs),1)
                        self.assertEqual(owner.state()['powers'][10],(0,3))
                        self.assertLess(duel.b.state()['hp'][0],hp)
                finally:duel.doCleanups()


    def test_first_air_reply_during_chongying_group_does_not_spend_yang_or_lose_retry(self):
        from native_player_combat_skills import DAOSHENG
        from unittest.mock import patch
        from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
        from static.skill_semantics.player_daosheng_20261117.test_main import PlayerDaoshengTests
        from static.world_mobs.test_world_mob_runtime import request

        duel=PlayerDaoshengTests()
        self.addCleanup(duel.doCleanups)
        duel.setUp();duel.duel()
        owner=duel.a
        owner.dispatch(arm_request(2497,0,owner.e.actor));duel.flush(2)
        ready=owner.call(lambda:owner.c.fashion_summons.cooldowns[(owner.e.actor,0)])
        before=owner.state()
        owner.sample=partial(type(owner).sample,owner,height=250,air=True)
        owner.call(owner.sample)
        raw=request(DAOSHENG,2498,duel.b.e.actor,actor=owner.e.actor,direction=0.)
        # 客户端预输入容差外的到达时间才由原公共调息拒绝；此处关闭容差核验原拦截。
        import native_career_cast_bridge as career_bridge
        with patch.object(career_bridge,'PRECAST_TOLERANCE',0.):
            self.assertEqual(owner.dispatch(raw),[])
            self.prove_height(duel,DAOSHENG,250)
            self.assertLess(duel.now,ready)
            self.assertEqual(owner.call(lambda:owner.e.last_result['reason']),'门派招式尚在公共调息')
        self.assertFalse(duel.service.transfers.jobs)
        self.assertEqual(owner.state()['powers'][10],before['powers'][10])
        self.assertIn('181091',owner.state()['entry']['buffs'][str(owner.e.actor)])
        self.assertNotIn(DAOSHENG,owner.state()['cooldowns'])
        duel.advance(ready-duel.now)
        owner.dispatch(raw)
        self.assertTrue(duel.settle(2498).target_committed)
        self.assertEqual(owner.state()['powers'][10],(0,3))
        self.assertEqual(len(duel.service.transfers.jobs),1)

    def arm_native_weiming_in_air(self,flow):
        from native_player_combat_weiming import ORIGINAL_ROOT
        from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
        from static.skill_semantics.test_player_combat_weiming import PlayerWeimingTests
        from static.world_mobs.test_world_mob_runtime import request

        duel=PlayerWeimingTests();duel.setUp();self.addCleanup(duel.doCleanups)
        duel.duel()
        owner=duel.a
        owner.call(lambda:owner.effect.powers.update({10:(3,3)}))
        owner.dispatch(arm_request(flow-1,0,owner.e.actor));duel.flush(2)
        self.assertIn('181091',owner.state()['entry']['buffs'][str(owner.e.actor)])
        ready_at=owner.call(lambda:owner.c.fashion_summons.cooldowns[(owner.e.actor,0)])
        duel.advance(max(0.,ready_at-duel.now+.001))
        owner.sample=partial(type(owner).sample,owner,height=100,air=True)
        owner.call(owner.sample)
        return duel,request(ORIGINAL_ROOT,flow,duel.b.e.actor,actor=owner.e.actor,direction=0.)

    def test_original_empowered_weiming_keeps_source_on_first_air_sample(self):
        from native_player_combat_weiming import ORIGINAL_ROOT,WEIMING,WIRE_STAGES

        flow=2520;duel,raw=self.arm_native_weiming_in_air(flow);owner=duel.a
        before=owner.state();hp=duel.b.state()['hp'][0]
        self.assertEqual(owner.dispatch(raw),[])
        self.assertEqual(owner.dispatch(raw),[])
        waiting=owner.state()
        for key in ('entry','powers','cooldowns','file'):
            self.assertEqual(waiting[key],before[key],key)
        self.assertFalse(duel.service.transfers.jobs)

        self.prove_height(duel,WEIMING,100)
        duel.settle()
        job,=[j for j in duel.service.transfers.jobs.values()
              if j.request.payload['source']['facts']['flow']==flow
              and not j.request.key.startswith('weiming-shadow:')]
        self.assertTrue(job.target_committed,job.ack)
        self.assertTrue(job.request.payload['source']['facts']['zhenwu_native_weiming'])
        casts=[int.from_bytes(p[12:16],'big') for p in duel.sent[owner.e.actor]
               if p[4:8]==bytes.fromhex('0000015f')]
        self.assertEqual(casts.count(ORIGINAL_ROOT),1)
        self.assertIn(WIRE_STAGES[0],casts)
        self.assertLess(duel.b.state()['hp'][0],hp)
        self.assertEqual(owner.state()['powers'][10],(0,3))

        from static.world_mobs.test_world_mob_runtime import request
        owner.sample=partial(type(owner).sample,owner,height=170,air=True)
        owner.call(owner.sample)
        followup=request(ORIGINAL_ROOT,flow+1,duel.b.e.actor,actor=owner.e.actor,direction=0.)
        self.assertEqual(owner.dispatch(followup),[])
        self.prove_height(duel,WEIMING,170)
        duel.settle()
        second,=[j for j in duel.service.transfers.jobs.values()
                 if j.request.payload['source']['facts']['flow']==flow+1
                 and not j.request.key.startswith('weiming-shadow:')]
        self.assertTrue(second.target_committed,second.ack)
        facts=second.request.payload['source']['facts']
        self.assertTrue(facts['zhenwu_native_weiming'])
        self.assertEqual(facts['input_segment'],2)
        self.assertEqual(owner.state()['powers'][10],(0,3))
        self.assertIn(WIRE_STAGES[1],[int.from_bytes(p[12:16],'big') for p in duel.sent[owner.e.actor]
                                    if p[4:8]==bytes.fromhex('0000015f')])

    def test_expired_native_weiming_wait_replies_with_original_spell_and_allows_retry(self):
        from native_entry_motion import QUERY_SECONDS
        from native_player_combat_weiming import ORIGINAL_ROOT,WEIMING
        from skill_support import build_cast_failure

        flow=2530;duel,raw=self.arm_native_weiming_in_air(flow);owner=duel.a
        def fill_xp():
            draft=copy.deepcopy(owner.store.state)
            maximum=draft.powers[4][1]
            draft.powers[4]=(maximum,maximum)
            owner.store._commit(draft)
            owner.effect.powers[4]=draft.powers[4]
        owner.call(fill_xp)
        before=owner.state();hp=duel.b.state()['hp'][0]
        before_saved=duel.saved(owner)
        generation=owner.call(lambda:owner.e.generation)
        self.assertEqual(owner.dispatch(raw),[])
        duel.advance(QUERY_SECONDS+.01);duel.flush(2)
        replies=duel.sent[owner.e.actor]
        self.assertEqual(replies.count(build_cast_failure(ORIGINAL_ROOT,flow)),1)
        self.assertNotIn(build_cast_failure(WEIMING,flow),replies)
        self.prove_height(duel,WEIMING,100)
        waiting=owner.state()
        for key in ('powers','cooldowns'):
            self.assertEqual(waiting[key],before[key],key)
        self.assertEqual(duel.saved(owner),before_saved)
        self.assertEqual(owner.call(lambda:owner.e.generation),generation)
        self.assertEqual(waiting['entry']['buffs'][str(owner.e.actor)]['181091'],
                         before['entry']['buffs'][str(owner.e.actor)]['181091'])
        self.assertFalse(duel.service.transfers.jobs)
        self.assertEqual(duel.b.state()['hp'][0],hp)

        owner.dispatch(raw);duel.settle()
        self.assertLess(duel.b.state()['hp'][0],hp)
        self.assertEqual(owner.state()['powers'][10],(0,3))

    def test_expired_cloud_body_request_stays_unpaid_when_height_arrives_late(self):
        from native_entry_motion import QUERY_SECONDS
        from native_player_combat_skills import DAOSHENG
        from skill_support import build_cast_failure
        from static.skill_semantics.player_daosheng_20261117.test_main import PlayerDaoshengTests
        from static.world_mobs.test_world_mob_runtime import request

        duel=PlayerDaoshengTests();duel.setUp();self.addCleanup(duel.doCleanups);duel.duel()
        owner=duel.a
        owner.sample=partial(type(owner).sample,owner,height=250,air=True)
        owner.call(owner.sample)
        raw=request(DAOSHENG,2510,duel.b.e.actor,actor=owner.e.actor,direction=0.)
        hp=duel.b.state()['hp'][0]
        self.assertEqual(owner.dispatch(raw),[])
        duel.advance(QUERY_SECONDS+.01)
        self.assertEqual(duel.sent[owner.e.actor].count(build_cast_failure(DAOSHENG,2510)),1)
        self.prove_height(duel,DAOSHENG,250)
        self.assertNotIn(DAOSHENG,owner.state()['cooldowns'])
        self.assertFalse(duel.service.transfers.jobs)
        self.assertEqual(duel.b.state()['hp'][0],hp)

        owner.dispatch(raw)
        self.assertTrue(duel.settle(2510).target_committed)
        self.assertLess(duel.b.state()['hp'][0],hp)


if __name__=='__main__':unittest.main()
