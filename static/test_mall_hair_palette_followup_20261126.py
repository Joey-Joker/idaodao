"""绘板专用消费者的锁内回包及查询契约；所有存档只写系统临时目录。"""
from contextlib import contextmanager
from copy import copy, deepcopy
from dataclasses import replace
from pathlib import Path
import struct
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "static"))
sys.path.insert(0, str(ROOT / "static/mall"))

import native_purchase_store as persistence
from native_hair_palette import (DECOMPOSE, DECOMPOSE_RESULT, FIRST_BOARD, QUERY, SYNC,
                                 UNMOUNT, UNMOUNT_RESULT, snapshot, unlock)
from native_items import build_update, response
from static.mall import test_hair_palette_five_agents_20261125 as fixtures
from static.mall.test_hair_palette_five_agents_20261125 import (
    ACTOR, HAIR, REWARD_ITEM, UNMOUNT_ITEM,
    mount_request, packet)

OBSERVATIONS = {}


def opcode(raw):
    return int.from_bytes(raw[4:8], "big")


def pending_family(store, proposed, root):
    original = persistence._replace_purchase_bytes

    def fail_role(path, data):
        if path == store.path:
            raise OSError("isolated palette pending role write")
        return original(path, data)

    with persistence.purchase_save_guard:
        with patch("native_purchase_store._replace_purchase_bytes", side_effect=fail_role):
            try:
                persistence.commit_family_saves(root, [(store, proposed)])
            except persistence.FamilySavePending:
                pass
            else:
                raise AssertionError("the real family journal must remain pending")
    journal = root / persistence._FAMILY_JOURNAL
    if not journal.exists():
        raise AssertionError("missing pending family journal")
    return journal


class HairPaletteConsumerFollowupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.HairPaletteTransactionsTests.setUpClass()

    def setUp(self):
        fixture = fixtures.HairPaletteTransactionsTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.f = fixture
        from role_appearance_store import store_path
        original_path = fixture.path
        fixture.path = store_path(original_path.parent, ACTOR)
        original_path.rename(fixture.path)
        fixture.reload()
        fixture.seed(UNMOUNT_ITEM, 2)
        fixture.seed(REWARD_ITEM, 10)

    def prepare(self, action):
        f = self.f
        proposed = deepcopy(f.store.state)
        rid = unlock(f.store, proposed, FIRST_BOARD)
        if action == UNMOUNT:
            dye = mount_request(proposed, rid)[1].hex()
            proposed.fashion_dyes[HAIR] = dict(
                flag=1, current=dye, saved=[dye] + [None] * 15, history={})
            body = struct.pack(">Q", rid)
        else:
            body = struct.pack(">iQ", 1, rid)
        f.store._commit(proposed)
        f.mall._restore()
        return rid, packet(action, body, 900 + action)

    def apply(self, raw):
        return self.f.fashion.handle_request(opcode(raw), raw)

    def assert_failure(self, replies, action, rid):
        if action == UNMOUNT:
            expected = response(UNMOUNT_RESULT, struct.pack(">iQ", -120008, rid))
        else:
            expected = response(DECOMPOSE_RESULT, struct.pack(">iii", -120008, 0, 0))
        self.assertEqual(replies, [expected])

    def assert_success_snapshot(self, replies, action):
        f = self.f
        cold = persistence.PurchaseStore(f.path, ACTOR, f.policies, wall_clock=lambda: f.wall)
        self.assertEqual([raw for raw in replies if opcode(raw) == SYNC], [snapshot(cold.state)])
        self.assertEqual(sorted(f.store.state.items, key=lambda item: item.position),
                         sorted(cold.state.items, key=lambda item: item.position))
        self.assertEqual(replies[0], build_update(f.store.state.items))
        result = next(raw for raw in replies if opcode(raw) ==
                      (UNMOUNT_RESULT if action == UNMOUNT else DECOMPOSE_RESULT))
        self.assertEqual(struct.unpack_from(">i", result, 12)[0], 0)
        if action == UNMOUNT:
            fashion = copy(f.fashion)
            fashion.mall = SimpleNamespace(store=cold)
            self.assertEqual([raw for raw in replies if opcode(raw) == 0x48C], [fashion.initial()])

    def read_failure(self, action):
        f = self.f
        rid, raw = self.prepare(action)
        original = persistence._read_purchase_bytes

        def fail_role(path):
            if path == f.path:
                raise PermissionError("isolated palette role read denied")
            return original(path)

        for replay in (False, True):
            if replay:
                self.assert_success_snapshot(self.apply(raw), action)
            before = f.unchanged()
            with patch("native_purchase_store._read_purchase_bytes", side_effect=fail_role):
                self.assert_failure(self.apply(raw), action, rid)
            f.assert_unchanged(before)
        OBSERVATIONS[f"read_failure_{action:x}"] = {"new_and_replay": "failure_only", "atomic": True}

    def test_unmount_read_failure_new_and_exact_replay(self):
        self.read_failure(UNMOUNT)

    def test_decompose_read_failure_new_and_exact_replay(self):
        self.read_failure(DECOMPOSE)

    def pending_recovery(self, action):
        f = self.f
        rid, raw = self.prepare(action)
        proposed = deepcopy(f.store.state)
        tid, count = (UNMOUNT_ITEM, 1) if action == UNMOUNT else (REWARD_ITEM, 40)
        proposed.items = [replace(item, count=count) if item.template_id == tid else item
                          for item in proposed.items]
        journal = pending_family(f.store, proposed, f.path.parent)
        before = f.unchanged()
        original = persistence._replace_purchase_bytes

        def fail_role(path, data):
            if path == f.path:
                raise OSError("isolated palette recovery unavailable")
            return original(path, data)

        with patch("native_purchase_store._replace_purchase_bytes", side_effect=fail_role):
            self.assert_failure(self.apply(raw), action, rid)
        f.assert_unchanged(before)
        self.assertTrue(journal.exists())
        self.assert_success_snapshot(self.apply(raw), action)
        self.assertFalse(journal.exists())
        self.assertEqual(f.stock(tid), 0 if action == UNMOUNT else 46)
        saved = f.path.read_bytes()
        self.assert_success_snapshot(self.apply(raw), action)
        self.assertEqual(f.path.read_bytes(), saved)
        f.reload()
        self.assert_success_snapshot(self.apply(raw), action)
        self.assertEqual(f.path.read_bytes(), saved)
        OBSERVATIONS[f"pending_recovery_{action:x}"] = {
            "failure_atomic": True, "final_stock": f.stock(tid), "replay_and_cold_login": "one_charge_or_reward"}

    def test_unmount_pending_recovery_failure_retry_and_cold_replay(self):
        self.pending_recovery(UNMOUNT)

    def test_decompose_pending_recovery_failure_retry_and_cold_replay(self):
        self.pending_recovery(DECOMPOSE)

    def response_boundary(self, action, *, replay=False):
        f = self.f
        _, raw = self.prepare(action)
        if replay:
            self.assert_success_snapshot(self.apply(raw), action)
        real_lock = persistence.transaction_lock
        events, external_state = [], {}
        old_snapshot_packets = f.mall.snapshot_packets

        def observe_snapshot():
            events.append("encode_snapshot")
            external_state["locked_packet"] = snapshot(f.store.state)
            return old_snapshot_packets()

        @contextmanager
        def release_then_external(store):
            with real_lock(store):
                yield
            events.append("transaction_lock_released")
            other = persistence.PurchaseStore(f.path, ACTOR, f.policies, wall_clock=lambda: f.wall)
            with real_lock(other):
                proposed = deepcopy(other.state)
                unlock(other, proposed, FIRST_BOARD + 1)
                other._commit(proposed)
            external_state["packet"] = snapshot(other.state)
            events.append("external_commit")

        with patch.object(f.mall, "snapshot_packets", side_effect=observe_snapshot):
            with patch("native_purchase_store.transaction_lock", side_effect=release_then_external):
                replies = self.apply(raw)
        OBSERVATIONS[f"{'replay' if replay else 'success'}_boundary_{action:x}"] = {
            "events": events, "returned_locked_palette": external_state["locked_packet"] in replies,
            "returned_external_palette": external_state["packet"] in replies}
        self.assertEqual([raw for raw in replies if opcode(raw) == SYNC],
                         [external_state["locked_packet"]])
        self.assertNotIn(external_state["packet"], replies)
        self.assertEqual(events, ["encode_snapshot", "transaction_lock_released", "external_commit"])

    def test_unmount_success_encodes_snapshot_inside_transaction_lock(self):
        self.response_boundary(UNMOUNT)

    def test_decompose_success_encodes_snapshot_inside_transaction_lock(self):
        self.response_boundary(DECOMPOSE)

    def test_decompose_receipt_encodes_snapshot_inside_transaction_lock(self):
        self.response_boundary(DECOMPOSE, replay=True)

    def test_exact_unmount_replay_encodes_snapshot_inside_transaction_lock(self):
        _, raw = self.prepare(UNMOUNT)
        self.assert_success_snapshot(self.apply(raw), UNMOUNT)
        real_lock = persistence.transaction_lock
        events = []
        old_snapshot_packets = self.f.mall.snapshot_packets

        @contextmanager
        def observe_lock(store):
            with real_lock(store):
                yield
            events.append("released")

        def observe_snapshot():
            events.append("snapshot")
            return old_snapshot_packets()

        with patch.object(self.f.mall, "snapshot_packets", side_effect=observe_snapshot):
            with patch("native_purchase_store.transaction_lock", side_effect=observe_lock):
                self.assert_success_snapshot(self.apply(raw), UNMOUNT)
        self.assertLess(events.index("snapshot"), events.index("released"))


class HairPaletteQueryFollowupTests(unittest.TestCase):
    def test_query_rejects_stale_and_io_failures_then_recovers_current_snapshot(self):
        from static.test_career_session_integration import CareerSessionTests

        case = CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        session = case.session
        role = session.roles.roles[0]
        case.select(session, role)
        store = session.active[2].store
        proposed = deepcopy(store.state)
        rid = unlock(store, proposed, FIRST_BOARD)
        store._commit(proposed)
        session.active[2]._restore()

        def query():
            raw = struct.pack(">IIQQI", 29, QUERY, 1001, store.actor, QUERY) + bytes([1])
            return session.handle_request(QUERY, raw)

        self.assertEqual(query(), [snapshot(store.state)])
        external = persistence.PurchaseStore(store.path, store.actor, store.policies)
        with persistence.transaction_lock(external):
            proposed = deepcopy(external.state)
            proposed.fashion_palettes.pop(rid)
            external._commit(proposed)
        stale_packet, fresh_packet = snapshot(store.state), snapshot(external.state)
        stale_replies = query()
        original = persistence._read_purchase_bytes

        def fail_read(path):
            if path == store.path:
                raise PermissionError("isolated query read denied")
            return original(path)

        with patch("native_purchase_store._read_purchase_bytes", side_effect=fail_read) as failed_read:
            denied_replies = query()
            read_calls = failed_read.call_count
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        store = session.active[2].store
        self.assertEqual(query(), [fresh_packet])
        proposed = deepcopy(store.state)
        proposed.wallets['points'] -= 100
        recovered_points = proposed.wallets['points']
        journal = pending_family(store, proposed, case.root)
        original_replace = persistence._replace_purchase_bytes

        def fail_recovery(path, data):
            if path == store.path:
                raise OSError("isolated query recovery unavailable")
            return original_replace(path, data)

        with patch("native_purchase_store._replace_purchase_bytes", side_effect=fail_recovery) as recovery:
            pending_replies = query()
            recovery_calls = recovery.call_count
        pending_sync = any(opcode(raw) == SYNC for raw in pending_replies)
        journal_still_pending = journal.exists()
        recovered_replies = query()
        self.assertFalse(journal.exists())
        self.assertEqual(store.state.wallets['points'], recovered_points)
        self.assertEqual(recovered_replies, [snapshot(store.state)])
        self.assertEqual(query(), [snapshot(store.state)])
        OBSERVATIONS["query_48f"] = {
            "normal_and_cold_login": "current", "stale_sync_returned": stale_packet in stale_replies,
            "fresh_sync_returned_before_relogin": fresh_packet in stale_replies,
            "read_failure_still_returns_sync": any(opcode(raw) == SYNC for raw in denied_replies),
            "authoritative_read_calls": read_calls, "pending_recovery_calls": recovery_calls,
            "pending_sync_returned": pending_sync, "journal_still_pending_after_query": journal_still_pending,
            "stale_replies": stale_replies, "denied_replies": denied_replies,
            "pending_replies": pending_replies, "query_recovered_current_snapshot": True,
            "journal_cleared_after_recovery_query": not journal.exists()}
        self.assertEqual(stale_replies, [])
        self.assertEqual(denied_replies, [])
        self.assertEqual(pending_replies, [])
        self.assertGreater(read_calls, 0)
        self.assertGreater(recovery_calls, 0)
        self.assertFalse(pending_sync)
        self.assertTrue(journal_still_pending)


if __name__ == "__main__":
    unittest.main()
