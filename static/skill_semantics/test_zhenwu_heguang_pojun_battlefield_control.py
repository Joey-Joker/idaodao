"""冲盈和光破军范围击飞沿真实战场实例作用域安装。"""
import unittest

from static.skill_semantics import test_player_combat_session as session
from static.skill_semantics import test_zhenwu_heguang_pojun_player_control as fixture
from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request


class HeguangPojunBattlefieldControlTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.HeguangPojunPlayerControlTests()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()

    def test_xiaoye_first_hit_keeps_control_in_current_instance(self):
        from native_entry_world import snapshot
        from native_player_combat_control import _lives

        x = self.f.x
        session.start_xiaoye(x)
        scope = x.b.c.player_combat.tx.binding.scope
        self.assertNotEqual(scope[3], 0)
        effect_scope = x.b.call(lambda: snapshot(x.b.c.world_mobs, dict(observe_only=True))['scope'])
        x.a.call(lambda: x.a.effect.powers.update({10: (3, 3)}))
        x.a.dispatch(arm_request(1199, 0, x.a.e.actor))
        x.advance(.2)
        x.cast(1200)
        x.flush(6)
        jobs = self.f.jobs()
        self.assertEqual(len(jobs), 1)
        self.assertTrue(jobs[0].target_committed and jobs[0].ack.accepted and jobs[0].ack.value['hit'])
        entry = x.b.state()['entry']
        control = entry['status']['player_control_layers']['knockup']
        self.assertTrue(control['source_event'].startswith('heguang-pojun-first:'))
        self.assertEqual(jobs[0].request.target.scope, scope)
        self.assertEqual(tuple(control['scope']), effect_scope)
        self.assertEqual(x.b.call(lambda: x.b.e.scope), effect_scope)
        live = x.b.call(lambda: [row for _, row in _lives(
            x.b.e, x.b.e.fresh_state(effect_scope), effect_scope, x.now)])
        self.assertIn(control['source_event'], [row['source_event'] for row in live])


if __name__ == '__main__':
    unittest.main()
