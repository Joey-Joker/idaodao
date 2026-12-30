"""真实双Coordinator：微明原段回执到驱影剩余打击的完整切磋路径。"""
import unittest,copy
from unittest.mock import patch
from static.skill_semantics import test_player_combat_weiming as fixture
from static.skill_semantics.test_player_combat_session import start_xiaoye
from static.world_mobs.test_world_mob_runtime import request
from native_player_combat_skills import WEIMING,LEAVES

DRIVER=18102001


class PlayerWeimingDriverTests(unittest.TestCase):
    setUp=fixture.PlayerWeimingTests.setUp
    saved=fixture.PlayerWeimingTests.saved
    flush=fixture.PlayerWeimingTests.flush
    advance=fixture.PlayerWeimingTests.advance
    duel=fixture.PlayerWeimingTests.duel
    create_league_guild=fixture.PlayerWeimingTests.create_league_guild
    declare_public_war=fixture.PlayerWeimingTests.declare_public_war
    ground=fixture.PlayerWeimingTests.ground
    cast=fixture.PlayerWeimingTests.cast
    settle=fixture.PlayerWeimingTests.settle
    submitted=fixture.PlayerWeimingTests.submitted
    buff=fixture.PlayerWeimingTests.buff

    def yin(self,value=100):
        def apply():
            self.a.effect.powers[9]=(value,self.a.effect.powers[9][1])
            self.a.effect.powers[10]=(0,self.a.effect.powers[10][1])
            self.a.c.fashion_youyu.publish_current()
        self.a.call(apply)

    def driver(self,flow=1000,target=None):
        target=self.b.role['actor_id']if target is None else target
        raw=request(DRIVER,flow,target,actor=self.a.role['actor_id'],direction=0.)
        out=self.a.dispatch(raw)
        self.assertTrue(self.a.call(lambda:self.a.c.world_mobs.casts.get((DRIVER,flow),{}).get('charged')),
                        self.a.events[-12:])
        return raw,out

    def driver_jobs(self):
        return [j for j in self.service.transfers.jobs.values()if j.request.payload['source']['facts']['root']==DRIVER]

    def answer_driver_retreat(self):
        def answer():
            active=self.a.e._career_driver_parent.active
            retreat=active['retreat'];scope=active['scope']
            self.assertTrue(self.a.terrain.receive(dict(kind='npc_height_result',request_id=retreat['ticket'],
                scene=scope[2],actor=str(scope[0]),map_id=scope[1],points=[
                    dict(point,ok=True,physical_z=3000,wire_z=1500,z_factor=2)for point in retreat['points']])))
        self.a.call(answer)

    def driver_submitted(self):
        self.driver();self.answer_driver_retreat();self.a.pump()
        self.assertEqual(len(self.driver_jobs()),1)
        self.assertEqual(self.driver_jobs()[0].status,'pending')

    def player_poll(self,owner):
        for packet in owner.call(lambda:owner.c.player_combat.poll()):owner.send(packet)

    def finish_driver(self):
        for _ in range(18):
            self.advance(.4);self.flush()
            if self.a.call(lambda:self.a.e._career_driver_parent.active is None):return
        self.fail(([(j.status,j.ack.error if j.ack else None)for j in self.driver_jobs()],self.a.events[-8:]))

    def test_xiaoye_weiming_manual_inputs_and_remaining_driver_hits_count_once(self):
        start_xiaoye(self)
        self.yin()
        before = self.b.state()['hp'][0]
        for flow in (301, 302):
            self.cast(flow)
            self.settle()
        raw, _ = self.driver(303, target=0)
        self.finish_driver()
        jobs = self.driver_jobs()
        self.assertEqual([job.request.payload['source']['facts']['phase'] for job in jobs],
                         list(LEAVES[WEIMING][2:]))
        self.assertTrue(all(job.status == 'settled' and job.ack.accepted for job in jobs))
        after = self.b.state()['hp'][0]
        self.assertLess(after, before)
        self.assertEqual(self.a.call(lambda: self.a.c.social.xiaoye_final_rank().factions[0].total), before - after)
        saved = self.saved(self.b)
        self.a.dispatch(raw)
        self.flush(2)
        self.assertEqual(self.saved(self.b), saved)

    def test_first_body_hit_driver_finishes_exactly_four_leaves_and_pays_once(self):
        self.yin();self.duel();self.cast(100);self.settle()
        before=self.a.state();target=self.b.state();raw,_=self.driver()
        self.answer_driver_retreat();self.advance(4)
        jobs=self.driver_jobs()
        self.assertEqual([j.request.payload['source']['facts']['phase']for j in jobs],list(LEAVES[WEIMING][1:]))
        self.assertTrue(all(j.status=='settled'and j.ack.accepted and j.target_committed for j in jobs))
        self.assertEqual(self.a.state()['powers'][9][0],before['powers'][9][0]-50)
        self.assertEqual(self.a.state()['powers'][10][0],before['powers'][10][0]+1)
        self.assertEqual(self.a.state()['cooldowns'][WEIMING],before['cooldowns'][WEIMING])
        self.assertLess(self.b.state()['hp'][0],target['hp'][0])
        saved=self.saved(self.b);powers=self.a.state()['powers']
        self.a.dispatch(raw);self.flush(3)
        self.assertEqual(self.saved(self.b),saved);self.assertEqual(self.a.state()['powers'],powers)

    def test_paid_retreat_uses_ground_answer_before_first_shadow_hit_on_socket(self):
        from native_career_motion_owner import _events
        self.yin();self.duel();self.cast(100);self.settle()
        a=self.a;commands=[]
        def prove_ground():
            facts=a.c.skill_facts;a.terrain.bind(commands.append);a.sample();facts.next_at=0
            facts.poll();job=facts.pending
            self.assertIsNotNone(job)
            scope=job['scope']
            self.assertTrue(a.terrain.receive(dict(kind='npc_height_result',request_id=job['ticket'],scene=scope[2],
                actor=str(scope[0]),map_id=scope[1],points=[dict(job['point'],ok=True,physical_z=3000,wire_z=1500,z_factor=2)])))
            facts.poll()
            self.assertTrue(facts.grounded(scope,job['sample']))
        a.call(prove_ground)
        actor=a.role['actor_id'];start=len(self.sent[actor]);before=self.b.state()['hp']
        def is_retreat(packet):return packet[4:8]==bytes.fromhex('0000015f') and int.from_bytes(packet[12:16],'big')==18102201
        _,out=self.driver();self.assertFalse(any(map(is_retreat,out)))
        query,=[row['payload'] for row in commands if row['type']=='npc_height_query' and len(row['payload']['points'])==4]
        self.assertEqual([(p['x'],p['y']) for p in query['points']],[(a.x,a.y-i*100)for i in range(4)])
        self.advance(.2);self.assertFalse(self.driver_jobs());self.assertEqual(self.b.state()['hp'],before)
        self.assertTrue(a.call(lambda:a.terrain.receive(dict(kind='npc_height_result',request_id=query['request_id'],
            scene=query['scene'],actor=query['actor'],map_id=query['map_id'],
            points=[dict(p,ok=True,physical_z=3000,wire_z=1500,z_factor=2)for p in query['points']]))))
        self.flush();self.finish_driver()
        retreat,=[p for p in self.sent[actor][start:] if is_retreat(p)]
        event,=[v for v in _events(retreat) if v[0]==31]
        self.assertEqual((event[4],int.from_bytes(event[2:4],'big')),(2,15707))
        self.assertEqual(tuple(int.from_bytes(event[i:i+3],'big')for i in (15,18)),(a.x,a.y-300))
        jobs=self.driver_jobs()
        self.assertEqual([j.request.payload['source']['facts']['phase']for j in jobs],list(LEAVES[WEIMING][1:]))
        self.assertTrue(all(j.status=='settled' and j.target_committed for j in jobs))
        self.assertLess(self.b.state()['hp'][0],before[0])

    def test_fourth_body_input_driver_only_finishes_fifth_leaf_without_selected_target(self):
        self.yin();self.duel()
        for flow in range(101,105):self.cast(flow);self.settle()
        before=self.a.state();target=self.b.state();self.driver(target=0);self.finish_driver()
        jobs=self.driver_jobs()
        self.assertEqual([j.request.payload['source']['facts']['phase']for j in jobs],[18103501])
        self.assertTrue(jobs[0].target_committed)
        self.assertEqual(self.a.state()['powers'][9][0],before['powers'][9][0]-50)
        self.assertEqual(self.a.state()['powers'][10][0],1)
        self.assertLess(self.b.state()['hp'][0],target['hp'][0])

    def test_second_body_input_driver_completes_last_three_leaves_with_exact_fifty_yin(self):
        self.yin(50);self.duel()
        for flow in(105,106):self.cast(flow);self.settle()
        self.driver();self.finish_driver();jobs=self.driver_jobs()
        self.assertEqual([j.request.payload['source']['facts']['phase']for j in jobs],list(LEAVES[WEIMING][2:]))
        self.assertTrue(all(j.target_committed for j in jobs));self.assertEqual(self.a.state()['powers'][9][0],0)
        self.assertEqual(self.a.state()['powers'][10][0],int(any(j.ack.value['hit']for j in jobs)))

    def test_third_body_input_driver_completes_last_two_leaves(self):
        self.yin();self.duel()
        for flow in(107,108,109):self.cast(flow);self.settle()
        self.driver();self.finish_driver();jobs=self.driver_jobs()
        self.assertEqual([j.request.payload['source']['facts']['phase']for j in jobs],list(LEAVES[WEIMING][3:]))
        self.assertTrue(all(j.target_committed for j in jobs))

    def test_cancelled_body_window_never_pays_driver(self):
        self.yin();self.duel();self.cast(190);self.settle()
        self.a.call(lambda:self.a.e.cancel('other_accepted_cast'));before=self.a.state()
        self.a.dispatch(request(DRIVER,191,self.b.role['actor_id'],actor=self.a.role['actor_id'],direction=0.))
        self.assertIsNot(self.a.call(lambda:self.a.c.world_mobs.casts.get((DRIVER,191),{}).get('charged')),True)
        self.assertEqual(self.a.state()['powers'],before['powers']);self.assertFalse(self.driver_jobs())

    def test_real_missed_shadow_stage_still_completes_remaining_leaves_without_false_yang(self):
        def miss_source():
            profile=copy.deepcopy(self.a.c.profile);profile['fight'][37]=0
            return self.a.c.sync_shenbing_profile(profile)
        for packet in self.a.call(miss_source):self.a.send(packet)
        self.flush();self.yin();self.duel()
        self.a.call(lambda:self.a.c.world_mobs.rng.seed(2));self.cast(200);self.settle()
        self.a.call(lambda:self.a.c.world_mobs.rng.seed(2));self.driver();self.finish_driver();jobs=self.driver_jobs()
        self.assertEqual(len(jobs),4);self.assertFalse(jobs[0].ack.value['hit'])
        self.assertEqual(jobs[0].ack.value['plan']['damage'],0)
        self.assertTrue(all(j.target_committed and j.status=='settled'for j in jobs))
        self.assertEqual(self.a.state()['powers'][10][0],int(any(j.ack.value['hit']for j in jobs)))

    def test_same_target_attribute_update_uses_current_profile_and_keeps_window(self):
        self.yin();self.duel();self.cast(210);self.settle()
        previous=self.b.call(lambda:id(self.b.e))
        def replace_profile():
            profile=copy.deepcopy(self.b.c.profile);profile['fight'][37]+=1
            return self.b.c.sync_shenbing_profile(profile)
        for packet in self.b.call(replace_profile):self.b.send(packet)
        self.flush();self.assertEqual(self.b.call(lambda:id(self.b.e)),previous)
        self.driver_submitted();job=self.driver_jobs()[0]
        relation=self.service.relations.grants[job.request.payload['relation']]
        self.assertEqual(relation.target_snapshot.profile['fight'][37],self.b.call(lambda:self.b.c.profile['fight'][37]))
        self.finish_driver();self.assertTrue(all(j.target_committed for j in self.driver_jobs()))

    def test_target_reconnect_with_new_entry_retires_old_window_before_driver_cost(self):
        from static.skill_semantics.test_player_combat_session import ConnectionOwner
        self.yin();self.duel();self.cast(210);self.settle()
        previous=self.b;previous.close()
        self.b=ConnectionOwner(self,previous.role,previous.x);self.addCleanup(self.b.close)
        self.assertIsNot(self.b.e,previous.e);self.flush(2);before=self.a.state()
        self.a.dispatch(request(DRIVER,211,self.b.role['actor_id'],actor=self.a.role['actor_id'],direction=0.))
        self.assertIsNot(self.a.call(lambda:self.a.c.world_mobs.casts.get((DRIVER,211),{}).get('charged')),True)
        self.assertEqual(self.a.state()['powers'],before['powers']);self.assertFalse(self.driver_jobs())

    def test_invalid_target_and_insufficient_yin_never_pay_or_launch(self):
        self.yin(40);self.duel();self.cast(110);self.settle();before=self.a.state()
        for flow,target in ((111,self.b.role['actor_id']),(112,self.a.role['actor_id']),(113,0x2000000000001)):
            raw=request(DRIVER,flow,target,actor=self.a.role['actor_id'],direction=0.)
            self.a.dispatch(raw)
            self.assertIsNot(self.a.call(lambda:self.a.c.world_mobs.casts.get((DRIVER,flow),{}).get('charged')),True)
            self.assertEqual(self.a.state()['powers'],before['powers'])
        self.assertFalse(self.driver_jobs())

    def test_unacknowledged_body_never_opens_driver_and_tampered_ack_closes_admission(self):
        self.yin();self.duel();self.submitted(120);before=self.a.state()
        self.a.dispatch(request(DRIVER,121,self.b.role['actor_id'],actor=self.a.role['actor_id'],direction=0.))
        self.assertIsNot(self.a.call(lambda:self.a.c.world_mobs.casts.get((DRIVER,121),{}).get('charged')),True)
        self.assertEqual(self.a.state()['powers'],before['powers'])
        self.flush(3);self.settle();job=next(iter(self.service.transfers.jobs.values()))
        damage=job.ack.value['plan']['damage'];job.ack.value['plan']['damage']+=1
        try:
            from native_career_driver_parent import can_cast
            self.assertFalse(self.a.call(lambda:can_cast(self.a.e)))
        finally:job.ack.value['plan']['damage']=damage

    def test_receiver_store_retry_does_not_advance_shadow_or_award_yang_before_ack(self):
        self.yin();self.duel();self.cast(130);self.settle();self.driver_submitted()
        def shadow():
            a=self.a.e._career_driver_parent.active
            return(a['index'],a['shadow_position'],a['shadow_wire'])
        before=self.a.call(shadow);target=self.b.state()
        with patch.object(self.b.store,'_commit',side_effect=OSError('driver receiver actual write')):
            self.b.pump();self.a.pump()
        self.assertEqual(self.a.call(shadow),before);self.assertEqual(self.b.state()['file'],target['file'])
        self.assertEqual(self.a.state()['powers'][10][0],0)
        self.advance(.26);self.finish_driver()
        jobs=self.driver_jobs();self.assertEqual(len(jobs),4)
        self.assertTrue(all(j.target_committed and j.status=='settled'for j in jobs))
        self.assertEqual(self.a.state()['powers'][10][0],1)

    def test_target_leaves_shadow_range_negative_ack_stops_remainder(self):
        self.yin();self.duel();self.cast(140);self.settle();self.driver_submitted();target=self.b.state()
        self.b.x+=7000;self.b.call(self.b.sample)
        self.flush(3);jobs=self.driver_jobs()
        self.assertEqual(len(jobs),1);self.assertFalse(jobs[0].ack.accepted);self.assertFalse(jobs[0].target_committed)
        self.assertEqual(self.b.state()['hp'],target['hp']);self.assertEqual(self.a.state()['powers'][10][0],0)
        self.assertIsNone(self.a.call(lambda:self.a.e._career_driver_parent.active))

    def test_success_ack_after_disconnect_and_deadline_awards_once(self):
        self.yin();self.duel();self.cast(150);self.settle();self.driver_submitted()
        self.player_poll(self.b);job=self.driver_jobs()[0]
        self.assertTrue(job.target_committed);saved=self.b.state()['file'];path=self.b.store.path
        self.b.close();self.now+=6;self.player_poll(self.a)
        self.assertEqual(job.status,'settled');self.assertEqual(self.a.state()['powers'][10][0],1)
        state=self.a.state();self.player_poll(self.a);self.assertEqual(self.a.state(),state)
        self.assertEqual(path.read_bytes(),saved)

    def test_same_generation_cancel_stops_new_shadow_jobs(self):
        self.yin();self.duel();self.cast(160);self.settle();self.driver_submitted()
        self.player_poll(self.b);self.player_poll(self.a)
        before=self.b.state();generation=self.a.call(lambda:self.a.e.generation)
        self.a.call(lambda:self.a.e.cancel('other_accepted_cast'))
        self.assertEqual(self.a.call(lambda:self.a.e.generation),generation)
        self.advance(2);self.assertEqual(len(self.driver_jobs()),1)
        self.assertEqual(self.b.state()['hp'],before['hp'])

    def test_liyuan_real_zero_damage_hits_award_yang_once(self):
        self.yin();self.duel();self.cast(170);self.settle()
        # 本体留在阵外，影子才可攻击阵内受方并验证护体后的命中收益。
        self.a.x=self.b.x-401;self.advance(.01)
        self.b.dispatch(request(18106001,171,0,actor=self.b.role['actor_id'],direction=0.))
        self.flush(3);before=self.b.state();self.driver_submitted();self.player_poll(self.b);self.player_poll(self.a)
        job=self.driver_jobs()[0]
        self.assertTrue(job.ack.value['hit']);self.assertEqual(job.ack.value['plan']['damage'],0)
        self.assertEqual(self.b.state()['hp'],before['hp']);self.assertEqual(self.a.state()['powers'][10][0],1)

    def test_shadow_front_and_distance_use_shadow_but_target_stays_real_body(self):
        self.yin();self.duel();self.cast(180);self.settle();self.driver_submitted()
        self.player_poll(self.b);self.player_poll(self.a)
        self.now+=.81
        for owner in(self.a,self.b):owner.call(owner.sample)
        self.a.pump();job=self.driver_jobs()[1]
        def facts():
            from native_player_combat_incoming import augment_player_facts,attack_facts
            relation=self.service.relations.grants[job.request.payload['relation']]
            context=dict(relation.target_snapshot.context,original_native_facing_radians=0.)
            return relation,augment_player_facts(relation.source_snapshot,context,attack_facts(DRIVER),relation=relation)
        relation,value=self.b.call(facts)
        self.assertNotEqual(relation.driver['origin'],relation.driver['body_position'])
        self.assertEqual(value['target_position'],relation.driver['body_position'])
        self.assertEqual(value['attacker_position'],relation.driver['origin'])
        import math
        target=relation.target_snapshot.context['position']
        self.assertEqual(value['attack_distance'],math.dist(target[:3],relation.driver['origin'][:3]))
        self.assertEqual(value['incoming_front'],relation.driver['origin'][0]>=target[0])
        old=relation.driver['origin'];relation.driver['origin']=(old[0]+1,*old[1:])
        try:
            with self.assertRaisesRegex(ValueError,'影子来源'):self.b.call(facts)
        finally:relation.driver['origin']=old
        self.flush(2)


if __name__=='__main__':unittest.main()
