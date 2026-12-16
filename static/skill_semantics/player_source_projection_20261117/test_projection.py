"""同锁玩家来源投影：真实关系、独立副本及原驱影坐标边界。
"""
import copy,threading,unittest
from dataclasses import replace
from unittest.mock import patch
import native_player_combat_incoming as incoming
from static.skill_semantics import test_player_combat_relation as relation_fixture
from static.skill_semantics import test_player_combat_weiming_driver as driver_fixture
from static.skill_semantics import test_player_combat_session as session_fixture


class ProjectionContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):relation_fixture.PlayerCombatRelationTests.setUpClass()

    def setUp(self):
        self.f=relation_fixture.PlayerCombatRelationTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.f.active();self.relation=self.f.authorize()
        self.source=self.f.b.call(lambda:incoming.bind_source(self.relation,actor=self.relation.source.actor,
            skill=self.relation.root,flow=self.relation.flow))

    def project(self,context=None,source=None):
        context=self.f.context(self.f.b)if context is None else context
        source=self.source if source is None else source
        return self.f.b.call(lambda:incoming.augment_player_source(source,context))

    def test_equal_full_output_with_exactly_one_relation_validation(self):
        def compare():
            context=self.f.context(self.f.b);before=copy.deepcopy(context)
            with patch.object(self.f.relations,'validate',wraps=self.f.relations.validate)as calls:
                snapshot=incoming.validate_source(self.source)
                old=incoming.augment_player_facts(snapshot,context,incoming.attack_facts(self.relation.root),relation=self.relation)
                self.assertEqual(calls.call_count,2)
                calls.reset_mock();new=incoming.augment_player_source(self.source,context)
                self.assertEqual(calls.call_count,1)
            self.assertEqual(new,old);self.assertEqual(context,before)
            new['target_powers'][0]=(0,1)
            self.assertNotEqual(new['target_powers'],snapshot.context['powers'])
        self.f.b.call(compare)

    def test_unknown_facing_and_wrong_layer_preserve_contract(self):
        context=self.f.context(self.f.b);context.pop('original_native_facing_radians',None)
        self.assertIsNone(self.project(context)['incoming_front'])
        context['position']=(*context['position'][:3],context['position'][3]+1)
        with self.assertRaisesRegex(ValueError,'物理层'):self.project(context)

    def test_forged_source_stale_relation_and_modified_snapshot_reject(self):
        for source in(object(),replace(self.source,seal=object()),replace(self.source,flow=self.source.flow+1)):
            with self.subTest(source=type(source).__name__),self.assertRaises(ValueError):self.project(source=source)
        context=self.relation.source_snapshot.context;original=context['powers'][0]
        context['powers'][0]=(original[0]-1,original[1])
        try:
            with self.assertRaises(ValueError):self.project()
        finally:context['powers'][0]=original
        self.f.a.call(lambda:self.f.relations.finish(self.f.a.lease,'projection revoke'))
        with self.assertRaises(ValueError):self.project()

    def test_registry_mutation_cannot_interleave_validation_and_projection(self):
        entered=threading.Event();acquired=threading.Event();worker=[]
        original=incoming._project_player_facts
        def revoke():
            entered.set()
            with self.f.registry.lock:
                self.f.relations.grants.pop(self.relation.token)
                acquired.set()
        def paused(*args):
            thread=threading.Thread(target=revoke);worker.append(thread);thread.start()
            self.assertTrue(entered.wait(1.))
            self.assertFalse(acquired.wait(.05),'Registry写者不应进入校验至投影之间')
            return original(*args)
        try:
            with patch.object(incoming,'_project_player_facts',side_effect=paused):self.project()
        finally:
            for thread in worker:thread.join(1.)
        self.assertFalse(worker[0].is_alive());self.assertTrue(acquired.is_set())
        # 这份输出不是后续免检凭据：锁外撤销后下一次入口仍拒绝。
        with self.assertRaises(ValueError):self.project()


class DriverProjectionTests(unittest.TestCase):
    def setUp(self):
        self.x=driver_fixture.PlayerWeimingDriverTests();self.x.setUp();self.addCleanup(self.x.doCleanups)

    def test_shadow_output_equivalence_and_changed_origin_rejection(self):
        x=self.x;x.yin();x.duel();x.cast(380);x.settle();x.driver_submitted()
        job=x.driver_jobs()[0];relation=x.service.relations.grants[job.request.payload['relation']]
        def compare():
            source=incoming.bind_source(relation,actor=relation.source.actor,skill=relation.driver['skill'],flow=relation.flow)
            context=dict(relation.target_snapshot.context,original_native_facing_radians=0.)
            old=incoming.augment_player_facts(incoming.validate_source(source),context,
                incoming.attack_facts(relation.root),relation=relation)
            new=incoming.augment_player_source(source,context)
            self.assertEqual(new,old)
            self.assertEqual(new['target_position'],relation.driver['body_position'])
            self.assertEqual(new['attacker_position'],relation.driver['origin'])
            origin=relation.driver['origin'];relation.driver['origin']=(origin[0]+1,*origin[1:])
            try:
                with self.assertRaisesRegex(ValueError,'影子来源'):incoming.augment_player_source(source,context)
            finally:relation.driver['origin']=origin
        x.b.call(compare)


class ProjectionTransactionTests(unittest.TestCase):
    def setUp(self):
        self.x=session_fixture.PlayerCombatSessionTests();self.x.setUp();self.addCleanup(self.x.doCleanups)
        x=self.x;x.duel();x.cast();x.a.pump()
        self.job=next(iter(x.service.transfers.jobs.values()))
        self.assertEqual(self.job.status,'pending')

    def test_deep_request_mutation_rejects_projection_then_restored_request_settles(self):
        x=self.x;job=self.job;before=x.b.state()
        # 实际受方重新报价建立request_token，只准备独立草稿，不写Store。
        x.b.call(lambda:x.b.c.player_combat._prepare_target(job.request))
        self.assertEqual(x.b.state()['file'],before['file'])
        relation=x.service.relations.grants[job.request.payload['relation']]
        source=x.b.call(lambda:incoming.bind_source(relation,actor=relation.source.actor,
            skill=relation.root,flow=relation.flow))
        facts=job.request.payload['source']['facts'];original=copy.deepcopy(facts['powers'])
        facts['powers'][9]=(original[9][0]+1,original[9][1])
        try:
            with self.assertRaisesRegex(ValueError,'原玩家快照已失效或签名不符')as rejected:
                x.b.call(lambda:incoming.augment_player_source(source,relation.target_snapshot.context))
            self.assertRegex(str(rejected.exception.__cause__),'请求凭据')
            self.assertFalse(job.target_committed)
            self.assertEqual(x.b.state()['file'],before['file'])
        finally:facts['powers']=original
        x.flush(4)
        self.assertEqual(job.status,'settled');self.assertTrue(job.target_committed)
        self.assertLess(x.b.state()['hp'][0],before['hp'][0])

    def test_mutation_after_projection_is_rejected_before_store(self):
        x=self.x;job=self.job;before=x.b.state();facts=job.request.payload['source']['facts']
        original=copy.deepcopy(facts['powers']);project=incoming.augment_player_source;changed=False
        def after_projection(*args):
            nonlocal changed
            result=project(*args)
            if not changed:
                changed=True;facts['powers'][9]=(original[9][0]+1,original[9][1])
            return result
        try:
            with patch.object(incoming,'augment_player_source',side_effect=after_projection):
                x.b.pump()
            self.assertTrue(changed);self.assertFalse(job.ack.accepted);self.assertFalse(job.target_committed)
            self.assertEqual(x.b.state()['file'],before['file'])
            self.assertEqual(x.b.state()['hp'],before['hp'])
            with self.assertRaisesRegex(ValueError,'请求凭据'):x.a.pump()
        finally:facts['powers']=original
        x.flush(4)
        self.assertEqual(job.status,'settled');self.assertFalse(job.target_committed)
        self.assertEqual(x.b.state()['file'],before['file'])
        self.assertEqual(x.b.state()['hp'],before['hp'])


if __name__=='__main__':unittest.main()
