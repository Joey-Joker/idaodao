"""只用临时档补查拒绝、备份I/O、旧会话及提交后同步边界。"""
from copy import deepcopy
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
REPORT = Path(__file__).with_name('phase12_yanxin_transaction_20261128.json')
TEMP = Path(tempfile.gettempdir()).resolve()
SOURCES = (
    'native_xinfa.py', 'xinfa_protocol.py', 'xinfa_tengxin_protocol.py',
    'cultivation_adapters.py', 'native_cultivation.py', 'cultivation_state.py',
    'native_purchase_store.py', 'native_inventory_store.py', 'gm_core.py',
    'native_mall.py', 'native_mall_catalog.py', 'original_bag_layout.py',
    'static/mall/phase10_yanxin_20261127_test.py',
    'static/test_native_cultivation.py',
)
OBSERVATIONS = {}
WRITES = set()


def check_write(path):
    if isinstance(path, int):
        return
    path = Path(os.fsdecode(path)).resolve()
    if path != REPORT and not path.is_relative_to(TEMP):
        raise AssertionError(f'本次测试越界写入: {path}')
    WRITES.add(str(path))


def audit(event, args):
    if event == 'open':
        path, mode, flags = args
        if (mode and any(c in mode for c in 'wax+')) or flags & (
                os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            check_write(path)
    elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
        check_write(args[0])
    elif event == 'os.rename':
        check_write(args[0])
        check_write(args[1])


if __name__ == '__main__':
    if not sys.dont_write_bytecode:
        raise RuntimeError('使用-B，避免共享源码缓存写入')
    if REPORT.exists():
        raise FileExistsError(f'保留已有结果: {REPORT}')
    sys.addaudithook(audit)

sys.path.insert(0, str(ROOT))
from cultivation_adapters import adapters
from native_cultivation import Cultivation
from native_item_effects import ItemEffects
from native_items import Inventory, NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
import gm_core

ACTOR = 281475032260671
NONCE = 'phase12-yanxin-temporary-owner'
PAIRS = ((151102, 151103), (151202, 151203))


def packet(mid, body, flow):
    return struct.pack('>IIQQI', 28 + len(body), mid, flow, ACTOR, mid) + body


class YanxinTransactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='phase12_yanxin_transaction_')
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'temporary_role.mall.json'
        self.owner = self.open()
        proposed = deepcopy(self.owner.mall.store.state)
        proposed.items = [NormalItem(tid, 700 + 2*i, 2, 2*i, flags=1)
                          for i, (tid, _) in enumerate(PAIRS)]
        proposed.items += [NormalItem(fragment, 701 + 2*i, 200, 2*i+1, flags=1)
                           for i, (_, fragment) in enumerate(PAIRS)]
        proposed.next_guid = max(proposed.next_guid, 704)
        self.owner.mall.store._commit(proposed)
        self.owner.mall._restore()

    def open(self, nonce=NONCE):
        effects = ItemEffects(ACTOR, powers={0: (100, 280), 1: (100, 500)})
        items = SimpleNamespace(actor=ACTOR, save_path=self.path,
                                bag=Inventory([], (), effects),
                                transfers=SimpleNamespace(stack_limits={}))
        mall = Mall(items, nonce, lambda *a, **k: None, catalog=self.catalog)
        events = []
        engine = Cultivation(mall, dict(actor_id=ACTOR, career=5, level=150), nonce,
                             lambda *a, **k: events.append((a, k)), adapters=adapters())
        self.assertTrue(mall.store.path.resolve().is_relative_to(Path(self.temp.name).resolve()))
        return SimpleNamespace(mall=mall, engine=engine, events=events)

    def combine(self, tid, flow):
        return packet(0x457e, struct.pack('>ii', tid, 1), flow)

    def deny(self, tid, flow):
        return packet(0x456c, struct.pack('>Hii', 0, tid, 1), flow)

    def send(self, owner, raw):
        return owner.engine.handle_request(int.from_bytes(raw[4:8], 'big'), raw)

    def snapshot(self, owner):
        store = owner.mall.store
        return (deepcopy(store.state), store.path.read_bytes(), store.persisted_sha256,
                deepcopy(owner.mall.items.bag.items))

    def response(self, replies, raw, error):
        mid = int.from_bytes(raw[4:8], 'big')
        result, = [p for p in replies if int.from_bytes(p[4:8], 'big') == mid+1]
        if mid == 0x456c:
            self.assertEqual(struct.unpack_from('>iHi', result, 12), (error, 0, 0))
        else:
            tid = int.from_bytes(raw[28:32], 'big', signed=True)
            self.assertEqual(struct.unpack_from('>iii', result, 12),
                             (error, tid, 0 if error else 1))

    def unchanged(self, owner, raw, *, error=-120008, replay=False):
        before = self.snapshot(owner)
        with patch.object(owner.mall.store, '_commit', side_effect=AssertionError('unexpected commit')), \
             patch('gm_core.backup_store', side_effect=AssertionError('unexpected backup')), \
             patch.object(owner.engine, 'prepare_profile', side_effect=AssertionError('unexpected profile')), \
             patch.object(owner.engine, 'post_commit', side_effect=AssertionError('unexpected post_commit')):
            if replay:
                with patch.object(owner.engine.adapters['xinfa'], 'quote',
                                  side_effect=AssertionError('replay must not requote')):
                    replies = self.send(owner, raw)
            else:
                replies = self.send(owner, raw)
        self.response(replies, raw, error)
        self.assertEqual(self.snapshot(owner), before)
        return replies

    def stock(self, owner, tid):
        return sum(i.count for i in owner.mall.store.state.items if i.template_id == tid)

    def test_repeated_pending_rejection_before_after_combine_and_cold_owners(self):
        rejected = 0
        for index, (tid, fragment) in enumerate(PAIRS):
            raw = self.deny(tid, 100 + index)
            for _ in range(2):
                self.unchanged(self.owner, raw)
                rejected += 1
            self.response(self.send(self.owner, self.combine(tid, 200 + index)),
                          self.combine(tid, 200 + index), 0)
            self.unchanged(self.owner, raw)
            self.unchanged(self.open(), raw)
            self.unchanged(self.open(NONCE + '-new-session'), raw)
            rejected += 3
            self.assertEqual((self.stock(self.owner, tid), self.stock(self.owner, fragment)), (3, 100))
        self.assertEqual(len(self.owner.mall.store.state.cultivation_history), 2)
        OBSERVATIONS['repeated_pending'] = dict(rejections=rejected,
            successful_adjacent_combinations=2, final_history_entries=2,
            refused_commits=0, consumed_by_rejections=0,
            note='Changed nonce is tested only for rejection, not positive cross-login idempotence')

    def test_stale_owner_rejects_pending_and_prior_receipt_before_reload(self):
        first = self.combine(151102, 301)
        self.response(self.send(self.owner, first), first, 0)
        stale = self.open()
        second = self.combine(151202, 302)
        self.response(self.send(self.owner, second), second, 0)
        for tid, _ in PAIRS:
            self.unchanged(stale, self.deny(tid, 303 + tid))
        self.unchanged(stale, first)
        self.unchanged(stale, self.combine(151102, 304))
        self.assertTrue(all('其他会话更新' in data['error']
                            for args, data in stale.events if args == ('cultivation_rejected',)))
        loaded = self.open()
        self.unchanged(loaded, first, error=0, replay=True)
        self.assertEqual([self.stock(loaded, tid) for tid in (151102, 151202, 151103, 151203)],
                         [3, 3, 100, 100])
        OBSERVATIONS['stale_owner'] = dict(rejections=4,
            old_receipt_does_not_bypass_stale_save_guard=True,
            reloaded_same_nonce_replay_commits=0, overwrote_newer_file=False)

    def test_real_backup_directory_obstruction_rejects_then_same_packet_succeeds(self):
        blocker = Path(self.temp.name) / 'gm_backups'
        blocker.write_bytes(b'phase12 temporary file obstructs backup directory')
        requests = [self.combine(tid, 400+i) for i, (tid, _) in enumerate(PAIRS)]
        for raw in requests:
            before = self.snapshot(self.owner)
            with patch.object(self.owner.mall.store, '_commit',
                              side_effect=AssertionError('backup failure must precede commit')), \
                 patch('gm_core.backup_store', wraps=gm_core.backup_store) as backup:
                self.response(self.send(self.owner, raw), raw, -120008)
            backup.assert_called_once()
            self.assertEqual(self.snapshot(self.owner), before)
        errors = [data['error'] for args, data in self.owner.events if args == ('cultivation_rejected',)]
        self.assertEqual(len(errors), 2)
        self.assertTrue(all('gm_backups' in error for error in errors))
        blocker.unlink()
        for raw in requests:
            with patch.object(self.owner.mall.store, '_commit',
                              wraps=self.owner.mall.store._commit) as commit:
                self.response(self.send(self.owner, raw), raw, 0)
            commit.assert_called_once()
        loaded = self.open()
        for raw in requests:
            self.unchanged(loaded, raw, error=0, replay=True)
        OBSERVATIONS['backup_io'] = dict(real_filesystem_obstructions=2,
            failed_request_commits=0, same_packet_retries_committed_once=2,
            same_nonce_cold_replays=2, injected_os_replace_error=False)

    def test_post_commit_callback_error_keeps_success_and_does_not_reexecute(self):
        callback = Mock(side_effect=OSError('phase12 controlled post-commit sync failure'))
        self.owner.engine.post_commit = callback
        requests = [self.combine(tid, 500+i) for i, (tid, _) in enumerate(PAIRS)]
        for raw in requests:
            with patch.object(self.owner.mall.store, '_commit',
                              wraps=self.owner.mall.store._commit) as commit:
                self.response(self.send(self.owner, raw), raw, 0)
            commit.assert_called_once()
            self.unchanged(self.owner, raw, error=0, replay=True)
        self.assertEqual(callback.call_count, 2)
        self.assertEqual(sum(args == ('cultivation_sync_error',) for args, _ in self.owner.events), 2)
        self.assertEqual(sum(args == ('cultivation_committed',) for args, _ in self.owner.events), 2)
        loaded = self.open()
        for raw in requests:
            self.unchanged(loaded, raw, error=0, replay=True)
        self.assertEqual([self.stock(loaded, tid) for tid in (151102, 151202, 151103, 151203)],
                         [3, 3, 100, 100])
        OBSERVATIONS['post_commit_callback'] = dict(controlled_fault_injections=2,
            real_successful_commits=2, error_acks_after_commit=0,
            same_session_replays=2, same_nonce_cold_replays=2,
            replay_requotes=0, replay_commits=0,
            note='Controlled callback fault is a boundary test, not a naturally observed production defect')


if __name__ == '__main__':
    before = {name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in SOURCES}
    started = time.perf_counter()
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(YanxinTransactionTests))
    after = {name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in SOURCES}
    report = dict(schema='phase12-yanxin-transaction-boundaries-v1',
        recorded_at=datetime.now().astimezone().isoformat(),
        command="& 'E:/Python315/python.exe' -B static/mall/phase12_yanxin_transaction_20261128_test.py",
        tests_run=result.testsRun, passed=result.wasSuccessful(),
        seconds=round(time.perf_counter()-started, 3),
        failures=[dict(test=test.id(), traceback=trace) for test, trace in result.failures+result.errors],
        observations=OBSERVATIONS,
        source_hashes_before=before, source_hashes_after=after,
        source_drift=[name for name in SOURCES if before[name] != after[name]],
        writes=sorted(WRITES), transaction_write_scope='system temporary directories only',
        production_changes=[], old_tests_executed=False,
        tests_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        ui_count_or_probability_claims=False, pending_changed=False,
        limitation='Four bounded new scenarios; not joint acceptance or a complete concurrency/crash audit')
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({key: report[key] for key in ('tests_run','passed','seconds','source_drift')},
                     ensure_ascii=False))
    raise SystemExit(0 if result.wasSuccessful() else 1)
