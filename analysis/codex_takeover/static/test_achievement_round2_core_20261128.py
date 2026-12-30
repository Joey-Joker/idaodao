"""身份入口在发布本人快照和采样环境之前确认临时存档归属。"""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from static.identity import test_native_identity as fixture
import identity_cooking_protocol as cooking
from native_identity import Identity
from native_purchase_store import PurchaseError, PurchaseStore


class IdentitySnapshotOwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.NativeIdentityTests.setUpClass()

    def setUp(self):
        self.case = fixture.NativeIdentityTests(methodName='runTest')
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.raw = fixture.request(cooking.INFO_REQ, cooking.info_request())

    def external_update(self):
        case = self.case
        external = PurchaseStore(case.path, fixture.ACTOR, case.policies, wall_clock=lambda:1000)
        draft = deepcopy(external.state)
        draft.wallets['silver'] = draft.wallets.get('silver', 0) + 1
        external._commit(draft)
        return external

    def test_stale_cooking_query_returns_no_old_proficiency(self):
        case = self.case
        external = self.external_update()
        before = case.path.read_bytes(), deepcopy(case.mall.store.state), deepcopy(external.state)
        with patch.object(case.identity, 'cooking_packet', side_effect=AssertionError('旧查询不得序列化厨艺')):
            self.assertEqual(case.identity.handle_request(cooking.INFO_REQ, self.raw), [])
        self.assertEqual((case.path.read_bytes(), case.mall.store.state, external.state), before)

    def test_stale_initial_rejects_before_any_snapshot_or_recovery(self):
        case = self.case
        external = self.external_update()
        before = case.path.read_bytes(), deepcopy(case.mall.store.state), deepcopy(external.state)
        with patch.object(case.identity, '_recover', side_effect=AssertionError('旧登录不得恢复或组包')):
            with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                case.identity.initial()
        self.assertEqual((case.path.read_bytes(), case.mall.store.state, external.state), before)

    def test_stale_throttled_poll_does_not_sample_or_advance_poll_time(self):
        case = self.case
        case.identity._next_poll = 1001
        case.c.npcs = SimpleNamespace(scene='old-scene')
        case.c.travel = SimpleNamespace(location=dict(map_id=10009))
        case.identity.atlas_context = SimpleNamespace(prime=Mock(side_effect=AssertionError('旧轮询不得发环境采样')))
        external = self.external_update()
        before = case.path.read_bytes(), deepcopy(case.mall.store.state), deepcopy(external.state)
        with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
            case.identity.poll_replies()
        self.assertEqual(case.identity._next_poll, 1001)
        case.identity.atlas_context.prime.assert_not_called()
        self.assertEqual((case.path.read_bytes(), case.mall.store.state, external.state), before)

    def test_stale_due_poll_rejects_before_adapter_side_effects(self):
        case = self.case
        external = self.external_update()
        before = case.path.read_bytes(), deepcopy(case.mall.store.state), deepcopy(external.state)
        with patch.object(case.identity, '_recover', side_effect=AssertionError('旧轮询不得派发子玩法')):
            with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                case.identity.poll_replies()
        self.assertEqual(case.identity._next_poll, 0)
        self.assertEqual((case.path.read_bytes(), case.mall.store.state, external.state), before)

    def test_current_and_cold_owner_initial_and_queries_are_read_only(self):
        case = self.case
        before = case.path.read_bytes(), deepcopy(case.mall.store.state)
        expected = case.identity.handle_request(cooking.INFO_REQ, self.raw)
        self.assertEqual(expected, [case.identity.cooking_packet()])
        self.assertTrue(case.identity.initial())
        case.identity._next_poll = 1001
        self.assertEqual(case.identity.poll_replies(), [])
        loaded = PurchaseStore(case.path, fixture.ACTOR, case.policies, wall_clock=lambda:1000)
        case.mall.store = loaded
        cold = Identity(case.c, lambda *a, **k:None, clock=lambda:1000)
        with patch.object(loaded, '_commit', side_effect=AssertionError('只读入口不得提交')):
            self.assertTrue(cold.initial())
            self.assertEqual(cold.handle_request(cooking.INFO_REQ, self.raw), expected)
        self.assertEqual((case.path.read_bytes(), loaded.state), before)

    def test_read_errors_propagate_and_malformed_queries_keep_rejection(self):
        case = self.case
        before = case.path.read_bytes(), deepcopy(case.mall.store.state)
        case.identity._next_poll = 1001
        with patch('native_purchase_store.read_purchase_save', side_effect=OSError('core read unavailable')):
            for call in (case.identity.initial, case.identity.poll_replies,
                         lambda:case.identity.handle_request(cooking.INFO_REQ, self.raw)):
                with self.subTest(call=call):
                    with self.assertRaisesRegex(OSError, 'core read unavailable'):
                        call()
            self.assertEqual(case.identity.handle_request(cooking.INFO_REQ, fixture.request(cooking.INFO_REQ, b'\x00')), [])
        self.assertEqual((case.path.read_bytes(), case.mall.store.state), before)


if __name__ == '__main__':
    unittest.main()
