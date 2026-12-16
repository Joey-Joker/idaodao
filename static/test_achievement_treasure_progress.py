import sys
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from achievement_catalog import catalog
from achievement_progress import Conditions
from native_achievements import Achievements, initial_packets
from native_purchase_store import PurchaseError, PurchaseStore, State
from npc_protocol import build_npc_leave


class TreasureAchievementProgressTests(unittest.TestCase):
    def setUp(self):
        self.state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        self.state.achievements['counters'] = {'269': 6}
        self.state.identity['core']['identities'] = [dict(
            identity_index=1, identity_id=9, identity_state=2,
            level=0, consume_exp=0, talents=[])]
        receipts = (
            ('treasure_single', {'count': 3}),
            ('treasure_single', {'count': 2}),
            ('treasure_scan', {'count': 100}),
        )
        for index, (operation, command) in enumerate(receipts, 1):
            token = 'id_' + f'{index:064x}'
            self.state.identity['history'][token] = dict(
                operation=operation,
                command=command,
                response=['00000000'])

    def test_committed_dig_receipts_restore_progress_without_changing_the_save(self):
        requirements = catalog()['requirements']
        conditions = Conditions(self.state, dict(career=5, level=130))

        self.assertEqual(conditions.value(requirements['269']), 6)
        self.assertEqual(conditions.value(requirements['21034']), 5)
        self.assertTrue(conditions.eligible(catalog()['definitions']['21050'], 0))
        self.assertIn(21034, conditions.ready(0))
        self.assertEqual(self.state.achievements['counters'], {'269': 6})

    def test_restored_progress_is_sent_in_initial_and_incremental_sync(self):
        role = dict(career=5, level=130, model='00000000')
        initial = next(packet for packet in initial_packets(self.state, role, now=1000)
                       if int.from_bytes(packet[4:8], 'big') == 0x1d6b)
        completed_count = int.from_bytes(initial[20:24], 'big')
        offset = 24 + completed_count * 8
        level_count = int.from_bytes(initial[offset:offset + 4], 'big', signed=True)
        offset += 4 + level_count * 12
        requirement_count = int.from_bytes(initial[offset:offset + 4], 'big')
        offset += 4
        initial_values = {}
        for _ in range(requirement_count):
            requirement_id = int.from_bytes(initial[offset:offset + 4], 'big')
            wide = int.from_bytes(initial[offset + 4:offset + 8], 'big')
            width = 8 if wide else 4
            initial_values[requirement_id] = int.from_bytes(initial[offset + 8:offset + 8 + width], 'big')
            offset += 8 + width

        self.assertEqual(initial_values[21034], 5)
        store = SimpleNamespace(actor=123, state=self.state, wall_clock=lambda: 1000,
                                assert_current_save=lambda: None)
        coordinator = SimpleNamespace(
            scene_ready=True,
            cultivation=SimpleNamespace(_condition_state_sent=True),
            active=[None, None, SimpleNamespace(store=store)],
            role=role,
            profile=dict(_ratings=dict(gongli=0, zhanli=0), fight=[0] * 169),
            social=SimpleNamespace(achievement_family_context=lambda: (0, (False, False))),
            fitting_lottery=SimpleNamespace(
                shop=SimpleNamespace(completed_achievements=lambda: {})))
        packets = Achievements(coordinator, lambda *args, **kwargs: None).sync(force=True)

        values = {}
        refreshed = set()
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid == 0x1d6c:
                requirement_id = int.from_bytes(packet[12:16], 'big')
                width = 8 if int.from_bytes(packet[16:20], 'big') else 4
                values[requirement_id] = int.from_bytes(packet[20:20 + width], 'big')
            elif mid == 0x1d79:
                count = int.from_bytes(packet[12:16], 'big', signed=True)
                refreshed.update(int.from_bytes(packet[16 + index * 4:20 + index * 4], 'big')
                                 for index in range(count))

        self.assertEqual(values[21034], 5)
        self.assertIn(21034, refreshed)


class TreasureAchievementTransactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.identity import test_native_identity_treasure

        cls.fixture_type = test_native_identity_treasure.ModernTreasureTests
        cls.fixture_type.setUpClass()
        cls.request = staticmethod(test_native_identity_treasure.request)

    def setUp(self):
        self.game = self.fixture_type('runTest')
        self.addCleanup(self.game.doCleanups)
        self.game.setUp()

    def values(self):
        conditions = Conditions(self.game.store.state, self.game.c.role)
        return tuple(conditions.value(catalog()['requirements'][str(key)])
                     for key in (269, 21034, 270))

    def reload(self):
        from native_identity_treasure import Treasure

        game = self.game
        game.store = PurchaseStore(game.path, game.mall.actor, game.policies,
                                   wall_clock=game.clock)
        game.mall.store = game.store
        game.rt = Treasure(game.h, terrain=game.terrain, monotonic=game.clock)

    def start_encounter(self):
        game = self.game
        game.h.treasure = game.rt
        game.set_draws(50_000_000, 0)
        game.rt.handle_request(0x4807, self.request())
        game.complete()
        self.assertTrue(game.rt.state['active'])
        self.assertTrue(game.rt.combat.visible)

    def assert_combat_reset(self):
        combat = self.game.rt.combat
        self.assertFalse(combat.visible)
        self.assertEqual(combat.state, {})
        self.assertEqual(combat.entries, {})
        self.assertEqual(combat.casts, {})
        self.assertIsNone(combat.pending)
        self.assertIsNone(combat.scene)

    def test_fee_write_failure_retry_replay_and_cold_load_keep_progress_atomic(self):
        import native_purchase_store

        game = self.game
        game.set_draws(0, 0, 0, 1, 0, 2)
        game.rt.handle_request(0x4807, self.request(2))
        self.assertEqual(self.values(), (2, 2, 2))
        before = deepcopy(game.store.state)
        raw = self.request(flow=2)
        replace_file = native_purchase_store.os.replace
        writes = []

        def fail_fee(source, destination):
            writes.append(destination)
            if len(writes) == 2:
                raise OSError('treasure fee save failed after ticket freeze')
            return replace_file(source, destination)

        with patch('native_purchase_store.os.replace', side_effect=fail_fee):
            with self.assertRaisesRegex(OSError, 'treasure fee save failed'):
                game.rt.handle_request(0x4807, raw)

        self.assertEqual(len(writes), 2)
        self.assertEqual(game.store.state.items, before.items)
        self.assertEqual(game.store.state.achievements, before.achievements)
        self.assertEqual(game.store.state.identity['history'], before.identity['history'])
        self.assertEqual(game.store.state.identity['vitality'], before.identity['vitality'])
        self.assertEqual(game.rt.state['cursor'], 2)
        self.assertEqual(game.rt.state['tickets']['2']['material_ticket'], 2)
        self.assertEqual(self.values(), (2, 2, 2))
        self.reload()
        self.assertEqual(self.values(), (2, 2, 2))
        game.rt.handle_request(0x4807, raw)
        self.assertEqual(self.values(), (3, 3, 3))
        self.assertEqual(game.count(2100123), 27)
        saved = game.path.read_bytes()
        game.rt.handle_request(0x4807, raw)
        self.assertEqual(game.path.read_bytes(), saved)
        self.assertEqual(game.h.rng.calls, [100_000_000, 3] * 3)
        self.reload()
        self.assertEqual(self.values(), (3, 3, 3))

    def test_delivery_rejection_does_not_advance_the_streak_or_partially_charge(self):
        from native_purchase_store import PurchaseError

        game = self.game
        game.set_draws(0, 0, 0, 1, 0, 2, 0, 0)
        game.rt.handle_request(0x4807, self.request(2))
        before = deepcopy(game.store.state)
        raw = self.request(2, flow=2)
        with patch.object(game.store, '_deliver', side_effect=PurchaseError('bag full')):
            packets = game.rt.handle_request(0x4807, raw)
        self.assertNotEqual(packets[0][12:16], bytes(4))
        self.assertEqual(game.store.state.items, before.items)
        self.assertEqual(game.store.state.identity['history'], before.identity['history'])
        self.assertEqual(game.store.state.identity['vitality'], before.identity['vitality'])
        self.assertEqual(self.values(), (2, 2, 2))
        game.rt.handle_request(0x4807, raw)
        self.assertEqual(self.values(), (4, 4, 4))
        self.assertEqual(game.count(2100123), 26)
        self.assertEqual(game.h.rng.calls, [100_000_000, 3] * 4)
        self.reload()
        self.assertEqual(self.values(), (4, 4, 4))

    def test_legacy_receipts_preserve_actual_totals_after_new_digs_and_reload(self):
        game = self.game
        game.set_draws(0, 0, 0, 1, 0, 2, 0, 0, 0, 1)
        game.rt.handle_request(0x4807, self.request(3))
        old_receipts = deepcopy(game.store.state.identity['history'])
        proposed = deepcopy(game.store.state)
        for key in ('269', '21034', '270'):
            proposed.achievements['counters'].pop(key, None)
        proposed.achievements['login_days'] = 3
        game.store._commit(proposed)
        self.assertEqual(self.values(), (3, 3, 3))
        game.rt.handle_request(0x4807, self.request(2, flow=2))
        self.assertEqual(self.values(), (5, 5, 5))
        for token, receipt in old_receipts.items():
            self.assertEqual(game.store.state.identity['history'][token], receipt)
        self.reload()
        self.assertEqual(self.values(), (5, 5, 5))
        proposed = deepcopy(game.store.state)
        proposed.achievements['login_days'] += 1
        game.store._commit(proposed)
        self.reload()
        self.assertEqual(self.values(), (5, 5, 5))

    def test_daily_reset_and_local_material_variants_preserve_original_branch_streak(self):
        game = self.game
        game.set_draws(*(value for index in range(10) for value in (0, index % 3)))
        game.rt.handle_request(0x4807, self.request(3))
        self.assertEqual(self.values(), (3, 3, 3))
        self.assertEqual([game.count(tid) for tid in (530023, 530013, 530003)], [1, 1, 1])
        game.clock.now += 86400
        self.reload()
        for flow in range(2, 9):
            packets = game.rt.handle_request(0x4807, self.request(flow=flow))
            self.assertEqual(packets[0][12:16], bytes(4))
        self.assertEqual(game.rt.state['daily_count'], 7)
        self.assertEqual(game.rt.state['cursor'], 10)
        self.assertEqual(self.values(), (10, 10, 10))
        conditions = Conditions(game.store.state, game.c.role)
        self.assertTrue(conditions.eligible(catalog()['definitions']['2219'], game.clock.now))
        self.reload()
        self.assertEqual(self.values(), (10, 10, 10))

    def test_npc_preflight_failure_then_cancel_preserve_only_committed_digs(self):
        game = self.game
        game.set_draws(0, 0, 0, 1, 0, 2, 50_000_000, 0)
        game.rt.handle_request(0x4807, self.request(3))
        proposed = deepcopy(game.store.state)
        proposed.achievements['counters']['270'] = 10
        game.store._commit(proposed)
        raw = self.request(flow=2)
        self.assertEqual(game.rt.handle_request(0x4807, raw), [])
        self.assertEqual(self.values(), (3, 3, 3))
        game.complete(ok=False)
        self.assertEqual(self.values(), (3, 3, 3))
        self.assertEqual(game.count(2100123), 27)
        self.assertEqual(game.rt.handle_request(0x4807, raw), [])
        game.complete()
        self.assertEqual(self.values(), (4, 4, 1))
        self.assertEqual(game.count(2100123), 26)
        self.assertTrue(game.rt.state['active'])
        game.rt.close()
        self.assertFalse(game.rt.state['active'])
        self.assertEqual(self.values(), (4, 4, 1))
        self.assertEqual(list(game.rt.state['completed'].values())[-1]['status'], 'encounter-cancelled')
        self.assertFalse(Conditions(game.store.state, game.c.role).eligible(
            catalog()['definitions']['2219'], game.clock.now))
        saved = game.path.read_bytes()
        game.rt.handle_request(0x4807, raw)
        self.assertEqual(game.path.read_bytes(), saved)
        self.reload()
        self.assertEqual(self.values(), (4, 4, 1))

    def test_sixty_four_batch_retention_keeps_history_and_latest_ten_after_cold_load(self):
        game = self.game
        proposed = deepcopy(game.store.state)
        proposed.items = [replace(proposed.items[0], count=80)]
        game.store._commit(proposed)
        game.set_draws(*(value for index in range(65) for value in (0, index % 3)))
        first_request = self.request()
        for index in range(65):
            if index and index % 20 == 0:
                game.clock.now += 86400
            if index == 64:
                self.reload()
            packets = game.rt.handle_request(0x4807, self.request(flow=index + 1))
            self.assertEqual(packets[0][12:16], bytes(4))

        self.assertEqual(game.rt.state['cursor'], 65)
        self.assertEqual(game.count(2100123), 15)
        self.assertEqual(len(game.rt.state['completed']), 64)
        self.assertEqual(len(game.store.state.identity['history']), 65)
        outcomes = [outcome for record in game.rt.state['completed'].values()
                    for outcome in record['outcomes']]
        self.assertEqual(sorted(row['ordinal'] for row in outcomes), list(range(1, 65)))
        proposed = deepcopy(game.store.state)
        for key in ('269', '21034', '270'):
            proposed.achievements['counters'].pop(key, None)
        game.store._commit(proposed)
        self.reload()
        total, first_dig, streak = self.values()
        self.assertEqual((total, first_dig), (65, 65))
        self.assertGreaterEqual(streak, 10)
        self.assertTrue(Conditions(game.store.state, game.c.role).eligible(
            catalog()['definitions']['2219'], game.clock.now))
        saved = game.path.read_bytes()
        game.rt.handle_request(0x4807, first_request)
        self.assertEqual(game.path.read_bytes(), saved)
        self.assertEqual(len(game.store.state.identity['history']), 65)
        self.assertEqual(game.rt.state['cursor'], 65)

    def test_close_clears_pending_navigation_and_ignores_late_terrain_result(self):
        game = self.game
        game.set_draws(50_000_000, 0)
        game.rt.handle_request(0x4807, self.request())
        self.assertIsNotNone(game.rt.pending)
        saved = game.path.read_bytes()

        self.assertEqual(game.rt.close(), [])
        self.assertIsNone(game.rt.pending)
        self.assert_combat_reset()
        self.assertEqual(game.complete(), [])
        self.assertFalse(game.rt.state['active'])
        self.assertEqual(game.path.read_bytes(), saved)

    def test_close_stale_store_still_leaves_npcs_and_resets_local_combat(self):
        game = self.game
        self.start_encounter()
        old_state = deepcopy(game.store.state)
        current = PurchaseStore(game.path, game.mall.actor, game.policies,
                                wall_clock=game.clock)
        changed = deepcopy(current.state)
        changed.wallets['points'] = 7
        current._commit(changed)
        current_state = deepcopy(current.state)
        current_saved = game.path.read_bytes()
        expected = [build_npc_leave(rid) for rid in game.rt.combat.visible]

        self.assertEqual(game.rt.close(), expected)

        self.assertEqual(game.store.state, old_state)
        self.assertEqual(game.path.read_bytes(), current_saved)
        self.assertEqual(current.state, current_state)
        self.assertTrue(current.state.identity['activities']['treasure']['active'])
        self.assert_combat_reset()

    def test_close_oserror_propagates_without_leaving_or_resetting_combat(self):
        game = self.game
        self.start_encounter()
        before = deepcopy(game.store.state)
        saved = game.path.read_bytes()
        visible = set(game.rt.combat.visible)
        combat_state = deepcopy(game.rt.combat.state)

        with patch('native_purchase_store.os.replace',
                   side_effect=OSError('treasure close disk failure')) as replace_file:
            with self.assertRaisesRegex(OSError, 'treasure close disk failure'):
                game.rt.close()

        replace_file.assert_called_once()
        self.assertEqual(game.store.state, before)
        self.assertEqual(game.path.read_bytes(), saved)
        self.assertEqual(game.rt.combat.visible, visible)
        self.assertEqual(game.rt.combat.state, combat_state)

        expected = [build_npc_leave(rid) for rid in game.rt.combat.visible]
        self.assertEqual(game.rt.close(), expected)
        self.assert_combat_reset()

    def test_close_nonstale_purchase_error_propagates_without_local_cleanup(self):
        game = self.game
        self.start_encounter()
        before = deepcopy(game.store.state)
        saved = game.path.read_bytes()
        visible = set(game.rt.combat.visible)
        combat_state = deepcopy(game.rt.combat.state)

        with patch.object(game.store, '_commit',
                          side_effect=PurchaseError('unrelated treasure close failure')) as commit:
            with self.assertRaisesRegex(PurchaseError, 'unrelated treasure close failure'):
                game.rt.close()

        commit.assert_called_once()
        self.assertEqual(game.store.state, before)
        self.assertEqual(game.path.read_bytes(), saved)
        self.assertEqual(game.rt.combat.visible, visible)
        self.assertEqual(game.rt.combat.state, combat_state)

        expected = [build_npc_leave(rid) for rid in game.rt.combat.visible]
        self.assertEqual(game.rt.close(), expected)
        self.assert_combat_reset()


if __name__ == '__main__':
    unittest.main()
