"""捕快成功回执与查询的旧 Store 归属回归，仅使用临时角色档。"""
from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static'), str(ROOT / 'static/identity')]

from identity_contract_protocol import arrest_member_check, arrest_scalar, decode_request
from native_purchase_store import PurchaseError, PurchaseStore
from static.identity import test_native_identity_contracts as fixture


class ArrestOwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.ContractRuntimeTests.setUpClass()

    def setUp(self):
        self.case = fixture.ContractRuntimeTests(methodName='runTest')
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.case.start_arrest()
        self.store = self.case.store
        self.runtime = self.case.rt
        self.assertTrue(self.runtime.state['arrest']['active'])
        self.assertEqual(self.runtime.state['arrest']['daily_used'], 1)

    def newer_owner(self):
        owner = PurchaseStore(self.case.path, fixture.ACTOR, self.case.policies,
                              wall_clock=self.case.clock)
        draft = deepcopy(owner.state)
        draft.wallets['bound_silver'] = draft.wallets.get('bound_silver', 0) + 1
        owner._commit(draft)
        return owner

    def queries(self):
        member = struct.pack('>BBBQ', 0, 3, 0, fixture.SERVICE)
        return (
            (0x516d, struct.pack('>i', 0), [arrest_scalar(0x516e, 3)]),
            (0x5161, member, [arrest_member_check(0, [dict(
                actor=fixture.ACTOR, remain_times=1, in_cd=0, have_item=1, actor_state=1)])]),
            (0x5163, struct.pack('>i', 1), [arrest_scalar(0x5164, 0)]),
            (0x5166, struct.pack('>i', 1), [arrest_scalar(0x5167, 0)]),
        )

    def test_shared_previous_rejects_stale_success_receipt(self):
        self.newer_owner()
        command = decode_request(0x515f, self.case.raw, fixture.ACTOR)
        before = self.case.path.read_bytes(), deepcopy(self.store.state)
        with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
            self.case.host.tx.previous('arrest_start', command, self.case.raw)
        self.assertEqual((self.case.path.read_bytes(), self.store.state), before)

    def test_current_owner_replays_success_without_commit_or_charge(self):
        before = self.case.path.read_bytes(), deepcopy(self.store.state)
        with patch.object(self.store, '_commit', wraps=self.store._commit) as committed:
            replies = self.runtime.handle_request(0x515f, self.case.raw)
        self.assertIn(arrest_scalar(0x5160, 0), replies)
        committed.assert_not_called()
        self.assertIsNone(self.runtime.pending)
        self.assertEqual((self.case.path.read_bytes(), self.store.state), before)

    def test_stale_owner_replay_returns_existing_failure_without_snapshot(self):
        owner = self.newer_owner()
        before = self.case.path.read_bytes(), deepcopy(self.store.state), deepcopy(owner.state)
        with (patch.object(self.store, '_commit', wraps=self.store._commit) as committed,
              patch.object(self.case.mall, 'snapshot_packets',
                           wraps=self.case.mall.snapshot_packets) as snapshot):
            replies = self.runtime.handle_request(0x515f, self.case.raw)
        self.assertEqual(replies, [arrest_scalar(0x5160, -1)])
        committed.assert_not_called()
        snapshot.assert_not_called()
        self.assertEqual((self.case.path.read_bytes(), self.store.state, owner.state), before)
        self.assertEqual(self.case.events[-1][0], 'identity_contract_rejected')
        self.assertIn('其他会话更新', self.case.events[-1][1]['reason'])

    def test_current_owner_queries_keep_existing_responses_without_receipt_lookup(self):
        before = self.case.path.read_bytes(), deepcopy(self.store.state)
        with (patch.object(self.case.host.tx, 'previous',
                           wraps=self.case.host.tx.previous) as previous,
              patch.object(self.store, '_commit', wraps=self.store._commit) as committed):
            for mid, body, expected in self.queries():
                with self.subTest(mid=hex(mid)):
                    replies = self.runtime.handle_request(mid, fixture.request(mid, body))
                    self.assertEqual(replies, expected)
                    self.assertEqual((self.case.path.read_bytes(), self.store.state), before)
        previous.assert_not_called()
        committed.assert_not_called()

    def test_stale_owner_queries_reject_before_early_return_without_receipt_lookup(self):
        owner = self.newer_owner()
        before = self.case.path.read_bytes(), deepcopy(self.store.state), deepcopy(owner.state)
        with (patch.object(self.case.host.tx, 'previous',
                           wraps=self.case.host.tx.previous) as previous,
              patch.object(self.store, '_commit', wraps=self.store._commit) as committed):
            for mid, body, _ in self.queries():
                with self.subTest(mid=hex(mid)):
                    self.case.events.clear()
                    replies = self.runtime.handle_request(mid, fixture.request(mid, body))
                    self.assertEqual(replies, [arrest_member_check(-1, [])] if mid == 0x5161 else [])
                    self.assertEqual(self.case.events[-1][0], 'identity_contract_rejected')
                    self.assertIn('其他会话更新', self.case.events[-1][1]['reason'])
                    self.assertEqual((self.case.path.read_bytes(), self.store.state, owner.state), before)
        previous.assert_not_called()
        committed.assert_not_called()

    def test_completed_chain_replay_preserves_rewards_and_achievements_for_both_owners(self):
        for _ in range(5):
            self.case.enter()
            self.case.kill_current()
        self.runtime.poll_replies()
        self.assertFalse(self.runtime.state['arrest']['active'])
        self.assertEqual(sum(item.count for item in self.store.state.items
                             if item.template_id == 1000049), 1)
        self.assertEqual(self.store.state.achievements['counters']['819'], 1)
        self.assertEqual(self.store.state.achievements['counters']['21041'], 1)
        before = self.case.path.read_bytes(), deepcopy(self.store.state)
        replies = self.runtime.handle_request(0x515f, self.case.raw)
        self.assertIn(arrest_scalar(0x5160, 0), replies)
        self.assertEqual((self.case.path.read_bytes(), self.store.state), before)
        owner = self.newer_owner()
        before = self.case.path.read_bytes(), deepcopy(self.store.state), deepcopy(owner.state)
        replies = self.runtime.handle_request(0x515f, self.case.raw)
        self.assertEqual(replies, [arrest_scalar(0x5160, -1)])
        self.assertEqual((self.case.path.read_bytes(), self.store.state, owner.state), before)
        cold = PurchaseStore(self.case.path, fixture.ACTOR, self.case.policies,
                             wall_clock=self.case.clock)
        self.assertEqual(cold.state, owner.state)

    def test_storage_io_failure_propagates_from_protocol_handler(self):
        before = self.case.path.read_bytes(), deepcopy(self.store.state)
        query = fixture.request(0x516d, struct.pack('>i', 0))
        with patch.object(self.store, 'assert_current_save', side_effect=OSError('临时存档读取失败')):
            for mid, raw in ((0x515f, self.case.raw), (0x516d, query)):
                with self.subTest(mid=hex(mid)):
                    with self.assertRaisesRegex(OSError, '临时存档读取失败'):
                        self.runtime.handle_request(mid, raw)
        self.assertEqual((self.case.path.read_bytes(), self.store.state), before)


if __name__ == '__main__':
    unittest.main()
