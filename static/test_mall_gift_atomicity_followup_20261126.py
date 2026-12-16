"""固定五物品礼包的有界只读生产验证；角色写入限系统临时目录。"""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import ctypes
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gift_catalog import load_catalog
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer, PurchaseStore
import native_purchase_store as saves
from role_appearance_store import store_path
from static.test_native_gifts import ACTOR, request, op
from static.test_mall_gift_receipt_freshness_20261126 import temp_writes_only

SOURCE, CALLBACK = 1001653, 851
OBSERVATIONS = {}
INPUTS = (
    'gift_generic_rules.py', 'gift_simple_rules.py', 'gift_weighted_rules.py',
    'gift_decoded_cached_rules.py', 'native_gifts.py', 'gift_catalog.py',
    'gift_cached_random_rules.py', 'native_mall.py', 'native_purchase_store.py',
    'native_inventory_store.py', 'native_item_lifetime.py',
    'static/test_native_gifts.py', 'static/test_simple_gift_rewards.py',
    'static/test_mall_gift_receipt_freshness_20261126.py',
    'static/gifts/fixed_gift_catalog.json', 'static/gifts/item_gift_rows.json',
    'static/feature_resources/runtime_20261030_150404/items.jsonl',
    'static/mall/item_catalog.json', 'static/mall/original_resource_audit_20261111.json',
)


def hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in INPUTS}


class GiftAtomicityFollowupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.gifts = load_catalog()
        cls.rule = cls.gifts['items'][str(SOURCE)]
        assert cls.rule['mode'] == 'native_simple_rewards'
        assert [(g['template_id'], g['count']) for g in cls.rule['grants']] == [
            (1801211, 20), (1801210, 2), (180960, 2), (1083911, 120), (150021, 24)]
        assert cls.rule['batch_max'] == 1

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='gift_atomicity_followup_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.now = time.time()
        self.events = []
        self.open()
        self.store._commit(deepcopy(self.store.state))
        self.raw = request(tick=851, batch=1)[:-4] + struct.pack('>i', CALLBACK)

    def open(self):
        effect = SimpleNamespace(powers={0: (100, 280), 1: (100, 500)}, ready_at={}, clock=lambda: 100.)
        owner = SimpleNamespace(actor=ACTOR,
            save_path=Path(str(store_path(self.root, ACTOR)).replace('.mall.json', '.json')),
            bag=SimpleNamespace(items={(2, 7): NormalItem(SOURCE, 5, 2, 7, flags=1)}, effect_handler=effect),
            transfers=SimpleNamespace(stack_limits={}))
        factory = lambda *a, **kw: PurchaseStore(*a, **kw, wall_clock=lambda: self.now)
        with patch('native_mall.PurchaseStore', side_effect=factory):
            self.mall = Mall(owner, 'gift-atomicity-followup', lambda *a, **kw: None, catalog=self.catalog)
        self.store = self.mall.store
        self.store.wall_clock = lambda: self.now
        self.store.mono_clock = lambda: 100.
        self.handler = Gifts(self.mall, dict(actor_id=ACTOR, career=5, level=200),
            'gift-atomicity-followup', lambda kind, **kw: self.events.append((kind, kw)),
            catalog=self.gifts, clock=lambda: 100.)

    def files(self):
        return {str(p.relative_to(self.root)): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}

    def live(self):
        return deepcopy(self.store.state), deepcopy(self.mall.items.bag.items), self.store.persisted_sha256

    def send(self):
        return self.handler.handle_request(0x3e80, self.raw)

    def assert_result(self, packets, error):
        response, = [p for p in packets if op(p) == 0x3e81]
        self.assertEqual(struct.unpack_from('>BiIi', response, 12), (3, error, SOURCE, CALLBACK))
        if error:
            self.assertEqual([op(p) for p in packets], [0x3e81])

    def assert_complete(self, peer=False):
        counts = {}
        for item in self.store.state.items:
            counts[item.template_id] = counts.get(item.template_id, 0) + item.count
        expected = {SOURCE: 1, **{g['template_id']: g['count'] for g in self.rule['grants']}}
        if peer:
            expected[1001305] = 1
        self.assertEqual(counts, expected)
        self.assertTrue(all(i.flags == 1 for i in self.store.state.items))
        self.assertEqual(self.store.state.wallets['langwen_smelt_points'], 300)
        self.assertEqual(self.store.state.wallets['bound_silver'], 35000000)
        self.assertEqual(len(self.store.state.receipts), 1)
        self.assertEqual(self.mall.items.bag.items,
                         {(i.container, i.position): i for i in self.store.state.items})

    def peer_commit(self):
        peer = PurchaseStore(self.store.path, ACTOR, self.catalog.policies)
        draft = deepcopy(peer.state)
        draft.wallets['bound_points'] += 13
        peer._deliver(draft, Offer('gift.followup.peer', 1001305, 1, 'points', 0, 1), 1)
        peer._commit(draft)

    def stage_pending(self):
        fixture = ROOT / 'static/test_mall_gift_receipt_freshness_20261126.py'
        subprocess.run([sys.executable, '-B', str(fixture), '--stage-pending', str(self.store.path)],
                       check=True, capture_output=True, text=True, timeout=40)
        self.assertTrue((self.root / saves._FAMILY_JOURNAL).is_file())

    def test_second_real_reward_full_bag_discards_all_staged_items_and_wallets(self):
        draft = deepcopy(self.store.state)
        draft.items.extend(NormalItem(2002018, 100 + slot, 9999, slot)
                           for slot in range(32) if slot not in (0, 7))
        self.store._commit(draft)
        self.mall._restore()
        before = self.live(), self.files()
        completed = []
        deliver = self.store._deliver

        def observe(proposed, offer, quantity, **kw):
            result = deliver(proposed, offer, quantity, **kw)
            completed.append((offer.template_id, proposed.wallets['bound_silver'],
                              proposed.wallets['langwen_smelt_points']))
            return result

        with patch.object(self.store, '_deliver', side_effect=observe) as delivery:
            self.assert_result(self.send(), -120008)
        self.assertEqual(delivery.call_count, 2)
        self.assertEqual(completed, [(1801211, 35000000, 300)])
        self.assertEqual((self.live(), self.files()), before)
        self.assertEqual(self.events[-1][1]['reason'], 'Bag is full')
        self.open()
        self.assertEqual(sorted(self.store.state.items, key=lambda i: i.guid),
                         sorted(before[0][0].items, key=lambda i: i.guid))
        self.assertFalse(self.store.state.receipts)
        self.assertFalse(self.store.state.gift_ready_at)
        OBSERVATIONS[self._testMethodName] = dict(deliver_attempts=2, completed_staged_rewards=completed,
            native_result=-120008, unchanged='state/live_bag/guid/wallets/receipt/cooldown/files', cold_source_retained=True)

    def test_second_delivery_internal_exception_exposes_error_without_partial_state(self):
        before = self.live(), self.files()
        deliver = self.store._deliver
        completed = []

        def fail_second(proposed, offer, quantity, **kw):
            if completed:
                raise ValueError('injected second reward encoder contract failure')
            result = deliver(proposed, offer, quantity, **kw)
            completed.append(offer.template_id)
            return result

        with patch.object(self.store, '_deliver', side_effect=fail_second):
            with self.assertRaisesRegex(ValueError, 'injected second reward'):
                self.send()
        self.assertEqual(completed, [1801211])
        self.assertEqual((self.live(), self.files()), before)
        OBSERVATIONS[self._testMethodName] = dict(fault_injected=True, exposed='ValueError', completed_staged_rewards=completed,
            state_and_files_unchanged=True)

    def test_real_windows_replace_denial_does_not_publish_staged_bundle(self):
        self.assertEqual(os.name, 'nt', '此实际文件共享冲突用例要求Windows')
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
                                      ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
        kernel.CreateFileW.restype = ctypes.c_void_p
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel.CloseHandle.restype = ctypes.c_int
        before = self.live(), self.files()
        # 允许原读写，拒绝DELETE共享，使真实os.replace失败。
        handle = kernel.CreateFileW(str(self.store.path), 0x80000000, 0x1 | 0x2, None, 3, 0x80, None)
        self.assertNotEqual(handle, ctypes.c_void_p(-1).value)
        try:
            with patch.object(self.store, '_deliver', wraps=self.store._deliver) as delivery:
                self.assert_result(self.send(), -120008)
            self.assertEqual(delivery.call_count, 5)
            rejection, = [fields for kind, fields in self.events if kind == 'gift_use_rejected']
            self.assertIn('[WinError 5]', rejection['reason'])
        finally:
            self.assertTrue(kernel.CloseHandle(handle))
        self.assertEqual((self.live(), self.files()), before)
        self.assertFalse(any(kind == 'gift_opened' for kind, _ in self.events))
        self.assert_result(self.send(), 0)
        self.assert_complete()
        OBSERVATIONS[self._testMethodName] = dict(fault_injected=False, actual_error_reason=rejection['reason'],
            staged_item_lines=5, state_and_files_unchanged_after_failure=True,
            current_contract='仅3E81/-120008失败ACK；释放文件句柄后同请求成功')

    def test_success_hot_and_cold_exact_replay_never_redeliver(self):
        self.assert_result(self.send(), 0)
        self.assert_complete()
        self.assertEqual(self.store.state.gift_ready_at, {SOURCE: 100.2})
        for cold in (False, True):
            if cold:
                self.open()
            before = self.live(), self.files()
            with patch.object(self.store, '_deliver', side_effect=AssertionError('replay cannot deliver')):
                for packets in (self.send(), self.handler.replay_request(self.raw)):
                    self.assert_result(packets, 0)
                    self.assertTrue(all(p in packets for p in self.mall.snapshot_packets()))
                    self.assertIn(self.mall.money(), packets)
            self.assertEqual((self.live(), self.files()), before)
            self.assert_complete()
        OBSERVATIONS[self._testMethodName] = dict(item_lines=5, wallet_totals={'bound_silver': 35000000,
            'langwen_smelt_points': 300}, replay_entries=2, hot_and_cold=True, no_second_delivery=True)

    def test_peer_commit_during_staging_rejects_new_use_without_overwriting_peer(self):
        before = self.live()
        deliver = self.store._deliver
        staged = []

        def commit_peer_after_first(proposed, offer, quantity, **kw):
            result = deliver(proposed, offer, quantity, **kw)
            if not staged:
                self.peer_commit()
            staged.append(offer.template_id)
            return result

        with patch.object(self.store, '_deliver', side_effect=commit_peer_after_first):
            self.assert_result(self.send(), -120008)
        self.assertEqual(len(staged), 5)
        self.assertEqual(self.live(), before)
        peer_bytes = self.files()
        self.open()
        self.assertEqual(self.store.state.wallets['bound_points'], 1000013)
        self.assertFalse(self.store.state.receipts)
        self.assertEqual(self.files(), peer_bytes)
        self.assert_result(self.send(), 0)
        self.assert_complete(peer=True)
        OBSERVATIONS[self._testMethodName] = dict(peer_commit_at='first real reward staged', staged_item_lines=5,
            native_result=-120008, no_old_snapshot=True, external_progress_preserved=True, cold_retry_success=True)

    def test_peer_commit_rejects_both_committed_receipt_entries(self):
        self.assert_result(self.send(), 0)
        self.peer_commit()
        before = self.live(), self.files()
        for packets in (self.send(), self.handler.replay_request(self.raw)):
            self.assert_result(packets, -120008)
        self.assertEqual((self.live(), self.files()), before)
        self.open()
        self.assert_result(self.handler.replay_request(self.raw), 0)
        self.assert_complete(peer=True)
        self.assertEqual(self.store.state.wallets['bound_points'], 1000013)
        OBSERVATIONS[self._testMethodName] = dict(replay_entries=2, native_result=-120008,
            no_old_snapshot=True, cold_replay_preserves_external_progress=True)

    def test_pending_recovery_blocks_old_new_use_and_old_committed_receipt(self):
        results = []
        initial_root = self.root
        for already_used in (False, True):
            with self.subTest(already_used=already_used):
                self.root = initial_root / str(already_used)
                self.root.mkdir()
                self.open()
                self.store._commit(deepcopy(self.store.state))
                if already_used:
                    self.assert_result(self.send(), 0)
                peer_points = self.store.state.wallets['bound_points']
                self.stage_pending()
                before = self.live()
                self.assert_result(self.send(), -120008)
                if already_used:
                    self.assert_result(self.handler.replay_request(self.raw), -120008)
                self.assertEqual(self.live(), before)
                self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
                recovered = self.files()
                self.open()
                self.assertEqual(self.store.state.wallets['bound_points'], peer_points + 13)
                self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 1001305), 1)
                if already_used:
                    self.assert_result(self.handler.replay_request(self.raw), 0)
                    self.assertEqual(self.files(), recovered)
                    self.assert_complete(peer=True)
                else:
                    self.assertFalse(self.store.state.receipts)
                    self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == SOURCE), 2)
                results.append(dict(already_used=already_used, recovered_before_rejection=True,
                                    stale_live_state_unchanged=True))
        OBSERVATIONS[self._testMethodName] = results

    def test_postcommit_reply_encoding_exception_keeps_complete_bundle_and_retry_recovers(self):
        with patch.object(self.mall, 'snapshot_packets', side_effect=ValueError('injected response encoding failure')):
            with self.assertRaisesRegex(ValueError, 'injected response encoding'):
                self.send()
        self.assert_complete()
        committed = self.live(), self.files()
        with patch.object(self.store, '_deliver', side_effect=AssertionError('committed retry cannot deliver')):
            self.assert_result(self.send(), 0)
        self.assertEqual((self.live(), self.files()), committed)
        self.open()
        self.assert_result(self.handler.replay_request(self.raw), 0)
        self.assert_complete()
        OBSERVATIONS[self._testMethodName] = dict(fault_injected=True, exposed='ValueError',
            at='commit后、库存回包编码时', complete_bundle_durable=True, exact_retry_no_redelivery=True,
            boundary='当前Gifts契约提交先于成功回包；本例不是交付中途的部分奖励发布')


if __name__ == '__main__':
    sys.addaudithook(temp_writes_only)
    initial = hashes()
    names = sys.argv[1:]
    suite = (unittest.defaultTestLoader.loadTestsFromNames(names, module=sys.modules[__name__])
             if names else unittest.defaultTestLoader.loadTestsFromTestCase(GiftAtomicityFollowupTests))
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite)
    final = hashes()
    print('FOLLOWUP_RESULT=' + json.dumps(dict(tests_run=result.testsRun,
        failures=len(result.failures), errors=len(result.errors), skipped=len(result.skipped), selected_tests=names,
        input_sha256_before=initial, input_sha256_after=final, inputs_unchanged=initial == final,
        observations=OBSERVATIONS), ensure_ascii=False))
    sys.exit(0 if result.wasSuccessful() and initial == final else 1)
