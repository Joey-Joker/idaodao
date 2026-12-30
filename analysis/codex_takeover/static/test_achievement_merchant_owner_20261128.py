"""行商查询、缓存回执与批次结算的旧 Store 归属回归，仅用临时档。"""
from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static'), str(ROOT / 'static/identity')]

import identity_merchant as rules
import identity_merchant_protocol as wire
from native_identity_merchant import ERROR, Merchant
from native_purchase_store import PurchaseError, PurchaseStore
from static.identity import test_native_identity_merchant as fixture


class MerchantOwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.MerchantRuntimeTests.setUpClass()

    def setUp(self):
        self.case = fixture.MerchantRuntimeTests(methodName='runTest')
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        sample = self.case.terrain.player_sample
        self.case.terrain.player_sample = lambda *args: dict(sample(*args), z_factor=2)
        self.store = self.case.store
        self.runtime = self.case.rt

    def run_new_owner(self, action):
        owner = PurchaseStore(self.case.path, fixture.f.ACTOR, self.case.policies,
                              wall_clock=self.case.clock)
        self.case.store = self.case.mall.store = owner
        try:
            replies = action(Merchant(self.case.host, terrain=self.case.terrain))
        finally:
            self.case.store = self.case.mall.store = self.store
        return owner, replies

    def query(self, mid=0x80ef, reserved=0):
        return self.case.raw(mid, struct.pack('>i', reserved), flow=90 + reserved)

    def buy_and_allocate(self):
        self.buy, packets = self.case.buy((20, 0, 0))
        self.assertIn(wire.result(0x80ec), packets)
        self.allocate, packets = self.case.allocate()
        self.assertIn(wire.result(0x80ee), packets)
        self.assertEqual(self.runtime.state['batch']['allocation'],
                         [[10, 0, 0], [0, 0, 0], [0, 0, 0]])

    def before(self, owner):
        return (self.case.path.read_bytes(), deepcopy(self.store.state),
                deepcopy(owner.state), self.store.persisted_sha256, owner.persisted_sha256)

    def assert_unchanged(self, owner, before):
        self.assertEqual((self.case.path.read_bytes(), self.store.state, owner.state,
                          self.store.persisted_sha256, owner.persisted_sha256), before)

    def test_stale_empty_store_query_does_not_send_empty_success_snapshot(self):
        raw = self.case.raw(0x80eb, struct.pack('>3i', 20, 0, 0))
        owner, replies = self.run_new_owner(lambda service: service.handle_request(0x80eb, raw))
        self.assertIn(wire.result(0x80ec), replies)
        self.assertFalse(self.runtime.state['batch'])
        self.assertTrue(owner.state.identity['activities']['merchant']['batch'])
        before = self.before(owner)
        with (patch.object(self.runtime, '_sync', wraps=self.runtime._sync) as sync,
              patch.object(self.store, '_commit', wraps=self.store._commit) as committed):
            replies = self.runtime.handle_request(0x80ef, self.query())
        self.assertEqual(replies, [])
        sync.assert_not_called()
        committed.assert_not_called()
        self.assert_unchanged(owner, before)

    def test_stale_active_batch_queries_do_not_report_old_allocation_or_prices(self):
        self.buy_and_allocate()
        raw = self.case.raw(0x80ed, b''.join(wire.sale_row(row)
                            for row in [[], [10, 0, 0], []]), flow=3)
        owner, replies = self.run_new_owner(lambda service: service.handle_request(0x80ed, raw))
        self.assertIn(wire.result(0x80ee), replies)
        self.assertEqual(owner.state.identity['activities']['merchant']['batch']['allocation'],
                         [[0, 0, 0], [10, 0, 0], [0, 0, 0]])
        self.case.clock.now = rules.midnight(self.runtime.state['batch']['day']) + 75600
        before = self.before(owner)
        with (patch.object(self.store, '_commit', wraps=self.store._commit) as committed,
              patch.object(self.case.host.tx, 'previous',
                           wraps=self.case.host.tx.previous) as previous,
              patch.object(self.runtime, '_sync', wraps=self.runtime._sync) as sync):
            for mid in (0x80ef, 0x80f3):
                with self.subTest(mid=hex(mid)):
                    raw = self.query(mid)
                    expected = [] if mid == 0x80ef else [wire.failure(
                        wire.decode_request(mid, raw, fixture.f.ACTOR), ERROR)]
                    self.assertEqual(self.runtime.handle_request(mid, raw), expected)
                    self.assertIn('其他会话更新', self.case.events[-1][1]['reason'])
                    self.assert_unchanged(owner, before)
        committed.assert_not_called()
        previous.assert_not_called()
        sync.assert_not_called()

    def test_stale_buy_and_allocate_cache_replays_return_existing_failures(self):
        self.buy_and_allocate()
        raw = self.case.raw(0x80ed, b''.join(wire.sale_row(row)
                            for row in [[], [10, 0, 0], []]), flow=3)
        owner, _ = self.run_new_owner(lambda service: service.handle_request(0x80ed, raw))
        before = self.before(owner)
        with (patch.object(self.runtime, '_sync', wraps=self.runtime._sync) as sync,
              patch.object(self.store, '_commit', wraps=self.store._commit) as committed):
            for mid, raw, response in ((0x80eb, self.buy, 0x80ec),
                                       (0x80ed, self.allocate, 0x80ee)):
                with self.subTest(mid=hex(mid)):
                    self.assertEqual(self.runtime.handle_request(mid, raw),
                                     [wire.result(response, ERROR)])
                    self.assert_unchanged(owner, before)
        sync.assert_not_called()
        committed.assert_not_called()

    def test_current_queries_and_old_receipts_keep_latest_plan_without_writing(self):
        self.buy_and_allocate()
        self.case.allocate([[], [10, 0, 0], []], flow=3)
        self.case.clock.now = rules.midnight(self.runtime.state['batch']['day']) + 75600
        snapshot = rules.snapshot(self.runtime.state, fixture.f.ACTOR, int(self.case.clock()))
        prices = rules.current_prices(self.runtime.state, int(self.case.clock()))
        before = self.case.path.read_bytes(), deepcopy(self.store.state)
        requests = ((0x80ef, self.query(), [snapshot]),
                    (0x80f3, self.query(0x80f3), [prices]),
                    (0x80eb, self.buy, [wire.result(0x80ec), snapshot]),
                    (0x80ed, self.allocate, [wire.result(0x80ee), snapshot]))
        with patch.object(self.store, '_commit', wraps=self.store._commit) as committed:
            for mid, raw, expected in requests:
                with self.subTest(mid=hex(mid)):
                    self.assertEqual(self.runtime.handle_request(mid, raw), expected)
                    self.assertEqual((self.case.path.read_bytes(), self.store.state), before)
        committed.assert_not_called()

    def test_current_due_query_settles_once_and_preserves_achievement_state(self):
        self.buy_and_allocate()
        achievements = deepcopy(self.store.state.achievements)
        self.case.clock.now = rules.midnight(self.runtime.state['batch']['day']) + 82860
        self.runtime.handle_request(0x80ef, self.query())
        self.assertEqual(self.runtime.state['batch'], {})
        last = self.runtime.state['last_settlement']
        self.assertEqual((last['refund'], last['sale_money']), (900000, 1300000))
        self.assertEqual(self.store.state.wallets['silver'], 100200000)
        achievements['counters']['3'] += 2200000
        self.assertEqual(self.store.state.achievements, achievements)
        operations = [row['operation'] for row in self.store.state.identity['history'].values()]
        self.assertEqual(operations.count('merchant_settle'), 1)
        before = self.case.path.read_bytes(), deepcopy(self.store.state)
        for mid, raw in ((0x80ef, self.query()), (0x80eb, self.buy), (0x80ed, self.allocate)):
            self.runtime.handle_request(mid, raw)
        self.assertEqual((self.case.path.read_bytes(), self.store.state), before)
        cold = PurchaseStore(self.case.path, fixture.f.ACTOR, self.case.policies,
                             wall_clock=self.case.clock)
        self.assertEqual(cold.state, self.store.state)

    def test_stale_due_query_does_not_publish_old_snapshot_or_repeat_new_owner_settlement(self):
        self.buy_and_allocate()
        achievements = deepcopy(self.store.state.achievements)
        self.case.clock.now = rules.midnight(self.runtime.state['batch']['day']) + 82860
        raw = self.query()
        owner, _ = self.run_new_owner(lambda service: service.handle_request(0x80ef, raw))
        self.assertFalse(owner.state.identity['activities']['merchant']['batch'])
        self.assertTrue(self.runtime.state['batch'])
        self.assertEqual(owner.state.wallets['silver'], 100200000)
        achievements['counters']['3'] += 2200000
        self.assertEqual(owner.state.achievements, achievements)
        before = self.before(owner)
        with (patch.object(self.runtime, '_sync', wraps=self.runtime._sync) as sync,
              patch.object(self.store, '_commit', wraps=self.store._commit) as committed):
            for mid, raw, expected in ((0x80ef, raw, []),
                                       (0x80eb, self.buy, [wire.result(0x80ec, ERROR)]),
                                       (0x80ed, self.allocate, [wire.result(0x80ee, ERROR)])):
                with self.subTest(mid=hex(mid)):
                    self.assertEqual(self.runtime.handle_request(mid, raw), expected)
                    self.assert_unchanged(owner, before)
        sync.assert_not_called()
        committed.assert_not_called()
        cold = PurchaseStore(self.case.path, fixture.f.ACTOR, self.case.policies,
                             wall_clock=self.case.clock)
        self.assertEqual(cold.state, owner.state)

    def test_stale_malformed_full_query_cannot_use_snapshot_fallback(self):
        raw = self.case.raw(0x80eb, struct.pack('>3i', 20, 0, 0))
        owner, _ = self.run_new_owner(lambda service: service.handle_request(0x80eb, raw))
        before = self.before(owner)
        with patch.object(self.runtime, '_sync', wraps=self.runtime._sync) as sync:
            for raw in (self.case.raw(0x80ef, b''), self.query(reserved=1)):
                with self.subTest(raw=raw.hex()):
                    self.assertEqual(self.runtime.handle_request(0x80ef, raw), [])
                    self.assert_unchanged(owner, before)
        sync.assert_not_called()

    def test_current_full_query_rejections_keep_existing_snapshot_contract(self):
        before = self.case.path.read_bytes(), deepcopy(self.store.state)
        expected = [rules.snapshot(self.runtime.state, fixture.f.ACTOR, int(self.case.clock()))]
        for raw in (self.case.raw(0x80ef, b''), self.query(reserved=1)):
            with self.subTest(raw=raw.hex()):
                self.assertEqual(self.runtime.handle_request(0x80ef, raw), expected)
                self.assertEqual((self.case.path.read_bytes(), self.store.state), before)

    def test_storage_io_errors_propagate_from_direct_and_fallback_paths(self):
        before = self.case.path.read_bytes(), deepcopy(self.store.state)
        buy = self.case.raw(0x80eb, struct.pack('>3i', 20, 0, 0))
        with patch.object(self.store, 'assert_current_save', side_effect=OSError('临时行商存档读取失败')):
            for mid, raw in ((0x80ef, self.query()), (0x80eb, buy),
                             (0x80ef, self.case.raw(0x80ef, b''))):
                with self.subTest(mid=hex(mid), raw=raw.hex()):
                    with self.assertRaisesRegex(OSError, '临时行商存档读取失败'):
                        self.runtime.handle_request(mid, raw)
        self.assertEqual((self.case.path.read_bytes(), self.store.state), before)

    def test_close_stale_due_suppresses_old_settlement_and_clears_interaction(self):
        self.buy_and_allocate()
        self.case.clock.now = rules.midnight(self.runtime.state['batch']['day']) + 82860
        self.assertTrue(self.runtime.remember_interaction(self.case.rid))
        owner = PurchaseStore(self.case.path, fixture.f.ACTOR, self.case.policies,
                              wall_clock=self.case.clock)
        proposed = deepcopy(owner.state)
        proposed.wallets['silver'] += 1
        owner._commit(proposed)
        saved = self.case.path.read_bytes()
        before = deepcopy(self.store.state)

        self.assertEqual(self.runtime.close(), [])

        self.assertIsNone(self.runtime._interaction)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.case.path.read_bytes(), saved)
        self.assertEqual(PurchaseStore(self.case.path, fixture.f.ACTOR, self.case.policies,
                                       wall_clock=self.case.clock).state, owner.state)

    def test_close_current_owner_settles_due_batch_once(self):
        self.buy_and_allocate()
        self.case.clock.now = rules.midnight(self.runtime.state['batch']['day']) + 82860
        self.assertTrue(self.runtime.remember_interaction(self.case.rid))

        packets = self.runtime.close()

        self.assertTrue(packets)
        self.assertIsNone(self.runtime._interaction)
        self.assertFalse(self.runtime.state['batch'])
        operations = [row['operation'] for row in self.store.state.identity['history'].values()]
        self.assertEqual(operations.count('merchant_settle'), 1)
        self.assertEqual(PurchaseStore(self.case.path, fixture.f.ACTOR, self.case.policies,
                                       wall_clock=self.case.clock).state, self.store.state)
        saved = self.case.path.read_bytes()
        self.assertEqual(self.runtime.close(), [])
        self.assertEqual(self.case.path.read_bytes(), saved)

    def test_close_write_error_propagates_without_settlement(self):
        self.buy_and_allocate()
        self.case.clock.now = rules.midnight(self.runtime.state['batch']['day']) + 82860
        self.assertTrue(self.runtime.remember_interaction(self.case.rid))
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()

        with patch('native_purchase_store.os.replace', side_effect=OSError('merchant close write failed')):
            with self.assertRaisesRegex(OSError, 'merchant close write failed'):
                self.runtime.close()

        self.assertIsNone(self.runtime._interaction)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.case.path.read_bytes(), saved)

    def test_close_nonstale_purchase_error_propagates_without_settlement(self):
        self.buy_and_allocate()
        self.case.clock.now = rules.midnight(self.runtime.state['batch']['day']) + 82860
        self.assertTrue(self.runtime.remember_interaction(self.case.rid))
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()

        with patch.object(self.store, '_commit',
                          side_effect=PurchaseError('unrelated merchant close failure')):
            with self.assertRaisesRegex(PurchaseError, 'unrelated merchant close failure'):
                self.runtime.close()

        self.assertIsNone(self.runtime._interaction)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.case.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
