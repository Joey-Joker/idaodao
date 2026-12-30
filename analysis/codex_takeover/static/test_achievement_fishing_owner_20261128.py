"""临时角色档：钓鱼重放、查询和取消必须遵守当前 Store 归属。"""
from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from native_items import EquipmentItem
from native_purchase_store import PurchaseError, PurchaseStore
from static.identity import test_native_identity_fishing as fixture


class FishingOwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.NativeFishingTests.setUpClass()

    def setUp(self):
        self.case = fixture.NativeFishingTests(methodName='runTest')
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.store = self.case.mall.store
        draft = deepcopy(self.store.state)
        draft.equipped.append(EquipmentItem(
            4024010, 501, 6, 0, container=7, use_count=7))
        self.store._commit(draft)

    def load_store(self):
        return PurchaseStore(
            self.case.path, fixture.ACTOR, self.case.policies,
            wall_clock=lambda: self.case.now, mono_clock=lambda: 100)

    def make_stale(self):
        current = self.load_store()
        self.assertEqual(current.state, self.store.state)
        draft = deepcopy(current.state)
        draft.wallets['silver'] = 1
        current._commit(draft)
        self.assertNotEqual(current.persisted_sha256, self.store.persisted_sha256)
        return current

    def assert_unchanged(self, before, digest, saved):
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.persisted_sha256, digest)
        self.assertEqual(self.case.path.read_bytes(), saved)

    def reject_stale(self, mid, raw, reply_mid):
        current = self.make_stale()
        before = deepcopy(self.store.state)
        digest = self.store.persisted_sha256
        saved = self.case.path.read_bytes()
        packets = self.case.identity.fishing.handle_request(mid, raw)
        if reply_mid is None:
            self.assertEqual(packets, [])
        else:
            self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets], [reply_mid])
            if mid != 0x172:
                self.assertLess(int.from_bytes(packets[0][12:16], 'big', signed=True), 0)
        self.assertTrue(any(args[0] == 'identity_fishing_rejected'
                            and '其他会话更新' in fields['reason']
                            for args, fields in self.case.events))
        self.assert_unchanged(before, digest, saved)
        self.assertEqual(self.load_store().state, current.state)

    def test_success_replay_preserves_reward_cost_bait_and_achievements(self):
        _, raw = self.case.pulling()
        packets = self.case.identity.fishing.handle_request(0x6403, raw)
        self.assertIn(0x640d, [int.from_bytes(p[4:8], 'big') for p in packets])
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        digest = self.store.persisted_sha256
        self.assertEqual(before.identity['activities']['fishing']['completed'], 1)
        self.assertEqual(sum(item.count for item in before.items), 1)
        self.assertEqual(next(item.use_count for item in before.equipped
                              if item.guid == 501), 6)
        weight = before.identity['activities']['fishing']['total_weight']
        self.assertEqual(before.achievements['counters']['1668'], weight)
        for cold in (False, True):
            with self.subTest(cold=cold):
                if cold:
                    self.store = self.case.mall.store = self.load_store()
                replay = self.case.identity.fishing.handle_request(0x6403, raw)
                self.assertEqual(next(p for p in replay if p[4:8] == bytes.fromhex('00006404'))[12:16], bytes(4))
                self.assertIn(0x640d, [int.from_bytes(p[4:8], 'big') for p in replay])
                self.assert_unchanged(before, digest, saved)

    def test_stale_success_replay_returns_failure_without_cached_reward(self):
        _, raw = self.case.pulling()
        self.case.identity.fishing.handle_request(0x6403, raw)
        self.reject_stale(0x6403, raw, 0x6404)

    def test_stale_cast_replay_returns_cast_failure(self):
        raw, _ = self.case.cast(28001)
        self.reject_stale(0x172, raw, 0x17d)

    def test_current_cancel_and_replay_do_not_spend_or_award(self):
        self.case.cast(28001)
        before = deepcopy(self.store.state)
        raw = fixture.request(0x6405, bytes(4), 28002)
        packets = self.case.identity.fishing.handle_request(0x6405, raw)
        self.assertEqual(packets[0][12:], bytes(4))
        self.assertEqual(self.store.state.identity['activities']['fishing']['session']['phase'], 'cancelled')
        self.assertEqual(self.store.state.identity['vitality'], before.identity['vitality'])
        self.assertEqual(self.store.state.equipped, before.equipped)
        self.assertEqual(self.store.state.items, before.items)
        self.assertEqual(self.store.state.achievements, before.achievements)
        after = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        digest = self.store.persisted_sha256
        for cold in (False, True):
            with self.subTest(cold=cold):
                if cold:
                    self.store = self.case.mall.store = self.load_store()
                replay = self.case.identity.fishing.handle_request(0x6405, raw)
                self.assertEqual(replay[0][12:], bytes(4))
                self.assert_unchanged(after, digest, saved)

    def test_stale_cancel_replay_returns_failure(self):
        self.case.cast(28001)
        raw = fixture.request(0x6405, bytes(4), 28002)
        self.case.identity.fishing.handle_request(0x6405, raw)
        self.reject_stale(0x6405, raw, 0x6406)

    def test_stale_active_cancel_returns_failure(self):
        self.case.cast(28001)
        self.reject_stale(0x6405, fixture.request(0x6405, bytes(4), 28002), 0x6406)

    def test_current_group_query_needs_no_new_receipt(self):
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        digest = self.store.persisted_sha256
        for map_id in (10011, 0):
            with self.subTest(map_id=map_id):
                packets = self.case.identity.fishing.handle_request(
                    0x641b, fixture.request(0x641b, struct.pack('>i', map_id), 28003))
                self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets], [0x641c])
                self.assert_unchanged(before, digest, saved)

    def test_stale_cached_group_query_returns_no_success(self):
        self.reject_stale(0x641b, fixture.request(0x641b, struct.pack('>i', 10011), 28003), None)

    def test_stale_unconfigured_group_query_returns_no_success(self):
        self.assertNotIn(0, self.case.identity.fishing.runtime.g.map_ids())
        self.reject_stale(0x641b, fixture.request(0x641b, bytes(4), 28003), None)

    def test_stale_bite_poll_keeps_round_and_save_unchanged(self):
        self.case.cast(28001)
        self.case.now = self.case.identity.fishing.state['session']['bite_at']
        self.make_stale()
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        digest = self.store.persisted_sha256
        with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
            self.case.identity.fishing.poll_replies()
        self.assert_unchanged(before, digest, saved)

    def test_current_close_persists_cancellation(self):
        self.case.cast(28001)
        saved = self.case.path.read_bytes()
        self.case.identity.fishing.close()
        self.assertEqual(self.store.state.identity['activities']['fishing']['session']['phase'], 'cancelled')
        self.assertNotEqual(self.case.path.read_bytes(), saved)
        self.assertEqual(self.load_store().state, self.store.state)

    def test_stale_close_finishes_local_cancel_and_remaining_cleanup(self):
        self.case.cast(28001)
        current = self.make_stale()
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        digest = self.store.persisted_sha256
        with (patch.object(self.case.identity.atlas, 'close') as atlas_close,
              patch.object(self.case.identity.music, 'close') as music_close):
            self.case.identity.close()
        self.assertEqual(self.store.state.identity['activities']['fishing']['session']['phase'], 'cancelled')
        atlas_close.assert_called_once_with()
        music_close.assert_called_once_with()
        local_after = deepcopy(self.store.state)
        local_after.identity['activities']['fishing'] = before.identity['activities']['fishing']
        self.assertEqual(local_after, before)
        self.assertEqual(self.store.persisted_sha256, digest)
        self.assertEqual(self.case.path.read_bytes(), saved)
        self.assertEqual(self.load_store().state, current.state)

    def test_close_propagates_save_read_errors(self):
        self.case.cast(28001)
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        digest = self.store.persisted_sha256
        with patch.object(self.store, 'assert_current_save', side_effect=OSError('存档读取失败')):
            with self.assertRaisesRegex(OSError, '存档读取失败'):
                self.case.identity.fishing.close()
        self.assert_unchanged(before, digest, saved)

    def test_close_propagates_non_stale_purchase_errors(self):
        self.case.cast(28001)
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        digest = self.store.persisted_sha256
        with patch.object(self.store, 'assert_current_save',
                          side_effect=PurchaseError('Identity transaction rejected')):
            with self.assertRaisesRegex(PurchaseError, 'Identity transaction rejected'):
                self.case.identity.fishing.close()
        self.assert_unchanged(before, digest, saved)

    def test_group_query_does_not_swallow_save_read_error(self):
        raw = fixture.request(0x641b, struct.pack('>i', 10011), 28003)
        before = deepcopy(self.store.state)
        saved = self.case.path.read_bytes()
        digest = self.store.persisted_sha256
        with patch.object(self.store, 'assert_current_save', side_effect=OSError('存档读取失败')):
            with self.assertRaisesRegex(OSError, '存档读取失败'):
                self.case.identity.fishing.handle_request(0x641b, raw)
        self.assert_unchanged(before, digest, saved)


if __name__ == '__main__':
    unittest.main()
