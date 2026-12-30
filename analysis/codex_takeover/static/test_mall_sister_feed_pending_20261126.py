"""7B4F料理已付回执的新鲜度；仅用真实临时Store，不运行gift/reset专项。"""
from copy import deepcopy
import hashlib
import json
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
sys.path.insert(0, str(ROOT))

import child_adoption
import child_care
import child_protocol as protocol
import native_children
import native_inventory_store
from native_items import NormalItem
from native_mall import Mall
import native_purchase_store as saves
from native_system_chat import SYSTEM_NOTICE
from role_appearance_store import store_path
# 只复用写入审计钩子，不加载或运行其TestCase。
from test_mall_sister_face_reset_pending_20261126 import temp_write_guard, WRITES

ACTOR = 0x10000034FA056
STAMP = 1795680000
FOOD, BONUS = 2220001, 1001305
POLICIES = {tid: saves.ItemPolicy('normal', 9999, allowed_flags=(0, 1))
            for tid in (FOOD, BONUS)}
EVIDENCE = {}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def input_hashes():
    paths = ['native_children.py', 'native_purchase_store.py', 'native_inventory_store.py',
        'native_items.py', 'native_mall.py', 'child_protocol.py', 'child_fashion.py',
        'child_adoption.py', 'child_care.py', 'child_state.py', 'native_child_catalog.py',
        'role_appearance_store.py', 'achievement_events.py',
        'static/test_mall_sister_feed_pending_20261126.py',
        'static/test_mall_sister_face_reset_pending_20261126.py',
        'static/companions/test_companion_care.py', 'static/companions/offline_child_model.json',
        'static/identity/cooking_catalog.json']
    paths.extend(p.relative_to(ROOT).as_posix()
                 for p in sorted((ROOT / 'static/companions').glob('Child*_0_rows.json')))
    return {path: digest(ROOT / path) for path in paths}


def external_update(path, pending):
    store = saves.PurchaseStore(path, ACTOR, POLICIES, wall_clock=lambda: STAMP)
    before = path.read_bytes()
    proposed = deepcopy(store.state)
    proposed.wallets['bound_points'] += 13
    proposed.children['children'][0]['powers'][10][0] += 7
    proposed.items.append(NormalItem(BONUS, 101, 1, 10, flags=1))
    proposed.next_guid = max(proposed.next_guid, 102)
    replace = native_inventory_store.atomic_replace

    def fail_role(source, target):
        if Path(target) == path:
            raise OSError('feed isolated final role replacement failed')
        return replace(source, target)

    with patch('native_inventory_store.atomic_replace', side_effect=fail_role if pending else replace):
        try:
            with saves.purchase_save_guard:
                saves.commit_family_saves(path.parent, [(store, proposed)])
        except saves.FamilySavePending:
            if not pending:
                raise
        else:
            assert not pending, 'expected a real durable pending transaction'
    journal = path.parent / saves._FAMILY_JOURNAL
    assert journal.exists() == pending
    if pending:
        assert path.read_bytes() == before
    return dict(before_sha256=hashlib.sha256(before).hexdigest(),
        committed_sha256=store.persisted_sha256, on_disk_sha256=digest(path),
        pending=pending, journal_path=str(journal), journal_sha256=digest(journal) if pending else None,
        wallet=proposed.wallets['bound_points'], trust=proposed.children['children'][0]['powers'][10][0],
        source_hashes=input_hashes(), write_destinations=sorted(WRITES))


class SisterFeedPendingTests(unittest.TestCase):
    def setUp(self):
        EVIDENCE[self.id()] = []

    def seed(self):
        temporary = tempfile.TemporaryDirectory(prefix='sister_feed_pending_role_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = store_path(self.root, ACTOR)
        self.attach((NormalItem(FOOD, 1, 3, 0, flags=1),))
        proposed = deepcopy(self.store.state)
        row = child_adoption.new_child(dict(name='料理隔离', nickname='师兄',
            trend=3, powers=[6, 9]), slot=1, rid=0x100000020056, now=STAMP, career=5)
        row['powers'][10][0] = 10
        row['flavor'] = [1, 0, 14, STAMP]
        proposed.children['children'].append(row)
        proposed.children['care_updated'] = {str(row['rid']): child_care.daily_boundary(STAMP)}
        self.store._commit(proposed)
        self.mall._restore()
        body = struct.pack('>3i', 1, 2, 0)
        self.raw = struct.pack('>IIQQI', 28 + len(body), protocol.FEED_REQ,
                               101, ACTOR, protocol.FEED_REQ) + body

    def attach(self, initial=()):
        effect = SimpleNamespace(powers={0: (280, 280), 1: (500, 500)}, ready_at={}, clock=lambda: STAMP)
        items = SimpleNamespace(actor=ACTOR, save_path=self.path.with_suffix(''),
            bag=SimpleNamespace(items={(i.container, i.position): i for i in initial}, effect_handler=effect),
            transfers=SimpleNamespace(stack_limits={}))
        self.mall = Mall(items, 'sister-feed-pending-isolation', lambda *a, **kw: None,
            catalog=SimpleNamespace(policies=POLICIES, products={}),
            role=dict(actor_id=ACTOR, career=5, level=120))
        self.store = self.mall.store
        self.assertEqual(self.store.path, self.path)
        self.store.wall_clock = lambda: STAMP
        self.service = native_children.NativeChildren(self.mall,
            dict(actor_id=ACTOR, career=5, level=120), lambda *a, **kw: None)

    def snapshot(self):
        return deepcopy(self.store.state), deepcopy(self.mall.items.bag.items)

    def fact(self):
        state = self.store.state
        disk = json.loads(self.path.read_bytes())
        return dict(disk_sha256=digest(self.path), session_sha256=self.store.persisted_sha256,
            journal_exists=(self.root / saves._FAMILY_JOURNAL).exists(),
            food=sum(i.count for i in state.items if i.template_id == FOOD),
            bonus=sum(i.count for i in state.items if i.template_id == BONUS),
            wallet=state.wallets['bound_points'], trust=state.children['children'][0]['powers'][10][0],
            quota_used=state.children['children'][0]['flavor'][1],
            disk_wallet=disk['wallets']['bound_points'], disk_trust=disk['children']['children'][0]['powers'][10][0],
            disk_bonus=sum(i['count'] for i in disk['items'] if i['template_id'] == BONUS),
            receipts=sum(key.startswith('child.feed.') for key in state.receipts))

    def send(self, *, replay=False):
        before = self.fact()
        if replay:
            with patch('child_care.randbelow', side_effect=AssertionError('paid feed rerolled reward')):
                packets = self.service.handle_request(protocol.FEED_REQ, self.raw)
        else:
            packets = self.service.handle_request(protocol.FEED_REQ, self.raw)
        reply, = [p for p in packets if int.from_bytes(p[4:8], 'big') == protocol.FEED_RSP]
        self.assertTrue(all(int.from_bytes(p[:4], 'big') == len(p) for p in packets))
        header = struct.unpack_from('>4iBB', reply, 12)
        result = struct.unpack_from('>i', reply, 30)[0] if header[-1] == 0 else 0
        fact = dict(before=before, after=self.fact(), request_hex=self.raw.hex(),
            reply_hex=reply.hex(), header=list(header), result=result,
            opcodes=[hex(int.from_bytes(p[4:8], 'big')) for p in packets],
            full_sync_sha256=[hashlib.sha256(p).hexdigest() for p in packets
                              if int.from_bytes(p[4:8], 'big') == protocol.FULL_SYNC])
        EVIDENCE[self.id()].append(dict(request=fact))
        return packets, fact

    def paid(self):
        before = self.fact()
        packets, observation = self.send()
        self.assertEqual(observation['result'], 0)
        self.assertEqual((observation['header'][3], observation['header'][-1]), (FOOD, 2))
        self.assertEqual(self.fact()['food'], before['food'] - 1)
        self.assertEqual(self.fact()['quota_used'], before['quota_used'] + 1)
        self.assertEqual(self.fact()['trust'], before['trust'] + 1)
        return packets

    def replay_success(self):
        before, saved = self.snapshot(), self.path.read_bytes()
        packets, fact = self.send(replay=True)
        self.assertEqual(fact['result'], 0)
        self.assertEqual(packets[:-1], [*self.mall.snapshot_packets(), self.service.initial()])
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.path.read_bytes(), saved)
        return packets

    def rejected(self, packets, fact):
        self.assertEqual(fact['result'], -120008, {k:fact[k] for k in ('result','opcodes','after')})
        self.assertEqual(fact['opcodes'], [hex(protocol.FEED_RSP), hex(SYSTEM_NOTICE)])
        self.assertEqual(fact['full_sync_sha256'], [])

    def external(self, pending):
        result = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(Path(__file__).resolve()),
            '--external-pending' if pending else '--external-commit', str(self.path)],
            capture_output=True, text=True, encoding='utf-8', check=True)
        fact = json.loads(result.stdout)
        self.assertEqual(fact['before_sha256'], self.store.persisted_sha256)
        self.assertNotEqual(fact['committed_sha256'], self.store.persisted_sha256)
        self.assertEqual(fact['source_hashes'], input_hashes())
        EVIDENCE[self.id()].append(dict(external_process=fact))
        return fact

    def test_current_feed_exact_replay_and_cold_login_are_once_only(self):
        self.seed()
        self.paid()
        self.replay_success()
        self.attach()
        self.replay_success()
        self.assertEqual((self.fact()['food'], self.fact()['trust'], self.fact()['receipts']), (2, 11, 1))

    def test_paid_replay_recovers_real_pending_then_rejects_stale_bag_and_children(self):
        self.seed()
        self.paid()
        peer = self.external(True)
        before = self.snapshot()
        self.rejected(*self.send(replay=True))
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(digest(self.path), peer['committed_sha256'])
        self.attach()
        self.replay_success()
        self.assertEqual((self.fact()['wallet'], self.fact()['trust'], self.fact()['bonus']),
                         (peer['wallet'], peer['trust'], 1))

    def test_paid_replay_recovery_io_retains_real_journal_without_snapshot(self):
        self.seed()
        self.paid()
        peer = self.external(True)
        before, saved = self.snapshot(), self.path.read_bytes()
        replace = native_inventory_store.atomic_replace

        def fail_role(source, target):
            if Path(target) == self.path:
                raise OSError('feed pending recovery role replacement failed')
            return replace(source, target)

        with patch('native_inventory_store.atomic_replace', side_effect=fail_role):
            self.rejected(*self.send(replay=True))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(digest(self.root / saves._FAMILY_JOURNAL), peer['journal_sha256'])
        self.rejected(*self.send(replay=True))
        self.assertEqual(digest(self.path), peer['committed_sha256'])
        self.attach()
        self.replay_success()

    def test_paid_replay_external_commit_and_read_io_fail_without_snapshot(self):
        for external_commit in (False, True):
            with self.subTest(external_commit=external_commit):
                self.seed()
                self.paid()
                if external_commit:
                    self.external(False)
                before, saved = self.snapshot(), self.path.read_bytes()
                if external_commit:
                    self.rejected(*self.send(replay=True))
                else:
                    original = Path.open
                    reads = []

                    def failed_open(path, *args, **kwargs):
                        if path == self.path and args and args[0] == 'rb':
                            reads.append(str(path))
                            raise OSError('feed authoritative read failed')
                        return original(path, *args, **kwargs)

                    with patch.object(Path, 'open', new=failed_open):
                        packets = self.service.handle_request(protocol.FEED_REQ, self.raw)
                    self.assertEqual(reads, [str(self.path)])
                    self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets], [protocol.FEED_RSP, SYSTEM_NOTICE])
                    self.assertEqual(struct.unpack_from('>i', packets[0], 30)[0], -120008)
                    EVIDENCE[self.id()].append(dict(read_io_failure=True, error=-120008,
                        opcodes=[hex(protocol.FEED_RSP),hex(SYSTEM_NOTICE)]))
                self.assertEqual(self.snapshot(), before)
                self.assertEqual(self.path.read_bytes(), saved)
                self.attach()
                self.replay_success()


def main():
    sys.addaudithook(temp_write_guard)
    if len(sys.argv) == 3 and sys.argv[1] in ('--external-pending', '--external-commit'):
        print(json.dumps(external_update(Path(sys.argv[2]), sys.argv[1] == '--external-pending')))
        return 0
    before, started = input_hashes(), time.monotonic()
    run_dir = Path(tempfile.mkdtemp(prefix='sister_feed_pending_'))
    if '--legacy-feed' in sys.argv:
        sys.path.insert(0, str(ROOT / 'static/mall'))
        sys.path.insert(0, str(ROOT / 'static/companions'))
        from test_companion_care import CompanionCareTests
        suite = unittest.TestSuite(CompanionCareTests(name) for name in (
            'test_food_failure_is_atomic_and_cap_does_not_consume',
            'test_previous_feed_receipt_remains_replayable_after_upgrade'))
    else:
        names = [arg for arg in sys.argv[1:] if arg.startswith('test_')]
        suite = (unittest.TestSuite(SisterFeedPendingTests(name) for name in names) if names
                 else unittest.defaultTestLoader.loadTestsFromTestCase(SisterFeedPendingTests))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    after = input_hashes()
    report = dict(schema='sister-feed-pending-run-20261126-v1',mode='actual_production_source',
        store_version=saves.VERSION, tests_run=result.testsRun, success=result.wasSuccessful(),
        elapsed_seconds=round(time.monotonic()-started,3), sources_stable=before==after,
        source_hashes_before=before,source_hashes_after=after,
        failures=[dict(test=str(t),traceback=trace)for t,trace in result.failures],
        errors=[dict(test=str(t),traceback=trace)for t,trace in result.errors],
        system_temp_only_enforced=True,write_destinations=sorted(WRITES),evidence=EVIDENCE)
    target = run_dir / 'results.json'
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2)+chr(10),encoding='utf-8')
    print('RESULT_JSON='+str(target),flush=True)
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
