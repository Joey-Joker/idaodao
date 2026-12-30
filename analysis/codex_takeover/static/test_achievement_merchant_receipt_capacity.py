"""真实商贾事务的回执容量、冷载重放及写盘失败原子性。"""
import hashlib
from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from identity_state import MAX_HISTORY
import identity_merchant as rules
import identity_merchant_protocol as wire
from native_identity_merchant import Merchant
from native_purchase_store import PurchaseStore
from static.identity import test_native_identity_merchant as fixture


class MerchantReceiptCapacityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.MerchantRuntimeTests.setUpClass()

    def setUp(self):
        self.case = fixture.MerchantRuntimeTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        sample = self.case.terrain.player_sample
        self.case.terrain.player_sample = lambda *args: dict(sample(*args), z_factor=2)
        self.store = self.case.store

    def seed_history(self, count):
        draft = deepcopy(self.store.state)
        history = draft.identity['history']
        self.assertLessEqual(len(history), count)
        for index in range(len(history), count):
            token = 'id_' + hashlib.sha256(f'merchant-capacity-{index}'.encode()).hexdigest()
            self.assertNotIn(token, history)
            history[token] = dict(operation='capacity_fixture',
                                  command=dict(action='fixture', index=index), response=[])
        self.store._commit(draft)
        return deepcopy(self.store.state.identity['history'])

    def snapshot(self):
        return (deepcopy(self.store.state), self.case.path.read_bytes(),
                self.store.persisted_sha256)

    def assert_unchanged(self, before):
        self.assertEqual(self.store.state, before[0])
        self.assertEqual(self.case.path.read_bytes(), before[1])
        self.assertEqual(self.store.persisted_sha256, before[2])

    def reload(self):
        before = self.snapshot()
        self.store = PurchaseStore(self.case.path, fixture.f.ACTOR, self.case.policies,
                                   wall_clock=self.case.clock)
        self.case.store = self.store
        self.case.mall.store = self.store
        self.case.rt = Merchant(self.case.host, terrain=self.case.terrain)
        self.assert_unchanged(before)

    def assert_ack(self, packets, mid, error=0):
        replies = [packet for packet in packets if int.from_bytes(packet[4:8], 'big') == mid]
        self.assertEqual(len(replies), 1)
        self.assertEqual(struct.unpack_from('>i', replies[0], 12)[0], error)

    def assert_progress(self, count, silver, previous):
        history = self.store.state.identity['history']
        self.assertEqual(len(history), count)
        self.assertEqual({key: history[key] for key in previous}, previous)
        self.assertEqual(self.store.state.wallets['silver'], silver)
        self.assertEqual(self.store.state.wallets['bound_silver'], 100000000)

    def assert_replay(self, mid, raw, ack):
        for cold in (False, True):
            with self.subTest(replay=hex(mid), cold=cold):
                if cold:
                    self.reload()
                before = self.snapshot()
                packets = self.case.rt.handle_request(mid, raw)
                self.assertEqual(packets, [wire.result(ack), rules.snapshot(
                    self.case.rt.state, fixture.f.ACTOR, int(self.case.clock()))])
                self.assert_unchanged(before)

    def assert_due_replay(self):
        for cold in (False, True):
            with self.subTest(due_replay=True, cold=cold):
                if cold:
                    self.reload()
                before = self.snapshot()
                self.case.rt.initial()
                self.case.rt.poll_replies()
                self.case.rt.close()
                self.assert_unchanged(before)

    def test_buy_rejects_without_room_for_all_three_future_receipts(self):
        for count in range(MAX_HISTORY - 3, MAX_HISTORY):
            with self.subTest(history=count):
                previous = self.seed_history(count)
                before = self.snapshot()
                for cold in (False, True):
                    if cold:
                        self.reload()
                    _, packets = self.case.buy((20, 0, 0), flow=100 + count)
                    self.assert_ack(packets, 0x80ec, -120008)
                    self.assert_unchanged(before)
                    self.assertEqual(self.case.rt.state['batch'], {})
                    self.assertIn('pending settlements reserved', self.case.events[-1][1]['reason'])
                    self.assert_progress(count, 100000000, previous)

    def test_tight_capacity_buy_allocate_expire_settle_and_cold_replay(self):
        previous = self.seed_history(MAX_HISTORY - 4)
        buy, packets = self.case.buy((20, 0, 0))
        self.assert_ack(packets, 0x80ec)
        self.assert_progress(MAX_HISTORY - 3, 98000000, previous)
        self.assertEqual(self.case.rt.state['batch']['allocation'], rules.empty_matrix())
        self.assert_replay(0x80eb, buy, 0x80ec)

        allocate, packets = self.case.allocate()
        self.assert_ack(packets, 0x80ee)
        self.assert_progress(MAX_HISTORY - 2, 98000000, previous)
        self.assertEqual(self.case.rt.state['batch']['allocation'], [[10, 0, 0], [0, 0, 0], [0, 0, 0]])
        self.assert_replay(0x80ed, allocate, 0x80ee)
        self.assert_replay(0x80eb, buy, 0x80ec)

        before = self.snapshot()
        _, packets = self.case.allocate([[], [10, 0, 0], []], flow=3)
        self.assert_ack(packets, 0x80ee, -120008)
        self.assert_unchanged(before)
        self.assertIn('pending settlements reserved', self.case.events[-1][1]['reason'])

        expiry = rules.midnight(self.case.rt.state['batch']['day']) + 82800
        self.case.clock.now = expiry
        self.case.rt.poll_replies()
        self.assert_progress(MAX_HISTORY - 1, 98900000, previous)
        self.assertTrue(self.case.rt.state['batch']['refunded'])
        self.assert_due_replay()

        self.case.clock.now = expiry + 60
        self.case.rt.poll_replies()
        self.assert_progress(MAX_HISTORY, 100200000, previous)
        self.assertEqual(self.case.rt.state['batch'], {})
        last = self.case.rt.state['last_settlement']
        self.assertEqual((last['refund'], last['sale_money'], last['sale_wallet']),
                         (900000, 1300000, 'silver'))
        added = self.store.state.identity['history'].keys() - previous.keys()
        self.assertEqual(sorted(self.store.state.identity['history'][key]['operation'] for key in added),
                         ['merchant_allocate', 'merchant_buy', 'merchant_expire', 'merchant_settle'])
        self.assert_due_replay()
        self.assert_replay(0x80eb, buy, 0x80ec)
        self.assert_replay(0x80ed, allocate, 0x80ee)

    def test_unallocated_expiry_releases_allocation_slot_and_refunds_once(self):
        previous = self.seed_history(MAX_HISTORY - 4)
        _, packets = self.case.buy((20, 0, 0))
        self.assert_ack(packets, 0x80ec)
        self.assert_progress(MAX_HISTORY - 3, 98000000, previous)
        expiry = rules.midnight(self.case.rt.state['batch']['day']) + 82800
        self.case.clock.now = expiry
        self.reload()
        self.case.rt.initial()
        self.assert_progress(MAX_HISTORY - 2, 99800000, previous)
        self.assertTrue(self.case.rt.state['batch']['refunded'])
        self.assert_due_replay()

        self.case.clock.now = expiry + 60
        self.case.rt.close()
        self.assert_progress(MAX_HISTORY - 1, 99800000, previous)
        self.assertEqual(self.case.rt.state['batch'], {})
        self.assertEqual(self.case.rt.state['last_ranks'], [])
        self.assertEqual(self.case.rt.state['last_settlement']['refund'], 1800000)
        self.assertEqual(self.case.rt.state['last_settlement']['sale_money'], 0)
        self.assert_due_replay()

    def test_cold_overdue_settlement_combines_refund_and_sale_without_expire(self):
        previous = self.seed_history(MAX_HISTORY - 4)
        buy, packets = self.case.buy((20, 0, 0))
        self.assert_ack(packets, 0x80ec)
        allocate, packets = self.case.allocate()
        self.assert_ack(packets, 0x80ee)
        self.assert_progress(MAX_HISTORY - 2, 98000000, previous)
        self.case.clock.now = rules.midnight(self.case.rt.state['batch']['day']) + 90000
        self.reload()
        self.case.rt.initial()
        self.assert_progress(MAX_HISTORY - 1, 100200000, previous)
        self.assertEqual(self.case.rt.state['batch'], {})
        last = self.case.rt.state['last_settlement']
        self.assertEqual((last['refund'], last['sale_money']), (900000, 1300000))
        added = self.store.state.identity['history'].keys() - previous.keys()
        self.assertEqual(sorted(self.store.state.identity['history'][key]['operation'] for key in added),
                         ['merchant_allocate', 'merchant_buy', 'merchant_settle'])
        self.assert_due_replay()
        self.assert_replay(0x80eb, buy, 0x80ec)
        self.assert_replay(0x80ed, allocate, 0x80ee)

    def test_fully_allocated_batch_keeps_zero_refund_receipt_and_settlement_slot(self):
        previous = self.seed_history(MAX_HISTORY - 4)
        _, packets = self.case.buy()
        self.assert_ack(packets, 0x80ec)
        _, packets = self.case.allocate()
        self.assert_ack(packets, 0x80ee)
        self.assert_progress(MAX_HISTORY - 2, 99000000, previous)
        expiry = rules.midnight(self.case.rt.state['batch']['day']) + 82800
        self.case.clock.now = expiry
        self.reload()
        self.case.rt.initial()
        self.assert_progress(MAX_HISTORY - 1, 99000000, previous)
        self.assertTrue(self.case.rt.state['batch']['refunded'])
        self.assert_due_replay()
        self.case.clock.now = expiry + 60
        self.case.rt.initial()
        self.assert_progress(MAX_HISTORY, 100300000, previous)
        self.assertEqual(self.case.rt.state['batch'], {})
        self.assertEqual(self.case.rt.state['last_settlement']['refund'], 0)
        self.assert_due_replay()

    def test_each_write_failure_is_atomic_and_cold_retry_uses_one_receipt(self):
        previous = self.seed_history(MAX_HISTORY - 4)
        buy = self.case.raw(0x80eb, struct.pack('>3i', 20, 0, 0), flow=10)
        allocate = self.case.raw(0x80ed, b''.join(
            wire.sale_row(row) for row in [[10, 0, 0], [], []]), flow=11)
        steps = [('buy', lambda: self.case.rt.handle_request(0x80eb, buy), 98000000, 0x80ec),
                 ('allocate', lambda: self.case.rt.handle_request(0x80ed, allocate), 98000000, 0x80ee),
                 ('expire', lambda: self.case.rt.initial(), 98900000, None),
                 ('settle', lambda: self.case.rt.initial(), 100200000, None)]
        for index, (operation, run, silver, ack) in enumerate(steps, start=1):
            with self.subTest(operation=operation):
                if operation in ('expire', 'settle'):
                    self.case.clock.now = rules.midnight(self.case.rt.state['batch']['day']) + (
                        82800 if operation == 'expire' else 82860)
                before = self.snapshot()
                with patch('native_purchase_store._replace_purchase_bytes',
                           side_effect=OSError('商贾写盘失败')) as write:
                    with self.assertRaisesRegex(OSError, '商贾写盘失败'):
                        run()
                write.assert_called_once()
                self.assert_unchanged(before)
                self.reload()
                packets = run()
                if ack is not None:
                    self.assert_ack(packets, ack)
                self.assert_progress(MAX_HISTORY - 4 + index, silver, before[0].identity['history'])
                added = self.store.state.identity['history'].keys() - before[0].identity['history'].keys()
                self.assertEqual([self.store.state.identity['history'][key]['operation'] for key in added],
                                 ['merchant_' + operation])
                if ack is None:
                    self.assert_due_replay()
                else:
                    self.assert_replay(0x80eb if operation == 'buy' else 0x80ed,
                                       buy if operation == 'buy' else allocate, ack)
        self.assert_progress(MAX_HISTORY, 100200000, previous)
        self.assertEqual(self.case.rt.state['batch'], {})


if __name__ == '__main__':
    unittest.main()
