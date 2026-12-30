"""扩展背包安装与重传的新鲜度；角色写入仅限系统临时目录。"""
from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "static"))

from native_bag_expansion import BagExpansion
from native_purchase_store import Offer, PurchaseStore
from static import test_mall_key_box_receipt_freshness_20261126 as fixture
from static.items.test_bag_expansion import BAG, transfer, use


class BagExpansionFreshnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.KeyBoxReceiptFreshnessTests.setUpClass()

    def setUp(self):
        self.fixture = fixture.KeyBoxReceiptFreshnessTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.connect()
        proposed = deepcopy(self.store.state)
        self.store._deliver(proposed, Offer("bag.fixture", BAG, 1, "points", 0), 1)
        self.store._commit(proposed)
        self.mall._restore()
        self.source = next(i for i in self.store.state.items if i.template_id == BAG)
        self.raw = use(2, self.source.position)

    def connect(self):
        self.mall = self.fixture.mall
        self.store = self.mall.store
        self.handler = BagExpansion(self.mall, {"level": 130}, "bag-freshness", lambda *a, **k: None)

    def cold(self):
        self.fixture.open()
        self.connect()

    def send(self, raw=None):
        return self.handler.handle_request(0x3e80, self.raw if raw is None else raw)

    def assert_result(self, packets, error, action=3):
        reply, = [p for p in packets if int.from_bytes(p[4:8], "big") == 0x3e81]
        self.assertEqual(struct.unpack_from(">BiIi", reply, 12), (action, error, BAG, 77))
        if error:
            self.assertEqual(packets, [reply])

    def test_current_install_replay_and_cold_login_keep_one_original_bag(self):
        self.assert_result(self.send(), 0)
        self.assertEqual(self.store.state.bag_slots, 50)
        for cold in (False, True):
            with self.subTest(cold=cold):
                if cold:
                    self.cold()
                before = self.fixture.snapshot()
                with patch.object(self.store, "_commit", side_effect=AssertionError("replay must not write")):
                    packets = self.send()
                self.assert_result(packets, 0)
                self.assertTrue(all(p in packets for p in self.mall.snapshot_packets()))
                self.assertEqual(self.fixture.snapshot(), before)
                self.assertEqual(len(self.store.state.installed_bags), 1)
                self.assertEqual(self.store.state.installed_bags[0].guid, self.source.guid)

    def test_stale_new_install_and_transfer_preserve_external_progress(self):
        self.fixture.peer_commit()
        before = self.fixture.snapshot()
        self.assert_result(self.send(), -120008)
        self.assertEqual(self.fixture.snapshot(), before)
        self.assert_result(self.send(transfer((2, self.source.position), (3, 0))), -120008, 1)
        self.assertEqual(self.fixture.snapshot(), before)
        cold = PurchaseStore(self.store.path, fixture.ACTOR, self.fixture.catalog.policies)
        self.assertEqual(cold.state.bag_slots, 32)
        self.assertEqual(sum(i.count for i in cold.state.items if i.template_id == 1001305), 1)

    def test_stale_committed_install_cannot_send_old_absolute_bag(self):
        self.assert_result(self.send(), 0)
        self.fixture.peer_commit()
        before = self.fixture.snapshot()
        self.assert_result(self.send(), -120008)
        self.assertEqual(self.fixture.snapshot(), before)

    def test_read_failure_rejects_new_and_committed_install(self):
        for replay in (False, True):
            with self.subTest(replay=replay):
                if replay:
                    self.assert_result(self.send(), 0)
                before = self.fixture.snapshot()
                with patch("native_purchase_store._read_purchase_bytes", side_effect=PermissionError("isolated read fault")):
                    self.assert_result(self.send(), -120008)
                self.assertEqual(self.fixture.snapshot(), before)

    def test_pending_recovery_precedes_replay_and_cold_login_preserves_external_item(self):
        self.assert_result(self.send(), 0)
        self.fixture.pending()
        self.assert_result(self.send(), -120008)
        self.assertFalse((self.fixture.root / fixture.saves._FAMILY_JOURNAL).exists())
        self.cold()
        before = self.fixture.snapshot()
        self.assert_result(self.send(), 0)
        self.assertEqual(self.fixture.snapshot(), before)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 1001305), 1)

    def test_pending_recovery_failure_returns_failure_without_old_snapshot(self):
        self.assert_result(self.send(), 0)
        self.fixture.pending()
        before = self.fixture.snapshot()
        journal = self.fixture.root / fixture.saves._FAMILY_JOURNAL
        journal_bytes = journal.read_bytes()
        with patch("native_inventory_store.atomic_replace", side_effect=OSError("isolated recovery fault")):
            self.assert_result(self.send(), -120008)
        self.assertEqual(self.fixture.snapshot(), before)
        self.assertEqual(journal.read_bytes(), journal_bytes)

    def test_write_failure_retries_once_and_preserves_guid_and_capacity(self):
        before = self.fixture.snapshot()
        with patch("native_inventory_store.atomic_replace", side_effect=OSError("isolated write fault")):
            self.assert_result(self.send(), -120008)
        self.assertEqual(self.fixture.snapshot(), before)
        self.assert_result(self.send(), 0)
        self.cold()
        self.assert_result(self.send(), 0)
        self.assertEqual(self.store.state.bag_slots, 50)
        self.assertEqual([i.guid for i in self.store.state.installed_bags], [self.source.guid])

    def test_other_item_and_ordinary_transfer_do_not_read_bag_expansion_store(self):
        with patch.object(self.store, "assert_current_save", side_effect=AssertionError("not this consumer")):
            self.assertIsNone(self.send(use(2, 7)))
            self.assertIsNone(self.send(transfer((2, 7), (2, 9))))

    def test_packet_encoding_fault_is_exposed_before_any_commit(self):
        before = self.fixture.snapshot()
        with patch.object(self.mall, "snapshot_packets", side_effect=ValueError("isolated codec fault")):
            with self.assertRaisesRegex(ValueError, "isolated codec fault"):
                self.send()
        self.assertEqual(self.fixture.snapshot(), before)


if __name__ == "__main__":
    sys.addaudithook(fixture.temp_writes_only)
    unittest.main()
