"""真实两处大驱影阵交叠时，结束击飞与另一阵压制分别交付。"""
import struct
import unittest

from native_zhenwu_fusion import FIELD, POJUN, QISHA
from static.skill_semantics import test_player_combat_guixuan as guixuan
from static.skill_semantics import test_player_combat_session as session
from static.world_mobs.test_world_mob_runtime import request


class PojunControlOverlapTests(unittest.TestCase):
    def prepare_overlap(self, *, reverse=False, target_fusion=False):
        f = guixuan.GuixuanTests()
        self.addCleanup(f.doCleanups)
        x = f.x = session.PlayerCombatSessionTests()
        f.addCleanup(x.doCleanups)
        x.setUp(role_level=200)
        second = f.xiaoye_with_second_enemy()
        extra = (second,)
        for owner in ((x.a, x.b, second) if target_fusion else (x.b, second)):
            reply = owner.request(0x1b3b, struct.pack('>ii', 1 if owner is x.a else 14, 0))
            merged, = [p for p in reply if int.from_bytes(p[4:8], 'big') == 0x1b3c]
            self.assertEqual(struct.unpack_from('>i', merged, 20)[0], 0)
        x.flush(5, extra=extra)
        x.b.dispatch(request(POJUN, 1850, 0, actor=x.b.e.actor, direction=0.))
        x.advance(.31, extra=extra)
        x.flush(5, extra=extra)
        end = x.b.state()['entry']['career_semantics']['0']['statuses'][FIELD]['until']
        x.advance(.7, extra=extra)
        second.dispatch(request(POJUN, 1851, 0, actor=second.e.actor, direction=0.))
        x.advance(end - x.now - .1, extra=extra)
        x.flush(5, extra=extra)
        if target_fusion:
            x.a.dispatch(request(QISHA, 1852, 0, actor=x.a.e.actor, direction=0.))
            self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']), x.a.events[-8:])
        other = second.state()['entry']['career_semantics']['0']['statuses'][FIELD]
        x.now = max(end + .06, other['next_tick'] + .01)
        self.assertLess(x.now, other['until'])
        for owner in (x.a, x.b, second):
            owner.call(owner.sample)
        # 两个施法连接先发布；受方随后处理正常排队的效果。
        for owner in ((second, x.b) if reverse else (x.b, second)):
            for _ in range(4):
                owner.pump()
        self.assertNotIn(FIELD, x.b.state()['entry']['career_semantics']['0']['statuses'])
        self.assertIn(FIELD, second.state()['entry']['career_semantics']['0']['statuses'])
        self.assertGreater(second.state()['entry']['career_semantics']['0']['statuses'][FIELD]['next_tick'],
                           other['next_tick'])
        return x, second

    def assert_delivered(self, x, second):
        from native_player_combat_control import _lives
        # 新脉冲同时带来真实伤害，须先交付受方回执再消费控制。
        x.flush(4, extra=(second,))
        layers = x.a.state()['entry']['status'].get('player_control_layers', {})
        self.assertIn('knockup', layers, layers)
        self.assertEqual(layers['knockup']['source_actor'], x.b.e.actor)
        self.assertIn('suppression', layers, layers)
        self.assertEqual(layers['suppression']['source_actor'], second.e.actor)
        live = x.a.call(lambda: [row['control'] for _, row in _lives(x.a.e, x.a.e.state, x.a.e.scope, x.now)])
        self.assertCountEqual(live, ['knockup', 'suppression'])
        x.flush(4, extra=(second,))
        self.assertEqual(x.a.state()['entry']['status']['player_control_layers']['knockup'], layers['knockup'])

    def test_other_field_pulse_does_not_overwrite_committed_finish_knockup(self):
        self.assert_delivered(*self.prepare_overlap())

    def test_finish_knockup_does_not_overwrite_other_field_suppression(self):
        self.assert_delivered(*self.prepare_overlap(reverse=True))


if __name__ == '__main__':
    unittest.main()
