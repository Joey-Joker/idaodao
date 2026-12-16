"""燕回七杀的范围与首领生命周期由实际双连接施放验证。"""
import copy
import math
import unittest
from unittest.mock import patch

from static.skill_semantics import test_longshou_party_entry as entry_fixture
from static.skill_semantics import test_longshou_party_combat as combat_fixture
from static.skill_semantics.test_longshou_party_entry import skill_request


class QishaScopeTests(combat_fixture.ThreatProtocol, entry_fixture.LongshouPartyCase):
    career_pair = (0, 1)

    def setUp(self):
        super().setUp()
        self.select_knack(16112200)
        self.enter_pair()
        self.actor = combat_fixture.SharedDriverTests.steady_boss(self)
        self.flush(2)
        self.cast_skill(16108001, 8620, seconds=1.5)
        self.before_score = self.score(self.b)
        self.assertGreater(self.before_score, 0)

    def place(self, distance, *, layer=None, height=0):
        x, y, z, base_layer = self.a.dungeon_state()['boss']['physical']
        self.b.physical_z = z + height
        self.b.wire_z = round((z + height) / 2)
        self.record(self.b, self.b.at(x + distance, y, base_layer if layer is None else layer))
        self.flush(2)

    def cast_queued(self, flow=8621, *, target=0):
        raw = skill_request(16112001, flow, target,
                            actor=self.b.role['actor_id'], direction=math.pi)
        self.record(self.b, self.b.dispatch(raw))
        self.assertTrue(self.b.call(lambda: self.b.e.last_result['accepted']), self.b.events[-10:])
        queue = self.b.call(lambda: copy.deepcopy(tuple(self.b.c.shared_npc.encounter.combat_queue)))
        self.assertTrue(any(job['kind'] == 'cast' and job['event'].startswith(f'cast:16112001:{flow}:')
                            for job in queue), queue)
        self.assertEqual(self.score(self.b), self.before_score)
        return raw

    def move_boss(self, distance, *, layer=None):
        def move():
            r = self.a.c.dungeon
            x, y, z, old_layer = r.boss['physical']
            p = (x + distance, y, z, old_layer if layer is None else layer)
            r.boss.update(physical=p, wire=(p[0], p[1], round(z / 2), p[3]), step=None)
            return r.shared_npc.broadcast([])
        self.record(self.a, self.a.call(move))

    def test_near_cast_still_reduces_after_boss_moves_away_before_queue_runs(self):
        self.place(900)
        self.cast_queued()
        self.move_boss(-1500)
        self.flush(5)
        self.assertEqual(self.score(self.b), self.before_score // 2)

    def test_far_cast_does_not_gain_reduction_when_boss_moves_near(self):
        self.place(1100)
        self.cast_queued()
        self.move_boss(1000)
        self.flush(5)
        self.assertEqual(self.score(self.b), self.before_score)

    def test_exact_thousand_centimeters_is_included(self):
        self.place(1000)
        self.cast_queued()
        self.flush(5)
        self.assertEqual(self.score(self.b), self.before_score // 2)

    def test_thousand_and_one_centimeters_is_excluded(self):
        self.place(1001)
        self.cast_queued()
        self.flush(5)
        self.assertEqual(self.score(self.b), self.before_score)

    def test_another_layer_is_excluded_even_if_boss_changes_layer_later(self):
        old_layer = self.a.dungeon_state()['boss']['physical'][3]
        self.place(150, layer=old_layer + 1)
        self.cast_queued()
        self.move_boss(0, layer=old_layer + 1)
        self.flush(5)
        self.assertEqual(self.score(self.b), self.before_score)

    def test_height_is_included_in_radius(self):
        self.place(801, height=600)
        self.cast_queued()
        self.flush(5)
        self.assertEqual(self.score(self.b), self.before_score)

    def test_selected_boss_on_other_layer_does_not_block_self_retreat(self):
        old_layer = self.a.dungeon_state()['boss']['physical'][3]
        self.place(150, layer=old_layer + 1)
        self.cast_queued(target=self.actor)
        self.advance(1.4)
        self.flush(5)
        self.assertEqual(self.score(self.b), self.before_score)
        motion = self.b.dungeon_state()['entry']['status']['career_motion_issued']
        self.assertEqual(motion['root'], 16112001)
        self.assertTrue(motion['motion_issued'])

    def moving_boss(self, first, last, *, elapsed=0):
        self.place(150)

        def walk():
            r = self.a.c.dungeon
            _, y, z, layer = r.boss['physical']
            start = (self.b.x + first, y, z, layer)
            end = (self.b.x + last, y, z, layer)
            r.boss.update(physical=start, wire=(start[0], y, round(z / 2), layer),
                          step=dict(start=start, end=end, wire_end=(end[0], y, round(z / 2), layer),
                                    begin=self.now - elapsed, end_at=self.now + 1))
            return r.shared_npc.broadcast([])
        self.record(self.a, self.a.call(walk))

    def test_moving_boss_uses_interpolated_position_at_cast(self):
        self.moving_boss(1400, 400, elapsed=1)
        self.cast_queued()
        self.flush(5)
        self.assertEqual(self.score(self.b), self.before_score // 2)

    def slow_payment(self, expected):
        commit = self.b.store._commit

        def delayed(draft):
            if write.call_count == 1:
                self.now += .75
            return commit(draft)

        with patch.object(self.b.store, '_commit', side_effect=delayed) as write:
            raw = self.cast_queued()
        self.flush(5)
        self.assertEqual(self.score(self.b), expected)
        self.record(self.b, self.b.dispatch(raw))
        self.flush(3)
        self.assertEqual(self.score(self.b), expected)
        casts = self.a.dungeon_state()['context']['casts']
        self.assertEqual(sum(key.startswith('shared:cast:16112001:8621:') for key in casts), 1)

    def test_departure_during_payment_keeps_in_range_threat(self):
        self.moving_boss(900, 1100)
        self.slow_payment(self.before_score // 2)

    def test_arrival_during_payment_does_not_add_a_target(self):
        self.moving_boss(1100, 900)
        self.slow_payment(self.before_score)

    def test_rejected_payment_drops_the_previous_range_on_new_input(self):
        self.moving_boss(900, 1100)
        raw = skill_request(16112001, 8621, 0, actor=self.b.role['actor_id'], direction=math.pi)
        before = self.b.dungeon_state()
        with patch.object(self.b.store, '_commit', side_effect=OSError('燕回首笔保存失败')):
            self.record(self.b, self.b.dispatch(raw))
        self.assertEqual(self.b.dungeon_state()['file'], before['file'])
        self.assertEqual(self.b.dungeon_state()['powers'][9], before['powers'][9])
        self.now += .75
        self.cast_queued(8622)
        self.flush(5)
        self.assertEqual(self.score(self.b), self.before_score)
        casts = self.a.dungeon_state()['context']['casts']
        self.assertFalse(any(key.startswith('shared:cast:16112001:8621:') for key in casts))
        self.assertEqual(sum(key.startswith('shared:cast:16112001:8622:') for key in casts), 1)

    def test_target_save_failure_keeps_score_then_retry_and_replay_apply_once(self):
        self.place(900)
        raw = self.cast_queued()
        before = self.a.dungeon_state()['file']
        with patch.object(self.a.store, '_commit', side_effect=OSError('七杀目标保存暂缓')):
            self.record(self.a, self.a.pump())
        self.assertEqual(self.a.dungeon_state()['file'], before)
        self.assertEqual(self.score(self.b), self.before_score)
        self.move_boss(-1500)
        self.flush(5)
        self.assertEqual(self.score(self.b), self.before_score // 2)
        self.record(self.b, self.b.dispatch(raw))
        self.flush(4)
        self.assertEqual(self.score(self.b), self.before_score // 2)
        receipts = self.a.dungeon_state()['context']['casts']
        self.assertEqual(sum(r.startswith('shared:cast:16112001:8621:') for r in receipts), 1)

    def test_source_save_failure_does_not_queue_threat_or_consume_sword(self):
        self.place(900)
        before = self.b.dungeon_state()
        raw = skill_request(16112001, 8621, 0,
                            actor=self.b.role['actor_id'], direction=math.pi)
        with patch.object(self.b.store, '_commit', side_effect=OSError('七杀施法保存暂缓')):
            self.record(self.b, self.b.dispatch(raw))
        self.flush(2)
        after = self.b.dungeon_state()
        self.assertEqual(after['file'], before['file'])
        self.assertEqual(after['powers'][9], before['powers'][9])
        self.assertEqual(self.score(self.b), self.before_score)
        queue = self.b.call(lambda: tuple(self.b.c.shared_npc.encounter.combat_queue))
        self.assertFalse(any(job['event'].startswith('cast:16112001:8621:') for job in queue))
        self.cast_queued(8622)
        self.flush(5)
        self.assertEqual(self.score(self.b), self.before_score // 2)

    def respawn(self):
        def replace_boss():
            r = self.a.c.dungeon
            packets = r._spawn(r.rows[0], dict(wire_z=500, physical_z=1000), reset_health=True)
            return r.shared_npc.broadcast(packets)
        self.record(self.a, self.a.call(replace_boss))

    def test_old_cast_cannot_write_receipt_to_respawned_boss(self):
        self.place(150)
        self.cast_queued()
        old_generation = self.a.call(lambda: self.a.c.shared_npc.encounter.generation)
        self.respawn()
        self.assert_old_target_cancelled(old_generation)

    def test_respawn_during_payment_cannot_receive_the_old_cast(self):
        self.place(200)
        old_generation = self.a.call(lambda: self.a.c.shared_npc.encounter.generation)
        commit = self.b.store._commit

        def publish_new_boss(draft):
            result = commit(draft)
            if write.call_count == 1:
                self.respawn()
            return result

        raw = skill_request(16112001, 8621, 0, actor=self.b.role['actor_id'], direction=math.pi)
        with patch.object(self.b.store, '_commit', side_effect=publish_new_boss) as write:
            self.record(self.b, self.b.dispatch(raw))
        self.assertTrue(self.b.call(lambda: self.b.e.last_result['accepted']))
        self.assert_old_target_cancelled(old_generation)
        self.record(self.b, self.b.dispatch(raw))
        self.flush(3)
        self.assertEqual(self.score(self.b), 0)
        self.assertFalse(any(k.startswith('shared:cast:16112001:8621:')
                             for k in self.a.dungeon_state()['context']['casts']))

    def assert_old_target_cancelled(self, old_generation):
        self.assertGreater(self.a.call(lambda: self.a.c.shared_npc.encounter.generation), old_generation)
        self.flush(5)
        history = self.a.call(lambda: dict(self.a.c.shared_npc.encounter.combat_history))
        results = [status for (_, event), status in history.items() if event.startswith('cast:16112001:8621:')]
        self.assertEqual(results, ['cancelled_npc_lifetime'])
        receipts = self.a.dungeon_state()['context']['casts']
        self.assertFalse(any(r.startswith('shared:cast:16112001:8621:') for r in receipts))


if __name__ == '__main__':
    unittest.main()
