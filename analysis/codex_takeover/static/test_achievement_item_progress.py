from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from achievement_catalog import catalog
from achievement_events import record_changes
from achievement_progress import Conditions
from achievement_state import initial
from native_achievements import Achievements, initial_packets
from native_items import EquipmentItem, NormalItem
from native_purchase_store import ItemPolicy, PurchaseStore, State


class ItemAchievementProgressTests(unittest.TestCase):
    def setUp(self):
        self.state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        self.role = dict(career=5, level=130, model='00000000')

    def test_owned_equipment_restores_get_item_and_syncs_as_ready(self):
        self.state.items.append(EquipmentItem(9201398, 1, 0, 100))
        self.state.equipped.append(EquipmentItem(9201398, 2, 0, 100, container=1))
        requirement = catalog()['requirements']['5545']
        achievement = catalog()['definitions']['28005']
        conditions = Conditions(self.state, self.role)

        self.assertEqual(conditions.value(requirement), 2)
        self.assertTrue(conditions.eligible(achievement, 0))

        initial = next(
            packet for packet in initial_packets(self.state, self.role, now=0)
            if int.from_bytes(packet[4:8], 'big') == 0x1D6B
        )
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
            initial_values[requirement_id] = int.from_bytes(
                initial[offset + 8:offset + 8 + width], 'big')
            offset += 8 + width
        self.assertEqual(initial_values[5545], 2)

        store = SimpleNamespace(actor=123, state=self.state, wall_clock=lambda: 0,
                                assert_current_save=lambda: None)
        coordinator = SimpleNamespace(
            scene_ready=True,
            cultivation=SimpleNamespace(_condition_state_sent=True),
            active=[None, None, SimpleNamespace(store=store)],
            role=self.role,
            profile=dict(_ratings=dict(gongli=0, zhanli=0), fight=[0] * 169),
            social=SimpleNamespace(achievement_family_context=lambda: (0, (False, False))),
            fitting_lottery=SimpleNamespace(
                shop=SimpleNamespace(completed_achievements=lambda: {})),
        )
        service = Achievements(coordinator, lambda *args, **kwargs: None)
        service.current_game_hour = lambda: None
        packets = service.sync(force=True)
        values = [packet for packet in packets
                  if int.from_bytes(packet[4:8], 'big') == 0x1D6C
                  and int.from_bytes(packet[12:16], 'big') == 5545]
        refreshed = set()
        for packet in packets:
            if int.from_bytes(packet[4:8], 'big') != 0x1D79:
                continue
            count = int.from_bytes(packet[12:16], 'big', signed=True)
            refreshed.update(int.from_bytes(packet[16 + index * 4:20 + index * 4], 'big')
                             for index in range(count))
        self.assertEqual(len(values), 1)
        self.assertEqual(int.from_bytes(values[0][20:24], 'big'), 2)
        self.assertIn(5545, service.ready)
        self.assertIn(5545, refreshed)

    def test_owned_item_stacks_restore_counts_and_saved_progress_is_preserved(self):
        requirement = catalog()['requirements']['14259']
        achievement = catalog()['definitions']['26863']
        self.state.items.append(NormalItem(1801690, 1, 999, 0))
        conditions = Conditions(self.state, self.role)
        self.assertEqual(conditions.value(requirement), 999)
        self.assertFalse(conditions.eligible(achievement, 0))

        self.state.items[0] = NormalItem(1801690, 1, 1000, 0)
        conditions = Conditions(self.state, self.role)
        self.assertEqual(conditions.value(requirement), 1000)
        self.assertTrue(conditions.eligible(achievement, 0))

        self.state.items.clear()
        self.state.achievements['counters'] = {'14259': 1100}
        self.assertEqual(Conditions(self.state, self.role).value(requirement), 1100)

    def test_legacy_item_count_is_preserved_before_consumption(self):
        self.state.items = [NormalItem(1801690, 1, 999, 0)]
        self.state.achievements = initial()
        self.state.achievements['login_days'] = 3
        proposed = deepcopy(self.state)
        proposed.items.clear()
        store = SimpleNamespace(state=self.state, wall_clock=lambda: 1000)

        record_changes(self.state, proposed, store)

        self.assertEqual(proposed.achievements['counters']['14259'], 999)
        self.assertEqual(Conditions(proposed, self.role).value(catalog()['requirements']['14259']), 999)
        self.assertEqual(self.state.achievements['counters'], {})
        saved = deepcopy(proposed.achievements)
        record_changes(proposed, proposed, store)
        self.assertEqual(proposed.achievements, saved)

    def test_same_state_collection_migration_keeps_legacy_item_use_receipts(self):
        self.state.fashion_owned = {3801: 0}
        self.state.receipts = {'gift.old': dict(product_id='use.88080.1.0', quantity=2)}
        store = SimpleNamespace(state=self.state, wall_clock=lambda: 1000)
        record_changes(self.state, self.state, store)
        self.assertEqual(self.state.achievements['counters']['2652'], 1)
        self.assertEqual(self.state.achievements['counters']['1277'], 2)
        saved = deepcopy(self.state.achievements)
        record_changes(self.state, self.state, store)
        self.assertEqual(self.state.achievements, saved)

    def test_new_items_accumulate_after_legacy_floor_and_preserve_higher_history(self):
        for saved, expected in ((0, 1000), (20, 1000), (1100, 1101)):
            with self.subTest(saved=saved):
                before = deepcopy(self.state)
                before.items = [NormalItem(1801690, 1, 999, 0)]
                before.achievements = initial()
                before.achievements['counters']['14259'] = saved
                proposed = deepcopy(before)
                proposed.items = [NormalItem(1801690, 1, 1000, 0)]
                store = SimpleNamespace(state=before, wall_clock=lambda: 1000)
                record_changes(before, proposed, store)
                self.assertEqual(proposed.achievements['counters']['14259'], expected)

                consumed = deepcopy(proposed)
                consumed.items.clear()
                record_changes(proposed, consumed, store)
                self.assertEqual(consumed.achievements['counters']['14259'], expected)
                self.assertTrue(Conditions(consumed, self.role).eligible(catalog()['definitions']['26863'], 0))

    def test_equipment_transfer_does_not_count_as_another_acquisition(self):
        self.state.items = [EquipmentItem(9201398, 1, 0, 100)]
        self.state.equipped = [EquipmentItem(9201398, 2, 0, 100, container=1)]
        proposed = deepcopy(self.state)
        proposed.items.clear()
        proposed.equipped.append(EquipmentItem(9201398, 1, 1, 100, container=1))
        store = SimpleNamespace(state=self.state, wall_clock=lambda: 1000)
        record_changes(self.state, proposed, store)
        self.assertEqual(proposed.achievements['counters']['5545'], 2)

        removed = deepcopy(proposed)
        removed.equipped.clear()
        record_changes(proposed, removed, store)
        self.assertEqual(removed.achievements['counters']['5545'], 2)

    def test_legacy_item_migration_rolls_back_on_failed_save_and_survives_reload(self):
        with TemporaryDirectory() as root:
            policies = {1801690: ItemPolicy('normal', 9999)}
            store = PurchaseStore(Path(root) / 'role.json', 73, policies)
            legacy = deepcopy(store.state)
            legacy.items = [NormalItem(1801690, 1, 999, 0)]
            legacy.achievements = initial()
            legacy.achievements['login_days'] = 3
            with patch('achievement_events.record_changes'):
                store._commit(legacy)
            proposed = deepcopy(store.state)
            proposed.items.clear()
            saved_bytes = store.path.read_bytes()
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('fixture write failed')):
                with self.assertRaises(OSError):
                    store._commit(proposed)
            self.assertEqual(store.path.read_bytes(), saved_bytes)
            self.assertEqual(store.state.achievements['counters'], {})
            self.assertEqual(proposed.achievements['counters'], {})

            store._commit(proposed)
            cold = PurchaseStore(store.path, 73, policies)
            self.assertEqual(cold.state.achievements['counters']['14259'], 999)
            cold._commit(deepcopy(cold.state))
            self.assertEqual(cold.state.achievements['counters']['14259'], 999)

    def test_legacy_item_migration_uses_family_commit_and_updates_live_connections(self):
        from native_purchase_store import commit_family_saves
        from role_appearance_store import store_path

        with TemporaryDirectory() as root:
            root = Path(root)
            policies = {1801690: ItemPolicy('normal', 9999)}
            store = PurchaseStore(store_path(root, 73), 73, policies)
            legacy = deepcopy(store.state)
            legacy.items = [NormalItem(1801690, 1, 999, 0)]
            legacy.achievements = initial()
            legacy.achievements['login_days'] = 3
            with patch('achievement_events.record_changes'):
                store._commit(legacy)
            observer = PurchaseStore(store.path, 73, policies)
            proposed = deepcopy(store.state)
            proposed.items.clear()
            saved_bytes = store.path.read_bytes()
            with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('fixture journal failed')):
                with self.assertRaises(OSError):
                    commit_family_saves(root, [(store, proposed)])
            self.assertEqual(store.path.read_bytes(), saved_bytes)
            self.assertEqual(proposed.achievements['counters'], {})
            self.assertEqual(observer.state.achievements['counters'], {})

            commit_family_saves(root, [(store, proposed)])
            cold = PurchaseStore(store.path, 73, policies)
            for connection in (store, observer, cold):
                self.assertEqual(connection.state.items, [])
                self.assertEqual(connection.state.achievements['counters']['14259'], 999)


if __name__ == '__main__':
    unittest.main()
