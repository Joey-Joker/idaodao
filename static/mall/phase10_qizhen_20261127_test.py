"""奇珍累计领取回执：临时档的重放、外部更新及真实恢复边界。"""
from base64 import b64decode
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
import json
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import native_purchase_store as persistence
from fitting_lottery_protocol import REWARD_REQ, REWARD_RSP
from native_fitting_lottery import ERROR
from static import test_qizhen_milestone_consumer_20261126 as milestone
from static.test_mall_fitting_draw_replay_20261126 import role_io

OBSERVATIONS = {}


class QizhenClaimReplayTests(unittest.TestCase):
    def setUp(self):
        self.flow = milestone.QizhenMilestoneConsumerTests()
        self.addCleanup(self.flow.doCleanups)
        self.flow.setUp()
        self.flow.seed(400)
        self.original, result = self.flow.call(81)
        self.assertEqual(result, (0, 15, 400))
        self.raw = milestone.request(REWARD_REQ, self.flow.mall.actor, (15,), 81)

    def rejected(self, replies):
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in replies], [REWARD_RSP])
        self.assertEqual(struct.unpack_from('>iii', replies[0], 12), (ERROR, 15, 0))

    def replay_packets(self):
        flow = self.flow
        service = flow.session.fitting_lottery
        receipt = next(p for p in self.original if int.from_bytes(p[4:8], 'big') == REWARD_RSP)
        return [*flow.mall.snapshot_packets(), flow.mall.account(), flow.mall.money(), receipt,
                *service.shop.condition_updates(), service.initial()]

    def test_external_commit_rejects_cached_success_and_cold_login_retains_actual_state(self):
        flow = self.flow
        external = persistence.PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies)
        draft = deepcopy(external.state)
        draft.wallets['points'] -= 5
        external._commit(draft)
        before = flow.unchanged()
        with patch.object(flow.store, 'assert_current_save', wraps=flow.store.assert_current_save) as checked:
            replies = flow.session.handle_request(REWARD_REQ, self.raw)
        observed = struct.unpack_from('>iii', next(p for p in replies
            if int.from_bytes(p[4:8], 'big') == REWARD_RSP), 12)
        OBSERVATIONS['external_commit'] = dict(result=observed, checks=checked.call_count,
            request_phase_unchanged=flow.unchanged() == before)
        self.rejected(replies)
        self.assertGreater(checked.call_count, 0)
        self.assertEqual(flow.unchanged(), before)
        flow.cold()
        self.assertEqual(flow.store.state.wallets, external.state.wallets)
        self.assertEqual(flow.store.state.fitting_lottery, external.state.fitting_lottery)
        self.assertEqual([flow.amount(t) for t in milestone.GIFTS], [1, 1, 0, 0, 0, 0])
        self.assertEqual(flow.call(81)[1], (ERROR, 15, 0))

    def test_read_failure_rejects_then_retry_replays_without_another_grant_or_commit(self):
        flow = self.flow
        before = flow.unchanged()
        with role_io(flow.store.path, 'read', fail=True) as reads:
            replies = flow.session.handle_request(REWARD_REQ, self.raw)
        OBSERVATIONS['read_failure'] = dict(reads=len(reads),
            result=struct.unpack_from('>iii', next(p for p in replies
                if int.from_bytes(p[4:8], 'big') == REWARD_RSP), 12))
        self.rejected(replies)
        self.assertGreater(len(reads), 0)
        self.assertEqual(flow.unchanged(), before)
        with patch.object(flow.session.fitting_lottery, 'claim', wraps=flow.session.fitting_lottery.claim) as claim, \
                patch.object(flow.store, '_commit', wraps=flow.store._commit) as commit:
            self.assertEqual(flow.session.handle_request(REWARD_REQ, self.raw), self.replay_packets())
        self.assertEqual((claim.call_count, commit.call_count), (0, 0))
        self.assertEqual(flow.unchanged(), before)

    def test_current_replay_checks_and_encodes_under_the_same_transaction_lock(self):
        flow = self.flow
        service = flow.session.fitting_lottery
        before = flow.unchanged()
        real_lock = persistence.transaction_lock
        depth, events = [0], []

        @contextmanager
        def observed_lock(store):
            with real_lock(store):
                depth[0] += 1
                try:
                    yield
                finally:
                    depth[0] -= 1
            events.append('released')

        def observed(name, function):
            def call():
                self.assertGreater(depth[0], 0)
                events.append(name)
                return function()
            return call

        with patch('native_fitting_lottery.transaction_lock', side_effect=observed_lock), \
                patch.object(flow.store, 'assert_current_save', side_effect=observed('check', flow.store.assert_current_save)), \
                patch.object(flow.mall, 'snapshot_packets', side_effect=observed('bag', flow.mall.snapshot_packets)), \
                patch.object(flow.mall, 'account', side_effect=observed('account', flow.mall.account)), \
                patch.object(flow.mall, 'money', side_effect=observed('money', flow.mall.money)), \
                patch.object(service.shop, 'condition_updates', side_effect=observed('conditions', service.shop.condition_updates)), \
                patch.object(service, 'initial', side_effect=observed('info', service.initial)), \
                patch.object(service, 'claim', wraps=service.claim) as claim, \
                patch.object(flow.store, '_commit', wraps=flow.store._commit) as commit:
            replies = flow.session.handle_request(REWARD_REQ, self.raw)
        self.assertEqual(replies, self.replay_packets())
        self.assertEqual(events, ['check', 'bag', 'account', 'money', 'conditions', 'info', 'released'])
        self.assertEqual((claim.call_count, commit.call_count), (0, 0))
        self.assertEqual(flow.unchanged(), before)
        OBSERVATIONS['current_replay'] = dict(events=events, claim_calls=0, commit_calls=0)

    def test_pending_recovery_returns_current_wallet_with_original_receipt_and_no_duplicate_grants(self):
        flow = self.flow
        draft = deepcopy(flow.store.state)
        draft.wallets['points'] -= 5
        draft.wallets['bound_points'] += 7
        draft.wallets['bound_silver'] += 11
        with persistence.purchase_save_guard, role_io(flow.store.path, 'write', fail=True) as writes:
            with self.assertRaises(persistence.FamilySavePending):
                persistence.commit_family_saves(flow.case.root, [(flow.store, draft)])
        self.assertGreater(len(writes), 0)
        journal = flow.case.root / persistence._FAMILY_JOURNAL
        pending = journal.read_bytes()
        expected_bytes = b64decode(json.loads(pending)[0][3])
        before = flow.unchanged()
        with role_io(flow.store.path, 'write', fail=True) as writes:
            replies = flow.session.handle_request(REWARD_REQ, self.raw)
        OBSERVATIONS['pending_failure'] = dict(writes=len(writes),
            result=struct.unpack_from('>iii', next(p for p in replies
                if int.from_bytes(p[4:8], 'big') == REWARD_RSP), 12))
        self.rejected(replies)
        self.assertEqual(len(writes), 1)
        self.assertEqual(flow.unchanged(), before)
        self.assertEqual(journal.read_bytes(), pending)
        service = flow.session.fitting_lottery
        with role_io(flow.store.path, 'write') as writes, \
                patch.object(service, 'claim', wraps=service.claim) as claim, \
                patch.object(flow.store, '_commit', wraps=flow.store._commit) as commit:
            replies = flow.session.handle_request(REWARD_REQ, self.raw)
            self.assertEqual(flow.session.handle_request(REWARD_REQ, self.raw), replies)
        self.assertEqual(len(writes), 1)
        self.assertFalse(journal.exists())
        self.assertEqual(flow.store.path.read_bytes(), expected_bytes)
        self.assertEqual(flow.store.state.wallets, draft.wallets)
        self.assertEqual((claim.call_count, commit.call_count), (0, 0))
        accounts = [p for p in replies if int.from_bytes(p[4:8], 'big') == 0x3a68]
        monies = [p for p in replies if int.from_bytes(p[4:8], 'big') == 0x6cd]
        OBSERVATIONS['pending_recovery_wallet_packets'] = dict(
            opcodes=[hex(int.from_bytes(p[4:8], 'big')) for p in replies],
            account_count=len(accounts), money_count=len(monies), expected_wallets=draft.wallets)
        self.assertEqual(len(accounts), 1, '成功重放必须同步journal恢复后的点券余额')
        self.assertEqual(len(monies), 1, '成功重放必须同步journal恢复后的其他货币')
        account_error, points, consume = struct.unpack_from('>iIQ', accounts[0], 12)
        self.assertEqual((account_error, points, consume), (0, draft.wallets['points'], flow.mall.consume()))
        self.assertEqual(struct.unpack_from('>Q', monies[0], 12)[0], flow.mall.actor)
        bound_silver, bound_points = struct.unpack_from('>QQ', monies[0], 28)
        self.assertEqual((bound_silver, bound_points),
                         (draft.wallets['bound_silver'], draft.wallets['bound_points']))
        OBSERVATIONS['pending_recovery_wallet_packets'].update(
            parsed_points=points, parsed_bound_silver=bound_silver, parsed_bound_points=bound_points)
        self.assertEqual(replies, self.replay_packets())
        self.assertEqual([flow.amount(t) for t in milestone.GIFTS], [1, 1, 0, 0, 0, 0])
        flow.cold()
        self.assertEqual(flow.store.state.wallets, draft.wallets)
        self.assertEqual([flow.amount(t) for t in milestone.GIFTS], [1, 1, 0, 0, 0, 0])
        OBSERVATIONS['pending_recovery'] = dict(recovery_writes=1, claim_calls=0, commit_calls=0,
            current_wallet=True, original_receipt=True, cold_login=True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
