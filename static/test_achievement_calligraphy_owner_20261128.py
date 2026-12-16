"""墨宝回执和列表只由当前存档会话发布，全部使用临时角色档。"""
from copy import deepcopy
import struct
import unittest
from unittest.mock import patch

from static.identity import test_native_identity_atlas as fixture
from identity_performance_atlas_protocol import decode_snapshot
from native_identity_atlas import Atlas, ERROR
from native_items import build_update
from native_purchase_store import PurchaseError, PurchaseStore


class CalligraphyOwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.NativeAtlasTests.setUpClass()

    def setUp(self):
        self.f = fixture.NativeAtlasTests(methodName='runTest')
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)

    def external_update(self):
        store = self.f.mall.store
        external = PurchaseStore(self.f.path, store.actor, store.policies,
            wall_clock=lambda: 1000, mono_clock=lambda: 100)
        proposed = deepcopy(external.state)
        proposed.wallets['silver'] = proposed.wallets.get('silver', 0) + 1
        external._commit(proposed)
        return external

    def assert_stale_creation_rejected(self, raw):
        f = self.f
        external = self.external_update()
        before = f.path.read_bytes(), deepcopy(f.mall.store.state), deepcopy(external.state)
        with (patch.object(f.mall.store, '_commit', side_effect=AssertionError('旧会话不得提交')),
              patch.object(f.mall, 'snapshot_packets', side_effect=AssertionError('旧会话不得发布快照'))):
            packets = f.adapter.handle_request(0x45c5, raw)
        self.assertEqual(len(packets), 1)
        self.assertEqual(decode_snapshot(packets[0]), dict(atlas_id=254, item_id=0, error=ERROR))
        self.assertEqual((f.path.read_bytes(), f.mall.store.state, external.state), before)

    def test_stale_pending_creation_replay_returns_existing_failure(self):
        raw, _ = self.f.create()
        self.assert_stale_creation_rejected(raw)

    def test_stale_finished_creation_replay_returns_existing_failure(self):
        raw, _ = self.f.create()
        self.f.now = 1032
        self.f.adapter.poll_replies()
        self.assert_stale_creation_rejected(raw)

    def test_stale_collection_replay_keeps_item_failure_callback(self):
        f = self.f
        f.finish()
        book = next(i for i in f.mall.store.state.items if i.template_id == 40102126)
        raw, _ = f.use(book)
        external = self.external_update()
        before = f.path.read_bytes(), deepcopy(f.mall.store.state), deepcopy(external.state)
        with (patch.object(f.mall.store, '_commit', side_effect=AssertionError('旧回执不得提交')),
              patch.object(f.mall, 'snapshot_packets', side_effect=AssertionError('旧回执不得发布快照')),
              patch.object(f.mall, 'money', side_effect=AssertionError('旧回执不得发布钱包'))):
            packets = f.adapter.handle_request(0x3e80, raw)
        self.assertEqual(len(packets), 1)
        self.assertEqual(int.from_bytes(packets[0][4:8], 'big'), 0x3e81)
        self.assertEqual(struct.unpack_from('>BiIi', packets[0], 12),
                         (3, ERROR, book.template_id, 77))
        self.assertEqual((f.path.read_bytes(), f.mall.store.state, external.state), before)

    def test_stale_collection_list_returns_failure_without_cached_times(self):
        f = self.f
        f.finish()
        book = next(i for i in f.mall.store.state.items if i.template_id == 40102126)
        f.use(book)
        external = self.external_update()
        before = f.path.read_bytes(), deepcopy(f.mall.store.state), deepcopy(external.state)
        raw = fixture.fixtures.request(0x45c7, bytes(4), 700)
        with patch.object(f.mall.store, '_commit', side_effect=AssertionError('列表不得提交')):
            packets = f.adapter.handle_request(0x45c7, raw)
        self.assertEqual(len(packets), 1)
        self.assertEqual(decode_snapshot(packets[0]), dict(error=ERROR, times=[0] * 1000))
        self.assertEqual((f.path.read_bytes(), f.mall.store.state, external.state), before)

    def test_stale_initial_collection_list_is_rejected_without_write(self):
        f = self.f
        external = self.external_update()
        before = f.path.read_bytes(), deepcopy(f.mall.store.state), deepcopy(external.state)
        with patch.object(f.mall.store, '_commit', side_effect=AssertionError('初始列表不得提交')):
            with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                f.adapter.initial()
        self.assertEqual((f.path.read_bytes(), f.mall.store.state, external.state), before)

    def test_current_owner_replays_creation_and_collection_after_reload_without_write(self):
        f = self.f
        raw, _ = f.create()
        before = f.path.read_bytes(), deepcopy(f.mall.store.state)
        with patch.object(f.mall.store, '_commit', side_effect=AssertionError('创作重放不得提交')):
            self.assertTrue(f.adapter.handle_request(0x45c5, raw))
        self.assertEqual((f.path.read_bytes(), f.mall.store.state), before)
        f.now = 1032
        f.adapter.poll_replies()
        before = f.path.read_bytes(), deepcopy(f.mall.store.state)
        with patch.object(f.mall.store, '_commit', side_effect=AssertionError('完成重放不得提交')):
            packets = f.adapter.handle_request(0x45c5, raw)
        result = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x45c6)
        self.assertEqual(decode_snapshot(result), dict(atlas_id=254, item_id=40102126, error=0))
        self.assertEqual((f.path.read_bytes(), f.mall.store.state), before)
        book = next(i for i in f.mall.store.state.items if i.template_id == 40102126)
        used, _ = f.use(book)
        for reloaded in (False, True):
            with self.subTest(reloaded=reloaded):
                if reloaded:
                    f.mall.store = PurchaseStore(f.path, f.mall.actor, f.policies,
                        wall_clock=lambda: 1000, mono_clock=lambda: 100)
                    f.mall.snapshot = lambda: build_update(f.mall.store.state.items)
                    f.adapter = Atlas(f.identity, f.adapter.provider)
                before = f.path.read_bytes(), deepcopy(f.mall.store.state)
                with patch.object(f.mall.store, '_commit', side_effect=AssertionError('收藏重放不得重复奖励')):
                    packets = f.adapter.handle_request(0x3e80, used)
                    self.assertIn(0x45c9, [int.from_bytes(p[4:8], 'big') for p in packets])
                    listed = f.adapter.handle_request(0x45c7, fixture.fixtures.request(0x45c7, bytes(4), 701))
                    self.assertEqual(decode_snapshot(listed[0])['times'][253], 1032)
                    self.assertEqual(decode_snapshot(f.adapter.initial()[0])['times'][253], 1032)
                self.assertEqual((f.path.read_bytes(), f.mall.store.state), before)

    def test_save_read_io_errors_are_not_swallowed_by_protocol_handlers(self):
        f = self.f
        created = fixture.fixtures.request(0x45c5, struct.pack('>I', 254), 1)
        f.finish()
        book = next(i for i in f.mall.store.state.items if i.template_id == 40102126)
        used, _ = f.use(book)
        listed = fixture.fixtures.request(0x45c7, bytes(4), 702)
        before = f.path.read_bytes(), deepcopy(f.mall.store.state)
        for mid, raw in ((0x45c5, created), (0x3e80, used), (0x45c7, listed)):
            with self.subTest(mid=mid):
                with patch('native_purchase_store.read_purchase_save', side_effect=OSError('calligraphy read unavailable')):
                    with self.assertRaisesRegex(OSError, 'calligraphy read unavailable'):
                        f.adapter.handle_request(mid, raw)
        with patch('native_purchase_store.read_purchase_save', side_effect=OSError('calligraphy initial unavailable')):
            with self.assertRaisesRegex(OSError, 'calligraphy initial unavailable'):
                f.adapter.initial()
        self.assertEqual((f.path.read_bytes(), f.mall.store.state), before)


if __name__ == '__main__':
    unittest.main()
