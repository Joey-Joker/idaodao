from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import struct
import unittest
from unittest.mock import patch

from achievement_catalog import catalog
from achievement_events import record_changes
from achievement_progress import Conditions
from achievement_state import initial
from native_achievements import handle_completion
from native_purchase_store import ItemPolicy, Offer, PurchaseStore, State


class ShopAchievementProgressTests(unittest.TestCase):
    def setUp(self):
        self.state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        self.state.achievements = initial()
        self.state.achievements['login_days'] = 3
        self.requirement = catalog()['requirements']['5657']
        self.role = dict(career=5, level=130)
        self.state.receipts = {
            'npc:old': dict(lines=[dict(product_id='npc.shelf.9200364', quantity=2)]),
        }

    def test_existing_shop_receipts_restore_progress_with_other_achievements(self):
        self.assertEqual(Conditions(self.state, self.role).value(self.requirement), 2)
        self.state.achievements['counters']['5657'] = 20
        self.assertEqual(Conditions(self.state, self.role).value(self.requirement), 20)

    def test_new_purchase_adds_to_legacy_receipts_once_and_keeps_higher_count(self):
        for saved, expected in ((0, 5), (1, 5), (20, 23)):
            with self.subTest(saved=saved):
                before = deepcopy(self.state)
                before.achievements['counters']['5657'] = saved
                proposed = deepcopy(before)
                proposed.receipts['npc:new'] = dict(
                    lines=[dict(product_id='npc.shelf.9200364', quantity=3)])
                record_changes(before, proposed, SimpleNamespace(state=before))
                self.assertEqual(proposed.achievements['counters']['5657'], expected)
                self.assertEqual(before.achievements['counters']['5657'], saved)
                saved_progress = deepcopy(proposed.achievements)
                record_changes(proposed, proposed, SimpleNamespace(state=proposed))
                self.assertEqual(proposed.achievements, saved_progress)

    def test_shop_projection_uses_exact_shelf_and_committed_purchase_lines(self):
        self.state.receipts.update({
            'fitting:old': dict(lines=[dict(product_id='fitting.shelf.9200364.offer', quantity=3)]),
            'encore:old': dict(product_id='encore.shelf.9200364', quantity=4),
            'other:old': dict(lines=[
                dict(product_id='npc.shelf.92003640', quantity=100),
                dict(product_id='fixture.shelf.9200364', quantity=100),
                dict(product_id='gift.9200364', quantity=100),
            ]),
        })
        self.assertEqual(Conditions(self.state, self.role).value(self.requirement), 9)

    def test_purchase_failure_retry_claim_and_cold_load_keep_legacy_count(self):
        with TemporaryDirectory() as root:
            policies = {1801690: ItemPolicy('normal', 9999)}
            store = PurchaseStore(Path(root) / 'role.json', 73, policies,
                                  initial_wallets={'points': 1000}, wall_clock=lambda: 1000)
            offer = Offer('npc.shelf.9200364', 1801690, 1, 'points', 1, 0)
            with patch('achievement_events.record_changes'):
                legacy = deepcopy(store.state)
                legacy.achievements = initial()
                legacy.achievements['login_days'] = 3
                store._commit(legacy)
                store.purchase_cart([(offer, 2)], 'legacy-purchase')
            self.assertEqual(Conditions(store.state, self.role).value(self.requirement), 2)
            saved_bytes = store.path.read_bytes()
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('fixture write failed')):
                with self.assertRaises(OSError):
                    store.purchase_cart([(offer, 3)], 'new-purchase')
            self.assertEqual(store.path.read_bytes(), saved_bytes)
            self.assertEqual(store.state.achievements['counters'], {})

            self.assertTrue(store.purchase_cart([(offer, 3)], 'new-purchase'))
            self.assertEqual(store.state.achievements['counters']['5657'], 5)
            saved_bytes = store.path.read_bytes()
            self.assertFalse(store.purchase_cart([(offer, 3)], 'new-purchase'))
            self.assertEqual(store.path.read_bytes(), saved_bytes)
            cold = PurchaseStore(store.path, 73, policies, wall_clock=lambda: 1000)
            self.assertEqual(Conditions(cold.state, self.role).values()[5657], 5)
            self.assertTrue(Conditions(cold.state, self.role).eligible(catalog()['definitions']['7621'], 1000))

            mall = SimpleNamespace(store=cold, actor=73, _restore=lambda: None,
                                   snapshot_packets=lambda: [], money=lambda: b'')
            request = struct.pack('>IIIIQII', 32, 0x1D6D, 0, 0, 73, 0x1D6D, 7621)
            reply = handle_completion(mall, self.role, lambda *args, **kwargs: None, 0x1D6D, request)
            self.assertEqual(struct.unpack_from('>IiI', reply[0], 12), (7621, 0, 1000))
            saved_bytes = store.path.read_bytes()
            handle_completion(mall, self.role, lambda *args, **kwargs: None, 0x1D6D, request)
            self.assertEqual(store.path.read_bytes(), saved_bytes)
            reloaded = PurchaseStore(store.path, 73, policies, wall_clock=lambda: 1000)
            self.assertEqual(reloaded.state.achievements['completed']['7621'], 1000)
            self.assertEqual(reloaded.state.achievements['counters']['5657'], 5)


if __name__ == '__main__':
    unittest.main()
