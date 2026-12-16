"""实际双 Coordinator/socket/Store 的冲盈和光三道与控制边界。"""
import concurrent.futures,copy,dataclasses,struct,threading,unittest
from unittest.mock import patch
from static.skill_semantics import test_player_combat_session as fixture
from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request,CHONGYING
from native_player_combat_skills import HEGUANG
from static.world_mobs.test_world_mob_runtime import request as skill_request


class ThreeStageTests(unittest.TestCase):
    def setUp(self):
        self.x=fixture.PlayerCombatSessionTests();self.x.setUp();self.addCleanup(self.x.doCleanups)

    def armed(self,distance=100):
        x=self.x
        def ready():
            x.a.effect.powers[10]=(3,x.a.effect.powers[10][1]);x.a.c.fashion_youyu.publish_current()
        x.a.call(ready)
        x.b.call(lambda:setattr(x.b,'x',10000+distance));x.b.call(x.b.sample)
        x.flush(2);x.duel()
        x.a.dispatch(arm_request(601,x.b.role['actor_id'],x.a.role['actor_id']));x.flush(2)
        self.assertTrue(x.a.call(lambda:x.a.c.world_mobs.casts[(CHONGYING,601)]['charged']))

    def jobs(self):return sorted(self.x.service.transfers.jobs.values(),key=lambda j:j.request.key)

    def waves(self):
        x=self.x;x.cast(602);x.flush(3);x.advance(1.7);x.flush(3)
        jobs=self.jobs();self.assertEqual(len(jobs),3)
        self.assertTrue(all(j.status=='settled'and j.ack.accepted for j in jobs))
        return jobs

    def verify_distance(self,distance):
        self.armed(distance);x=self.x;before=x.a.state();jobs=self.waves();after=x.a.state()
        self.assertEqual([j.request.payload['source']['facts']['ordinal']for j in jobs],[1,2,3])
        self.assertEqual([j.request.payload['source']['facts']['last_phase']for j in jobs],[False,False,True])
        self.assertEqual([j.ack.value['source_modifiers']['phase']for j in jobs],['default:1','default:2','default:3'])
        self.assertEqual([j.ack.value['source_modifiers']['dingli_factor']for j in jobs],[1.,1.,2.])
        for job in jobs:self.assertAlmostEqual(job.ack.value['source_modifiers']['damage_factor'],1+distance/2000)
        hits=sum(j.ack.value['hit']for j in jobs)
        self.assertEqual(after['powers'][9][0],min(after['powers'][9][1],before['powers'][9][0]+10*hits))
        self.assertEqual(after['powers'][3][0],min(after['powers'][3][1],before['powers'][3][0]+5*hits))
        self.assertEqual(after['powers'][10][0],0)
        self.assertNotIn('chongying_armed',after['entry']['career_semantics']['0']['statuses'])
        cast=x.a.call(lambda:x.a.c.world_mobs.casts[(HEGUANG,602)])
        self.assertTrue(cast['hit']);self.assertEqual(cast['player_heguang_completed'],3)
        paid=[event for event in x.a.events if event[0]=='career_entry_accepted'and event[1]['spell']==HEGUANG]
        self.assertEqual(len(paid),1);self.assertEqual(paid[0][1]['stages'],3)

    def test_three_actual_waves_100cm_cost_once_and_exact_modifiers(self):self.verify_distance(100)
    def test_distance_1000cm_uses_current_target_quote(self):self.verify_distance(1000)
    def test_distance_1900cm_uses_original_maximum(self):self.verify_distance(1900)

    def test_actual_miss_has_no_rewards_or_last_control(self):
        self.armed();x=self.x;before=x.a.state()
        with patch('native_dungeon_damage._roll',return_value=.999999):jobs=self.waves()
        self.assertTrue(all(not j.ack.value['hit']for j in jobs))
        self.assertEqual(x.a.state()['powers'][9],before['powers'][9])
        self.assertEqual(x.a.state()['powers'][3],before['powers'][3])
        from native_player_combat_control import controlled
        self.assertFalse(x.b.call(lambda:controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.b.e.clock())))

    def test_last_actual_hit_installs_control_after_store_and_expires(self):
        self.armed();x=self.x;x.cast(602);x.flush(3)
        self.assertEqual(len(self.jobs()),1)
        from native_player_combat_control import controlled
        self.assertFalse(x.b.call(lambda:controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.b.e.clock())))
        x.advance(.81);x.flush(2);self.assertEqual(len(self.jobs()),2)
        self.assertFalse(x.b.call(lambda:controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.b.e.clock())))
        before_cancel=x.b.call(lambda:x.b.e.cancellation_serial)
        x.advance(.81);x.flush(3);self.assertTrue(self.jobs()[-1].ack.value['hit'])
        self.assertTrue(x.b.call(lambda:controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.b.e.clock())))
        self.assertGreater(x.b.call(lambda:x.b.e.cancellation_serial),before_cancel)
        buffs=x.b.state()['entry']['buffs'][str(x.b.e.actor)]
        self.assertEqual(buffs['1004']['source'],x.a.e.actor)
        x.advance(2.01);x.flush(2)
        self.assertFalse(x.b.call(lambda:controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.b.e.clock())))

    def test_receiver_store_failure_third_wave_has_no_control_until_retry(self):
        self.armed();x=self.x;x.cast(602);x.flush(3);x.advance(.81);x.flush(2)
        x.now+=.81
        for owner in(x.a,x.b):owner.call(owner.sample)
        x.a.pump();before=x.b.state();source=x.a.state()
        from native_player_combat_control import controlled
        with patch.object(x.b.store,'_commit',side_effect=OSError('third-wave Store failure')):x.b.pump()
        self.assertEqual(x.b.state()['file'],before['file']);self.assertEqual(x.b.state()['entry'],before['entry'])
        self.assertFalse(x.b.call(lambda:controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.b.e.clock())))
        self.assertEqual(x.a.state()['powers'][9],source['powers'][9])
        x.advance(.26);x.flush(4)
        self.assertTrue(x.b.call(lambda:controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.b.e.clock())));self.assertEqual(len(self.jobs()),3)

    def test_committed_slow_ack_keeps_paid_empowerment_after_five_seconds(self):
        self.armed();x=self.x;x.cast(602);x.a.pump()
        original=x.b.store._commit
        def slow(draft):
            result=original(draft);x.now+=5.1;return result
        with patch.object(x.b.store,'_commit',side_effect=slow):x.b.pump()
        for owner in(x.a,x.b):owner.call(owner.sample)
        x.a.pump();x.flush(3);x.advance(.81);x.flush(4)
        jobs=self.jobs();self.assertEqual(len(jobs),3,x.a.events[-4:])
        self.assertTrue(all(j.status=='settled'and j.ack.accepted for j in jobs))
        self.assertEqual([j.ack.value['source_modifiers']['damage_factor']for j in jobs],[1.05]*3)
        self.assertEqual(jobs[-1].ack.value['source_modifiers']['dingli_factor'],2.)
        self.assertEqual(x.a.state()['powers'][10][0],0)

    def test_new_skill_after_second_ack_cancels_unissued_third_wave(self):
        self.armed();x=self.x;x.cast(602);x.flush(3);x.advance(.81);x.flush(2)
        self.assertEqual(len(self.jobs()),2)
        x.a.dispatch(skill_request(18110001,603,0,actor=x.a.e.actor,direction=0.));x.flush(3)
        x.advance(1.);x.flush(3);self.assertEqual(len(self.jobs()),2)
        from native_player_combat_control import controlled
        self.assertFalse(x.b.call(lambda:controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.b.e.clock())))

    def test_negative_ack_cancels_remaining_waves(self):
        self.armed();x=self.x;x.cast(602);x.a.pump()
        x.b.call(lambda:x.service.relations.finish(x.b.c.player_combat.lease,'test_negative_ack'))
        x.flush(4);x.advance(2.);x.flush(2)
        jobs=self.jobs();self.assertEqual(len(jobs),1);self.assertFalse(jobs[0].ack.accepted)
        self.assertIsNone(x.a.call(lambda:x.a.e.pending))

    def test_issued_phase_ordinal_and_request_fact_tampering_rejected(self):
        self.armed();x=self.x;x.cast(602);x.a.pump()
        def invalid_phase():
            from native_player_combat_phase import validate_source
            owner=x.a.c.player_combat;source=next(iter(owner.sources.values()));old=source.phase['last']
            source.phase['last']=True
            try:
                with self.assertRaises(ValueError):validate_source(source)
            finally:source.phase['last']=old
        x.a.call(invalid_phase)
        x.flush(3);x.advance(.81);x.flush(2)
        self.assertEqual(len(self.jobs()),2)
        x.now+=.81
        for owner in(x.a,x.b):owner.call(owner.sample)
        x.a.pump()
        job=self.jobs()[-1];original=copy.deepcopy(job.request.payload['source']['facts'])
        job.request.payload['source']['facts']['ordinal']=1
        try:
            with self.assertRaises(ValueError):x.b.pump()
        finally:job.request.payload['source']['facts'].clear();job.request.payload['source']['facts'].update(original)
        x.flush(3);self.assertEqual(job.status,'settled')

    def test_slow_third_store_starts_complete_two_second_control_after_install(self):
        self.armed();x=self.x;x.cast(602);x.flush(3);x.advance(.81);x.flush(2)
        x.now+=.81
        for owner in(x.a,x.b):owner.call(owner.sample)
        x.a.pump();original=x.b.store._commit
        def slow(draft):
            result=original(draft);x.now+=3.1;return result
        with patch.object(x.b.store,'_commit',side_effect=slow):x.b.pump()
        installed_at=x.now
        for owner in(x.a,x.b):owner.call(owner.sample)
        x.flush(3)
        from native_player_combat_control import controlled,ATTR,Lease
        row=x.b.state()['entry']['status']['career_controls'][str(x.b.e.actor)]
        self.assertEqual(row['until'],installed_at+2)
        self.assertIsInstance(x.b.call(lambda:getattr(x.b.e,ATTR)),Lease)
        x.advance(1.9)
        self.assertTrue(x.b.call(lambda:controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.b.e.clock())))
        x.advance(.11)
        self.assertFalse(x.b.call(lambda:controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.b.e.clock())))
        self.assertIsNone(x.b.call(lambda:getattr(x.b.e,ATTR,None)))

    def test_control_only_immunity_keeps_damage_and_last_dingli(self):
        self.armed();x=self.x
        def immunity():
            scope=x.b.e.scope
            x.b.e.state['status'].setdefault('career_effect_leases',{})['test_control_only']=dict(
                target=x.b.e.actor,until=x.now+10,source=18108001,scope=scope,
                modifiers={'immune_control':1},kind='immunity',policy='test fixture actual self lease')
            x.b.c.fashion_youyu.publish_current()
        x.b.call(immunity);before=x.b.state();jobs=self.waves();last=jobs[-1]
        self.assertTrue(last.ack.value['target_facts']['target_control_immune'])
        self.assertGreater(last.ack.value['plan']['damage'],0)
        self.assertEqual(last.ack.value['source_modifiers']['dingli_factor'],2.)
        self.assertLess(x.b.state()['hp'][0],before['hp'][0])
        self.assertEqual(x.a.state()['powers'][9][0],50)
        from native_player_combat_control import controlled
        self.assertFalse(x.b.call(lambda:controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.b.e.clock())))

    def test_paid_liyuan_prevents_control_and_keeps_actual_hit_resources(self):
        self.armed();x=self.x
        x.b.dispatch(skill_request(18106001,604,0,actor=x.b.e.actor,direction=0.));x.flush(3)
        self.assertTrue(x.b.call(lambda:x.b.e.last_result['accepted']))
        before=x.b.state();jobs=self.waves()
        self.assertTrue(jobs[-1].ack.value['target_facts']['target_control_immune'])
        self.assertEqual(x.b.state()['hp'],before['hp'])
        self.assertEqual(x.a.state()['powers'][9][0],50)
        from native_player_combat_control import controlled
        self.assertFalse(x.b.call(lambda:controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.b.e.clock())))

    def test_control_blocks_skill_and_move_allows_shouzhong_then_liyuan_cleanses(self):
        self.armed();x=self.x;self.waves()
        from native_player_combat_control import controlled
        self.assertTrue(x.b.call(lambda:controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.b.e.clock())))
        before=x.b.state();last=x.b.call(lambda:copy.deepcopy(x.b.e.last_result))
        x.b.dispatch(skill_request(18110001,605,0,actor=x.b.e.actor,direction=0.));x.flush(2)
        self.assertEqual(x.b.state()['file'],before['file'])
        self.assertEqual(x.b.call(lambda:x.b.e.last_result),last)
        position=x.b.call(lambda:x.b.c.movement.position)
        body=struct.pack('>i',2)+struct.pack('>iiiB',11000,20000,1500,0)+struct.pack('>iiiB',12000,20000,1500,0)
        body+=struct.pack('>IBfIiB',123,1,0.,500,0,0)
        replies=x.b.request(4,body)
        self.assertEqual(x.b.call(lambda:x.b.c.movement.position),position)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==7 for p in replies))
        x.b.dispatch(skill_request(18109501,606,0,actor=x.b.e.actor,direction=0.));x.flush(3)
        self.assertTrue(x.b.call(lambda:x.b.e.last_result['accepted']))
        self.assertEqual(x.b.call(lambda:x.b.e.last_result['spell']),18109501)
        self.assertTrue(x.b.call(lambda:controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.b.e.clock())))
        x.b.dispatch(skill_request(18106001,607,0,actor=x.b.e.actor,direction=0.));x.flush(3)
        self.assertTrue(x.b.call(lambda:x.b.e.last_result['accepted']))
        self.assertFalse(x.b.call(lambda:controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.b.e.clock())))
        x.b.request(4,body)
        self.assertEqual(x.b.call(lambda:x.b.c.movement.position),(11000,20000,1500,0))

    def test_candidate_control_facts_and_replaced_relation_cannot_authorize(self):
        self.armed();x=self.x;x.cast(602);x.a.pump()
        def source_boundary():
            from native_player_combat_phase import _facts
            owner=x.a.c.player_combat;source=next(iter(owner.sources.values()))
            context=dict(source.facts,target_control_immune=True,zhenwu_empowered_heguang=False,last_phase=True)
            facts=_facts(x.a.e,context,source.before_powers,602,x.a.e.generation,1,100,x.now,HEGUANG,HEGUANG,source.phase)
            self.assertNotIn('target_control_immune',facts)
            self.assertTrue(facts['zhenwu_empowered_heguang']);self.assertFalse(facts['last_phase'])
            relation=owner.relation_for(x.b.e.actor)
            forged=dataclasses.replace(relation,heguang=(3,True,True,'0'*64,'0'*64))
            with self.assertRaises(ValueError):relation.service.validate(forged,owner.lease)
        x.a.call(source_boundary);x.flush(3)

    def test_target_committing_keeps_duel_when_source_pose_expires(self):
        self.armed();x=self.x;x.cast(602);x.a.pump()
        entered=threading.Event();release=threading.Event();original=x.b.store._commit
        def blocked(draft):
            entered.set()
            if not release.wait(30):raise AssertionError('test Store release timed out')
            return original(draft)
        with patch.object(x.b.store,'_commit',side_effect=blocked),concurrent.futures.ThreadPoolExecutor(max_workers=1)as pool:
            target=pool.submit(x.b.pump)
            try:
                self.assertTrue(entered.wait(15));x.now+=1.2
                x.a.pump();self.assertEqual(self.jobs()[0].status,'target_committing')
                self.assertTrue(x.service.relations.duels)
                self.assertNotIn(x.a.c.player_combat.lease.token,x.peers.views)
            finally:release.set()
            target.result(timeout=30)
        for owner in(x.a,x.b):owner.call(owner.sample)
        x.flush(4);x.advance(1.7);x.flush(3)
        self.assertEqual(len(self.jobs()),3);self.assertTrue(all(j.status=='settled'for j in self.jobs()))
        self.assertEqual(x.a.state()['powers'][10][0],0)

    def test_restored_view_waits_for_actual_579_before_next_wave(self):
        self.armed();x=self.x;x.cast(602);x.a.pump();x.b.pump()
        self.assertEqual(self.jobs()[0].status,'acknowledged')
        x.a.call(lambda:x.peers.publish(x.a.c.player_combat.lease,None))
        x.b.pump()
        token=x.b.c.player_combat.lease.token
        self.assertFalse(any(key[0]==x.a.c.player_combat.lease.token for key in x.peers.shown[token]))
        x.now+=.81
        for owner in(x.a,x.b):owner.call(owner.sample)
        x.a.pump();self.assertEqual(len(self.jobs()),1)
        self.assertTrue(any(event=='career_description_phase_exception'and data['retry']
            and data['error']=='双方尚未确认送达原玩家入场通知'for event,data in x.a.events))
        x.b.pump();x.advance(1.1);x.flush(3)
        self.assertEqual(len(self.jobs()),3);self.assertTrue(all(j.status=='settled'for j in self.jobs()))

    def test_missing_target_view_exhausts_bounded_retry_without_new_cost(self):
        self.armed();x=self.x;x.cast(602);x.flush(3);before=x.a.state()
        x.b.call(lambda:x.peers.publish(x.b.c.player_combat.lease,None))
        with patch.object(x.b.c.fashion_youyu,'publish_current',return_value=False):
            x.advance(3.);x.flush(2)
        self.assertEqual(len(self.jobs()),1)
        self.assertIsNone(x.a.call(lambda:x.a.e.pending))
        self.assertEqual(x.a.state()['powers'][10],before['powers'][10])
        self.assertNotIn(x.a.c.player_combat.lease.token,x.service.relations.heguang_continuations)
        attempts=[data for event,data in x.a.events if event=='career_description_phase_exception']
        self.assertLessEqual(len(attempts),4);self.assertFalse(attempts[-1]['retry'])

    def test_target_disconnect_after_commit_settles_first_without_resuming(self):
        self.armed();x=self.x;x.cast(602);x.a.pump();x.b.pump()
        self.assertTrue(self.jobs()[0].target_committed);x.b.close()
        x.a.pump();self.assertEqual(self.jobs()[0].status,'settled')
        for _ in range(4):
            x.now+=.4;x.a.call(x.a.sample);x.a.pump()
        self.assertEqual(len(self.jobs()),1);self.assertEqual(x.a.state()['powers'][9][0],30)
        self.assertIsNone(x.a.call(lambda:x.a.e.pending));self.assertFalse(x.service.relations.duels)



if __name__=='__main__':unittest.main()
