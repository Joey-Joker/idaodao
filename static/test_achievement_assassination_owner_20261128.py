"""临时双 Store：暗杀接取、放弃重放及查询的旧会话边界。"""
from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static' / 'identity')]

import test_native_identity_assassination as fixture
import identity_assassination_protocol as wire
from native_identity_assassination import ERROR
from native_purchase_store import PurchaseError, PurchaseStore


class AssassinationOwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.AssassinationTests.setUpClass()

    def setUp(self):
        self.f = fixture.AssassinationTests(methodName='runTest')
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()

    def load_store(self):
        return PurchaseStore(
            self.f.path, self.f.mall.actor, self.f.policies, wall_clock=self.f.clock)

    def make_stale(self):
        current = self.load_store()
        self.assertEqual(current.state, self.f.store.state)
        draft = deepcopy(current.state)
        draft.wallets['silver'] = 1
        current._commit(draft)
        self.assertNotEqual(current.persisted_sha256, self.f.store.persisted_sha256)
        return current

    def giveup(self):
        serial = self.f.a.state['active']['serial']
        raw = self.f.raw(0x484a, struct.pack('>Q', serial), 28002)
        packets = self.f.a.handle_request(0x484a, raw)
        self.assertIn(wire.result(0x4852, serial), packets)
        self.assertFalse(self.f.a.state['active'])
        return serial, raw

    def query_raw(self, mid):
        body = struct.pack('>iiiiB', 0, 10, 0, 0, 1) if mid == 0x4846 else bytes(4)
        return self.f.raw(mid, body, 28003)

    def assert_rejected_without_changes(self, mid, raw, expected):
        before = deepcopy(self.f.store.state)
        digest = self.f.store.persisted_sha256
        saved = self.f.path.read_bytes()
        pending = deepcopy(self.f.a.pending)
        calls = deepcopy(self.f.terrain.calls)
        packets = self.f.a.handle_request(mid, raw)
        self.assertEqual(packets, expected)
        self.assertTrue(any(event == 'identity_assassination_rejected'
                            and '其他会话更新' in fields['reason']
                            for event, fields in self.f.events))
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.store.persisted_sha256, digest)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertEqual(self.f.a.pending, pending)
        self.assertEqual(self.f.terrain.calls, calls)

    def test_current_accept_replay_is_read_only_warm_and_cold(self):
        raw, _ = self.f.start()
        serial = self.f.a.state['active']['serial']
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        for cold in (False, True):
            with self.subTest(cold=cold):
                if cold:
                    self.f.store = self.f.mall.store = self.load_store()
                packets = self.f.a.handle_request(0x4848, raw)
                self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets],
                                 [0x4851, 0x4859, 0x4856])
                self.assertEqual(packets[0], wire.result(0x4851, serial))
                self.assertEqual(struct.unpack_from('>i', packets[1], 12)[0], 1)
                self.assertEqual(self.f.store.state, before)
                self.assertEqual(self.f.path.read_bytes(), saved)

    def test_stale_accept_replay_returns_existing_failure(self):
        raw, _ = self.f.start()
        serial = self.f.a.state['active']['serial']
        current = self.make_stale()
        self.assert_rejected_without_changes(
            0x4848, raw, [wire.result(0x4851, serial, ERROR)])
        self.assertEqual(self.load_store().state, current.state)

    def test_stale_pending_accept_retry_returns_existing_failure(self):
        serial = fixture.rules.offer_serial(
            self.f.a.state, self.f.mall.actor, 35, int(self.f.clock()))
        raw = self.f.raw(0x4848, struct.pack('>QQQ', serial, 0, fixture.f.SERVICE), 28001)
        self.assertEqual(self.f.a.handle_request(0x4848, raw), [])
        self.assertIsNotNone(self.f.a.pending)
        self.make_stale()
        self.assert_rejected_without_changes(
            0x4848, raw, [wire.result(0x4851, serial, ERROR)])

    def test_current_giveup_replay_preserves_new_job_warm_and_cold(self):
        self.f.start()
        serial, raw = self.giveup()
        self.f.start(flow=28004)
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        for cold in (False, True):
            with self.subTest(cold=cold):
                if cold:
                    self.f.store = self.f.mall.store = self.load_store()
                packets = self.f.a.handle_request(0x484a, raw)
                self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets],
                                 [0x4852, 0x4859, 0x4856])
                self.assertEqual(packets[0], wire.result(0x4852, serial))
                self.assertEqual(struct.unpack_from('>i', packets[1], 12)[0], 1)
                self.assertEqual(self.f.store.state, before)
                self.assertEqual(self.f.path.read_bytes(), saved)

    def test_stale_giveup_replay_returns_existing_failure(self):
        self.f.start()
        serial, raw = self.giveup()
        current = self.make_stale()
        self.assert_rejected_without_changes(
            0x484a, raw, [wire.result(0x4852, serial, ERROR)])
        self.assertEqual(self.load_store().state, current.state)

    def test_current_queries_keep_tracking_without_appending_receipts(self):
        self.f.start()
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        for mid in (0x4846, 0x484b):
            with self.subTest(mid=hex(mid)):
                packets = self.f.a.handle_request(mid, self.query_raw(mid))
                sync, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x4859]
                self.assertEqual(struct.unpack_from('>i', sync, 12)[0], 1)
                if mid == 0x4846:
                    page, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x484f]
                    self.assertGreater(struct.unpack_from('>iii', page, 12)[2], 0)
                else:
                    self.assertIn(wire.mine_list_empty(), packets)
                self.assertEqual(self.f.store.state, before)
                self.assertEqual(self.f.path.read_bytes(), saved)

    def test_stale_offer_query_returns_existing_empty_page_without_cached_tracking(self):
        self.f.start()
        self.make_stale()
        self.assert_rejected_without_changes(
            0x4846, self.query_raw(0x4846), [wire.reward_list(0, 0, [])])

    def test_stale_mine_query_returns_existing_empty_page_without_cached_tracking(self):
        self.f.start()
        self.make_stale()
        self.assert_rejected_without_changes(
            0x484b, self.query_raw(0x484b), [wire.reward_list(0, 0, [])])

    def test_query_save_read_errors_propagate(self):
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        for mid in (0x4846, 0x484b):
            with self.subTest(mid=hex(mid)):
                with patch.object(self.f.store, 'assert_current_save',
                                  side_effect=OSError('暗杀存档读取失败')):
                    with self.assertRaisesRegex(OSError, '暗杀存档读取失败'):
                        self.f.a.handle_request(mid, self.query_raw(mid))
                self.assertEqual(self.f.store.state, before)
                self.assertEqual(self.f.path.read_bytes(), saved)

    def test_stale_identity_close_cleans_encounter_without_publishing_terminal_state(self):
        self.f.host.assassination = self.f.a
        self.f.start()
        serial = self.f.a.state['active']['serial']
        owner = self.make_stale()
        stale_before = deepcopy(self.f.store.state)
        owner_before = deepcopy(owner.state)
        saved = self.f.path.read_bytes()
        terminal = {int.from_bytes(packet[4:8], 'big') for packet in (
            wire.fight_finish(serial, 0), wire.removed(serial, 0),
            wire.accepted_sync([]), wire.target_positions([]))}
        with patch.object(self.f.host.predicates, 'revoke',
                          wraps=self.f.host.predicates.revoke) as revoke:
            packets = self.f.host.close()
        self.assertFalse(any(int.from_bytes(packet[4:8], 'big') in terminal for packet in packets))
        self.assertIsNone(self.f.a.pending)
        self.assertIsNone(self.f.a.plan)
        self.assertFalse(self.f.a.combat.entries)
        self.assertFalse(self.f.a.combat.visible)
        self.assertTrue(self.f.a.state['active'])
        revoke.assert_called_once_with()
        self.assertFalse(any(event == 'identity_assassination_finished' for event, _ in self.f.events))
        self.assertEqual(self.f.store.state, stale_before)
        self.assertEqual(owner.state, owner_before)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_current_owner_identity_close_commits_context_lost(self):
        self.f.host.assassination = self.f.a
        self.f.start()
        self.f.host.close()
        self.assertFalse(self.f.a.state['active'])
        self.assertIsNone(self.f.a.plan)
        self.assertFalse(self.f.a.combat.entries)
        self.assertTrue(any(event == 'identity_assassination_finished'
                            for event, _ in self.f.events))
        self.assertFalse(self.load_store().state.identity['activities']['assassination']['active'])

    def test_identity_close_propagates_oserror_and_current_owner_purchase_error(self):
        self.f.host.assassination = self.f.a
        self.f.start()
        for error in (OSError('存档读取失败'), PurchaseError('其他业务错误')):
            with self.subTest(error=type(error).__name__):
                with patch.object(self.f.a, '_commit', side_effect=error):
                    with self.assertRaises(type(error)) as caught:
                        self.f.host.close()
                self.assertIs(caught.exception, error)


if __name__ == '__main__':
    unittest.main()
