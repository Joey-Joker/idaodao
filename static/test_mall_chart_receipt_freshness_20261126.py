"""减负链海图的成功回执必须先核对当前存档，测试仅写临时角色。"""
from copy import deepcopy
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from static import test_mall_calendar_followup_20261125 as fixture
from native_purchase_store import Offer, PurchaseStore
from native_sailing_quests import CHART, PORT_CHART
from native_map_exploration import sea_sync


class ChartReceiptFreshness(unittest.TestCase):
    def setUp(self):
        fixture.MallCalendarFollowupTests.setUpClass()
        self.f = fixture.MallCalendarFollowupTests(methodName='runTest')
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        draft = deepcopy(self.f.mall.store.state)
        draft.sailing_quests = dict(quest=CHART, since=int(self.f.now), bits=0)
        self.f.mall.store._deliver(draft, Offer('chart-receipt-fixture', PORT_CHART, 1, 'points', 0, 0), 1)
        self.f.mall.store._commit(draft)
        self.f.mall._restore()
        self.f.c.npcs = SimpleNamespace(map_id=10009)
        self.raw = self.f.packet(PORT_CHART, 301)
        self.f.success(self.f.use(self.raw), PORT_CHART)
        self.assertEqual(self.f.count(PORT_CHART), 0)
        self.assertEqual(self.f.mall.store.state.sailing_quests['bits'], 1)

    def assert_rejected_without_snapshots(self, packets):
        result = next(p for p in packets if fixture.opcode(p) == 0x3e81)
        self.assertEqual(struct.unpack_from('>BiIi', result, 12), (3, -120008, PORT_CHART, 0))
        self.assertFalse(any(fixture.opcode(p) in (0x3e82, 0x3e83, 0x3e84, fixture.opcode(sea_sync(update=True))) for p in packets))

    def test_committed_chart_replay_rejects_changed_disk_without_old_snapshot(self):
        store = self.f.mall.store
        cold = PurchaseStore(store.path, store.actor, self.f.catalog.policies, wall_clock=lambda: self.f.now)
        draft = deepcopy(cold.state)
        draft.wallets['bound_points'] += 1
        cold._commit(draft)
        before, disk = deepcopy(store.state), store.path.read_bytes()
        self.assert_rejected_without_snapshots(self.f.use(self.raw))
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), disk)

    def test_committed_chart_replay_read_failure_is_retryable_without_another_cost(self):
        store = self.f.mall.store
        before, disk = deepcopy(store.state), store.path.read_bytes()
        with patch('native_purchase_store.read_purchase_save', side_effect=OSError('chart receipt read failure')):
            packets = self.f.use(self.raw)
        self.assert_rejected_without_snapshots(packets)
        self.assertFalse(any('仍在背包'.encode() in p for p in packets))
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), disk)
        self.f.success(self.f.use(self.raw), PORT_CHART)
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), disk)

    def test_cold_login_replays_saved_chart_receipt_without_revealing_or_consuming_again(self):
        self.f.open('a' * 32)
        self.f.c.npcs = SimpleNamespace(map_id=10009)
        store = self.f.mall.store
        before, disk = deepcopy(store.state), store.path.read_bytes()
        with patch.object(store, '_commit', side_effect=AssertionError('replay must not write')):
            self.f.success(self.f.use(self.raw), PORT_CHART)
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), disk)


if __name__ == '__main__':
    unittest.main(verbosity=2)
