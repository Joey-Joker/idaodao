from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import native_purchase_store as persistence
from fitting_lottery_protocol import REWARD_REQ, REWARD_RSP
from native_fitting_lottery import ERROR, FittingLottery
from role_appearance_store import store_path
from static.fitting_lottery import test_transactions as fixture
from static.test_mall_fitting_draw_replay_20261126 import role_io


class FittingClaimReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.Transactions.setUpClass()

    def setUp(self):
        self.flow = fixture.Transactions()
        self.flow.setUp()
        self.addCleanup(self.flow.tearDown)
        original = self.flow.store
        self.store = persistence.PurchaseStore(
            store_path(self.flow.path.parent, original.actor), original.actor, original.policies,
            initial_items=original.state.items, initial_wallets=original.state.wallets)
        self.service = FittingLottery(fixture.Mall(self.store), fixture.NONCE,
                                     lambda *args, **fields: None, catalog=self.flow.service.catalog)
        proposed = deepcopy(self.store.state)
        proposed.fitting_lottery['pools']['36'] = dict(
            count=500, guarantee=[0]*5, groups={}, special=0, extra=0)
        self.store._commit(proposed)
        self.raw = fixture.request(REWARD_REQ, (36,), sequence=81)
        self.original = self.service.handle_request(REWARD_REQ, self.raw)
        self.assertEqual(self.result(self.original), (0, 36, 500))

    def result(self, packets):
        packet, = [p for p in packets if int.from_bytes(p[4:8], 'big') == REWARD_RSP]
        return struct.unpack_from('>iii', packet, 12)

    def test_external_commit_rejects_cached_success_without_overwriting_new_save(self):
        external = persistence.PurchaseStore(self.store.path, self.store.actor, self.store.policies)
        proposed = deepcopy(external.state)
        proposed.wallets['points'] -= 5
        external._commit(proposed)
        before = self.store.path.read_bytes()
        memory = deepcopy(self.store.state)
        packets = self.service.handle_request(REWARD_REQ, self.raw)
        self.assertEqual(self.result(packets), (ERROR, 36, 0))
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.store.state, memory)
        cold = persistence.PurchaseStore(self.store.path, self.store.actor, self.store.policies)
        self.assertEqual(cold.state, external.state)

    def test_read_failure_rejects_then_same_request_replays_without_regrant(self):
        before = self.store.path.read_bytes()
        memory = deepcopy(self.store.state)
        with role_io(self.store.path, 'read', fail=True) as reads:
            packets = self.service.handle_request(REWARD_REQ, self.raw)
        self.assertEqual(self.result(packets), (ERROR, 36, 0))
        self.assertGreater(len(reads), 0)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.store.state, memory)
        with patch.object(self.service, 'claim', wraps=self.service.claim) as claim, \
                patch.object(self.store, '_commit', wraps=self.store._commit) as commit:
            self.assertEqual(self.service.handle_request(REWARD_REQ, self.raw), self.original)
        self.assertEqual((claim.call_count, commit.call_count), (0, 0))
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.store.state, memory)

    def test_pending_recovery_and_projection_share_lock_and_never_regrant(self):
        proposed = deepcopy(self.store.state)
        proposed.wallets['points'] -= 5
        with persistence.purchase_save_guard, role_io(self.store.path, 'write', fail=True):
            with self.assertRaises(persistence.FamilySavePending):
                persistence.commit_family_saves(self.store.path.parent, [(self.store, proposed)])
        journal = self.store.path.parent / persistence._FAMILY_JOURNAL
        self.assertTrue(journal.is_file())
        real_lock = persistence.transaction_lock
        depth, projected = [0], []

        @contextmanager
        def observed_lock(store):
            with real_lock(store):
                depth[0] += 1
                try:
                    yield
                finally:
                    depth[0] -= 1

        def snapshot():
            self.assertGreater(depth[0], 0)
            self.assertEqual(self.store.state.wallets, proposed.wallets)
            self.assertFalse(journal.exists())
            projected.append(deepcopy(self.store.state))
            return []

        with patch('native_fitting_lottery.transaction_lock', side_effect=observed_lock), \
                patch.object(self.service.mall, 'snapshot_packets', side_effect=snapshot), \
                patch.object(self.service, 'claim', wraps=self.service.claim) as claim, \
                patch.object(self.store, '_commit', wraps=self.store._commit) as commit:
            packets = self.service.handle_request(REWARD_REQ, self.raw)
        self.assertEqual(self.result(packets), (0, 36, 500))
        self.assertEqual(len(projected), 1)
        self.assertEqual((claim.call_count, commit.call_count), (0, 0))
        cold = persistence.PurchaseStore(self.store.path, self.store.actor, self.store.policies)
        self.assertEqual(cold.state, self.store.state)
        self.assertEqual(cold.state.fitting_lottery, proposed.fitting_lottery)
        self.assertEqual(cold.state.items, proposed.items)


if __name__ == '__main__':
    unittest.main(verbosity=2)
