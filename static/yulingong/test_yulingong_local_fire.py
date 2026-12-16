"""离火本地状态机定向测试；只使用内存 State 草稿。"""
import copy
import json
import math
import unittest
from types import SimpleNamespace as NS

from travel_state import instance as validate_instance
from yulingong_catalog import node_at
import yulingong_fire as fire


class LocalFireTests(unittest.TestCase):
    def state(self, plane=43001, now=100):
        position = plane - 43000
        origin = dict(map_id=10012, x=1, y=2, z=3, layer=0, direction=0.0)
        context = dict(id=123, plane_id=plane, map_id=plane, created=int(now),
                       phase='active', dead=[], hp={}, casts=[], session='local-fire-test',
                       origin=origin, location=dict(origin, map_id=plane),
                       yulingong=dict(level=1, camp_pos=1, node_pos=position,
                                      node_id=int(node_at(1, 1, position)['Id']),
                                      training=False, double_drop=0, wave=0,
                                      fire=fire.initial(plane, now)))
        return NS(travel={'instance': context}, wallets={'native_money_27': 7})

    def context(self, state):
        return state.travel['instance']

    def status(self, state):
        return self.context(state)['yulingong']['fire']

    def start(self, plane=43001, now=100):
        state = self.state(plane, now)
        fire.action(state, 'start', now)
        return state

    def roundtrip(self, state):
        context = json.loads(json.dumps(self.context(state), allow_nan=False))
        validate_instance(context, source_version=256)
        self.assertEqual(context, self.context(state))
        return NS(travel={'instance': context}, wallets=copy.deepcopy(state.wallets))

    def test_initial_states_and_local_limits(self):
        self.assertEqual(fire.TIME_LIMITS, {43001: 300, 43002: 300, 43003: 600, 43004: 600})
        for plane in fire.TIME_LIMITS:
            with self.subTest(plane=plane):
                state = self.state(plane)
                status = self.status(state)
                fire.validate(status, self.context(state))
                self.assertEqual(status['rules'], 'local_fire_v1')
                self.assertEqual(status['phase'], 'forging' if plane == 43004 else 'waiting')
                self.assertEqual(status['started_at'], 100 if plane == 43004 else None)
                self.assertFalse(fire.won(self.context(state)))
                self.roundtrip(state)

    def test_initial_rejects_non_fire_planes_and_invalid_time(self):
        for plane in (43000, 43005, True, '43001'):
            with self.subTest(plane=plane), self.assertRaises(ValueError):
                fire.initial(plane, 100)
        for now in (True, -1, float('inf'), float('nan'), None):
            with self.subTest(now=now), self.assertRaises(ValueError):
                fire.initial(43001, now)

    def test_start_grants_starter_iron_once_and_does_not_reset_timer(self):
        state = self.state()
        self.assertIn('本地', fire.action(state, 'start', 110))
        status = self.status(state)
        self.assertEqual((status['temp'], status['iron'], status['started_at']), (500, 2, 110))
        self.assertIn('不会重置', fire.action(state, 'start', 120))
        self.assertEqual((status['iron'], status['started_at']), (2, 110))
        fire.validate(status, self.context(state))

    def test_waiting_has_no_deadline_until_player_starts(self):
        state = self.state()
        before = copy.deepcopy(state)
        self.assertFalse(fire.tick(state, 10000))
        self.assertEqual(state, before)
        fire.action(state, 'start', 10000)
        self.assertEqual(self.status(state)['started_at'], 10000)

    def test_heat_cool_and_overheat_are_explicit_local_rules(self):
        state = self.start()
        fire.action(state, 'heat', 100)
        self.assertEqual(self.status(state)['temp'], 680)
        fire.action(state, 'cool', 100)
        self.assertEqual(self.status(state)['temp'], 480)
        self.status(state).update(temp=1100, quality=20)
        self.assertIn('过高', fire.action(state, 'heat', 100))
        self.assertEqual((self.status(state)['temp'], self.status(state)['quality']), (650, 10))
        self.status(state).update(temp=1100, quality=0)
        fire.action(state, 'heat', 100)
        self.assertEqual(self.status(state)['quality'], 0)
        fire.validate(self.status(state), self.context(state))

    def test_cooling_has_a_zero_floor(self):
        state = self.start()
        self.status(state)['temp'] = 100
        fire.action(state, 'cool', 100)
        self.assertEqual(self.status(state)['temp'], 0)

    def test_forge_requires_830_and_iron(self):
        state = self.start()
        status = self.status(state)
        status['temp'] = 829
        before = copy.deepcopy(state)
        with self.assertRaisesRegex(ValueError, '830'):
            fire.action(state, 'forge', 100)
        self.assertEqual(state, before)
        status.update(temp=830, iron=0)
        before = copy.deepcopy(state)
        with self.assertRaisesRegex(ValueError, '铁料不足'):
            fire.action(state, 'forge', 100)
        self.assertEqual(state, before)
        status['iron'] = 1
        fire.action(state, 'forge', 100)
        self.assertEqual((status['iron'], status['quality'], status['temp']), (0, 20, 680))

    def test_all_three_forge_planes_have_a_complete_playable_path(self):
        for plane in (43001, 43002, 43003):
            with self.subTest(plane=plane):
                state = self.start(plane)
                status = self.status(state)
                template = {43001: 2694221, 43002: 2694121, 43003: 2694021}[plane]
                for slot in (1, 2, 3):
                    self.assertTrue(fire.death(state, dict(boss_id=slot, template_id=template), 100))
                for _ in range(5):
                    while status['temp'] < fire.FORGE_TEMP:
                        self.assertIn('本地', fire.action(state, 'heat', 100))
                    self.assertIn('本地', fire.action(state, 'forge', 100))
                self.assertEqual((status['quality'], status['iron'], status['phase']), (100, 0, 'complete'))
                self.assertTrue(fire.won(self.context(state)))
                self.assertEqual(self.context(state)['phase'], 'active')
                self.assertEqual(state.wallets, {'native_money_27': 7})
                fire.validate(status, self.context(state))
                self.roundtrip(state)

    def test_kills_only_grant_iron_and_repeated_slot_is_idempotent(self):
        state = self.start()
        row = dict(boss_id=9, template_id=2694221)
        self.assertTrue(fire.death(state, row, 100))
        self.assertEqual(self.status(state)['iron'], 3)
        after = copy.deepcopy(state)
        self.assertFalse(fire.death(state, row, 101))
        self.assertEqual(state, after)
        self.assertEqual(self.status(state)['phase'], 'forging')
        self.assertEqual(self.context(state)['dead'], [])

    def test_iron_earned_before_start_is_retained(self):
        state = self.state()
        fire.death(state, dict(boss_id=1, template_id=2694221), 101)
        fire.validate(self.status(state), self.context(state))
        fire.action(state, 'start', 102)
        self.assertEqual(self.status(state)['iron'], 3)

    def test_passive_cooling_preserves_fractional_elapsed_time(self):
        state = self.start()
        self.assertFalse(fire.tick(state, 100.75))
        self.assertTrue(fire.tick(state, 101.25))
        self.assertEqual((self.status(state)['temp'], self.status(state)['updated_at']), (498, 101))
        self.assertTrue(fire.tick(state, 102))
        self.assertEqual(self.status(state)['temp'], 496)
        before = copy.deepcopy(state)
        self.assertFalse(fire.tick(state, 102))
        self.assertEqual(state, before)

    def test_deadline_is_exclusive_for_every_plane(self):
        for plane, limit in fire.TIME_LIMITS.items():
            with self.subTest(plane=plane):
                state = self.start(plane)
                fire.tick(state, 100 + limit - .001)
                self.assertEqual(self.status(state)['phase'], 'forging')
                self.assertTrue(fire.tick(state, 100 + limit))
                self.assertEqual(self.status(state)['phase'], 'failed')
                self.assertEqual(self.context(state)['phase'], 'complete')
                self.assertFalse(fire.won(self.context(state)))
                fire.validate(self.status(state), self.context(state))

    def test_expired_action_returns_failure_for_caller_to_commit(self):
        for plane, limit in fire.TIME_LIMITS.items():
            with self.subTest(plane=plane):
                state = self.start(plane, 1000.1)
                message = fire.action(state, 'start', 1000.1 + limit)
                self.assertIn('失败', message)
                self.assertEqual(self.status(state)['phase'], 'failed')
                self.assertEqual(self.context(state)['phase'], 'complete')

    def test_fractional_deadline_is_exact_for_every_plane(self):
        for plane, limit in fire.TIME_LIMITS.items():
            with self.subTest(plane=plane):
                state = self.start(plane, 1000.1)
                deadline = self.status(state)['started_at'] + limit
                fire.tick(state, math.nextafter(deadline, -math.inf))
                self.assertEqual(self.status(state)['phase'], 'forging')
                self.assertTrue(fire.tick(state, deadline))
                self.assertEqual(self.status(state)['phase'], 'failed')
                self.assertEqual(self.context(state)['phase'], 'complete')

    def test_save_reload_preserves_deadline_and_version_gate(self):
        for plane, limit in fire.TIME_LIMITS.items():
            with self.subTest(plane=plane):
                state = self.start(plane, 1000.1)
                fire.tick(state, 1001.35)
                restored = self.roundtrip(state)
                with self.assertRaisesRegex(ValueError, '本地离火'):
                    validate_instance(self.context(restored), source_version=255)
                self.assertEqual(self.status(restored)['started_at'], 1000.1)
                self.assertIn('不会重置', fire.action(restored, 'start', 1002.5))
                fire.tick(restored, 1000.1 + limit)
                self.assertEqual(self.status(restored)['phase'], 'failed')
                self.assertFalse(fire.won(self.context(restored)))
                self.roundtrip(restored)

    def test_player_death_failure_shape_is_valid_and_frozen_on_every_plane(self):
        # 与 runtime 死亡收束写入相同的状态形状，不运行客户端或真实存档。
        for plane in fire.TIME_LIMITS:
            for started in (False, True):
                with self.subTest(plane=plane, started=started):
                    state = self.start(plane, 1000.1) if started else self.state(plane, 1000.1)
                    context, status = self.context(state), self.status(state)
                    context['phase'] = 'complete'
                    status.update(phase='failed', updated_at=1001.25)
                    if status['started_at'] is None:
                        status['started_at'] = status['updated_at']
                    state = self.roundtrip(state)
                    before = copy.deepcopy(state)
                    template = {43001: 2694221, 43002: 2694121, 43003: 2694021, 43004: 2698004}[plane]
                    row = dict(boss_id=1, template_id=template)
                    self.assertFalse(fire.tick(state, 10000))
                    self.assertFalse(fire.death(state, row, 10000))
                    for operation in fire.OPERATIONS:
                        with self.assertRaises(ValueError):
                            fire.action(state, operation, 10000)
                    self.assertFalse(fire.won(self.context(state)))
                    self.assertEqual(state, before)

    def test_boss_win_only_completes_fire_not_context_or_rewards(self):
        state = self.state(43004)
        row = dict(boss_id=1, template_id=2698004)
        self.assertTrue(fire.death(state, row, 699.999))
        self.assertTrue(fire.won(self.context(state)))
        self.assertEqual(self.context(state)['phase'], 'active')
        self.assertEqual(state.wallets, {'native_money_27': 7})
        self.assertEqual(self.context(state)['dead'], [])
        fire.validate(self.status(state), self.context(state))
        self.roundtrip(state)
        after = copy.deepcopy(state)
        self.assertFalse(fire.death(state, row, 701))
        self.assertFalse(fire.tick(state, 10000))
        self.assertEqual(state, after)

    def test_death_at_deadline_fails_without_recording_kill_on_every_plane(self):
        for plane, limit in fire.TIME_LIMITS.items():
            with self.subTest(plane=plane):
                state = self.start(plane, 1000.1)
                iron = self.status(state)['iron']
                template = {43001: 2694221, 43002: 2694121, 43003: 2694021, 43004: 2698004}[plane]
                row = dict(boss_id=1, template_id=template)
                self.assertTrue(fire.death(state, row, 1000.1 + limit))
                self.assertEqual((self.status(state)['phase'], self.status(state)['kills']), ('failed', []))
                self.assertEqual(self.status(state)['iron'], iron)
                self.assertEqual(self.context(state)['phase'], 'complete')
                self.assertFalse(fire.won(self.context(state)))

    def test_boss_cannot_be_finished_by_another_template_or_forge_actions(self):
        state = self.state(43004)
        before = copy.deepcopy(state)
        with self.assertRaisesRegex(ValueError, '首领'):
            fire.death(state, dict(boss_id=1, template_id=2698104), 100)
        self.assertEqual(state, before)
        for operation in ('heat', 'cool', 'forge'):
            with self.subTest(operation=operation), self.assertRaises(ValueError):
                fire.action(state, operation, 100)
        self.assertEqual(state, before)

    def test_completed_forge_is_frozen_and_cannot_pay_or_consume_twice(self):
        state = self.start()
        self.status(state).update(temp=830, quality=80)
        fire.action(state, 'forge', 100)
        after = copy.deepcopy(state)
        self.assertFalse(fire.tick(state, 10000))
        self.assertFalse(fire.death(state, dict(boss_id=99, template_id=2694221), 10000))
        with self.assertRaises(ValueError):
            fire.action(state, 'forge', 10000)
        self.assertEqual(state, after)

    def test_invalid_operations_and_prestart_controls_are_business_errors(self):
        state = self.state()
        before = copy.deepcopy(state)
        for operation in ('blow', '', None, 1, 'heat', 'cool', 'forge'):
            with self.subTest(operation=operation), self.assertRaises(ValueError):
                fire.action(state, operation, 100)
        self.assertEqual(state, before)

    def test_time_cannot_run_backwards(self):
        state = self.start()
        for operation in (lambda: fire.tick(state, 99), lambda: fire.action(state, 'heat', 99)):
            with self.assertRaisesRegex(ValueError, '倒退'):
                operation()

    def test_validate_rejects_corruption_and_wrong_plane(self):
        state = self.start()
        for key, value in (('rules', 'original'), ('plane_id', 43002), ('phase', 'unknown'),
                           ('temp', 1101), ('quality', 101), ('iron', -1), ('iron', True),
                           ('started_at', None), ('updated_at', 99), ('kills', [1, 1]),
                           ('kills', [True]), ('kills', [4097])):
            with self.subTest(key=key, value=value):
                invalid = copy.deepcopy(self.status(state))
                invalid[key] = value
                with self.assertRaises(ValueError):
                    fire.validate(invalid, self.context(state))
        invalid = copy.deepcopy(self.status(state))
        invalid['unexpected'] = 1
        with self.assertRaises(ValueError):
            fire.validate(invalid, self.context(state))

    def test_event_slots_are_read_only_and_no_fire_is_not_a_win(self):
        state = self.start()
        before = copy.deepcopy(state)
        self.assertEqual(fire.event_values(self.context(state)), {21: 500, 22: 0})
        self.assertEqual(state, before)
        self.assertEqual(fire.event_values({}), {})
        self.assertEqual(fire.event_values(None), {})
        self.assertFalse(fire.won({}))
        self.assertFalse(fire.won(None))

    def test_only_passed_draft_changes(self):
        original = self.state()
        saved = copy.deepcopy(original)
        proposed = copy.deepcopy(original)
        fire.action(proposed, 'start', 100)
        fire.death(proposed, dict(boss_id=1, template_id=2694221), 100)
        self.assertEqual(original, saved)
        self.assertNotEqual(proposed, original)


if __name__ == '__main__':
    unittest.main()
