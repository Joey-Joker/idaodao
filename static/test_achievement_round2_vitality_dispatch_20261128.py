"""真实活力药旧请求在耗尽或原格换物后仍由原回执处理。"""
from copy import deepcopy
import unittest
from unittest.mock import patch

from static.identity import test_native_identity_vitality_items as fixture
from native_items import NormalItem
from native_identity import Identity
from native_purchase_store import ItemPolicy, PurchaseStore


class VitalityDispatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.NativeVitalityMedicineTests.setUpClass()

    def setUp(self):
        self.case = fixture.NativeVitalityMedicineTests(methodName='runTest')
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        case = self.case
        case.seed([NormalItem(9554016, 400, 1, 0)], 60000)
        self.raw = case.use(0, 81000)
        self.assertTrue(case.accepted(case.identity.handle_request(0x3e80, self.raw)))
        self.assertEqual(case.mall.store.state.items, [])

    def test_exhausted_medicine_replays_original_success_without_recovery_or_write(self):
        case = self.case
        before = case.path.read_bytes(), deepcopy(case.mall.store.state)
        with patch.object(case.mall.store, '_commit', side_effect=AssertionError('旧药请求不得提交')):
            replies = case.identity.handle_request(0x3e80, self.raw)
            self.assertIsNotNone(replies)
            self.assertTrue(case.accepted(replies))
        self.assertEqual((case.path.read_bytes(), case.mall.store.state), before)

    def replace_with_book(self):
        case = self.case
        case.mall.store.policies[40102101] = ItemPolicy('normal', 99, allowed_flags=(0, 1))
        draft = deepcopy(case.mall.store.state)
        draft.items = [NormalItem(40102101, 401, 1, 0, flags=1)]
        case.mall.store._commit(draft)

    def test_medicine_replay_does_not_collect_replacement_book(self):
        case = self.case
        self.replace_with_book()
        before = case.path.read_bytes(), deepcopy(case.mall.store.state)
        replies = case.identity.handle_request(0x3e80, self.raw)
        self.assertEqual(case.path.read_bytes(), before[0], '旧活力药请求重新消费了原格墨宝')
        self.assertTrue(case.accepted(replies))
        ack = next(packet for packet in replies if int.from_bytes(packet[4:8], 'big') == 0x3e81)
        self.assertEqual(int.from_bytes(ack[17:21], 'big'), 9554016)
        self.assertEqual(case.mall.store.state, before[1])

    def test_stale_medicine_receipt_rejects_before_replacement_adapter_or_snapshot(self):
        case = self.case
        self.replace_with_book()
        external = PurchaseStore(case.path, case.mall.actor, case.mall.store.policies, wall_clock=lambda:1000)
        draft = deepcopy(external.state)
        draft.wallets['silver'] = draft.wallets.get('silver', 0) + 1
        external._commit(draft)
        before = case.path.read_bytes(), deepcopy(case.mall.store.state), deepcopy(external.state)
        with (patch.object(case.identity.atlas, 'handle_request', side_effect=AssertionError('旧药回执不得派给墨宝')),
              patch.object(case.mall, 'snapshot_packets', side_effect=AssertionError('旧药回执不得发布背包'))):
            self.assertEqual(case.identity.handle_request(0x3e80, self.raw), [])
        self.assertEqual((case.path.read_bytes(), case.mall.store.state, external.state), before)

    def test_cold_replay_uses_current_vitality_and_read_errors_propagate(self):
        from vitality_protocol import SYNC, decode_sync
        case = self.case
        draft = deepcopy(case.mall.store.state)
        draft.identity['vitality']['current'] -= 200
        case.mall.store._commit(draft)
        loaded = PurchaseStore(case.path, case.mall.actor, case.mall.store.policies, wall_clock=lambda:1000)
        case.mall.store = loaded
        cold = Identity(case.c, lambda *a, **k:None, clock=lambda:1000)
        before = case.path.read_bytes(), deepcopy(loaded.state)
        with patch.object(loaded, '_commit', side_effect=AssertionError('冷载重放不得再次恢复活力')):
            replies = cold.handle_request(0x3e80, self.raw)
            self.assertTrue(case.accepted(replies))
            vitality = next(packet for packet in replies if int.from_bytes(packet[4:8], 'big') == SYNC)
            self.assertEqual(decode_sync(vitality)['current'], loaded.state.identity['vitality']['current'])
        with patch('native_purchase_store.read_purchase_save', side_effect=OSError('medicine read unavailable')):
            with self.assertRaisesRegex(OSError, 'medicine read unavailable'):
                cold.handle_request(0x3e80, self.raw)
        self.assertEqual((case.path.read_bytes(), loaded.state), before)


if __name__ == '__main__':
    unittest.main()
