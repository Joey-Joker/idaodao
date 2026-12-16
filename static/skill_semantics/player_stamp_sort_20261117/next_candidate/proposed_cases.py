"""候选用例草稿：仅在显式应用source_projection.patch后手动运行。

本文件不以test_命名，未加入总回归；当前只做语法编译，未执行。
"""
import copy,threading,unittest
from dataclasses import replace
from unittest.mock import patch
import native_player_combat_incoming as incoming
from static.skill_semantics import test_player_combat_relation as relation_fixture
from static.skill_semantics import test_player_combat_weiming_driver as driver_fixture


class ProjectionContractDraft(unittest.TestCase):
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
        self.f.a.call(lambda:self.f.relations.finish(self.f.a.lease,'draft revoke'))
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
        with patch.object(incoming,'_project_player_facts',side_effect=paused):self.project()
        worker[0].join(1.);self.assertFalse(worker[0].is_alive());self.assertTrue(acquired.is_set())
        # 这份输出不是后续免检凭据：锁外撤销后下一次入口仍拒绝。
        with self.assertRaises(ValueError):self.project()


class DriverProjectionDraft(unittest.TestCase):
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


if __name__=='__main__':unittest.main()
