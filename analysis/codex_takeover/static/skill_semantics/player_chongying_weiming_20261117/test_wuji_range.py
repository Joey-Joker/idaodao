"""无迹武曲租约对原冲盈微明本体的付款边界；动态用例由主线程串行执行。"""
import copy,unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

import native_player_combat_weiming as weiming
import native_career_manual_groups as groups
from native_player_combat_skills import WEIMING,LEAVES
from native_zhenwu_mechanics import WUJI_WEIMING_RANGE_STATUS


class WujiRangeRowsTests(unittest.TestCase):
    def setUp(self):
        self.now=100.
        self.profile=dict(id=0,_description_semantics_enabled=True,
            _knack_deco_groups=[18114100],deco_ids=[18114100,18114101])
        self.state=dict(career_semantics={'0':dict(statuses={
            WUJI_WEIMING_RANGE_STATUS:dict(source=18114001,started=100.,until=102.5)})})
        self.scope=(1,2,3,0)
        self.root=dict(cdLength=20000,costMP=0,subSkills=dict(values=list(LEAVES[WEIMING])))
        self.shadow_actor=(0x1f<<48)|7
        shadow=NS(actor=self.shadow_actor,created=True,owner=1,bindings=[(0,self.shadow_actor)],
                  place=lambda *args:b'placed')
        self.entry=NS(actor=1,profile=self.profile,clock=lambda:self.now,
            fresh_state=lambda scope:copy.deepcopy(self.state),
            row=lambda root:copy.deepcopy(self.root),rows={WEIMING:self.root},
            stage_row=lambda root,leaf:dict(id=leaf,functions={},
                selection=dict(distanceMin=0,distanceMax=250,heightMax=300)),
            data=dict(entries={WEIMING:dict(mode='chain')}),
            _career_cast_owner=NS(c=NS(shadow=shadow)))

    def proposal(self,index):
        mark=dict(index=index,combo_key='wuji-range-test',series='wuji-range-test',zhenwu_empowered=True,
                  **{weiming.NATIVE:True})
        context=dict(root=WEIMING,flow=200+index,generation=1,now=self.now,scope=self.scope,
                     position=(1000,1000,3000,0),wire_position=(1000,1000,1500,0),
                     actual_manual_input=mark)
        plan=dict(spell=WEIMING,state=copy.deepcopy(self.state),packets=[],direction=0.,
                  stages=[dict(skill=leaf,row=self.entry.stage_row(WEIMING,leaf))
                          for leaf in LEAVES[WEIMING]])
        previous=NS(sequence=NS(plan=dict(stages=[dict(weiming_shadow=(self.shadow_actor,context['position']))])))
        with (patch.object(groups,'_candidate',return_value=mark),
              patch.object(groups,'_source',return_value=previous if index else None),
              patch.object(weiming,'native_combo',return_value=previous)):
            return groups.adapt(self.entry,plan,context)

    def test_all_five_native_body_rows_match_preview_and_live_lease(self):
        for index,leaf in enumerate(LEAVES[WEIMING]):
            for at,extra in ((99.999,0),(100.,200),(102.499,200),(102.5,0),(102.501,0)):
                with self.subTest(index=index,at=at):
                    self.now=at
                    with (patch.object(groups,'empowered_next',return_value=leaf if index else None),
                          patch.object(weiming,'routed',return_value=True)):
                        preview=weiming.preview_row(self.entry,dict(scope=self.scope,flow=200+index))
                    plan=self.proposal(index);stage,=plan['stages']
                    expected=(250 if index==0 else 450)+extra
                    self.assertEqual(preview['selection']['distanceMax'],expected)
                    self.assertEqual(stage['row']['selection']['distanceMax'],expected)
                    self.assertEqual(stage['wire_skill'],weiming.WIRE_STAGES[index])
                    self.assertEqual(stage['row']['selection']['heightMax'],300)
                    mark=plan[groups.MARKER]
                    self.assertEqual(mark.get(weiming.WUJI_RANGE_AT),at if extra else None)

    def test_continuation_rechecks_expiry_instead_of_reusing_first_paid_range(self):
        self.now=102.499
        first=self.proposal(0)
        self.assertEqual(first['stages'][0]['row']['selection']['distanceMax'],450)
        self.now=102.5
        continuation=self.proposal(1)
        self.assertNotIn(weiming.WUJI_RANGE_AT,continuation[groups.MARKER])
        self.assertEqual(continuation['stages'][0]['row']['selection']['distanceMax'],450)
        self.assertEqual(first['stages'][0]['row']['selection']['distanceMax'],450)
        self.assertEqual(first[groups.MARKER][weiming.WUJI_RANGE_AT],102.499)
        source=NS(owner=self.entry._career_cast_owner,index=0,root=WEIMING,sequence=NS(plan=first))
        phase=dict(root=WEIMING,ordinal=1,career_sequence=NS(sequence=source.sequence,ordinal=1))
        self.entry.issued={'body':phase}
        with (patch.object(groups,'_module',return_value=NS(_rows=lambda entry:{WEIMING:source})),
              patch.object(groups,'_live',return_value=first[groups.MARKER])):
            facts=groups.phase_facts(source.owner,self.entry,phase,first['stages'][0]['row'],dict(now=self.now))
        self.assertEqual(facts[weiming.WUJI_RANGE_AT],102.499)
        self.assertTrue(facts[weiming.NATIVE])

    def test_wrong_wuji_source_or_unselected_knack_grants_no_native_range(self):
        for source,selected in ((18103001,True),(18114001,False)):
            with self.subTest(source=source,selected=selected):
                self.state['career_semantics']['0']['statuses'][WUJI_WEIMING_RANGE_STATUS]['source']=source
                self.profile['_knack_deco_groups']=[18114100] if selected else []
                for index in (0,1):
                    plan=self.proposal(index)
                    self.assertNotIn(weiming.WUJI_RANGE_AT,plan[groups.MARKER])
                    self.assertEqual(plan['stages'][0]['row']['selection']['distanceMax'],250 if index==0 else 450)


class WujiRangeOriginalEntryTests(unittest.TestCase):
    def setUp(self):
        from static.skill_semantics.player_wuji_20261117.test_main import PlayerWujiTests
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
        self.wuji=PlayerWujiTests();self.wuji.setUp();self.addCleanup(self.wuji.doCleanups)
        self.x=x=self.wuji.x
        select_knack(x,44702,18114100)
        self.wuji.ready();self.wuji.cast();self.assertTrue(self.wuji.finish().ack.accepted)
        self.until=x.a.state()['entry']['career_semantics']['0']['statuses'][WUJI_WEIMING_RANGE_STATUS]['until']
        x.a.call(lambda:x.a.effect.powers.update({10:(3,3)}))
        x.a.dispatch(arm_request(1500,0,x.a.e.actor));x.flush(2)

    def position(self,distance,height=0):
        x=self.x
        x.b.x=x.a.call(lambda:x.a.c.world_mobs._sample()['physical_position'][0])+distance
        x.b.call(lambda:x.b.sample(height=height));x.flush(2)

    def cast(self,flow):
        from static.world_mobs.test_world_mob_runtime import request
        x=self.x
        return x.a.dispatch(request(weiming.ORIGINAL_ROOT,flow,x.b.e.actor,actor=x.a.e.actor,direction=0.))

    def body_job(self,flow):
        return next((job for job in self.x.service.transfers.jobs.values()
            if job.request.payload['source']['facts']['root']==WEIMING
            and job.request.payload['source']['facts']['flow']==flow
            and not job.request.key.startswith('weiming-shadow:')),None)

    def finish(self,flow):
        x=self.x
        for _ in range(20):
            x.ground();x.flush(2)
            job=self.body_job(flow)
            if job is not None and job.status=='settled':break
            x.advance(.1)
        self.assertIsNotNone(job,(x.a.events[-8:],x.b.events[-8:]))
        self.assertEqual(job.status,'settled',job.ack)
        self.assertTrue(job.target_committed and job.ack.accepted,job.ack)
        source=x.a.call(lambda:__import__('native_changsheng_five_source')._rows(x.a.e)[WEIMING])
        if x.now<=source.eligible_at:x.advance(source.eligible_at-x.now+.001)
        return job

    def assert_rejected_without_payment(self,flow):
        x=self.x;before=x.a.state();hp=x.b.state()['hp']
        packets=self.cast(flow)
        self.assertTrue(any(p[4:8]==bytes.fromhex('0000017d')
            and int.from_bytes(p[12:16],'big')==weiming.ORIGINAL_ROOT for p in packets))
        after=x.a.state()
        self.assertEqual((after['powers'],after['entry'],after['cooldowns'],after['file']),
                         (before['powers'],before['entry'],before['cooldowns'],before['file']))
        self.assertEqual(x.b.state()['hp'],hp)
        self.assertIsNone(self.body_job(flow))

    def test_original_entry_450_650_boundaries_expiry_and_fixed_shadow_reach(self):
        x=self.x
        for distance,height in ((451,0),(300,301)):
            self.position(distance,height);self.assert_rejected_without_payment(1501)
        self.position(450);self.cast(1501);first=self.finish(1501)
        self.assertEqual(x.a.state()['powers'][10],(0,3))
        self.assertLess(x.now,self.until)
        self.position(651);self.assert_rejected_without_payment(1502)
        self.position(650);self.cast(1502);second=self.finish(1502)
        for job,leaf,reach in ((first,18103101,450),(second,18103201,650)):
            source=job.request.payload['source']
            self.assertTrue(source['facts'][weiming.NATIVE])
            self.assertLess(source['facts'][weiming.WUJI_RANGE_AT],self.until)
            self.assertEqual(source['caster']['skill_catalog']['nodes'][str(leaf)]['selection']['distanceMax'],reach)
        self.assertFalse(any(job.target_committed and job.ack.accepted
            for job in x.service.transfers.jobs.values() if job.request.key.startswith('weiming-shadow:')
            and job.request.payload['source']['facts']['weiming_shadow_skill']==18114201))
        if x.now<self.until:x.advance(self.until-x.now)
        self.position(451);self.assert_rejected_without_payment(1503)
        self.position(450);self.cast(1503);third=self.finish(1503)
        source=third.request.payload['source']
        self.assertNotIn(weiming.WUJI_RANGE_AT,source['facts'])
        self.assertEqual(source['caster']['skill_catalog']['nodes']['18103301']['selection']['distanceMax'],450)

    def test_paid_before_expiry_keeps_range_during_receiver_store_retry(self):
        x=self.x
        x.advance(self.until-x.now-.05)
        self.position(450);before=x.a.state()['powers'][10]
        self.cast(1511)
        self.assertEqual(before,(3,3))
        self.assertEqual(x.a.state()['powers'][10],(0,3))
        for _ in range(10):
            x.ground();x.a.pump()
            if self.body_job(1511) is not None:break
        job=self.body_job(1511);self.assertIsNotNone(job,x.a.events[-8:])
        target=x.b.state()
        with patch.object(x.b.store,'_commit',side_effect=OSError('无迹增距已付款受方重试')):
            x.b.pump();x.a.pump()
            self.assertFalse(job.target_committed)
            self.assertEqual(x.b.state()['file'],target['file'])
            x.advance(self.until-x.now+.01)
        x.advance(.26);self.finish(1511)
        facts=job.request.payload['source']['facts']
        self.assertLess(facts[weiming.WUJI_RANGE_AT],self.until)
        self.assertGreater(x.now,self.until)
        self.assertEqual(x.a.state()['powers'][10],(0,3))
        saved=x.b.state()['file'];x.flush(3)
        self.assertEqual(x.b.state()['file'],saved)


if __name__=='__main__':unittest.main()
