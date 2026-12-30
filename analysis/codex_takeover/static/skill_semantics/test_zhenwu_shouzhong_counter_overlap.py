"""两名真武守中强化上善，逐条核对各自范围和来源生命周期。"""
import unittest
from unittest.mock import patch

from native_player_combat_control import _lives
from native_player_combat_skills import SHANGSHAN
from static.skill_semantics import test_player_combat_guixuan as guixuan
from static.world_mobs.test_world_mob_runtime import request


class ShouzhongCounterOverlapTests(unittest.TestCase):
    def prepare(self, *, fail_later=False):
        f = guixuan.GuixuanTests()
        self.addCleanup(f.doCleanups)
        f.prepare()
        x = f.x
        second = f.xiaoye_with_second_enemy()
        for index, owner in enumerate((x.b, second)):
            owner.dispatch(request(18109501, 1900 + index, 0, actor=owner.e.actor, direction=0.))
        x.flush(3, extra=(second,))
        ready = max(owner.call(lambda: owner.c.fashion_summons.cooldowns.get(
            (owner.e.actor, 0), x.now)) for owner in (x.b, second))
        x.advance(max(0, ready - x.now) + .001, extra=(second,))
        self.hp = x.a.state()['hp']
        first_at = x.now
        x.b.dispatch(request(SHANGSHAN, 1902, 0, actor=x.b.e.actor, direction=0.))
        # 两个施法连接先发布，期间受方尚未轮询待发控制。
        x.now += .1
        for owner in (x.a, x.b, second):
            owner.call(owner.sample)
        raw = request(SHANGSHAN, 1903, 0, actor=second.e.actor, direction=0.)
        if fail_later:
            with patch.object(second.store, '_commit', side_effect=OSError('强化上善临时存档失败')):
                second.dispatch(raw)
            self.assertFalse(second.call(lambda: second.e.last_result['accepted']))
        else:
            second.dispatch(raw)
        for owner in (x.b, second):
            owner.pump()
            statuses = owner.state()['entry']['career_semantics']['0']['statuses']
            if fail_later and owner is second:
                self.assertNotIn('shangshan_guard', statuses)
                continue
            self.assertTrue(statuses['shangshan_guard']['enhanced'])
            self.assertNotIn('shangshan_pursuit', statuses)
        self.assertFalse(self.live(x))
        return x, second, first_at

    def live(self, x):
        return x.a.call(lambda: {row['control']: row for _, row in
            _lives(x.a.e, x.a.e.state, x.a.e.scope, x.now)})

    def assert_delivered(self, x, source, flow):
        x.a.pump()
        live = self.live(x)
        self.assertIn('suppression', live)
        self.assertEqual((live['suppression']['source_actor'], live['suppression']['source_flow']),
                         (source.e.actor, flow))
        self.assertEqual(x.a.state()['hp'], self.hp)
        self.assertFalse(x.a.call(lambda: x.service.relations.shouzhong_counters.get(
            x.a.c.player_combat.lease.token)))
        x.a.pump()
        self.assertEqual(self.live(x), live)

    def test_both_valid_controls_keep_later_deadline_without_replay(self):
        x, second, _ = self.prepare()
        self.assert_delivered(x, second, 1903)

    def test_leaving_later_area_keeps_first_valid_control(self):
        x, second, _ = self.prepare()
        x.a.x = x.b.x - 370
        self.assertGreater(second.x - x.a.x, 400)
        x.a.call(x.a.sample)
        self.assert_delivered(x, x.b, 1902)

    def test_later_source_disconnect_keeps_first_valid_control(self):
        x, second, _ = self.prepare()
        second.close()
        self.assert_delivered(x, x.b, 1902)

    def test_first_source_disconnect_keeps_later_valid_control(self):
        x, second, _ = self.prepare()
        x.b.close()
        self.assert_delivered(x, second, 1903)

    def test_later_source_scene_change_keeps_first_valid_control(self):
        from native_travel_catalog import route
        x, second, _ = self.prepare()
        second.call(lambda: second.c.transfer_scene(route(39)['location'], prepare=False))
        self.assert_delivered(x, x.b, 1902)

    def test_receiver_disconnect_removes_both_pending_controls(self):
        x, second, _ = self.prepare()
        token = x.a.c.player_combat.lease.token
        self.assertEqual(len(x.service.relations.shouzhong_counters[token]), 2)
        x.a.close()
        self.assertNotIn(token, x.service.relations.shouzhong_counters)

    def test_expired_first_control_does_not_block_later_control(self):
        from native_zhenwu_mechanics import CONTROL
        x, second, first_at = self.prepare()
        x.now = first_at + CONTROL + .01
        for owner in (x.a, x.b, second):
            owner.call(owner.sample)
            owner.call(owner.c.fashion_youyu.publish_current)
        self.assert_delivered(x, second, 1903)
        self.assertAlmostEqual(self.live(x)['suppression']['until'], first_at + .1 + CONTROL)

    def test_all_expired_controls_are_discarded(self):
        from native_zhenwu_mechanics import CONTROL
        x, second, first_at = self.prepare()
        x.now = first_at + .1 + CONTROL
        x.a.call(x.a.sample)
        x.a.pump()
        self.assertFalse(self.live(x))
        self.assertNotIn(x.a.c.player_combat.lease.token, x.service.relations.shouzhong_counters)

    def test_failed_later_store_keeps_first_control_and_retry_commits_once(self):
        x, second, _ = self.prepare(fail_later=True)
        queue = x.service.relations.shouzhong_counters[x.a.c.player_combat.lease.token]
        self.assertEqual([pulse.source.actor for pulse in queue.values()], [x.b.e.actor])
        self.assert_delivered(x, x.b, 1902)
        raw = request(SHANGSHAN, 1903, 0, actor=second.e.actor, direction=0.)
        second.dispatch(raw)
        second.pump()
        self.assertTrue(second.call(lambda: second.e.last_result['accepted']))
        self.assert_delivered(x, second, 1903)
        before = self.live(x)
        second.dispatch(raw)
        x.a.pump()
        self.assertEqual(self.live(x), before)
        self.assertEqual(x.a.state()['hp'], self.hp)

    def test_missing_sample_preserves_both_pending_controls(self):
        x, second, _ = self.prepare()
        token = x.a.c.player_combat.lease.token
        before = dict(x.service.relations.shouzhong_counters[token])
        with patch.object(x.a.c.player_combat.host, '_sample', return_value=None):
            x.a.pump()
        self.assertEqual(x.service.relations.shouzhong_counters[token], before)
        self.assertFalse(self.live(x))
        x.a.call(x.a.sample)
        # 缺样本时已撤销可见性；恢复后须交付原入场通知，再安装待发控制。
        x.flush(2, extra=(second,))
        self.assert_delivered(x, second, 1903)
        self.assertEqual(self.live(x)['suppression']['until'], max(pulse.until for pulse in before.values()))

    def test_duel_scene_change_clears_pending_counter(self):
        from native_travel_catalog import route
        from static.skill_semantics.test_player_combat_shangshan import ShouzhongCounterTests
        f = ShouzhongCounterTests()
        self.addCleanup(f.doCleanups)
        x = f.ready(100, suppressed=False)
        x.b.dispatch(request(SHANGSHAN, 1904, 0, actor=x.b.e.actor, direction=0.))
        token = x.a.c.player_combat.lease.token
        self.assertEqual(len(x.service.relations.shouzhong_counters[token]), 1)
        x.b.call(lambda: x.b.c.transfer_scene(route(39)['location'], prepare=False))
        self.assertNotIn(token, x.service.relations.shouzhong_counters)
        x.a.pump()
        self.assertFalse(self.live(x))
        self.assertFalse(x.service.relations.duels)


if __name__ == '__main__':
    unittest.main()
