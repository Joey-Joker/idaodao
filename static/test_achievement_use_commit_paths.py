from copy import deepcopy
from dataclasses import asdict, replace
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from achievement_catalog import catalog
from achievement_events import observe_request
from achievement_progress import Conditions
from achievement_state import ensure
from native_items import NormalItem
import native_purchase_store as purchases
from role_appearance_store import store_path


class AchievementUseCommitPathTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.path = store_path(self.root, 73)
        self.policies = {88080: purchases.ItemPolicy('normal', 99)}
        self.requirement = catalog()['requirements']['1277']
        self.assertEqual((self.requirement['eAchvReqType'], self.requirement['iAchvReqParam1']), (5, 88080))

    def receipt(self, count):
        offer = purchases.Offer('use.88080.1.0', 88080, 1, 'points', 0)
        return dict(lines=[dict(asdict(offer), quantity=count)])

    def cold(self):
        return purchases.PurchaseStore(self.path, 73, self.policies, wall_clock=lambda: 1000)

    def legacy(self, counters=None, *, item=False):
        store = self.cold()
        proposed = deepcopy(store.state)
        proposed.receipts = {'gift.old': self.receipt(2)}
        proposed.achievements = {}
        if counters is not None:
            ensure(proposed)['counters'].update(counters)
        if item:
            proposed.items = [NormalItem(88080, 123, 5, 0)]
        self.path.write_bytes(store._serialize(proposed))
        return self.cold()

    def value(self, store):
        return Conditions(store.state, dict(career=5, level=150)).value(self.requirement)

    def counter(self, store):
        return store.state.achievements.get('counters', {}).get('1277', 0)

    def commit(self, route, store, proposed):
        if route == 'single':
            store._commit(proposed)
        else:
            with purchases.purchase_save_guard:
                purchases.commit_family_saves(self.root, [(store, proposed)])

    def test_old_receipts_plus_new_receipt_recover_with_other_counters(self):
        for route in ('single', 'family'):
            with self.subTest(route=route):
                store = self.legacy({'3': 7})
                saved = self.path.read_bytes()
                self.assertEqual(self.value(store), 2)
                self.assertEqual(self.counter(store), 0)
                self.assertEqual(self.path.read_bytes(), saved)
                proposed = deepcopy(store.state)
                proposed.receipts['gift.new'] = self.receipt(3)
                self.commit(route, store, proposed)
                self.assertEqual(store.state.achievements['counters']['3'], 7)
                self.assertEqual(self.counter(store), 5)
                self.assertEqual(self.value(store), 5)
                self.assertEqual(self.counter(self.cold()), 5)
                saved = self.path.read_bytes()
                self.commit(route, store, proposed)
                self.assertEqual(self.path.read_bytes(), saved)
                self.assertEqual(self.counter(store), 5)

    def test_existing_empty_achievements_also_recover_old_receipts(self):
        for route in ('single', 'family'):
            with self.subTest(route=route):
                store = self.legacy()
                proposed = deepcopy(store.state)
                self.commit(route, store, proposed)
                self.assertEqual(self.counter(store), 2)
                self.assertEqual(self.counter(self.cold()), 2)

    def test_existing_higher_or_lower_type5_counter_uses_history_as_lower_bound(self):
        for route in ('single', 'family'):
            for count in (1, 7):
                with self.subTest(route=route, count=count):
                    store = self.legacy({'3': 7, '1277': count})
                    self.assertEqual(self.value(store), max(2, count))
                    proposed = deepcopy(store.state)
                    proposed.receipts['gift.new'] = self.receipt(3)
                    self.commit(route, store, proposed)
                    self.assertEqual(self.counter(store), max(2, count) + 3)
                    self.assertEqual(self.counter(self.cold()), max(2, count) + 3)
                    self.assertEqual(store.state.achievements['counters']['3'], 7)

    def test_same_object_commit_preserves_old_receipts_once(self):
        for route in ('single', 'family'):
            with self.subTest(route=route):
                store = self.legacy({'3': 7})
                proposed = store.state
                self.commit(route, store, proposed)
                self.assertEqual(self.counter(store), 2)
                self.assertEqual(self.counter(self.cold()), 2)
                saved = self.path.read_bytes()
                self.commit(route, store, store.state)
                self.assertEqual(self.path.read_bytes(), saved)
                self.assertEqual(self.counter(store), 2)

    def test_single_failed_write_restores_proposal_and_retry_counts_once(self):
        store = self.legacy({'3': 7})
        proposed = deepcopy(store.state)
        proposed.receipts['gift.new'] = self.receipt(3)
        before = deepcopy(store.state)
        proposal_before = deepcopy(proposed)
        saved = self.path.read_bytes()
        digest = store.persisted_sha256
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('type5 single write failed')):
            with self.assertRaisesRegex(OSError, 'type5 single write failed'):
                self.commit('single', store, proposed)
        self.assertEqual(store.state, before)
        self.assertEqual(proposed, proposal_before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(store.persisted_sha256, digest)
        self.commit('single', store, proposed)
        self.assertEqual(self.counter(store), 5)
        self.assertEqual(self.counter(self.cold()), 5)
        saved = self.path.read_bytes()
        self.commit('single', store, proposed)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_single_same_object_failed_write_keeps_online_state_until_retry(self):
        store = self.legacy({'3': 7})
        proposed = store.state
        before = deepcopy(proposed)
        saved = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('type5 same object failed')):
            with self.assertRaisesRegex(OSError, 'type5 same object failed'):
                self.commit('single', store, proposed)
        self.assertIs(store.state, proposed)
        self.assertEqual(store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.commit('single', store, proposed)
        self.assertEqual(self.counter(store), 2)
        self.assertEqual(self.counter(self.cold()), 2)

    def test_family_failed_journal_restores_proposal_and_online_stores_before_retry(self):
        store = self.legacy({'3': 7})
        peer = self.cold()
        proposed = deepcopy(store.state)
        proposed.receipts['gift.new'] = self.receipt(3)
        before = deepcopy(store.state)
        proposal_before = deepcopy(proposed)
        saved = self.path.read_bytes()
        digest = store.persisted_sha256
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('type5 journal failed')):
            with self.assertRaisesRegex(OSError, 'type5 journal failed'):
                self.commit('family', store, proposed)
        self.assertEqual(proposed, proposal_before)
        self.assertEqual(store.state, before)
        self.assertEqual(peer.state, before)
        self.assertEqual(store.persisted_sha256, digest)
        self.assertEqual(peer.persisted_sha256, digest)
        self.assertEqual(self.path.read_bytes(), saved)
        self.commit('family', store, proposed)
        cold = self.cold()
        for current in (store, peer, cold):
            self.assertEqual(self.counter(current), 5)
            self.assertEqual(current.persisted_sha256, cold.persisted_sha256)
        saved = self.path.read_bytes()
        self.commit('family', store, proposed)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.counter(peer), 5)

    def test_family_same_object_retry_synchronizes_recovered_counter_to_peer(self):
        store = self.legacy({'3': 7})
        peer = self.cold()
        proposed = store.state
        before = deepcopy(proposed)
        saved = self.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('type5 alias journal failed')):
            with self.assertRaisesRegex(OSError, 'type5 alias journal failed'):
                self.commit('family', store, proposed)
        self.assertIs(store.state, proposed)
        self.assertEqual(proposed, before)
        self.assertEqual(peer.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.commit('family', store, proposed)
        cold = self.cold()
        self.assertEqual(self.counter(store), 2)
        self.assertEqual(self.counter(cold), 2)
        self.assertEqual(peer.persisted_sha256, cold.persisted_sha256)
        self.assertEqual(self.counter(peer), 2)

    def test_family_same_object_updates_online_counter_not_only_digest(self):
        store = self.legacy({'3': 7})
        peer = self.cold()
        self.commit('family', store, store.state)
        cold = self.cold()
        self.assertEqual(self.counter(store), 2)
        self.assertEqual(self.counter(cold), 2)
        self.assertEqual(peer.persisted_sha256, cold.persisted_sha256)
        self.assertEqual(self.value(peer), 2)
        self.assertEqual(self.counter(peer), 2)

    def test_family_durable_journal_recovers_member_write_failure_once(self):
        store = self.legacy({'3': 7})
        peer = self.cold()
        proposed = deepcopy(store.state)
        proposed.receipts['gift.new'] = self.receipt(3)
        saved = self.path.read_bytes()
        replace_bytes = purchases._replace_purchase_bytes

        def fail_member_write(path, data):
            if Path(path).resolve() == self.path.resolve():
                raise OSError('type5 member write failed')
            return replace_bytes(path, data)

        with patch('native_purchase_store._replace_purchase_bytes', side_effect=fail_member_write):
            with self.assertRaises(purchases.FamilySavePending):
                self.commit('family', store, proposed)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.counter(store), 5)
        self.assertEqual(self.counter(peer), 5)
        cold = self.cold()
        self.assertEqual(self.counter(cold), 5)
        self.assertEqual(store.persisted_sha256, cold.persisted_sha256)
        saved = self.path.read_bytes()
        self.commit('family', store, proposed)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.counter(self.cold()), 5)

    def test_observed_consumption_and_new_receipt_add_to_old_history_once(self):
        from test_mall_voucher_exchange import request

        for route in ('single', 'family'):
            with self.subTest(route=route):
                store = self.legacy({'3': 7}, item=True)
                peer = self.cold()
                proposed = deepcopy(store.state)
                proposed.items = [replace(proposed.items[0], count=2)]
                proposed.receipts['gift.new'] = self.receipt(3)
                body = struct.pack('>BBHBIHHHi', 3, 2, 0, 0, 0, 1, 0, 0, 77)
                raw = request(73, 0x3e80, 1, body)
                with observe_request(store, 0x3e80, raw):
                    self.commit(route, store, proposed)
                self.assertEqual(self.counter(store), 5)
                self.assertEqual(self.counter(self.cold()), 5)
                if route == 'family':
                    self.assertEqual(self.counter(peer), 5)
                    self.assertEqual(peer.state.items[0].count, 2)
                saved = self.path.read_bytes()
                with observe_request(store, 0x3e80, raw):
                    self.commit(route, store, deepcopy(store.state))
                self.assertEqual(self.path.read_bytes(), saved)
                self.assertEqual(self.counter(store), 5)


if __name__ == '__main__':
    unittest.main()
