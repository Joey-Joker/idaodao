"""图鉴成就容量回归；仅使用临时角色档，不修改生产代码。

旧档若已含4096条回执和atlas.pending，当前完成、取消和登录初始化均不能
追加终态回执；专项保留全部旧回执确认此限制，不以删除或截断回执恢复。
"""
import copy
import hashlib
import struct
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static' / 'identity'))
import test_native_identity_atlas as atlas_fixture
from test_native_identity import request, ACTOR
from native_identity_atlas import Atlas
from native_items import NormalItem, build_update
from native_purchase_store import PurchaseError, PurchaseStore
from native_achievements import initial_packets, handle_completion
from achievement_catalog import catalog
from achievement_progress import Conditions
from identity_state import MAX_HISTORY
from identity_performance_atlas import atlas
from identity_performance_atlas_protocol import decode_snapshot


def initial_values(packets):
    values = {}
    for packet in packets:
        mid = int.from_bytes(packet[4:8], 'big')
        if mid == 0x1D6B:
            completed_count = struct.unpack_from('>I', packet, 20)[0]
            offset = 24 + completed_count * 8
            level_count = struct.unpack_from('>i', packet, offset)[0]
            offset += 4 + level_count * 12
            count = struct.unpack_from('>I', packet, offset)[0]
            offset += 4
        elif mid == 0x1D6C:
            offset, count = 12, 1
        else:
            continue
        for _ in range(count):
            rid, wide = struct.unpack_from('>Ii', packet, offset)
            offset += 8
            values[rid] = struct.unpack_from('>Q' if wide else '>I', packet, offset)[0]
            offset += 8 if wide else 4
        if offset != len(packet):
            raise AssertionError('成就初始化包未被完整解码')
    return values


class AtlasAchievementReadonlyAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        atlas_fixture.NativeAtlasTests.setUpClass()

    def setUp(self):
        self.f = atlas_fixture.NativeAtlasTests('test_real_wire_32s_cost_book_recipe_proficiency_and_reload')
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()

    def count(self, rid, state=None):
        return Conditions(state or self.f.mall.store.state, self.f.c.role).value(
            catalog()['requirements'][str(rid)])

    def fill_receipts(self, count):
        draft = copy.deepcopy(self.f.mall.store.state)
        # 最小合法回执仅用于容量边界；不把夹具当作实际图鉴成功。
        original = dict(operation='capacity_fixture', command={}, response=[])
        for index in range(len(draft.identity['history']), count):
            key = 'id_' + hashlib.sha256(('atlas-capacity-fixture-' + str(index)).encode()).hexdigest()
            draft.identity['history'][key] = copy.deepcopy(original)
        self.f.mall.store._commit(draft)
        self.assertEqual(len(self.f.identity.state['history']), count)

    def claim(self, aid):
        return handle_completion(self.f.mall, self.f.c.role, lambda *a, **k: None,
            0x1D6D, request(0x1D6D, struct.pack('>I', aid), flow=9000 + aid))

    def reload_adapter(self):
        cold = PurchaseStore(self.f.path, ACTOR, self.f.policies,
            wall_clock=lambda: self.f.now, mono_clock=lambda: 100)
        self.f.mall.store = cold
        self.f.mall.snapshot = lambda: build_update(cold.state.items)
        self.f.adapter = Atlas(self.f.identity, self.f.adapter.provider)
        return cold

    def assert_last_receipt_reserved(self):
        before = copy.deepcopy(self.f.mall.store.state)
        saved = self.f.path.read_bytes()
        plan = self.f.identity._plan(copy.deepcopy(self.f.identity.state))
        with self.assertRaisesRegex(PurchaseError, 'Identity receipts full'):
            self.f.identity.tx.commit('capacity_probe', {}, b'atlas-reservation-probe',
                plan, self.f.now)
        self.assertEqual(self.f.mall.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def create_result(self, packets):
        return decode_snapshot(next(packet for packet in packets
            if int.from_bytes(packet[4:8], 'big') == 0x45C6))

    def test_repeat_creation_counts_distinct_successes_and_start_replay_once(self):
        first, _ = self.f.create(flow=10)
        self.f.now += 32
        self.f.adapter.poll_replies()
        self.assertEqual(self.count(21081), 1)
        saved = self.f.path.read_bytes()
        self.f.adapter.handle_request(0x45C5, first)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.f.create(flow=11)
        self.f.now += 32
        self.f.adapter.poll_replies()
        self.assertEqual(self.count(21081), 2)
        self.assertEqual(self.count(816), 0)
        self.assertEqual(len(self.f.adapter.state['recipes']), 1)
        cold = PurchaseStore(self.f.path, ACTOR, self.f.policies)
        self.assertEqual(self.count(21081, cold.state), 2)

    def test_collection_unique_old_generic_ledger_missing_initial_and_claim_agree(self):
        self.f.finish()
        draft = copy.deepcopy(self.f.mall.store.state)
        slot = max(item.position for item in draft.items) + 1
        row = atlas(153)
        draft.items.append(NormalItem(row['item_id'], 50000, 2, slot, flags=1))
        self.f.mall.store._commit(draft)
        book = next(item for item in self.f.mall.store.state.items if item.guid == 50000)
        raw, _ = self.f.use(book, flow=21)
        self.assertEqual((self.count(816), self.count(817), self.count(11207), self.count(21081)), (1, 1, 1, 1))
        saved = self.f.path.read_bytes()
        self.f.adapter.handle_request(0x3E80, raw)
        self.assertEqual(self.f.path.read_bytes(), saved)
        remaining = next(item for item in self.f.mall.store.state.items if item.guid == 50000)
        rejected = self.f.use(remaining, flow=22)[1]
        self.assertNotEqual(struct.unpack_from('>i', rejected[0], 13)[0], 0)
        self.assertEqual(self.f.path.read_bytes(), saved)
        draft = copy.deepcopy(self.f.mall.store.state)
        draft.achievements = {}
        self.f.mall.store._commit(draft)
        cold = PurchaseStore(self.f.path, ACTOR, self.f.policies)
        values = initial_values(initial_packets(cold.state, self.f.c.role, now=1032))
        for rid in (816, 817, 11207, 21081):
            self.assertEqual(values[rid], 1)
        for aid in (358, 367, 21064):
            result = self.claim(aid)[0]
            self.assertEqual(struct.unpack_from('>IiI', result, 12)[:2], (aid, 0))
            saved = self.f.path.read_bytes()
            self.assertEqual(struct.unpack_from('>i', self.claim(aid)[0], 16)[0], 0)
            self.assertEqual(self.f.path.read_bytes(), saved)
        cold = PurchaseStore(self.f.path, ACTOR, self.f.policies)
        self.assertTrue({'358', '367', '21064'} <= cold.state.achievements['completed'].keys())

    def test_token_window_rollover_does_not_cap_type150_history_projection(self):
        self.f.finish()
        draft = copy.deepcopy(self.f.mall.store.state)
        draft.identity['activities']['atlas']['completed_tokens'] = ['old-token-' + str(i) for i in range(512)]
        self.f.mall.store._commit(draft)
        self.assertEqual(self.count(21081), 1)
        self.f.create(flow=30)
        self.f.now += 32
        self.f.adapter.poll_replies()
        self.assertEqual(len(self.f.adapter.state['completed_tokens']), 512)
        self.assertEqual(self.count(21081), 2)
        cold = PurchaseStore(self.f.path, ACTOR, self.f.policies)
        self.assertEqual(self.count(21081, cold.state), 2)

    def test_capacity_4094_reserves_finish_through_cold_load_replay_and_claim(self):
        self.fill_receipts(MAX_HISTORY - 2)
        history = copy.deepcopy(self.f.identity.state['history'])
        raw, _ = self.f.create(flow=40)
        self.assertEqual(len(self.f.identity.state['history']), MAX_HISTORY - 1)
        self.assertIsNotNone(self.f.adapter.state['pending'])
        self.assert_last_receipt_reserved()
        self.reload_adapter()
        saved = self.f.path.read_bytes()
        self.f.adapter.initial()
        self.f.adapter.handle_request(0x45C5, raw)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertIsNotNone(self.f.adapter.state['pending'])
        self.assert_last_receipt_reserved()
        self.f.now += 32
        result = self.create_result(self.f.adapter.poll_replies())
        self.assertEqual(result, dict(atlas_id=254, item_id=40102126, error=0))
        self.assertEqual(len(self.f.identity.state['history']), MAX_HISTORY)
        self.assertIsNone(self.f.adapter.state['pending'])
        self.assertEqual(self.count(21081), 1)
        self.assertEqual(next(item.count for item in self.f.mall.store.state.items
            if item.template_id == 40103052), 2)
        for key, receipt in history.items():
            self.assertEqual(self.f.identity.state['history'][key], receipt)
        saved = self.f.path.read_bytes()
        self.assertEqual(self.create_result(self.f.adapter.handle_request(0x45C5, raw)), result)
        self.assertEqual(self.f.adapter.poll_replies(), [])
        self.assertEqual(self.f.path.read_bytes(), saved)
        cold = self.reload_adapter()
        self.assertEqual(self.create_result(self.f.adapter.handle_request(0x45C5, raw)), result)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertEqual(self.count(21081, cold.state), 1)
        self.assertEqual(initial_values(initial_packets(cold.state, self.f.c.role, now=self.f.now))[21081], 1)
        self.assertEqual(struct.unpack_from('>i', self.claim(21064)[0], 16)[0], 0)
        saved = self.f.path.read_bytes()
        self.assertEqual(struct.unpack_from('>i', self.claim(21064)[0], 16)[0], 0)
        self.assertEqual(self.f.path.read_bytes(), saved)
        cold = self.reload_adapter()
        self.assertIn('21064', cold.state.achievements['completed'])
        self.assertEqual(self.count(21081, cold.state), 1)

    def test_capacity_4095_rejects_start_without_pending_or_receipt(self):
        self.fill_receipts(MAX_HISTORY - 1)
        before = copy.deepcopy(self.f.mall.store.state)
        saved = self.f.path.read_bytes()
        raw, replies = self.f.create(flow=41)
        self.assertNotEqual(self.create_result(replies)['error'], 0)
        self.assertIsNone(self.f.adapter.state['pending'])
        self.assertEqual(self.f.mall.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertEqual(self.count(21081), 0)
        cold = self.reload_adapter()
        self.assertEqual(cold.state, before)
        self.assertNotEqual(self.create_result(self.f.adapter.handle_request(0x45C5, raw))['error'], 0)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertIsNone(self.f.adapter.state['pending'])
        self.assertEqual(self.f.adapter.close(), [])

    def cancel_at_capacity(self, *, login):
        self.fill_receipts(MAX_HISTORY - 2)
        raw, _ = self.f.create(flow=42)
        history = copy.deepcopy(self.f.identity.state['history'])
        items = copy.deepcopy(self.f.mall.store.state.items)
        self.assertEqual(len(history), MAX_HISTORY - 1)
        self.assert_last_receipt_reserved()
        if login:
            self.reload_adapter()
            self.f.c.scene_ready = False
            replies = self.f.adapter.initial()
            self.f.c.scene_ready = True
        else:
            replies = self.f.adapter.close()
        result = self.create_result(replies)
        self.assertNotEqual(result['error'], 0)
        self.assertIsNone(self.f.adapter.state['pending'])
        self.assertEqual(len(self.f.identity.state['history']), MAX_HISTORY)
        for key, receipt in history.items():
            self.assertEqual(self.f.identity.state['history'][key], receipt)
        self.assertEqual(self.f.mall.store.state.items, items)
        self.assertEqual(self.count(21081), 0)
        saved = self.f.path.read_bytes()
        self.assertEqual(self.create_result(self.f.adapter.handle_request(0x45C5, raw)), result)
        self.assertEqual(self.f.adapter.close(), [])
        cold = self.reload_adapter()
        self.f.adapter.initial()
        self.assertEqual(self.create_result(self.f.adapter.handle_request(0x45C5, raw)), result)
        self.assertEqual(self.count(21081, cold.state), 0)
        self.assertEqual(initial_values(initial_packets(cold.state, self.f.c.role, now=self.f.now)).get(21081, 0), 0)
        self.assertNotEqual(struct.unpack_from('>i', self.claim(21064)[0], 16)[0], 0)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_capacity_4094_reserves_close_cancellation_and_replay(self):
        self.cancel_at_capacity(login=False)

    def test_capacity_4094_reserves_cold_login_cancellation_and_replay(self):
        self.cancel_at_capacity(login=True)

    def test_legacy_full_pending_has_no_nonlossy_terminal_commit(self):
        self.fill_receipts(MAX_HISTORY - 2)
        self.f.create(flow=43)
        # 直接保存合法历史形状，模拟修复前普通事务占用最后一条回执的旧档。
        self.fill_receipts(MAX_HISTORY)
        self.reload_adapter()
        self.assertIsNotNone(self.f.adapter.state['pending'])
        self.assertEqual(len(self.f.identity.state['history']), MAX_HISTORY)
        before = copy.deepcopy(self.f.mall.store.state)
        saved = self.f.path.read_bytes()
        self.f.now += 32
        with self.assertRaisesRegex(ValueError, 'Identity receipts full'):
            self.f.adapter.poll_replies()
        with self.assertRaisesRegex(ValueError, 'Identity receipts full'):
            self.f.adapter.close()
        cold = self.reload_adapter()
        self.assertEqual(cold.state, before)
        self.f.c.scene_ready = False
        with self.assertRaisesRegex(ValueError, 'Identity receipts full'):
            self.f.adapter.initial()
        self.assertEqual(self.f.mall.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertEqual(self.f.identity.state['history'], before.identity['history'])
        self.assertEqual(self.count(21081), 0)

    def test_root_close_stale_pending_cancel_is_readonly_and_cleans_following_adapters(self):
        self.f.create(flow=44)
        root_atlas = self.f.identity.atlas
        self.assertIsNotNone(root_atlas.state['pending'])
        root_atlas.waiting = dict(command=dict(atlas_id=254))
        root_atlas._missing_since = self.f.now

        external = PurchaseStore(self.f.path, ACTOR, self.f.policies,
            wall_clock=lambda: self.f.now, mono_clock=lambda: 100)
        external_state = copy.deepcopy(external.state)
        external_state.wallets['silver'] = external_state.wallets.get('silver', 0) + 1
        external._commit(external_state)
        saved = self.f.path.read_bytes()
        stale_state = copy.deepcopy(self.f.mall.store.state)
        cleanup = []

        with (patch.object(self.f.identity.contracts, 'close',
                           side_effect=lambda: cleanup.append('contracts') or []),
              patch.object(self.f.identity.predicates, 'revoke',
                           side_effect=lambda: cleanup.append('predicates'))):
            replies = self.f.identity.close()

        self.assertNotIn(0x45C6, [int.from_bytes(packet[4:8], 'big') for packet in replies])
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertEqual(self.f.mall.store.state, stale_state)
        self.assertEqual(external.state, external_state)
        self.assertIsNotNone(root_atlas.state['pending'])
        self.assertIsNone(root_atlas.waiting)
        self.assertIsNone(root_atlas._missing_since)
        self.assertEqual(cleanup, ['contracts', 'predicates'])

    def test_close_propagates_oserror_and_nonstale_purchase_error(self):
        self.f.create(flow=45)
        before = copy.deepcopy(self.f.mall.store.state)
        saved = self.f.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('atlas close disk failure')):
            with self.assertRaisesRegex(OSError, 'atlas close disk failure'):
                self.f.identity.atlas.close()
        self.assertEqual(self.f.mall.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertIsNotNone(self.f.identity.atlas.state['pending'])
        self.assertIsNone(self.f.identity.atlas.waiting)
        self.assertIsNone(self.f.identity.atlas._missing_since)

        error = PurchaseError('Identity receipts full; pending settlements reserved')
        with patch.object(self.f.identity.tx, 'commit', side_effect=error):
            with self.assertRaisesRegex(PurchaseError, 'Identity receipts full'):
                self.f.identity.atlas.close()
        self.assertEqual(self.f.mall.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertIsNotNone(self.f.identity.atlas.state['pending'])
        self.assertIsNone(self.f.identity.atlas.waiting)
        self.assertIsNone(self.f.identity.atlas._missing_since)

    def test_failed_completion_and_collection_do_not_publish_achievement_progress(self):
        self.f.create(flow=50)
        self.f.now += 32
        before = self.f.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('atlas audit disk fault')):
            with self.assertRaises(OSError):
                self.f.adapter.poll_replies()
        self.assertEqual(self.count(21081), 0)
        self.assertEqual(self.f.path.read_bytes(), before)
        self.f.adapter.poll_replies()
        self.assertEqual(self.count(21081), 1)
        book = next(item for item in self.f.mall.store.state.items if item.template_id == 40102126)
        before = self.f.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('atlas audit disk fault')):
            with self.assertRaises(OSError):
                self.f.use(book, flow=51)
        self.assertEqual(self.count(816), 0)
        self.assertEqual(self.f.path.read_bytes(), before)
        self.f.use(book, flow=51)
        self.assertEqual(self.count(816), 1)


if __name__ == '__main__':
    unittest.main()
