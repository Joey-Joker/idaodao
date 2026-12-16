"""真实双Coordinator的冲盈微明付款、连续输入与驱影强化。"""
import copy,random,unittest
from dataclasses import replace
from unittest.mock import patch
from static.skill_semantics import test_player_combat_weiming_driver as fixture
from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request,CHONGYING
from static.world_mobs.test_world_mob_runtime import request
from native_player_combat_skills import WEIMING,DRIVER,LEAVES


class ChongyingWeimingTests(unittest.TestCase):
    def setUp(self):
        self.x=fixture.PlayerWeimingDriverTests();self.x.setUp();self.addCleanup(self.x.doCleanups)

    def arm(self,flow=300,*,public_war=False):
        x=self.x
        def powers():
            x.a.effect.powers[9]=(100,x.a.effect.powers[9][1])
            x.a.effect.powers[10]=(3,x.a.effect.powers[10][1])
            x.a.c.fashion_youyu.publish_current()
        x.a.call(powers)
        if public_war:x.declare_public_war()
        else:x.duel()
        x.a.dispatch(arm_request(flow,0,x.a.role['actor_id']));x.flush(3)
        self.assertTrue(x.a.call(lambda:x.a.c.world_mobs.casts[(CHONGYING,flow)]['charged']))
        self.assertEqual(x.a.state()['powers'][10][0],3)
        x.advance(.2)

    def test_armed_first_cast_consumes_three_yang_body_normal_driver_double_once(self):
        x=self.x;self.arm();raw,_=x.cast(301);x.settle()
        self.assertEqual(x.a.state()['powers'][10][0],0)
        self.assertNotIn('chongying_armed',x.a.state()['entry']['career_semantics']['0']['statuses'])
        body=next(iter(x.service.transfers.jobs.values()))
        self.assertEqual(body.request.payload['source']['career']['damage_factor'],1.)
        before=x.a.state();driver_raw,_=x.driver()
        import native_player_combat_damage as damage
        quote=damage.quote;comparison=[]
        def measured(*args,**kwargs):
            rng=random.Random();rng.setstate(kwargs['rng'].getstate())
            baseline=quote(*args,**dict(kwargs,rng=rng,career_modifiers=replace(kwargs['career_modifiers'],damage_factor=1.)))
            actual=quote(*args,**kwargs)
            comparison.append((baseline['incoming_damage'],actual['incoming_damage']))
            return actual
        with patch.object(damage,'quote',side_effect=measured):x.finish_driver()
        jobs=x.driver_jobs()
        self.assertEqual([j.request.payload['source']['facts']['phase']for j in jobs],list(LEAVES[WEIMING][1:]))
        self.assertTrue(all(j.status=='settled'and j.target_committed for j in jobs))
        self.assertTrue(all(j.request.payload['source']['career']['damage_factor']==2. for j in jobs))
        self.assertEqual(x.a.state()['powers'][9][0],before['powers'][9][0]-50)
        self.assertEqual(x.a.state()['powers'][10][0],1)
        self.assertEqual(len(comparison),4)
        self.assertTrue(any(b>0 for b,_ in comparison))
        self.assertTrue(all(abs(actual-base*2)<=2 for base,actual in comparison),comparison)
        saved=x.saved(x.b);powers=x.a.state()['powers'];x.a.dispatch(raw);x.a.dispatch(driver_raw);x.flush(3)
        self.assertEqual(x.saved(x.b),saved);self.assertEqual(x.a.state()['powers'],powers)

    def test_three_yang_cost_remains_cast_only_under_receiver_store_retry(self):
        x=self.x;self.arm();x.submitted(311);before=x.a.state();target=x.b.state()
        self.assertEqual(before['powers'][10][0],0)
        with patch.object(x.b.store,'_commit',side_effect=OSError('chongying actual receiver Store')):
            x.b.pump();x.a.pump()
        self.assertEqual(x.a.state()['powers'],before['powers']);self.assertEqual(x.b.state()['file'],target['file'])
        x.advance(.26);x.settle();self.assertEqual(x.a.state()['powers'][10][0],0)
        self.assertTrue(next(iter(x.service.transfers.jobs.values())).target_committed)

    def test_continued_series_after_five_seconds_keeps_driver_empowerment(self):
        x=self.x;self.arm();start=x.now
        for flow in range(321,325):
            x.cast(flow);x.settle()
            if flow<324:x.advance(1.)
        self.assertGreater(x.now-start,5.)
        self.assertEqual(x.a.state()['powers'][10][0],0)
        self.assertFalse(any(k.startswith('empowered:')for k in x.a.state()['entry']['career_semantics']['0']['statuses']))
        x.driver();x.finish_driver();jobs=x.driver_jobs();self.assertEqual(len(jobs),1)
        self.assertEqual(jobs[0].request.payload['source']['career']['damage_factor'],2.)

    def test_new_manual_series_does_not_inherit_old_empowerment(self):
        x=self.x;self.arm();x.cast(331);x.settle();x.advance(20.1)
        x.cast(332);x.settle();x.driver();x.finish_driver()
        self.assertTrue(all(j.request.payload['source']['career']['damage_factor']==1. for j in x.driver_jobs()))

    def test_changed_paid_marker_cannot_grant_driver_empowerment(self):
        x=self.x;x.yin();x.duel();x.cast(341);x.settle()
        paid=x.a.call(lambda:x.a.e._career_driver_parent.window.paid)
        paid.plan['original_manual_chain']['zhenwu_empowered']=True
        before=x.a.state()
        x.a.dispatch(request(DRIVER,342,x.b.role['actor_id'],actor=x.a.role['actor_id'],direction=0.))
        self.assertIsNot(x.a.call(lambda:x.a.c.world_mobs.casts.get((DRIVER,342),{}).get('charged')),True)
        self.assertEqual(x.a.state()['powers'],before['powers']);self.assertFalse(x.driver_jobs())

    def test_failed_cast_store_keeps_three_yang_armed_and_can_retry_new_input(self):
        x=self.x;self.arm();before=x.a.state()
        raw=request(WEIMING,351,x.b.role['actor_id'],actor=x.a.role['actor_id'],direction=0.)
        with patch.object(x.a.store,'_commit',side_effect=OSError('chongying actual cast Store')):
            x.a.dispatch(raw)
        after=x.a.state()
        self.assertEqual(after['file'],before['file']);self.assertEqual(after['powers'],before['powers'])
        self.assertEqual(after['entry'],before['entry']);self.assertEqual(after['cooldowns'],before['cooldowns'])
        self.assertFalse(x.service.transfers.jobs)
        x.cast(352);x.settle();self.assertEqual(x.a.state()['powers'][10][0],0)

    def test_paid_combo_uses_450cm_continuation_range_and_preserves_retry(self):
        self.arm()
        x=self.x;actor=x.a.e.actor;target=x.b.e.actor
        x.cast(371);x.settle()
        raw=request(WEIMING,372,target,actor=actor,direction=0.)
        before=x.a.state();hp=x.b.state()['hp']
        for distance,height in ((451,0),(300,301)):
            x.b.x=x.a.x+distance;x.b.call(lambda:x.b.sample(height=height));x.flush(2)
            rejected=x.a.dispatch(raw)
            self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in rejected))
            after=x.a.state()
            self.assertEqual((after['powers'],after['entry'],after['cooldowns'],after['file']),
                             (before['powers'],before['entry'],before['cooldowns'],before['file']))
            self.assertEqual(x.b.state()['hp'],hp)
        for segment in range(2,6):
            flow=370+segment
            height=300 if segment==3 else 0
            x.b.x=x.a.x+(300 if height else 450)
            x.b.call(lambda:x.b.sample(height=height));x.flush(2)
            x.a.call(lambda:x.a.c.world_mobs.rng.seed(11))
            replies=x.a.dispatch(request(WEIMING,flow,target,actor=actor,direction=0.))
            self.assertTrue(x.a.call(lambda:x.a.c.world_mobs.casts.get((WEIMING,flow),{}).get('charged')),
                            ([int.from_bytes(p[4:8],'big') for p in replies],x.a.events[-7:]))
            x.a.pump();x.ground();x.flush(3)
            x.settle()
            job,=(j for j in x.service.transfers.jobs.values() if j.request.payload['source']['facts']['flow']==flow)
            self.assertTrue(job.target_committed and job.ack.accepted)
            facts=job.request.payload['source']['facts']
            self.assertEqual(facts['input_segment'],segment)
            self.assertEqual(facts['target_position'][2]-facts['position'][2],height)
            self.assertEqual(job.request.payload['source']['caster']['skill_catalog']['nodes'][str(LEAVES[WEIMING][segment-1])]
                ['selection']['distanceMax'],450)
            self.assertLess(x.b.state()['hp'][0],hp[0])
            hp=x.b.state()['hp']
            self.assertEqual(x.a.state()['powers'][10],(0,3))
            self.assertEqual(x.a.state()['cooldowns'][WEIMING],before['cooldowns'][WEIMING])

    def test_original_weiming_requires_paid_arm_and_completes_five_original_inputs(self):
        x=self.x;actor=x.a.e.actor;target=x.b.e.actor
        def cast(spell,flow):
            raw=request(spell,flow,target,actor=actor,direction=0.)
            replies=x.a.dispatch(raw);x.sent[actor].extend(replies)
            return raw,replies
        def spells(packets,opcode):
            return [int.from_bytes(p[12:16],'big') for p in packets if int.from_bytes(p[4:8],'big')==opcode]
        _,failure=cast(18104001,391)
        self.assertEqual(spells(failure,0x17d),[18104001])
        self.arm()
        x.buff(x.b,161140);x.buff(x.b,1057);x.flush(2)
        initial=x.a.state()
        for index,flow in enumerate(range(391,396)):
            raw,packets=cast(18104001,flow)
            self.assertIn(18104001,spells(packets,0x15f),x.a.events[-8:])
            self.assertEqual(x.a.dispatch(raw),[])
            if not index:
                before=x.a.state()
                self.assertEqual(spells(cast(18104001,392)[1],0x17d),[18104001])
                self.assertEqual(x.a.state()['powers'],before['powers'])
            before_hit=x.b.state()
            layers=before_hit['entry']['status'].get('player_control_layers',{})
            self.assertFalse(any(row['source_flow']==flow for row in layers.values()))
            if index==4:
                failed=[]
                def fail_final(draft):
                    failed.append(draft.powers[0])
                    raise OSError('微明第五段受方写盘失败')
                with patch.object(x.b.store,'_commit',side_effect=fail_final):
                    x.flush(4);x.ground();x.advance(.1);x.flush(3)
                    self.assertTrue(failed,x.a.events[-8:])
                    self.assertEqual(x.b.state()['hp'],before_hit['hp'])
                    layers=x.b.state()['entry']['status'].get('player_control_layers',{})
                    self.assertFalse(any(row['source_flow']==flow for row in layers.values()))
                x.advance(.26)
            x.settle()
            job,=(j for j in x.service.transfers.jobs.values()
                  if j.request.payload['source']['facts']['flow']==flow and not j.request.key.startswith('weiming-shadow:'))
            self.assertTrue(job.target_committed and job.ack.accepted)
            self.assertEqual(job.request.payload['source']['facts']['input_segment'],index+1)
            self.assertTrue(job.request.payload['source']['facts']['zhenwu_native_weiming'])
            source=x.a.call(lambda:__import__('native_changsheng_five_source')._rows(x.a.e)[WEIMING])
            at=source.cast.mechanic_context['now']
            self.assertAlmostEqual(source.eligible_at-at,(1.13,1.,.73,1.63,1.5)[index])
            self.assertAlmostEqual(source.until-at,(1.63,1.5,1.23,2.13,1.5)[index])
            self.assertEqual(x.a.state()['powers'][10],(0,3))
            if not index:
                buffs=x.b.state()['entry']['buffs'][str(target)]
                self.assertNotIn('161140',buffs)
                self.assertIn('1057',buffs)
                before=x.a.state()
                _,ordinary=cast(WEIMING,392)
                self.assertEqual(spells(ordinary,0x17d),[WEIMING])
                _,driver=cast(DRIVER,393)
                self.assertEqual(spells(driver,0x17d),[DRIVER])
                self.assertEqual(x.a.state()['powers'],before['powers'])
        layers=x.b.state()['entry']['status']['player_control_layers']
        row=layers['shangshan_counter_down']
        self.assertEqual((row['source'],row['source_actor'],row['source_flow']),(WEIMING,actor,395))
        self.assertAlmostEqual(row['until'],job.ack.value['plan']['quoted_at']+2.)
        self.assertGreater(row['until'],x.now)
        markers=[(int.from_bytes(p[24:28],'big'),int.from_bytes(p[41:45],'big')) for p in x.sent[target]
                 if p[4:8]==bytes.fromhex('00000161') and int.from_bytes(p[24:28],'big') in (1001,1004)]
        self.assertEqual([row for row in markers if row[1] in (1000,2000)],[(1001,2000),(1004,1000)])
        phases=[s for s in spells(x.sent[actor],0x15f) if 18104101<=s<=18104501]
        self.assertEqual(phases,[18104101,18104201,18104301,18104401,18104501])
        self.assertGreater(x.a.state()['cooldowns'][WEIMING],x.now)
        self.assertEqual(initial['powers'][10],(3,3))
        self.assertEqual(spells(cast(18104001,396)[1],0x17d),[18104001])

    def test_original_weiming_player_shadow_hits_survive_next_input_and_settle_once(self):
        x=self.x;self.arm();actor=x.a.e.actor;target=x.b.e.actor
        initial=x.b.state()['hp'][0];flows=range(431,436)
        attempted=[];commit=x.b.store._commit
        def refuse_first_third_shadow(draft):
            job=next((j for j in children() if j.status=='target_committing'),None)
            if job is not None and job.request.payload['source']['facts']['weiming_shadow_skill']==18114301:
                attempted.append(x.b.store.state)
                if len(attempted)==1:raise OSError('微明第三段影击受方写盘失败')
                self.assertIs(attempted[0],attempted[1])
                self.assertFalse(job.target_committed)
                self.assertIsNone(job.ack)
            commit(draft)
        def children():
            return [j for j in x.service.transfers.jobs.values() if j.request.key.startswith('weiming-shadow:')]
        for index,flow in enumerate(flows):
            raw=request(18104001,flow,target,actor=actor,direction=0.)
            packets=x.a.dispatch(raw);x.sent[actor].extend(packets)
            self.assertIn(18104001,[int.from_bytes(p[12:16],'big') for p in packets
                                    if p[4:8]==bytes.fromhex('0000015f')],x.a.events[-8:])
            self.assertEqual(x.a.dispatch(raw),[])
            if index==2:
                with patch.object(x.b.store,'_commit',side_effect=refuse_first_third_shadow):
                    x.settle()
                    x.advance(.26);x.flush(3)
                self.assertEqual(len(attempted),2)
            else:x.settle()
            if index==0:self.assertEqual(children(),[])
            if index==1:
                self.assertEqual([j.request.payload['source']['facts']['weiming_shadow_skill'] for j in children()],
                                 [18114201,18114101])
        x.advance(1.3);x.flush(5)
        jobs=[j for j in x.service.transfers.jobs.values()
              if j.request.payload['source']['facts']['flow'] in flows]
        shadows=children()
        self.assertEqual([j.request.payload['source']['facts']['weiming_shadow_skill'] for j in shadows],
                         [18114201,18114101,18114301,18114401,18114501])
        self.assertEqual(len(jobs),10)
        self.assertTrue(all(j.target_committed and j.status=='settled' for j in jobs))
        body=[j for j in jobs if j not in shadows]
        first=next(j.request for j in shadows
                   if j.request.payload['source']['facts']['weiming_shadow_skill']==18114101)
        self.assertGreater(first.created,body[1].request.payload['source']['facts']['now'])
        self.assertGreaterEqual(first.created+1e-6,body[0].request.payload['source']['facts']['now']+1.3)
        self.assertTrue(all(j.ack.value['plan']['damage']>0 for j in shadows))
        from native_career_public_combat import NS,SECONDS
        latest=max(j.ack.value['plan']['quoted_at'] for j in jobs if j.ack.value['plan']['damage']>0)
        for owner in (x.a,x.b):
            self.assertEqual(owner.state()['entry']['status'][NS]['until'],latest+SECONDS)
        markers=[(int.from_bytes(p[24:28],'big'),int.from_bytes(p[41:45],'big')) for p in x.sent[target]
                 if p[4:8]==bytes.fromhex('00000161')]
        for marker in ((1001,2115),(1004,1300),(1051,813),(1005,2500),(1006,1069)):
            self.assertEqual(markers.count(marker),1,markers)
        self.assertEqual(initial-x.b.state()['hp'][0],sum(j.ack.value['plan']['damage'] for j in jobs))
        self.assertEqual(x.a.state()['powers'][10],(0,3))
        from native_dungeon_packets import _cast_layout
        visuals=[(int.from_bytes(p[12:16],'big'),p) for p in x.sent[actor] if p[4:8]==bytes.fromhex('0000015f')]
        shadow_visuals=[(sid,p) for sid,p in visuals if 18114101<=sid<=18114501]
        self.assertEqual([sid for sid,_ in shadow_visuals],[18114201,18114101,18114301,18114401,18114501])
        for _,packet in shadow_visuals:
            targets,_,_,tags=_cast_layout(packet)
            self.assertEqual(targets,[target])
            self.assertIn(57,tags)
            self.assertIn(37,tags)
            self.assertIn(bytes((57,1,0)),packet)

    def test_original_weiming_shadow_rechecks_target_161140_after_body_store(self):
        x=self.x;self.arm();actor=x.a.e.actor;target=x.b.e.actor
        for flow in (441,442,443):
            raw=request(18104001,flow,target,actor=actor,direction=0.)
            x.sent[actor].extend(x.a.dispatch(raw))
            if flow!=443:x.settle()
        for _ in range(14):
            x.ground();x.a.pump();x.b.pump()
            body=next((j for j in x.service.transfers.jobs.values() if j.request.payload['source']['facts']['flow']==443),None)
            if body is not None and body.status=='acknowledged':break
            x.advance(.04)
        self.assertIsNotNone(body)
        self.assertEqual(body.status,'acknowledged')
        self.assertTrue(body.target_committed)
        x.buff(x.b,161140)
        hp=x.b.state()['hp']
        x.flush(5)
        child,=(j for j in x.service.transfers.jobs.values() if j.request.key.startswith('weiming-shadow:')
               and j.request.payload['source']['facts']['flow']==443)
        self.assertEqual(child.status,'settled')
        self.assertFalse(child.target_committed or child.ack.accepted)
        self.assertEqual(child.ack.error,'微明影击原受方条件阻止命中')
        self.assertEqual(x.b.state()['hp'],hp)
        self.assertFalse(any(p[4:8]==bytes.fromhex('0000015f') and int.from_bytes(p[12:16],'big')==18114301
                             for p in x.sent[actor]))

    def test_original_weiming_shadow_can_defeat_public_war_target_once(self):
        x=self.x;self.arm(public_war=True);actor=x.a.e.actor;target=x.b.e.actor
        raw=request(18104001,451,target,actor=actor,direction=0.)
        x.sent[actor].extend(x.a.dispatch(raw))
        x.settle()
        self.assertEqual(len(x.service.transfers.jobs),1)
        def lower_hp():
            draft=copy.deepcopy(x.b.store.state)
            draft.powers[0]=(1,draft.powers[0][1])
            x.b.store._commit(draft)
            x.b.c.active[2]._restore()
        x.b.call(lower_hp);x.flush()
        x.advance(.27);x.flush(5)
        child,=(j for j in x.service.transfers.jobs.values() if j.request.key.startswith('weiming-shadow:'))
        plan=child.ack.value['plan']
        self.assertTrue(child.target_committed and plan['killed'])
        self.assertEqual((plan['original_numeric_leaf'],plan['damage'],plan['receiver_policy']),
                         (18114101,1,'family free war'))
        self.assertEqual(x.b.state()['hp'][0],0)
        self.assertTrue(x.b.call(lambda:x.b.store.state.social['free_war_revive_at']))
        self.assertFalse(x.service.relations.duels)
        x.a.dispatch(raw);x.advance(.4);x.flush(3)
        self.assertEqual(len(x.service.transfers.jobs),2)
        self.assertEqual(x.a.state()['powers'][10],(0,3))

    def test_original_weiming_rechecks_target_161140_on_second_phase(self):
        x=self.x;self.arm();actor=x.a.e.actor;target=x.b.e.actor
        def cast(flow):
            p=request(18104001,flow,target,actor=actor,direction=0.)
            replies=x.a.dispatch(p)
            self.assertTrue(any(p[4:8]==bytes.fromhex('0000015f')
                and int.from_bytes(p[12:16],'big')==18104001 for p in replies))
        cast(400);x.settle()
        x.buff(x.b,161140);x.flush(2)
        hp=x.b.state()['hp'];powers=x.a.state()['powers']
        cast(401)
        x.a.pump();x.ground();x.flush(3)
        failures=[data for name,data in x.a.events if name=='career_description_phase_exception'
                  and data.get('flow')==401]
        self.assertTrue(any(f['error']=='original_NeedsStatusFunc_blocked' for f in failures),x.a.events[-9:])
        self.assertEqual(x.b.state()['hp'],hp)
        self.assertEqual(x.a.state()['powers'],powers)
        self.assertEqual(len(x.service.transfers.jobs),1)

    def test_armed_but_insufficient_yang_never_pays_or_starts(self):
        x=self.x;self.arm()
        def reduce():
            x.a.effect.powers[10]=(2,x.a.effect.powers[10][1]);x.a.c.fashion_youyu.publish_current()
        x.a.call(reduce);before=x.a.state()
        x.a.dispatch(request(WEIMING,361,x.b.role['actor_id'],actor=x.a.role['actor_id'],direction=0.))
        after=x.a.state()
        self.assertEqual(after['file'],before['file']);self.assertEqual(after['powers'],before['powers'])
        self.assertEqual(after['entry'],before['entry']);self.assertEqual(after['cooldowns'],before['cooldowns'])
        self.assertFalse(x.service.transfers.jobs)


if __name__=='__main__':unittest.main()
