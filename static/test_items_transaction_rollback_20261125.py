from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import test_mall_lifetime_five_agents_20261125 as fixture
from native_inventory_store import SaveError
from native_purchase_store import PurchaseError, PurchaseStore


class ItemTransactionRollbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.LifetimeGameplayTests.setUpClass()

    def setUp(self):
        self.case = fixture.LifetimeGameplayTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.case.prepare()

    def test_failed_restore_rolls_back_and_retry_consumes_once(self):
        before = self.case.snapshot()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated disk failure')):
            with self.assertRaisesRegex(OSError, 'isolated disk failure'):
                self.case.items.handle_request(0x3e80, fixture.request())
        self.assertEqual(self.case.snapshot(), before)
        self.assertEqual(fixture.error(self.case.items.handle_request(0x3e80, fixture.request())), 0)
        self.assertEqual(self.case.items.bag.items[(2, 0)].count, 4)
        self.assertEqual(self.case.effect.powers[0], (280, 280))
        self.assertEqual(self.case.effect.ready_at, {fixture.HP: self.case.mono + 180})
        self.case.open()
        self.assertEqual(self.case.items.bag.items[(2, 0)].count, 4)
        self.assertEqual(self.case.effect.powers[0], (280, 280))

    def test_rejected_request_cannot_persist_failed_restore(self):
        before = self.case.snapshot()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated disk failure')):
            with self.assertRaises(OSError):
                self.case.items.handle_request(0x3e80, fixture.request())
        rejected = bytearray(fixture.request(flow=2))
        struct.pack_into('>H', rejected, 39, 1)
        self.assertEqual(fixture.error(self.case.items.handle_request(0x3e80, rejected)), -120008)
        self.assertEqual(self.case.snapshot(), before)

    def test_stale_save_rejection_keeps_live_inventory_and_newer_wallet(self):
        store = self.case.mall.store
        other = PurchaseStore(store.path, store.actor, store.policies,
                              wall_clock=store.wall_clock, mono_clock=store.mono_clock)
        newer = deepcopy(other.state)
        newer.wallets['points'] -= 1
        other._commit(newer)
        before = self.case.snapshot()
        with self.assertRaises(PurchaseError):
            self.case.items.handle_request(0x3e80, fixture.request())
        self.assertEqual(self.case.snapshot(), before)
        self.case.open()
        self.assertEqual(self.case.mall.store.state.wallets['points'], newer.wallets['points'])
        self.assertEqual(self.case.items.bag.items[(2, 0)].count, 5)

    def test_save_error_preserves_previous_successful_effect(self):
        self.case.items.handle_request(0x3e80, fixture.request())
        self.case.wall += 180
        self.case.mono += 180
        before = self.case.snapshot()
        with patch.object(self.case.items, 'persist', side_effect=SaveError('invalid save')):
            with self.assertRaises(SaveError):
                self.case.items.handle_request(0x3e80, fixture.request(flow=2))
        self.assertEqual(self.case.snapshot(), before)

    def test_failed_move_and_split_restore_bag_and_guid_allocator(self):
        for amount in (0, 2):
            with self.subTest(amount=amount):
                before = self.case.snapshot()
                transfers = self.case.items.transfers
                allocator = transfers.next_guid
                last_result = transfers.last_result
                body = struct.pack('>BBHBHHi', 1, 2, 0, 2, 3, amount, 77)
                packet = struct.pack('>IIQQI', 28 + len(body), 0x3e80, 1, fixture.ACTOR, 0x3e80) + body
                with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated disk failure')):
                    with self.assertRaises(OSError):
                        self.case.items.handle_request(0x3e80, packet)
                self.assertEqual(self.case.snapshot(), before)
                self.assertEqual(transfers.next_guid, allocator)
                self.assertEqual(transfers.last_result, last_result)
        self.assertEqual(fixture.error(self.case.items.handle_request(0x3e80, packet)), 0)
        self.assertEqual(self.case.items.bag.items[(2, 0)].count, 3)
        self.assertEqual(self.case.items.bag.items[(2, 3)].count, 2)
        self.case.open()
        self.assertEqual(self.case.items.bag.items[(2, 0)].count, 3)
        self.assertEqual(self.case.items.bag.items[(2, 3)].count, 2)


if __name__ == '__main__':
    unittest.main()
