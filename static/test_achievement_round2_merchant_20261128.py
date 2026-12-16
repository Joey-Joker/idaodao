"""行商初始化与轮询归属回归，仅使用独立临时 Store 和静态行商资源。"""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import identity_merchant as rules
from identity_transaction import IdentityTransaction
from native_identity import Identity
from native_identity_merchant import Merchant
from native_purchase_store import PurchaseError, PurchaseStore

ACTOR = 0x10000034fa033


class TemporaryHost:
    def __init__(self, store, clock):
        self.mall = SimpleNamespace(store=store, actor=ACTOR, _restore=lambda: None)
        self.c = SimpleNamespace(profile={'_ratings': {'gongli': 19000}},
                                 npcs=SimpleNamespace(talking=None, scene='merchant-test'),
                                 travel=SimpleNamespace(location={'map_id': 10010}))
        self.clock = clock
        self.tx = IdentityTransaction(self.mall, 'merchant-round2', schedule=())
        self.events = []

    @property
    def state(self):
        return self.mall.store.state.identity

    def _plan(self, identity, **fields):
        return dict(expected_identity=deepcopy(self.state), identity=identity, **fields)

    def _commit(self, operation, command, inner, plan):
        packets, _ = self.tx.commit(operation, command, inner, plan, int(self.clock()))
        return packets

    def emit(self, event, **fields):
        self.events.append((event, fields))


class MerchantPollingOwnerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='merchant-round2-')
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'merchant.json'
        self.now = rules.midnight(rules.day(1793502000)) + 43200
        self.clock = lambda: self.now
        self.store = PurchaseStore(self.path, ACTOR, {}, wall_clock=self.clock,
                                   initial_wallets={'silver': 100000000, 'bound_silver': 0})
        self.store._commit(deepcopy(self.store.state))
        self.host = TemporaryHost(self.store, self.clock)
        self.runtime = Merchant(self.host)
        self.root = Identity.__new__(Identity)
        self.root.mall = self.host.mall
        self.root.c = self.host.c
        self.root.clock = self.clock
        self.root._recover = Mock(return_value=[])
        self.root.atlas_context = SimpleNamespace(prime=Mock())
        self.root.c.scene_ready = True
        self.root._next_poll = self.now + 3600
        self.root.merchant = self.runtime

    def seed_batch(self, *, refunded=False):
        state = rules.initial_state()
        state['purchase_day'] = rules.day(self.now)
        state['batch'] = dict(token=self.host.tx.token('merchant_buy', b'batch'),
            day=rules.day(self.now), started=self.now, map_id=10010, counts=[20, 0, 0],
            allocation=[[10, 0, 0], [0, 0, 0], [0, 0, 0]],
            prices=rules.prices_for([]), spent=2000000, refunded=refunded,
            bonus_percent=0, policy=rules.POLICY)
        draft = deepcopy(self.store.state)
        draft.identity['activities']['merchant'] = rules.validate_state(state)
        draft.wallets['silver'] = 98900000 if refunded else 98000000
        self.store._commit(draft)
        self.expiry = rules.midnight(state['purchase_day']) + 82800

    def newer_owner(self):
        owner = PurchaseStore(self.path, ACTOR, {}, wall_clock=self.clock)
        draft = deepcopy(owner.state)
        draft.wallets['bound_silver'] += 1
        owner._commit(draft)
        return owner

    def snapshot(self):
        return self.path.read_bytes(), deepcopy(self.store.state), self.store.persisted_sha256

    def assert_unchanged(self, before):
        self.assertEqual((self.path.read_bytes(), self.store.state, self.store.persisted_sha256), before)

    def prepare_identity_close(self):
        self.root.pet_shop = SimpleNamespace(close=Mock())
        self.root.performance = {}
        self.root.atlas_context = SimpleNamespace(close=Mock())
        for name in ('fishing', 'atlas', 'contracts', 'treasure', 'assassination',
                     'capture', 'hunting', 'pets', 'supplies', 'city',
                     'city_scenery', 'music'):
            setattr(self.root, name, SimpleNamespace(close=Mock(return_value=[])))
        self.root.merchant = self.runtime
        self.root.predicates = SimpleNamespace(revoke=Mock())

    def test_current_initial_read_only_snapshot_has_no_commit(self):
        expected = [rules.snapshot(self.runtime.state, ACTOR, self.now)]
        before = self.snapshot()
        with patch.object(self.store, '_commit', wraps=self.store._commit) as committed:
            self.assertEqual(self.runtime.initial(), expected)
        committed.assert_not_called()
        self.assert_unchanged(before)

    def test_root_initial_without_batch_rejects_before_merchant_snapshot(self):
        self.newer_owner()
        before = self.snapshot()
        with patch.object(self.runtime, 'initial', wraps=self.runtime.initial) as initial:
            with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                self.root.initial()
        initial.assert_not_called()
        self.root._recover.assert_not_called()
        self.assert_unchanged(before)

    def test_root_initial_before_expiry_rejects_before_merchant_snapshot(self):
        self.seed_batch()
        self.newer_owner()
        before = self.snapshot()
        with patch.object(self.runtime, 'initial', wraps=self.runtime.initial) as initial:
            with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                self.root.initial()
        initial.assert_not_called()
        self.assert_unchanged(before)

    def test_root_initial_after_refund_rejects_before_merchant_snapshot(self):
        self.seed_batch(refunded=True)
        self.now = self.expiry + 30
        self.newer_owner()
        before = self.snapshot()
        with patch.object(self.runtime, 'initial', wraps=self.runtime.initial) as initial:
            with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                self.root.initial()
        initial.assert_not_called()
        self.assert_unchanged(before)

    def test_root_poll_rejects_before_sampling_throttle_and_merchant_poll(self):
        self.newer_owner()
        before = self.snapshot()
        deadline = self.root._next_poll
        with patch.object(self.runtime, 'poll_replies', wraps=self.runtime.poll_replies) as poll:
            with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                self.root.poll_replies()
        poll.assert_not_called()
        self.root.atlas_context.prime.assert_not_called()
        self.assertEqual(self.root._next_poll, deadline)
        self.assert_unchanged(before)

    def test_stale_poll_without_due_transaction_keeps_empty_reply_contract(self):
        for active in (False, True):
            with self.subTest(active=active):
                if active:
                    self.seed_batch()
                self.newer_owner()
                before = self.snapshot()
                with patch.object(self.store, '_commit', wraps=self.store._commit) as committed:
                    self.assertEqual(self.runtime.poll_replies(), [])
                    self.assertEqual(self.runtime.poll_replies(), [])
                committed.assert_not_called()
                self.assert_unchanged(before)
                if not active:
                    self.store = PurchaseStore(self.path, ACTOR, {}, wall_clock=self.clock)
                    self.host.mall.store = self.store
                    self.now += 1

    def test_stale_expiry_and_settlement_propagate_business_error_without_writes(self):
        self.seed_batch()
        owner = self.newer_owner()
        owner_before = deepcopy(owner.state)
        before = self.snapshot()
        with patch.object(self.store, '_commit', wraps=self.store._commit) as committed:
            for offset in (0, 60):
                self.now = self.expiry + offset
                for entry in (self.runtime.initial, self.runtime.poll_replies):
                    with self.subTest(offset=offset, entry=entry.__name__):
                        with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                            entry()
                        self.assert_unchanged(before)
        committed.assert_not_called()
        self.assertEqual(owner.state, owner_before)

    def test_identity_close_discards_stale_settlement_and_continues_cleanup_once(self):
        self.seed_batch()
        self.now = self.expiry + 60
        owner = self.newer_owner()
        owner_before = deepcopy(owner.state)
        before = self.snapshot()
        self.prepare_identity_close()
        with patch('native_identity.performance.reconcile',
                   return_value=dict(progress={}, packets=[])):
            self.assertEqual(self.root.close(), [])
        self.assertEqual(owner.state, owner_before)
        self.assert_unchanged(before)
        self.root.music.close.assert_called_once()
        self.root.predicates.revoke.assert_called_once()

        self.host.mall.store = owner
        self.runtime.close()
        self.runtime.close()
        self.assertFalse(owner.state.identity['activities']['merchant']['batch'])
        self.assertEqual([row['operation'] for row in
                          owner.state.identity['history'].values()], ['merchant_settle'])
        cold = PurchaseStore(self.path, ACTOR, {}, wall_clock=self.clock)
        self.assertEqual(cold.state, owner.state)

    def test_close_propagates_current_owner_business_and_storage_errors(self):
        self.seed_batch()
        self.now = self.expiry + 60
        before = self.snapshot()
        with patch('native_purchase_store._read_purchase_bytes',
                   side_effect=OSError('临时行商读取失败')):
            with self.assertRaisesRegex(OSError, '临时行商读取失败'):
                self.runtime.close()
        with patch.object(self.host, '_commit',
                          side_effect=PurchaseError('当前行商业务失败')):
            with self.assertRaisesRegex(PurchaseError, '当前行商业务失败'):
                self.runtime.close()
        self.assert_unchanged(before)

    def test_current_refund_and_settlement_commit_wallet_and_achievements_once(self):
        self.seed_batch()
        achievements = deepcopy(self.store.state.achievements)
        self.now = self.expiry
        self.runtime.initial()
        self.assertTrue(self.runtime.state['batch']['refunded'])
        self.assertEqual(self.store.state.wallets['silver'], 98900000)
        self.now += 60
        self.runtime.poll_replies()
        self.assertFalse(self.runtime.state['batch'])
        self.assertEqual(self.store.state.wallets['silver'], 100200000)
        achievements['counters']['3'] = 2200000
        self.assertEqual(self.store.state.achievements, achievements)
        self.assertEqual(sorted(row['operation'] for row in self.host.state['history'].values()),
                         ['merchant_expire', 'merchant_settle'])
        before = self.snapshot()
        self.runtime.initial()
        self.now += 1
        self.assertEqual(self.runtime.poll_replies(), [])
        self.assert_unchanged(before)
        cold = PurchaseStore(self.path, ACTOR, {}, wall_clock=self.clock)
        self.assertEqual(cold.state, self.store.state)

    def test_read_io_failure_propagates_on_snapshot_and_due_transactions(self):
        before = self.snapshot()
        with patch('native_purchase_store._read_purchase_bytes', side_effect=OSError('临时行商读取失败')):
            with self.assertRaisesRegex(OSError, '临时行商读取失败'):
                self.root.initial()
        self.assert_unchanged(before)
        self.seed_batch()
        self.now = self.expiry + 60
        before = self.snapshot()
        with patch('native_purchase_store._read_purchase_bytes', side_effect=OSError('临时行商读取失败')):
            for entry in (self.runtime.initial, self.runtime.poll_replies):
                with self.subTest(entry=entry.__name__):
                    with self.assertRaisesRegex(OSError, '临时行商读取失败'):
                        entry()
        self.assert_unchanged(before)

    def test_settlement_write_failure_propagates_and_retry_commits_once(self):
        self.seed_batch()
        self.now = self.expiry + 60
        before = self.snapshot()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('临时行商写入失败')):
            for entry in (self.runtime.initial, self.runtime.poll_replies):
                with self.subTest(entry=entry.__name__):
                    with self.assertRaisesRegex(OSError, '临时行商写入失败'):
                        entry()
                    self.assert_unchanged(before)
        self.now += 1
        self.runtime.poll_replies()
        self.assertFalse(self.runtime.state['batch'])
        self.assertEqual(self.store.state.wallets['silver'], 100200000)
        self.assertEqual([row['operation'] for row in self.host.state['history'].values()],
                         ['merchant_settle'])


if __name__ == '__main__':
    unittest.main()
