"""实际双 Coordinator/socket/Store 的冲盈和光三道与控制边界。"""
import concurrent.futures,copy,dataclasses,struct,threading,unittest
from unittest.mock import patch
from static.skill_semantics import test_player_combat_session as fixture
from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request,CHONGYING
from native_player_combat_heguang import damage_fields
from native_player_combat_skills import HEGUANG
from static.world_mobs.test_world_mob_runtime import request as skill_request


class ThreeStageTests(unittest.TestCase):
    def setUp(self):
        self.x=fixture.PlayerCombatSessionTests();self.x.setUp();self.addCleanup(self.x.doCleanups)

    def armed(self,distance=100,*,wait=.2):
        x=self.x
        def ready():
            x.a.effect.powers[10]=(3,x.a.effect.powers[10][1]);x.a.c.fashion_youyu.publish_current()
        x.a.call(ready)
        x.b.call(lambda:setattr(x.b,'x',10000+distance));x.b.call(x.b.sample)
        x.flush(2);x.duel()
        x.a.dispatch(arm_request(601,x.b.role['actor_id'],x.a.role['actor_id']));x.flush(2)
        self.assertTrue(x.a.call(lambda:x.a.c.world_mobs.casts[(CHONGYING,601)]['charged']))

        x.advance(wait)

    def test_original_heguang_uses_its_own_shared_cooldowns_at_200ms(self):
        from cooldown_protocol import decode_cooldown
        self.armed(wait=.199)
        x=self.x
        raw=skill_request(18111001,602,x.b.e.actor,actor=x.a.e.actor)
        before=x.a.state()['powers']
        self.assertTrue(any(p[4:8]==bytes.fromhex('0000017d') for p in x.a.dispatch(raw)))
        self.assertEqual(x.a.state()['powers'],before)
        x.advance(.001)
        packets=x.a.dispatch(raw)
        rows=[r for p in packets if p[4:8]==bytes.fromhex('00004269')
              for r in decode_cooldown(p)[1] if r.type==0]
        self.assertCountEqual([(r.id,r.left,r.total) for r in rows],
                              [(0,1500,1500),(9,1000,1000),(44,10000,10000)])
        self.assertEqual(x.a.state()['powers'][10][0],0)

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
        for job in jobs:self.assertAlmostEqual(job.ack.value['source_modifiers']['damage_factor'],1+distance/3000)
        for ordinal,job in enumerate(jobs,1):
            source=job.request.payload['source']
            self.assertFalse(source['facts']['zhenwu_native_heguang'])
            self.assertEqual(source['caster']['skill_catalog']['nodes']['18108001']['fields'],damage_fields(ordinal))
        hits=sum(j.ack.value['hit']for j in jobs)
        slow=x.b.state()['entry']['buffs'].get(str(x.b.e.actor),{}).get('180115')
        self.assertEqual(slow is not None,jobs[0].ack.value['hit'])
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

    def test_original_heguang_checks_height_before_payment_and_uses_paid_impact_height(self):
        self.armed(100)
        x=self.x;actor=x.a.e.actor;target=x.b.e.actor;flow=602
        x.b.call(lambda:x.b.sample(height=1001));x.flush(3)
        before=x.a.state();hp=x.b.state()['hp']
        raw=skill_request(18111001,flow,target,actor=actor)
        packets=x.a.dispatch(raw);x.flush(3)
        self.assertTrue(any(p[4:8]==bytes.fromhex('0000017d') and p[12:16]==(18111001).to_bytes(4,'big') for p in packets))
        after=x.a.state()['powers']
        self.assertEqual({i:after[i] for i in(3,9,10)},
                         {i:before['powers'][i] for i in(3,9,10)})
        self.assertEqual(x.a.state()['entry']['buffs'][str(actor)]['181091'],before['entry']['buffs'][str(actor)]['181091'])
        self.assertEqual(x.b.state()['hp'],hp)
        self.assertEqual(self.jobs(),[])

        x.b.call(lambda:x.b.sample(height=1000));x.flush(3)
        x.a.dispatch(raw);x.flush(3)
        first,=self.jobs()
        self.assertTrue(first.ack.value['hit'])
        x.b.call(lambda:x.b.sample(height=1500))
        x.advance(1.7);x.flush(3)
        self.assertEqual(len(self.jobs()),3)
        self.assertTrue(all(job.ack.value['hit'] for job in self.jobs()))
        self.assertEqual(x.a.state()['powers'][10],(0,3))

    def test_paid_energy_reaches_3000cm_and_drops_at_3001cm(self):
        self.armed(100)
        x = self.x
        x.cast(602)
        x.flush(3)
        first, = self.jobs()
        self.assertTrue(first.ack.value['hit'])

        x.b.x = 13000
        x.b.call(x.b.sample)
        x.advance(.81)
        x.flush(3)
        stages = self.jobs()
        self.assertEqual(len(stages), 2, '已付款冲盈剑气原 3000 厘米边界应命中')
        self.assertTrue(stages[1].ack.value['hit'])
        self.assertEqual(stages[1].ack.value['source_modifiers']['damage_factor'], 2.)
        before = x.a.state()['powers']
        hp = x.b.state()['hp']

        x.b.x = 13001
        x.b.call(x.b.sample)
        x.advance(.81)
        x.flush(3)
        self.assertEqual(len(self.jobs()), 2)
        self.assertEqual(x.b.state()['hp'], hp)
        after=x.a.state()['powers']
        self.assertEqual({i:after[i] for i in(3,9,10)},
                         {i:before[i] for i in(3,9,10)})
        from native_player_combat_control import controlled
        self.assertFalse(x.b.call(lambda: controlled(x.b.e, state=x.b.e.state, scope=x.b.e.scope, now=x.b.e.clock())))

    def test_original_heguang_request_settles_native_phases_and_deduplicates_alias(self):
        self.armed()
        x=self.x;actor=x.a.e.actor;target=x.b.e.actor;flow=602
        original=skill_request(18111001,flow,target,actor=actor)
        marker=x.a.state()['entry']['buffs'][str(actor)]['181091']
        initial=x.a.state()['powers']
        x.sent[actor].extend(x.a.dispatch(original))
        self.assertEqual(x.a.dispatch(original),[])
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15f for p in
            x.a.dispatch(skill_request(18108001,flow,target,actor=actor))))
        x.flush(3);x.advance(1.7);x.flush(3)

        casts=[int.from_bytes(p[12:16],'big') for p in x.sent[actor]
               if int.from_bytes(p[4:8],'big')==0x15f]
        visible=[spell for spell in casts if spell in (18111001,18111101,18111401,18111201)]
        self.assertEqual(visible,[18111001,18111101,18111401,18111201])
        jobs=self.jobs()
        self.assertEqual(len(jobs),3)
        self.assertTrue(all(j.status=='settled' and j.ack.accepted and j.ack.value['hit'] for j in jobs))
        sources=[j.request.payload['source'] for j in jobs]
        self.assertTrue(all(source['facts']['zhenwu_native_heguang'] for source in sources))
        words=[source['caster']['skill_catalog']['nodes']['18108001']['fields'] for source in sources]
        self.assertEqual([tuple(row[k] for k in ('m_eLifeDamageType','m_nLifeDamageValue',
            'm_fLifeDamageFactor','m_fLifeDamageParam','m_fGongLiDamageFactor')) for row in words],
            [(8,7,.11249999701976776,.140625,0.)]*2+[(8,12,.3375000059604645,.421875,0.)])
        self.assertEqual([j.ack.value['source_modifiers']['dingli_factor'] for j in jobs],[1.,1.,2.])
        after=x.a.state()
        self.assertEqual(after['powers'][10],(0,3))
        self.assertEqual(after['powers'][9][0],initial[9][0]+30)
        self.assertEqual(after['powers'][3][0],initial[3][0]+15)
        self.assertNotIn('181091',after['entry']['buffs'].get(str(actor),{}))
        paid=[d for name,d in x.a.events if name=='zhenwu_original_heguang_request' and d['flow']==flow]
        self.assertEqual([d['marker'] for d in paid],[marker['serial']])

    def test_original_heguang_first_hit_commits_native_slow_once(self):
        from native_buff_protocol import build_buff_remove
        self.armed();x=self.x;actor=x.a.e.actor;target=x.b.e.actor
        raw=skill_request(18111001,602,target,actor=actor)
        x.a.dispatch(raw);x.a.pump();before=x.b.state()
        with patch.object(x.b.store,'_commit',side_effect=OSError('首段迟缓受方写盘失败')):
            x.b.pump()
        self.assertEqual(x.b.state()['entry'],before['entry'])
        self.assertEqual(x.b.state()['file'],before['file'])
        x.advance(.26);x.flush(4)
        job,=self.jobs();self.assertTrue(job.target_committed and job.ack.value['hit'])
        def installed():
            return x.b.state()['entry']['buffs'].get(str(target),{}).get('180115')
        mark=installed()
        self.assertEqual(mark['source'],actor)
        self.assertAlmostEqual(mark['until']-x.now,2.5)
        initial_packets=x.sent[target][:]
        hit,=(p for p in initial_packets if p[4:8]==bytes.fromhex('00000161')
               and int.from_bytes(p[24:28],'big')==180115)
        self.assertEqual(int.from_bytes(hit[41:45],'big'),2500)
        self.assertFalse(any(p[4:8]==bytes.fromhex('00000da3') and p[22]==11 for p in initial_packets))
        self.assertEqual(x.a.dispatch(raw),[])
        x.advance(1.7);x.flush(3)
        self.assertEqual(len(self.jobs()),3)
        self.assertEqual(installed(),mark)
        self.assertEqual(x.sent[target].count(hit),1)
        x.advance(mark['until']-x.now+.02);x.flush(3)
        self.assertIsNone(installed())
        self.assertIn(build_buff_remove(target,180115,mark['serial']),x.sent[target])

    def test_original_heguang_last_hit_has_decorated_float_and_down(self):
        self.armed()
        x=self.x;actor=x.a.e.actor;target=x.b.e.actor;flow=602
        x.sent[actor].extend(x.a.dispatch(skill_request(18111001,flow,target,actor=actor)))
        x.flush(3);x.advance(.81);x.flush(2)
        self.assertEqual(len(self.jobs()),2)
        x.now+=.81
        for owner in (x.a,x.b):owner.call(owner.sample)
        x.a.pump()
        before=x.b.state()
        with patch.object(x.b.store,'_commit',side_effect=OSError('冲盈和光末段写盘失败')):
            x.b.pump()
        self.assertEqual(x.b.state()['file'],before['file'])
        self.assertEqual(x.b.state()['entry'],before['entry'])
        x.advance(.26);x.flush(4)
        job=self.jobs()[-1]
        self.assertTrue(job.target_committed and job.ack.value['hit'])
        from native_player_combat_control import _lives
        def live():
            return x.b.call(lambda:{row.get('slot',row['control']):row
                                    for _,row in _lives(x.b.e,x.b.e.state,x.b.e.scope,x.b.e.clock())})
        layers=live()
        at=job.ack.value['plan']['quoted_at']
        self.assertAlmostEqual(layers['knockup']['until']-at,1.2)
        self.assertAlmostEqual(layers['shangshan_counter_down']['until']-at,2.43)
        markers=[(int.from_bytes(p[24:28],'big'),int.from_bytes(p[41:45],'big')) for p in x.sent[target]
                 if p[4:8]==bytes.fromhex('00000161') and int.from_bytes(p[24:28],'big') in (1001,1004)]
        self.assertCountEqual(markers,[(1001,2430),(1004,1200)])
        x.advance(at+1.21-x.now)
        self.assertNotIn('knockup',live())
        self.assertIn('shangshan_counter_down',live())
        x.advance(at+2.44-x.now)
        self.assertFalse(live())

    def test_original_heguang_requires_marker_and_blocks_during_five_hit_combo(self):
        x=self.x;actor=x.a.e.actor;target=x.b.e.actor;flow=602
        original=skill_request(18111001,flow,target,actor=actor)
        def reject(raw,spell):
            before=x.a.state()
            packets=x.a.dispatch(raw)
            self.assertEqual([struct.unpack_from('>IH',p,12) for p in packets
                if int.from_bytes(p[4:8],'big')==0x17d],[(spell,flow)])
            self.assertEqual(x.a.state(),before)
        reject(original,18111001)
        self.armed()
        def enter_combo():
            x.a.e.add_buff(x.a.e.state,actor,180102,5000,[])
        x.a.call(enter_combo)
        reject(original,18111001)
        x.a.call(lambda:x.a.e.state['buffs'][str(actor)].pop('180102'))
        reject(skill_request(18111401,flow,target,actor=actor),18111401)
        self.assertTrue(any(struct.unpack_from('>II',p,4)==(0x15f,0x15f)
            and int.from_bytes(p[12:16],'big')==18111001 for p in x.a.dispatch(original)))
        self.assertEqual(x.a.state()['powers'][10],(0,3))

    def test_exact_stage_deadline_is_due_without_an_extra_poll(self):
        self.armed();x=self.x;x.cast(602);x.flush(3)
        self.assertEqual(len(self.jobs()),1)
        x.advance(.8);x.flush(3)
        jobs=self.jobs()
        self.assertEqual(len(jobs),2)
        self.assertEqual([j.request.payload['source']['facts']['ordinal']for j in jobs],[1,2])

    def test_actual_miss_has_no_rewards_or_last_control(self):
        x=self.x
        def low_accuracy():
            profile=copy.deepcopy(x.a.c.profile);profile['fight'][37]=0
            return x.a.c.sync_shenbing_profile(profile)
        for packet in x.a.call(low_accuracy):x.a.send(packet)
        x.flush(2);self.armed();before=x.a.state()
        # 原计算器的三个实际随机值均高于低命中角色0.8的命中率。
        # 不替换计算器或伪造MISS回执。
        x.a.call(lambda:x.a.c.world_mobs.rng.seed(23));jobs=self.waves()
        self.assertTrue(all(not j.ack.value['hit']for j in jobs))
        self.assertNotIn('180115',x.b.state()['entry']['buffs'].get(str(x.b.e.actor),{}))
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
        x.advance(2.44);x.flush(2)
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
        self.assertEqual([j.ack.value['source_modifiers']['damage_factor']for j in jobs],[1+100/3000]*3)
        self.assertEqual(jobs[-1].ack.value['source_modifiers']['dingli_factor'],2.)
        self.assertEqual(x.a.state()['powers'][10][0],0)

    def test_new_skill_after_second_ack_cancels_unissued_third_wave(self):
        self.armed();x=self.x;x.cast(602);x.flush(3);x.advance(.81);x.flush(2)
        self.assertEqual(len(self.jobs()),2)
        x.advance(.19)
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

    def test_original_heguang_negative_ack_preserves_failure_id(self):
        self.armed()
        x=self.x;actor=x.a.e.actor;flow=602
        x.a.dispatch(skill_request(18111001,flow,x.b.e.actor,actor=actor))
        x.a.pump()
        x.b.call(lambda:x.service.relations.finish(x.b.c.player_combat.lease,'test_negative_ack'))
        x.flush(4);x.advance(2.);x.flush(2)
        job,=self.jobs()
        self.assertFalse(job.ack.accepted)
        self.assertIn((18111001,flow),[struct.unpack_from('>IH',p,12) for p in x.sent[actor]
            if int.from_bytes(p[4:8],'big')==0x17d])
        self.assertIsNone(x.a.call(lambda:x.a.e.pending))
        self.assertEqual(x.a.state()['powers'][10],(0,3))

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

    def test_slow_third_store_preserves_both_control_durations_after_install(self):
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
        layers=x.b.state()['entry']['status']['player_control_layers']
        self.assertEqual(layers['knockup']['until'],installed_at+1.2)
        self.assertEqual(layers['shangshan_counter_down']['until'],installed_at+2.43)
        self.assertIsInstance(x.b.call(lambda:getattr(x.b.e,ATTR)),Lease)
        x.advance(1.21)
        self.assertTrue(x.b.call(lambda:controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.b.e.clock())))
        self.assertIsNone(x.b.call(lambda:getattr(x.b.e,ATTR,None)))
        x.advance(1.23)
        self.assertFalse(x.b.call(lambda:controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.b.e.clock())))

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

    def test_paid_ruoshui_blocks_native_foreign_knockup_on_empowered_last_wave(self):
        from native_player_combat_control import controlled, superarmor

        self.armed()
        x = self.x
        b = x.b
        x.cast(602)
        x.flush(3)
        x.advance(.81)
        x.flush(2)
        self.assertEqual(len(self.jobs()), 2)
        x.advance(.60)
        b.dispatch(skill_request(18110001, 604, 0, actor=b.e.actor, direction=0.))
        x.flush(2)
        self.assertTrue(b.call(lambda: b.e.last_result['accepted']))
        before = b.state()
        guard = before['entry']['career_semantics']['0']['statuses']['shangshan_guard']
        before_cancel = b.call(lambda: b.e.cancellation_serial)
        x.advance(.21)
        x.flush(4)
        self.assertEqual(len(self.jobs()), 3)
        last = self.jobs()[-1]
        self.assertTrue(last.target_committed and last.ack.accepted and last.ack.value['hit'])
        self.assertLess(last.ack.value['plan']['quoted_at'], guard['until'])
        self.assertEqual(last.ack.value['plan']['damage'], 0)
        self.assertEqual(b.state()['hp'], before['hp'])
        self.assertTrue(last.ack.value['target_facts']['target_control_immune'])
        self.assertFalse(b.call(lambda: controlled(b.e, state=b.e.state, scope=b.e.scope, now=b.e.clock())))
        self.assertFalse(b.call(lambda: superarmor(b.e, b.e.state, b.e.scope, b.e.clock())))
        self.assertEqual(b.call(lambda: b.e.cancellation_serial), before_cancel)
        self.assertNotIn('1004', b.state()['entry']['buffs'].get(str(b.e.actor), {}))
        pursuit = b.state()['entry']['career_semantics']['0']['statuses']['shangshan_pursuit']
        self.assertEqual((pursuit['target'], pursuit['original_incoming_event']),
                         (x.a.e.actor, last.request.token))

    def test_paid_liyuan_prevents_control_and_keeps_actual_hit_resources(self):
        # The attacker stays outside Liyuan suppression while the defender is at its center.
        self.armed(distance=500);x=self.x
        x.b.dispatch(skill_request(18106001,604,0,actor=x.b.e.actor,direction=0.));x.flush(3)
        self.assertTrue(x.b.call(lambda:x.b.e.last_result['accepted']))
        before=x.b.state();jobs=self.waves()
        self.assertTrue(jobs[-1].ack.value['target_facts']['target_control_immune'])
        after=x.b.state()
        self.assertEqual(after['hp'],before['hp'])
        self.assertEqual(after['powers'][3],before['powers'][3])
        self.assertNotIn('180115',after['entry']['buffs'].get(str(x.b.e.actor),{}))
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
        x.advance(.5)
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
