"""伙伴派遣/领奖回执新鲜度；真实存档和中断事务仅写系统临时目录。"""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for directory in (ROOT, ROOT / 'static/companions', ROOT / 'static/mall'):
    sys.path.insert(0, str(directory))

import native_inventory_store
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_partners import NativePartners
import native_purchase_store as saves
from native_purchase_store import Offer, PurchaseStore
import partner_state
import partner_protocol as protocol
from role_appearance_store import store_path
from test_partner_protocol import decode

ACTOR = 0x10000034FA033
STAMP = 1795665600
CUTOFF = STAMP + 60  # 已有库存的人造期限，不代表原版发券规则。
EVIDENCE = {}
WRITES = set()
TEMP_ROOT = Path(tempfile.gettempdir()).resolve()


def temp_write_guard(event, args):
    def allowed(path):
        if isinstance(path, (str, bytes, os.PathLike)):
            resolved = Path(os.fsdecode(path)).resolve()
            if not resolved.is_relative_to(TEMP_ROOT):
                raise PermissionError('伙伴回执测试只可写系统临时目录：' + str(resolved))
            WRITES.add(str(resolved))
    if event == 'open':
        path, mode, flags = args
        if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            allowed(path)
    elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
        allowed(args[0])
    elif event in ('os.rename', 'os.replace'):
        allowed(args[0])
        allowed(args[1])


def stage_external_pending(path):
    """独立进程真实提交事务日志，在角色文件原子替换前注入IO失败。"""
    store = PurchaseStore(path, ACTOR, MallCatalog().policies, wall_clock=lambda: CUTOFF)
    before = store.path.read_bytes()
    proposed = deepcopy(store.state)
    proposed.wallets['bound_points'] += 13
    store._deliver(proposed, Offer('partner.receipt.external', 1001305, 1, 'points', 0, 1), 1)
    replace = native_inventory_store.atomic_replace

    def fail_role(source, target):
        if Path(target) == store.path:
            raise OSError('partner receipt external role write failure')
        return replace(source, target)

    with patch('native_inventory_store.atomic_replace', side_effect=fail_role):
        try:
            with saves.purchase_save_guard:
                saves.commit_family_saves(store.path.parent, [(store, proposed)])
        except saves.FamilySavePending:
            pass
        else:
            raise AssertionError('expected durable pending transaction')
    journal = store.path.parent / saves._FAMILY_JOURNAL
    assert journal.is_file() and store.path.read_bytes() == before
    print(json.dumps(dict(before_sha256=hashlib.sha256(before).hexdigest(),
        committed_sha256=store.persisted_sha256, journal_sha256=hashlib.sha256(journal.read_bytes()).hexdigest(),
        journal=str(journal), system_temp_only_enforced=True, write_destination_count=len(WRITES))))


class ReceiptChecks:
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='partner_receipt_role_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.now, self.sequence, self.events = CUTOFF - 1, 0, []
        self.role = dict(actor_id=ACTOR, name='伙伴回执隔离', career=5, level=200)
        self.attach((NormalItem(3330300, 2, 1, 0, flags=1, expire_time=CUTOFF),))
        proposed = deepcopy(self.store.state)
        owned = partner_state.new_partner()
        owned['level'] = 60
        proposed.partners['owned']['1'] = owned
        self.store._commit(proposed)
        self.mall._restore()
        if self.phase == 'reward':
            self.assert_success(self.send(self.request(protocol.DISPATCH_REQ)))
            self.now = self.store.state.partners['dispatches']['1001']['ready_at']
        self.mid = protocol.DISPATCH_REQ if self.phase == 'dispatch' else protocol.DISPATCH_REWARD_REQ
        self.raw = self.request(self.mid)

    def attach(self, initial=()):
        effect = SimpleNamespace(powers={0: (280, 280), 1: (500, 500)}, ready_at={}, clock=lambda: self.now)
        inventory_path = store_path(self.root, ACTOR).name.replace('.mall.json', '.json')
        items = SimpleNamespace(actor=ACTOR, save_path=self.root / inventory_path,
            bag=SimpleNamespace(items={(i.container, i.position): i for i in initial}, effect_handler=effect),
            transfers=SimpleNamespace(stack_limits={}))
        emit = lambda event, **fields: self.events.append(dict(event=event, **fields))
        self.mall = Mall(items, 'partner-receipt-freshness', emit, catalog=self.catalog, role=self.role)
        self.store = self.mall.store
        self.store.wall_clock = lambda: self.now
        self.partners = NativePartners(self.mall, self.role, emit)

    def request(self, mid):
        self.sequence += 1
        body = struct.pack('>iiB', 1, 1001, 0) if mid == protocol.DISPATCH_REQ else struct.pack('>ii', 1, 1001)
        return struct.pack('>IIQQI', 28 + len(body), mid, self.sequence, ACTOR, mid) + body

    def send(self, raw):
        mid = int.from_bytes(raw[4:8], 'big')
        packets = self.partners.handle_request(mid, raw)
        reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == mid + 1)
        for packet in packets:
            if int.from_bytes(packet[4:8], 'big') in (protocol.LIST_RSP, mid + 1):
                _, status, consumed = decode(0x3B9D970, packet[8:])
                self.assertEqual((status, consumed), (0, len(packet) - 8))
        EVIDENCE.setdefault(self.id(), []).append(dict(request_hex=raw.hex(), now=self.now,
            result=struct.unpack_from('>i', reply, 12)[0], reply_hex=reply.hex(),
            opcodes=[hex(int.from_bytes(p[4:8], 'big')) for p in packets],
            saved_sha256=hashlib.sha256(self.store.path.read_bytes()).hexdigest() if self.store.path.exists() else None,
            receipt_count=len(self.store.state.partners['operations'])))
        return packets

    def assert_success(self, packets):
        reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') in (protocol.DISPATCH_RSP, protocol.DISPATCH_REWARD_RSP))
        self.assertEqual(struct.unpack_from('>i', reply, 12)[0], 0)
        mids = {int.from_bytes(p[4:8], 'big') for p in packets}
        self.assertTrue({0x3e82, protocol.LIST_RSP} <= mids)
        return reply

    def assert_rejected(self, packets):
        reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == self.mid + 1)
        self.assertEqual(struct.unpack_from('>i', reply, 12)[0], -120008)
        self.assertFalse({0x3e82, 0x3e83, 0x3e84, protocol.LIST_RSP} & {int.from_bytes(p[4:8], 'big') for p in packets})

    def snapshot(self):
        return deepcopy(self.store.state), deepcopy(self.mall.items.bag.items), self.store.path.read_bytes(), self.store.persisted_sha256

    def committed(self):
        reply = self.assert_success(self.send(self.raw))
        token = hashlib.sha256(self.raw).hexdigest()
        self.assertIn(token, self.store.state.partners['operations'])
        self.assertEqual(self.store.state.partners['operations'][token]['action'],
                         'dispatch' if self.phase == 'dispatch' else 'dispatch_reward')
        self.assertFalse(any(i.template_id == 3330300 for i in self.store.state.items))
        return reply

    def external_pending(self):
        result = subprocess.run([sys.executable, '-B', str(Path(__file__).resolve()),
            '--stage-pending', str(self.store.path)], capture_output=True, text=True, check=True)
        fact = json.loads(result.stdout)
        EVIDENCE.setdefault(self.id(), []).append(dict(external_process=fact))
        self.assertEqual(fact['before_sha256'], self.store.persisted_sha256)
        self.assertNotEqual(fact['committed_sha256'], self.store.persisted_sha256)
        return fact

    def test_committed_replay_after_cold_login_is_current_and_write_free(self):
        original_reply = self.committed()
        proposed = deepcopy(self.store.state)
        proposed.partners['owned']['1']['level'] += 1
        proposed.items.append(NormalItem(3330300, 3, 1, 20, flags=1, expire_time=CUTOFF + 7200))
        self.store._commit(proposed)
        self.mall._restore()
        if self.phase == 'dispatch':
            self.now = CUTOFF
        for cold in (False, True):
            with self.subTest(cold=cold):
                if cold:
                    self.attach()
                before = self.snapshot()
                with patch.object(self.store, '_commit', side_effect=AssertionError('receipt replay must not commit')):
                    packets = self.send(self.raw)
                    self.assertEqual(self.assert_success(packets), original_reply)
                self.assertEqual(self.snapshot(), before)
                self.assertEqual(next(p for p in packets if int.from_bytes(p[4:8], 'big') == protocol.LIST_RSP), self.partners.initial())
                self.assertTrue(all(p in packets for p in self.mall.snapshot_packets()))
                self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 3330300), 1)

    def test_stale_session_rejects_committed_receipt_without_old_snapshots(self):
        self.committed()
        peer = PurchaseStore(self.store.path, ACTOR, self.catalog.policies, wall_clock=lambda: self.now)
        proposed = deepcopy(peer.state)
        proposed.partners['owned']['1']['level'] += 1
        peer._deliver(proposed, Offer('partner.receipt.peer', 1001305, 1, 'points', 0, 1), 1)
        peer._commit(proposed)
        before = self.snapshot()
        self.assert_rejected(self.send(self.raw))
        self.assertEqual(self.snapshot(), before)
        self.attach()
        before = self.snapshot()
        self.assert_success(self.send(self.raw))
        self.assertEqual(self.snapshot(), before)

    def test_committed_receipt_read_io_failure_is_retryable(self):
        self.committed()
        before = self.snapshot()
        open_path = Path.open

        def fail_role(path, *args, **kwargs):
            if path == self.store.path:
                raise OSError('partner receipt role read failure')
            return open_path(path, *args, **kwargs)

        with patch.object(Path, 'open', new=fail_role):
            packets = self.partners.handle_request(self.mid, self.raw)
        self.assert_rejected(packets)
        self.assertEqual(self.snapshot(), before)
        self.assert_success(self.send(self.raw))
        self.assertEqual(self.snapshot(), before)

    def test_external_pending_commit_is_recovered_before_receipt(self):
        self.committed()
        fact = self.external_pending()
        before = deepcopy(self.store.state), deepcopy(self.mall.items.bag.items)
        self.assert_rejected(self.send(self.raw))
        self.assertEqual((self.store.state, self.mall.items.bag.items), before)
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(hashlib.sha256(self.store.path.read_bytes()).hexdigest(), fact['committed_sha256'])
        self.attach()
        before = self.snapshot()
        self.assert_success(self.send(self.raw))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 1001305), 1)

    def test_pending_recovery_io_failure_rejects_without_old_snapshots(self):
        self.committed()
        self.external_pending()
        before = self.snapshot()
        journal = self.root / saves._FAMILY_JOURNAL
        journal_before = journal.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('partner pending recovery disk failure')):
            packets = self.send(self.raw)
        self.assert_rejected(packets)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(journal.read_bytes(), journal_before)
        self.assert_rejected(self.send(self.raw))
        self.attach()
        before = self.snapshot()
        self.assert_success(self.send(self.raw))
        self.assertEqual(self.snapshot(), before)

    def test_uncommitted_write_failure_does_not_publish_receipt(self):
        before = self.snapshot()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('partner new receipt disk failure')):
            self.assert_rejected(self.send(self.raw))
        self.assertEqual(self.snapshot(), before)
        self.assertNotIn(hashlib.sha256(self.raw).hexdigest(), self.store.state.partners['operations'])
        self.committed()
        self.attach()
        before = self.snapshot()
        self.assert_success(self.send(self.raw))
        self.assertEqual(self.snapshot(), before)

    def test_missing_save_rejects_committed_receipt(self):
        self.committed()
        before = self.snapshot()
        self.store.path.unlink()
        self.assert_rejected(self.send(self.raw))
        self.assertFalse(self.store.path.exists())
        self.assertEqual((self.store.state, self.mall.items.bag.items, self.store.persisted_sha256),
                         (before[0], before[1], before[3]))


class DispatchReceiptFreshness(ReceiptChecks, unittest.TestCase):
    phase = 'dispatch'

    def test_failed_dispatch_retry_at_exact_deadline_has_no_success_receipt(self):
        before = self.snapshot()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('partner dispatch disk failure')):
            self.assert_rejected(self.send(self.raw))
        self.assertEqual(self.snapshot(), before)
        self.now = CUTOFF
        self.attach()
        before = self.snapshot()
        self.assert_rejected(self.send(self.raw))
        self.assertEqual(self.snapshot(), before)
        self.assertNotIn(hashlib.sha256(self.raw).hexdigest(), self.store.state.partners['operations'])
        self.assertEqual(self.events[-1]['reason'], 'Insufficient exchange items')


class RewardReceiptFreshness(ReceiptChecks, unittest.TestCase):
    phase = 'reward'


def source_hashes():
    paths = ('native_partners.py', 'partner_gameplay.py', 'partner_protocol.py', 'partner_state.py',
        'native_partner_catalog.py', 'native_partner_growth.py', 'native_purchase_store.py',
        'native_item_lifetime.py', 'native_items.py', 'native_gifts.py', 'native_mall.py',
        'native_mall_catalog.py', 'static/test_mall_partner_receipt_freshness_20261126.py')
    return {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in paths}


def main():
    sys.addaudithook(temp_write_guard)
    if len(sys.argv) == 3 and sys.argv[1] == '--stage-pending':
        stage_external_pending(Path(sys.argv[2]))
        return 0
    run_dir = Path(tempfile.mkdtemp(prefix='partner_receipt_freshness_'))
    before, started = source_hashes(), time.monotonic()
    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(cls)
        for cls in (DispatchReceiptFreshness, RewardReceiptFreshness))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    after = source_hashes()
    report = dict(schema='partner-receipt-freshness-run-20261126-v1', store_version=saves.VERSION,
        tests_run=result.testsRun, success=result.wasSuccessful(),
        elapsed_seconds=round(time.monotonic() - started, 3),
        failures=[dict(test=str(test), traceback=trace) for test, trace in result.failures],
        errors=[dict(test=str(test), traceback=trace) for test, trace in result.errors],
        source_hashes_before=before, source_hashes_after=after, sources_stable=before == after,
        system_temp_only_enforced=True, write_destinations=sorted(WRITES), evidence=EVIDENCE)
    target = run_dir / 'results.json'
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('RESULT_JSON=' + str(target), flush=True)
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
