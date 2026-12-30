"""普通神池领奖重放必须校验存档 owner；双 Store 仅操作临时角色。"""
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import native_purchase_store as persistence
from fitting_lottery_protocol import DRAW_REQ, DRAW_RSP, INFO_RSP, REWARD_REQ, REWARD_RSP, build_reward
from native_fitting_lottery import ERROR, FittingLottery
from native_items import NormalItem
from native_mall import Mall as NativeMall
from native_mall_catalog import MallCatalog
from role_appearance_store import store_path

ACTOR = 0x10000034fa033


def request(mid, values, sequence=1):
    return (struct.pack('>IIIIQI', 28 + 4 * len(values), mid, 0, sequence, ACTOR, mid)
            + struct.pack('>' + 'i' * len(values), *values))


def opcode(raw):
    return int.from_bytes(raw[4:8], 'big')


class TemporaryMall:
    snapshot_packets = NativeMall.snapshot_packets

    def __init__(self, store):
        self.store, self.actor = store, store.actor
        self._restore()

    def _restore(self):
        self.bag = {(item.container, item.position): item for item in self.store.state.items}


class LotteryRewardReplayOwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='lottery_reward_replay_owner_')
        self.addCleanup(temporary.cleanup)
        self.path = store_path(Path(temporary.name), ACTOR)
        self.store = persistence.PurchaseStore(self.path, ACTOR, self.policies,
            initial_items=[NormalItem(3000728, 100, 10, 0, flags=1)])
        self.mall = TemporaryMall(self.store)
        self.service = FittingLottery(self.mall, 'a' * 32, lambda *args, **kwargs: None, randbelow=lambda n: 1)
        proposed = deepcopy(self.store.state)
        proposed.fitting_lottery['pools']['36'] = dict(
            count=9799, guarantee=[0] * 5, groups={}, special=0, extra=0)
        milestones = [n for n in self.service.catalog['lucky_draw']['36']['nMilestoneCountArray']
                      if 0 < n <= 9799]
        self.assertTrue(milestones)
        proposed.fitting_lottery['claimed']['36'] = milestones[-2] if len(milestones) > 1 else 0
        self.store._commit(proposed)
        self.claim_request = request(REWARD_REQ, (36,))
        before_items = deepcopy(self.store.state.items)
        with patch.object(self.service, 'grant', wraps=self.service.grant) as granted:
            replies = self.service.handle_request(REWARD_REQ, self.claim_request)
        self.receipt, = [raw for raw in replies if opcode(raw) == REWARD_RSP]
        self.assertEqual(self.receipt, build_reward(36, milestones[-1]))
        self.assertEqual(granted.call_count, 1)
        self.assertNotEqual(self.store.state.items, before_items)
        self.assertNotIn('38331', self.store.state.achievements.get('completed', {}))

    def test_other_store_reaches_9800_then_old_reward_replay_is_rejected_without_refresh_or_write(self):
        external_store = persistence.PurchaseStore(self.path, ACTOR, self.policies)
        external = FittingLottery(TemporaryMall(external_store), 'b' * 32,
            lambda *args, **kwargs: None, randbelow=lambda n: 1)
        single = external.catalog['lucky_draw']['36']['nOneSSRId']
        replies = external.handle_request(DRAW_REQ, request(DRAW_REQ, (36, single, 0), 2))
        draw, = [raw for raw in replies if opcode(raw) == DRAW_RSP]
        self.assertEqual(struct.unpack_from('>i', draw, 12)[0], 0)
        self.assertEqual(external_store.state.fitting_lottery['pools']['36']['count'], 9800)
        self.assertIn('38331', external_store.state.achievements['completed'])
        self.assertIn(0x1D6E, [opcode(raw) for raw in replies])
        persisted = persistence.PurchaseStore(self.path, ACTOR, self.policies)
        self.assertEqual(persisted.state.fitting_lottery['pools']['36']['count'], 9800)
        self.assertIn('38331', persisted.state.achievements['completed'])
        old_info = self.service.initial()
        self.assertEqual(struct.unpack_from('>ii', old_info, 20), (36, 9799))
        before = self.path.read_bytes(), deepcopy(self.store.state), deepcopy(self.mall.bag)
        external_before = deepcopy(external_store.state)
        owner = self.store.state
        with (patch.object(self.store, 'assert_current_save', wraps=self.store.assert_current_save) as checked,
              patch.object(self.store, '_commit', wraps=self.store._commit) as committed,
              patch.object(self.service, 'claim', wraps=self.service.claim) as claimed,
              patch.object(self.service, 'grant', wraps=self.service.grant) as granted,
              patch.object(self.mall, '_restore', wraps=self.mall._restore) as restored,
              patch.object(self.mall, 'snapshot_packets', wraps=self.mall.snapshot_packets) as snapshot,
              patch.object(self.service.shop, 'condition_updates', wraps=self.service.shop.condition_updates) as conditions,
              patch.object(self.service, 'initial', wraps=self.service.initial) as initial):
            replay = self.service.handle_request(REWARD_REQ, self.claim_request)
        self.assertEqual(replay, [build_reward(36, 0, error=ERROR)])
        self.assertNotIn(INFO_RSP, [opcode(raw) for raw in replay])
        checked.assert_called_once_with()
        for operation in (committed, claimed, granted, restored, snapshot, conditions, initial):
            operation.assert_not_called()
        self.assertIs(self.store.state, owner)
        self.assertEqual((self.path.read_bytes(), self.store.state, self.mall.bag), before)
        self.assertEqual(external_store.state, external_before)

    def test_current_owner_replay_succeeds_under_lock_without_granting_or_writing(self):
        expected = [*self.mall.snapshot_packets(), self.receipt,
                    *self.service.shop.condition_updates(), self.service.initial()]
        before = self.path.read_bytes(), deepcopy(self.store.state), deepcopy(self.mall.bag)
        owner = self.store.state
        depth = [0]
        events = []
        real_lock = persistence.transaction_lock

        @contextmanager
        def observed_lock(store):
            self.assertIs(store, self.store)
            with real_lock(store):
                depth[0] += 1
                try:
                    yield
                finally:
                    depth[0] -= 1

        def observe(name, function):
            def call():
                self.assertGreater(depth[0], 0)
                events.append(name)
                return function()
            return call

        with (patch('native_fitting_lottery.transaction_lock', side_effect=observed_lock),
              patch.object(self.store, 'assert_current_save',
                           side_effect=observe('check', self.store.assert_current_save)),
              patch.object(self.mall, 'snapshot_packets',
                           side_effect=observe('snapshot', self.mall.snapshot_packets)),
              patch.object(self.service.shop, 'condition_updates',
                           side_effect=observe('conditions', self.service.shop.condition_updates)),
              patch.object(self.service, 'initial', side_effect=observe('info', self.service.initial)),
              patch.object(self.service, 'claim', wraps=self.service.claim) as claimed,
              patch.object(self.service, 'grant', wraps=self.service.grant) as granted,
              patch.object(self.store, '_commit', wraps=self.store._commit) as committed,
              patch.object(self.mall, '_restore', wraps=self.mall._restore) as restored):
            replay = self.service.handle_request(REWARD_REQ, self.claim_request)
        self.assertEqual(replay, expected)
        self.assertEqual(events, ['check', 'snapshot', 'conditions', 'info'])
        for operation in (claimed, granted, committed, restored):
            operation.assert_not_called()
        self.assertIs(self.store.state, owner)
        self.assertEqual((self.path.read_bytes(), self.store.state, self.mall.bag), before)


if __name__ == '__main__':
    unittest.main()
