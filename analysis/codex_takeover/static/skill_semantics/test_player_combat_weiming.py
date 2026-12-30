"""两个真实Coordinator的微明五次输入，原受方Store/ACK及原地形查询。"""
import copy,json,unittest
from unittest.mock import patch
from static.skill_semantics import test_player_combat_session as fixture
from static.world_mobs.test_world_mob_runtime import request
from native_player_combat_skills import WEIMING,LEAVES


class PlayerWeimingTests(unittest.TestCase):
    def setUp(self):
        fixture.PlayerCombatSessionTests.setUp(self)
        for owner in(self.a,self.b):
            def bind(owner=owner):
                owner.c.active[1].power4.clock=lambda:self.now
                owner.c.active[1].reset_power4()
            owner.call(bind)

    def saved(self,owner):
        value=json.loads(owner.state()['file']);value.pop('saved_at')
        return value
    flush=fixture.PlayerCombatSessionTests.flush
    advance=fixture.PlayerCombatSessionTests.advance
    duel=fixture.PlayerCombatSessionTests.duel
    create_league_guild=fixture.PlayerCombatSessionTests.create_league_guild
    declare_public_war=fixture.PlayerCombatSessionTests.declare_public_war

    def ground(self):
        def answer():
            bridge=getattr(self.a.e,'_career_motion_bridge',None)
            if bridge is None:return
            for job in list(bridge.service.jobs.values()):
                self.assertTrue(self.a.terrain.receive(dict(kind='npc_height_result',request_id=job.ticket,
                    scene=job.authority.scope[2],actor=str(job.authority.scope[0]),map_id=job.authority.scope[1],
                    points=[dict(q,ok=True,physical_z=3000,wire_z=1500,z_factor=2)for q in job.points])))
        self.a.call(answer)

    def cast(self,flow):
        raw=request(WEIMING,flow,self.b.role['actor_id'],actor=self.a.role['actor_id'],direction=0.)
        out=self.a.dispatch(raw)
        self.assertTrue(self.a.call(lambda:self.a.e.last_result['accepted']),self.a.call(lambda:self.a.e.last_result))
        return raw,out

    def settle(self):
        for _ in range(20):
            self.ground();self.flush()
            done=self.a.call(lambda:any(p.get('done')for p in self.a.e.issued.values()if p['kind']=='default'))
            if done:break
            self.advance(.1)
        self.assertTrue(done,(self.a.call(lambda:getattr(self.a.e,'_career_motion_bridge').failures),
                              self.a.events[-10:],self.b.events[-10:]))
        eligible=self.a.call(lambda:__import__('native_changsheng_five_source')._rows(self.a.e)[WEIMING].eligible_at)
        if self.now<=eligible:self.advance(eligible-self.now+.001)
        self.flush()

    def submitted(self,flow):
        self.cast(flow)
        for _ in range(10):
            self.ground();self.a.pump()
            if self.a.call(lambda:self.a.c.player_combat.tx.active is not None):return
        self.fail('原微明DEFAULT没有签发真实受方事务')

    def buff(self,owner,buff):
        def apply():
            e=owner.e;state=e.fresh_state(e.scope);packets=[]
            e.add_buff(state,e.actor,buff,5000,packets,source=e.actor)
            e.state=state;owner.c.fashion_youyu.publish_current()
            return packets
        packets=owner.call(apply)
        for packet in packets:owner.send(packet)

    def test_guixuan_qisha_keeps_player_weiming_as_a_manual_input(self):
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        from native_career_driver_parent import can_cast
        self.duel()
        select_knack(self,44103,18112200);self.flush(2)
        hp=self.b.state()['hp'][0]
        self.cast(829);self.settle()
        self.assertLess(self.b.state()['hp'][0],hp)
        self.assertEqual(self.a.call(lambda:self.a.e.last_result['stages']),1)
        self.assertTrue(self.a.call(lambda:can_cast(self.a.e)))
        self.assertFalse(any(k=='career_driver_parent_started' and v.get('automatic') for k,v in self.a.events))

    def test_receiver_store_failure_never_unlocks_or_grants_hit_and_retry_once(self):
        self.duel();self.submitted(830);before=self.b.state();source=self.a.state()
        with patch.object(self.b.store,'_commit',side_effect=OSError('actual weiming receiver write')):
            self.b.pump();self.a.pump()
        self.assertEqual(self.b.state()['file'],before['file'])
        self.assertEqual(self.a.state()['entry'],source['entry'])
        self.assertFalse(self.a.call(lambda:any(p.get('done')for p in self.a.e.issued.values())))
        raw=request(WEIMING,831,self.b.role['actor_id'],actor=self.a.role['actor_id'],direction=0.)
        self.a.dispatch(raw)
        self.assertIsNot(self.a.call(lambda:self.a.c.world_mobs.casts.get((WEIMING,831),{}).get('charged')),True)
        self.advance(.26);self.settle()
        after=self.b.state();self.assertLess(after['hp'][0],before['hp'][0]);saved=self.saved(self.b)
        self.flush(4);self.assertEqual(self.saved(self.b),saved)
        self.cast(832);self.settle()
        self.assertEqual(self.a.call(lambda:__import__('native_changsheng_five_source')._rows(self.a.e)[WEIMING].index),1)

    def test_first_original_target_clear_is_owned_by_receiver_and_retries_atomically(self):
        self.duel();self.buff(self.b,161140);self.buff(self.b,1057)
        self.buff(self.a,161140)
        self.submitted(840);before=self.b.state()
        with patch.object(self.b.store,'_commit',side_effect=OSError('actual clear plus damage write')):
            self.b.pump();self.a.pump()
        self.assertEqual(self.b.state()['entry'],before['entry'])
        self.advance(.26);self.settle()
        own=self.a.state()['entry']['buffs'][str(self.a.role['actor_id'])]
        other=self.b.state()['entry']['buffs'].get(str(self.b.role['actor_id']),{})
        self.assertIn('161140',own);self.assertNotIn('161140',other);self.assertNotIn('1057',other)
        self.assertLess(self.b.state()['hp'][0],before['hp'][0])

    def test_new_target_block_before_second_receiver_quote_rejects_without_hit_reward(self):
        self.duel();self.cast(850);self.settle();self.submitted(851)
        self.buff(self.b,161140);before=self.b.state();source=self.a.state()
        self.flush(3)
        self.assertEqual(self.b.state()['hp'],before['hp'])
        self.assertIn('161140',self.b.state()['entry']['buffs'][str(self.b.role['actor_id'])])
        jobs=self.a.call(lambda:list(self.a.c.player_combat.manager.transfers.jobs.values()))
        self.assertFalse(next(j for j in jobs if j.request.payload['source']['facts']['flow']==851).ack.accepted)
        self.assertEqual(self.a.state()['powers'],source['powers'])
        self.assertEqual(self.a.state()['entry']['status']['career_effect_leases'],
                         source['entry']['status']['career_effect_leases'])
        import native_career_manual_groups as groups
        self.assertIsNone(self.a.call(lambda:groups.lease(self.a.e,WEIMING,self.a.e.scope,self.now)))

    def test_one_input_does_not_auto_play_and_three_second_window_expires(self):
        self.duel();self.cast(860);self.settle();before=self.b.state();cd=self.a.state()['cooldowns'][WEIMING]
        self.advance(3.01)
        self.assertEqual(self.b.state()['hp'],before['hp'])
        raw=request(WEIMING,861,self.b.role['actor_id'],actor=self.a.role['actor_id'],direction=0.)
        self.a.dispatch(raw);self.flush()
        self.assertIsNot(self.a.call(lambda:self.a.c.world_mobs.casts.get((WEIMING,861),{}).get('charged')),True)
        self.assertEqual(self.a.state()['cooldowns'][WEIMING],cd)

    def test_five_actual_inputs_hit_once_each_and_retain_original_cooldown(self):
        self.duel();initial=self.a.state();before=self.b.state();cd=None;leaves=[]
        for i,wanted in enumerate(LEAVES[WEIMING]):
            raw,_=self.cast(810+i)
            self.settle()
            current=self.b.state();self.assertLess(current['hp'][0],before['hp'][0]);before=current
            accepted=self.a.call(lambda:[p for p in self.a.e.issued.values()if p['kind']=='default'])
            self.assertEqual([p['skill']for p in accepted],[wanted]);leaves.append(accepted[0]['skill'])
            self.assertTrue(accepted[0]['done'])
            state=self.a.state()
            if cd is None:cd=state['cooldowns'][WEIMING]
            self.assertEqual(state['cooldowns'][WEIMING],cd)
            self.assertEqual(state['powers'][1],initial['powers'][1])
            motion=state['entry']['status']['career_motion_issued']
            self.assertEqual(motion['root'],WEIMING);self.assertTrue(motion['motion_issued'])
            leases=state['entry']['status']['career_effect_leases']
            self.assertTrue(any(x.get('modifiers')=={'hit_rate_add':.09}for x in leases.values()))
            layers=current['entry']['status'].get('player_control_layers',{})
            if i<4:self.assertFalse({'knockup','shangshan_counter_down'}.intersection(layers))
            else:
                job=next(j for j in self.service.transfers.jobs.values() if j.request.payload['source']['facts']['flow']==814)
                down=layers['shangshan_counter_down']
                self.assertEqual((down['source'],down['source_flow']),(WEIMING,814))
                self.assertAlmostEqual(down['until'],job.ack.value['plan']['quoted_at']+2.4)
                markers=[(int.from_bytes(p[24:28],'big'),int.from_bytes(p[41:45],'big')) for p in self.sent[self.b.e.actor]
                         if p[4:8]==bytes.fromhex('00000161') and int.from_bytes(p[24:28],'big') in (1001,1004)]
                self.assertEqual(markers,[(1001,2400),(1004,1100)])
            saved=self.saved(self.b);self.a.dispatch(raw);self.flush()
            self.assertEqual(self.saved(self.b),saved)
        ledger=list(self.a.state()['entry']['status']['actual_manual_input_series'].values())
        self.assertEqual(len(ledger),1);self.assertEqual(len(ledger[0]['groups']),5)
        self.assertEqual(leaves,list(LEAVES[WEIMING]))
        self.assertEqual(self.a.state()['mobs'],initial['mobs'])

    def test_original_xp_tick_during_ground_wait_preserves_second_phase(self):
        self.duel();self.cast(870);self.settle();self.cast(871);self.a.pump()
        job=self.a.call(lambda:next(iter(self.a.e._career_motion_bridge.service.jobs.values())))
        before=self.a.state();wait=self.a.call(lambda:1-self.a.c.active[1].power4.credit+.001)
        self.assertLess(wait,1);self.advance(wait)
        self.assertGreater(self.a.state()['powers'][4][0],before['powers'][4][0])
        self.settle()
        self.assertFalse(self.a.call(lambda:self.a.e._career_motion_bridge.failures))
        self.assertEqual(self.a.call(lambda:next(p['skill']for p in self.a.e.issued.values()if p['kind']=='default')),18103201)
        self.assertTrue(self.a.call(lambda:job.commit_deadline==self.a.e._career_motion_bridge.service.rebased[id(job)][1].commit_deadline))

    def test_expired_ground_relation_does_not_commit_or_unlock_successor(self):
        self.duel();self.cast(880);self.a.pump();before=self.b.state()
        self.advance(1.01);self.ground();self.flush()
        self.assertEqual(self.b.state()['hp'],before['hp'])
        self.assertFalse(self.service.transfers.jobs)
        self.assertFalse(self.a.call(lambda:any(p.get('done')for p in self.a.e.issued.values())))
        self.assertTrue(self.a.call(lambda:self.a.e._career_motion_bridge.failures))

    def test_real_miss_has_no_hit_bonus_and_still_allows_next_manual_input(self):
        # 临时角色的低命中属性与固定RNG；仍走原计算器，不能注入一份假MISS回执。
        def miss_source():
            profile=copy.deepcopy(self.a.c.profile);profile['fight'][37]=0
            return self.a.c.sync_shenbing_profile(profile)
        for packet in self.a.call(miss_source):self.a.send(packet)
        self.flush();self.duel()
        def seed():
            self.a.c.world_mobs.rng.seed(2)
        self.a.call(seed);before=self.b.state()
        self.cast(890);self.settle()
        job=next(iter(self.service.transfers.jobs.values()))
        self.assertTrue(job.ack.accepted);self.assertFalse(job.ack.value['hit'],job.ack.value['plan']['hits'])
        self.assertEqual(self.b.state()['hp'],before['hp'])
        self.assertFalse(self.a.state()['entry']['status']['career_effect_leases'])
        self.cast(891);self.settle()
        self.assertEqual(self.a.call(lambda:__import__('native_changsheng_five_source')._rows(self.a.e)[WEIMING].index),1)

    def test_original_liyuan_zero_damage_is_still_hit_and_grants_two_second_bonus(self):
        self.duel()
        center=self.b.x
        self.a.x=center+401
        self.advance(.1)
        self.b.dispatch(request(18106001,900,0,actor=self.b.role['actor_id'],direction=0.))
        # 攻击者站在阵外，受方在阵内仍保留原护体。
        self.b.x=center+250
        self.flush(4);self.advance(.1);before=self.b.state();self.cast(901);self.settle()
        job=next(iter(self.service.transfers.jobs.values()))
        self.assertTrue(job.ack.accepted);self.assertTrue(job.ack.value['hit'])
        self.assertEqual(job.ack.value['plan']['damage'],0);self.assertEqual(self.b.state()['hp'],before['hp'])
        self.assertTrue(any(x.get('modifiers')=={'hit_rate_add':.09}
                            for x in self.a.state()['entry']['status']['career_effect_leases'].values()))

    def test_success_ack_after_target_disconnect_and_deadline_settles_once(self):
        self.duel();self.submitted(910)
        def send(owner):
            for packet in owner.call(lambda:owner.c.player_combat.poll()):owner.send(packet)
        send(self.b);job=next(iter(self.service.transfers.jobs.values()))
        self.assertTrue(job.target_committed);self.assertTrue(job.ack.accepted)
        saved=self.b.state()['file'];path=self.b.store.path;self.b.close();self.now+=6
        send(self.a);self.assertEqual(job.status,'settled');state=self.a.state()
        send(self.a);self.assertEqual(self.a.state(),state);self.assertEqual(path.read_bytes(),saved)
        self.assertTrue(self.a.call(lambda:any(p.get('done')for p in self.a.e.issued.values())))
        self.assertFalse(any(x['until']>self.now for x in state['entry']['status']['career_effect_leases'].values()))

    def test_changed_settled_ack_cannot_unlock_next_input(self):
        self.duel();self.cast(920);self.settle();job=next(iter(self.service.transfers.jobs.values()))
        import native_career_manual_groups as groups
        check=lambda:groups.lease(self.a.e,WEIMING,self.a.e.scope,self.now)
        self.assertIsNotNone(self.a.call(check))
        damage=job.ack.value['plan']['damage'];job.ack.value['plan']['damage']+=1
        try:self.assertIsNone(self.a.call(check))
        finally:job.ack.value['plan']['damage']=damage
        self.assertIsNotNone(self.a.call(check))

    def test_target_moves_outside_original_250cm_before_quote_is_rejected(self):
        self.duel();self.submitted(930);before=self.b.state()
        self.b.x=10300;self.b.call(self.b.sample);self.flush(3)
        job=next(iter(self.service.transfers.jobs.values()))
        self.assertFalse(job.ack.accepted);self.assertFalse(job.target_committed)
        self.assertEqual(self.b.state()['hp'],before['hp'])
        self.assertFalse(self.a.state()['entry']['status'].get('career_effect_leases'))


if __name__=='__main__':unittest.main()
