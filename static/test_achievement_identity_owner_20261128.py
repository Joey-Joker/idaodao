"""身份回执只由仍持有当前存档的会话重放。"""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from static.identity import test_identity_transaction as fixture
from identity_transaction import IdentityTransaction
from native_purchase_store import PurchaseError, PurchaseStore
from types import SimpleNamespace


class IdentityReceiptOwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.IdentityTransactionTests.setUpClass()

    def setUp(self):
        self.case = fixture.IdentityTransactionTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.command, self.plan = self.case.plan()
        self.inner = b'achievement-owner-receipt'

    def external_update(self):
        case = self.case
        external = PurchaseStore(case.path, case.actor, case.policies,
            wall_clock=lambda: 1000, mono_clock=lambda: 100)
        proposed = deepcopy(external.state)
        proposed.wallets['silver'] += 1
        external._commit(proposed)
        return external

    def test_stale_owner_cannot_read_or_commit_a_cached_success(self):
        case = self.case
        first, committed = case.tx.commit('cook', self.command, self.inner, self.plan, 1000)
        self.assertTrue(committed)
        self.assertEqual(first, self.plan['response'])
        external = self.external_update()
        before = case.path.read_bytes(), deepcopy(case.store.state), deepcopy(external.state)
        with patch.object(case.store, '_commit', side_effect=AssertionError('重放不得写盘')):
            with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                case.tx.previous('cook', self.command, self.inner)
            with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                case.tx.commit('cook', self.command, self.inner, self.plan, 1001)
        self.assertEqual((case.path.read_bytes(), case.store.state, external.state), before)

    def test_stale_owner_is_rejected_before_preparing_a_new_transaction(self):
        case = self.case
        external = self.external_update()
        before = case.path.read_bytes(), deepcopy(case.store.state), deepcopy(external.state)
        with (patch.object(case.store, '_commit', side_effect=AssertionError('旧会话不得进入提交')),
              patch.object(case.mall, '_restore', side_effect=AssertionError('旧会话不得安装状态')),
              patch('identity_transaction.validate_progress',
                    side_effect=AssertionError('旧会话不得执行提案'))):
            with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                case.tx.commit('cook', self.command, self.inner, self.plan, 1001)
        self.assertEqual((case.path.read_bytes(), case.store.state, external.state), before)

    def test_current_owner_replay_is_read_only_and_survives_reload(self):
        case = self.case
        first, committed = case.tx.commit('cook', self.command, self.inner, self.plan, 1000)
        self.assertTrue(committed)
        loaded = PurchaseStore(case.path, case.actor, case.policies,
            wall_clock=lambda: 1000, mono_clock=lambda: 100)
        cold_mall = SimpleNamespace(store=loaded, _restore=lambda: None)
        cold = IdentityTransaction(cold_mall, 'session', schedule=((43200, 14),))
        before = case.path.read_bytes(), deepcopy(case.store.state), deepcopy(loaded.state)
        for transaction, store in ((case.tx, case.store), (cold, loaded)):
            with self.subTest(reloaded=transaction is cold):
                with patch.object(store, '_commit', side_effect=AssertionError('重放不得重复奖励')):
                    self.assertEqual(transaction.previous('cook', self.command, self.inner), first)
                    self.assertEqual(transaction.commit('cook', self.command, self.inner, self.plan, 1001),
                                     (first, False))
        self.assertEqual((case.path.read_bytes(), case.store.state, loaded.state), before)

    def test_current_owner_still_rejects_request_collisions(self):
        case = self.case
        case.tx.commit('cook', self.command, self.inner, self.plan, 1000)
        before = case.path.read_bytes(), deepcopy(case.store.state)
        other = dict(self.command, fire_rid=123)
        with self.assertRaisesRegex(PurchaseError, 'collision'):
            case.tx.previous('cook', other, self.inner)
        self.assertEqual((case.path.read_bytes(), case.store.state), before)

    def test_missing_receipt_checks_owner_without_writing(self):
        case = self.case
        before = case.path.read_bytes(), deepcopy(case.store.state)
        self.assertIsNone(case.tx.previous('cook', self.command, self.inner))
        self.assertEqual((case.path.read_bytes(), case.store.state), before)
        self.external_update()
        with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
            case.tx.previous('cook', self.command, self.inner)


class IdentityActionOwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.identity import test_native_identity
        cls.fixture = test_native_identity
        cls.fixture.NativeIdentityTests.setUpClass()

    def setUp(self):
        self.case = self.fixture.NativeIdentityTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.raw = self.fixture.request(0xc27, b'\x09\x01')

    def test_selected_identity_replay_then_stale_connection_returns_only_failure(self):
        import identity_protocol
        case = self.case
        replies = case.identity.handle_request(0xc27, self.raw)
        acknowledgement, = [packet for packet in replies
                            if int.from_bytes(packet[4:8], 'big') == 0xc28]
        self.assertEqual(acknowledgement[12:], bytes(4))
        saved = case.path.read_bytes(), deepcopy(case.mall.store.state)
        with patch.object(case.mall.store, '_commit', side_effect=AssertionError('重放不得写盘')):
            current_replay = case.identity.handle_request(0xc27, self.raw)
        self.assertIn(acknowledgement, current_replay)
        self.assertEqual((case.path.read_bytes(), case.mall.store.state), saved)
        external = PurchaseStore(case.path, case.mall.actor, case.policies,
            wall_clock=lambda: 1000, mono_clock=lambda: 100)
        proposed = deepcopy(external.state)
        proposed.wallets['silver'] = proposed.wallets.get('silver', 0) + 1
        external._commit(proposed)
        before = case.path.read_bytes(), deepcopy(case.mall.store.state), deepcopy(external.state)
        command = identity_protocol.decode_request(0xc27, self.raw, case.mall.actor)
        with (patch.object(case.mall.store, '_commit', side_effect=AssertionError('旧连接不得写盘')),
              patch.object(case.mall, 'snapshot_packets', side_effect=AssertionError('旧连接不得同步背包')),
              patch.object(case.mall, '_restore', side_effect=AssertionError('旧连接不得重装缓存'))):
            self.assertEqual(case.identity.handle_request(0xc27, self.raw),
                             [identity_protocol.failure(command, -120008)])
        self.assertEqual((case.path.read_bytes(), case.mall.store.state, external.state), before)


if __name__ == '__main__':
    unittest.main()
