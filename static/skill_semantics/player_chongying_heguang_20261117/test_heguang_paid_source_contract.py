"""和光已付款来源边界；组合轻量源方夹具，不启动Coordinator或Store。"""
import copy
import unittest
from static.skill_semantics import test_player_combat_phase as source_fixture


class PaidSourceContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source_fixture.PlayerSourceTests.setUpClass()

    def setUp(self):
        self.fixture=source_fixture.PlayerSourceTests()
        self.fixture.setUp()

    def test_explicit_unempowered_phase_ignores_same_key_short_status(self):
        f=self.fixture
        f.status(f'empowered:{source_fixture.phase.ROOT}:1:10')
        before=copy.deepcopy((f.e.state,f.effect.powers,f.issued))
        source=f.source()
        self.assertIs(source.facts['zhenwu_empowered_heguang'],False)
        self.assertIsNone(source.facts['heguang_sequence_sha256'])
        self.assertEqual((source.career_modifiers.damage_factor,source.career_modifiers.dingli_factor),(1.,1.))
        self.assertEqual((f.e.state,f.effect.powers,f.issued),before)

    def test_committed_three_yang_sequence_retains_empowerment_after_short_status_expires(self):
        import native_career_sequence as sequence
        import native_zhenwu_mechanics as mechanics
        f=self.fixture;root=source_fixture.phase.ROOT
        f.status('chongying_armed')
        context=dict(copy.deepcopy(f.context),root=root,phase=root,flow=10,
            generation=f.e.generation+1,ordinal=0,now=f.now,accepted=True,event_id='paid-heguang')
        mechanic=mechanics.evaluate('cast',f.e.profile,f.e.state,context)
        self.assertEqual(mechanic.power_changes()[10],(0,3))
        base=sequence.base_plan(f.e,root,10,0,context,mechanic=mechanic)
        proposed=sequence.prepare(f.e,base,mechanic,context)
        plan=sequence.adapted_plan(proposed)
        self.assertIs(proposed.plan['_career_zhenwu_heguang_empowered'],True)
        sequence.committed(f.e,plan)
        f.e.state=mechanic.install(plan['state']);f.e.generation=plan['generation'];f.e.scope=plan['scope']
        f.effect.powers.update(mechanic.power_changes());f.context['powers']=copy.deepcopy(f.effect.powers)
        cast=f.o.casts[(root,10)];cast['entry_generation']=f.e.generation
        cast['entry_scope']['generation']=f.e.generation
        f.now+=6
        for ordinal in(1,2,3):
            with self.subTest(ordinal=ordinal):
                # 轻量源方契约提供已ACK计数；本测试不模拟网络或持久化。
                cast['player_heguang_completed']=ordinal-1
                f.issued.update(generation=f.e.generation,ordinal=ordinal,last=ordinal==3,expires=f.now+5,
                    career_sequence=sequence.phase_annotation(plan,ordinal))
                source=f.source()
                self.assertIs(source.facts['zhenwu_empowered_heguang'],True)
                self.assertEqual(source.facts['heguang_sequence_sha256'],proposed.payload_sha256)
                self.assertAlmostEqual(source.career_modifiers.damage_factor,1+100/3000)
                self.assertEqual(source.career_modifiers.dingli_factor,2. if ordinal==3 else 1.)

    def test_missing_flag_retains_existing_status_based_npc_semantics(self):
        import native_zhenwu_mechanics as mechanics
        f=self.fixture;root=source_fixture.phase.ROOT
        f.status(f'empowered:{root}:1:10')
        context=dict(copy.deepcopy(f.context),root=root,phase=root,flow=10,generation=1,
            ordinal=1,now=f.now,attack_distance=100,last_phase=True,target_is_player=False)
        self.assertNotIn('zhenwu_empowered_heguang',context)
        result=mechanics.evaluate('before_damage',f.e.profile,f.e.state,context)
        self.assertAlmostEqual(result.modifiers['damage_multiplier'],1+100/3000)
        self.assertEqual(result.modifiers['dingli_damage_multiplier'],2.)


if __name__=='__main__':unittest.main()
