"""师妹7B40赠礼的真实family journal边界；只写系统临时目录。"""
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
sys.path.insert(0, str(ROOT))

import child_adoption
import child_care
import child_protocol as protocol
import native_children
import native_inventory_store
from native_items import NormalItem
from native_mall import Mall
import native_purchase_store as saves
from role_appearance_store import store_path

ACTOR = 0x10000034FA053
STAMP = 1795680000
GIFT, BONUS = 1090114, 1001305
POLICIES = {tid: saves.ItemPolicy('normal', 9999, allowed_flags=(0, 1))
            for tid in (GIFT, BONUS)}
TEMP_ROOT = Path(tempfile.gettempdir()).resolve()
WRITES, EVIDENCE = set(), {}
USE_STORE_GUARD = '--store-guard' in sys.argv


def temp_write_guard(event, args):
    def allowed(path):
        if isinstance(path, (str, bytes, os.PathLike)):
            path = Path(os.fsdecode(path)).resolve()
            if not path.is_relative_to(TEMP_ROOT):
                raise PermissionError('师妹pending专项只可写系统临时目录：' + str(path))
            WRITES.add(str(path))
    if event == 'open':
        path, mode, flags = args
        if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            allowed(path)
    elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
        allowed(args[0])
    elif event in ('os.rename', 'os.replace'):
        allowed(args[0])
        allowed(args[1])


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def input_hashes():
    paths = ['native_children.py', 'native_purchase_store.py', 'native_inventory_store.py',
        'native_items.py', 'native_mall.py', 'child_protocol.py', 'child_fashion.py',
        'child_adoption.py', 'child_care.py', 'child_state.py', 'native_child_catalog.py',
        'role_appearance_store.py', 'achievement_events.py',
        'static/test_mall_sister_gift_pending_20261126.py',
        'static/companions/offline_child_model.json']
    paths.extend(str(p.relative_to(ROOT)).replace('\\', '/')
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
            raise OSError('sister gift isolated final role replacement failed')
        return replace(source, target)

    with patch('native_inventory_store.atomic_replace', side_effect=fail_role if pending else replace):
        try:
            with saves.purchase_save_guard:
                saves.commit_family_saves(path.parent, [(store, proposed)])
        except saves.FamilySavePending:
            if not pending:
                raise
        else:
            assert not pending, 'expected a durable pending transaction'
    journal = path.parent / saves._FAMILY_JOURNAL
    assert journal.exists() == pending
    if pending:
        assert path.read_bytes() == before
    return dict(before_sha256=hashlib.sha256(before).hexdigest(),
        committed_sha256=store.persisted_sha256, on_disk_sha256=digest(path),
        journal_path=str(journal), journal_sha256=digest(journal) if pending else None,
        expected_wallet=proposed.wallets['bound_points'],
        expected_trust=proposed.children['children'][0]['powers'][10][0],
        bonus_template=BONUS, pending=pending, store_version=saves.VERSION,
        production_hashes=input_hashes(), system_temp_only_enforced=True,
        write_destinations=sorted(WRITES))


class SisterGiftPendingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='sister_gift_pending_role_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = store_path(self.root, ACTOR)
        self.events = []
        self.attach((NormalItem(GIFT, 1, 3, 0, flags=1),))
        proposed = deepcopy(self.store.state)
        row = child_adoption.new_child(dict(name='师妹隔离', nickname='师兄',
            trend=3, powers=[6, 9]), slot=1, rid=0x100000020053, now=STAMP, career=5)
        row['flavor'] = [1, 0, 14, STAMP]
        proposed.children['children'].append(row)
        proposed.children['care_updated'] = {str(row['rid']): child_care.daily_boundary(STAMP)}
        self.store._commit(proposed)
        self.mall._restore()
        body = struct.pack('>3i', 1, 2, 0)
        self.raw = struct.pack('>IIQQI', 28 + len(body), protocol.RAISE_REQ,
            101, ACTOR, protocol.RAISE_REQ) + body
        EVIDENCE[self.id()] = []

    def attach(self, initial=()):
        effect = SimpleNamespace(powers={0: (280, 280), 1: (500, 500)},
                                 ready_at={}, clock=lambda: STAMP)
        items = SimpleNamespace(actor=ACTOR, save_path=self.path.with_suffix(''),
            bag=SimpleNamespace(items={(i.container, i.position): i for i in initial}, effect_handler=effect),
            transfers=SimpleNamespace(stack_limits={}))
        emit = lambda event, **fields: self.events.append(dict(event=event, **fields))
        self.mall = Mall(items, 'sister-gift-pending-isolation', emit,
            catalog=SimpleNamespace(policies=POLICIES, products={}),
            role=dict(actor_id=ACTOR, career=5, level=120))
        self.store = self.mall.store
        self.assertEqual(self.store.path, self.path)
        self.store.wall_clock = lambda: STAMP
        self.service = native_children.NativeChildren(self.mall,
            dict(actor_id=ACTOR, career=5, level=120), emit)

    def snapshot(self):
        return deepcopy(self.store.state), deepcopy(self.mall.items.bag.items),

    def fact(self):
        disk = json.loads(self.path.read_text(encoding='utf-8'))
        return dict(on_disk_sha256=digest(self.path), session_sha256=self.store.persisted_sha256,
            journal_exists=(self.root / saves._FAMILY_JOURNAL).exists(),
            gift_count=sum(i.count for i in self.store.state.items if i.template_id == GIFT),
            bonus_count=sum(i.count for i in self.store.state.items if i.template_id == BONUS),
            trust=self.store.state.children['children'][0]['powers'][10][0],
            wallet=self.store.state.wallets['bound_points'],
            disk_wallet=disk['wallets']['bound_points'],
            disk_trust=disk['children']['children'][0]['powers'][10][0],
            disk_bonus_count=sum(i['count'] for i in disk['items'] if i['template_id'] == BONUS),
            gift_receipt_count=sum(key.startswith('child.raise.') for key in self.store.state.receipts))

    def send(self):
        before = self.fact()
        # 仅本实例、本次7B40调用替换guard，模拟建议的一行补丁；不写生产源码。
        with patch.object(self.store, 'assert_current_save', wraps=self.store.assert_current_save) as authority:
            if USE_STORE_GUARD:
                with patch.object(self.service, '_current_save', new=self.store.assert_current_save):
                    packets = self.service.handle_request(protocol.RAISE_REQ, self.raw)
            else:
                packets = self.service.handle_request(protocol.RAISE_REQ, self.raw)
        reply, = [p for p in packets if int.from_bytes(p[4:8], 'big') == protocol.RAISE_RSP]
        observation = dict(before=before, after=self.fact(), request_hex=self.raw.hex(),
            result=struct.unpack_from('>i', reply, 12)[0], reply_hex=reply.hex(),
            opcodes=[hex(int.from_bytes(p[4:8], 'big')) for p in packets],
            packet_sha256=[hashlib.sha256(p).hexdigest() for p in packets],
            authoritative_guard_calls=authority.call_count, events=deepcopy(self.events))
        EVIDENCE[self.id()].append(dict(request=observation))
        return packets, observation

    def success(self, packets, observation):
        self.assertEqual(observation['result'], 0)
        self.assertIn(self.service._single(self.store.state.children['children'][0]), packets)
        self.assertTrue(all(p in packets for p in self.mall.snapshot_packets()))

    def rejected(self, packets, observation):
        self.assertEqual(observation['result'], -120008, observation)
        self.assertEqual([hex(int.from_bytes(p[4:8], 'big')) for p in packets], ['0x7b41'])

    def commit_gift(self):
        before = self.fact()
        packets, observation = self.send()
        self.success(packets, observation)
        self.assertEqual(self.fact()['gift_count'], before['gift_count'] - 1)
        self.assertEqual(self.fact()['trust'], before['trust'] + native_children.TRUST_GAIN)
        self.assertEqual(self.fact()['gift_receipt_count'], 1)

    def external(self, pending):
        output = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(Path(__file__).resolve()),
            '--external-pending' if pending else '--external-commit', str(self.path)],
            capture_output=True, text=True, encoding='utf-8', check=True)
        fact = json.loads(output.stdout)
        EVIDENCE[self.id()].append(dict(external_process=fact))
        self.assertEqual(fact['before_sha256'], self.store.persisted_sha256)
        self.assertNotEqual(fact['committed_sha256'], self.store.persisted_sha256)
        self.assertEqual(fact['production_hashes'], input_hashes())
        return fact

    def cold_replay(self, expected_wallet, expected_trust):
        self.attach()
        before, saved = self.snapshot(), self.path.read_bytes()
        packets, observation = self.send()
        self.success(packets, observation)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.fact()['wallet'], expected_wallet)
        self.assertEqual(self.fact()['trust'], expected_trust)

    def test_current_request_replay_and_cold_login_are_once_only(self):
        self.commit_gift()
        before, saved = self.snapshot(), self.path.read_bytes()
        packets, observation = self.send()
        self.success(packets, observation)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.cold_replay(before[0].wallets['bound_points'],
                         before[0].children['children'][0]['powers'][10][0])

    def test_completed_external_commit_already_rejects_stale_replay(self):
        self.commit_gift()
        peer = self.external(False)
        before, saved = self.snapshot(), self.path.read_bytes()
        self.rejected(*self.send())
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.cold_replay(peer['expected_wallet'], peer['expected_trust'])

    def test_external_pending_replay_recovers_then_rejects_stale_snapshots(self):
        self.commit_gift()
        peer = self.external(True)
        before = self.snapshot()
        self.rejected(*self.send())
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(digest(self.path), peer['committed_sha256'])
        self.cold_replay(peer['expected_wallet'], peer['expected_trust'])

    def test_pending_recovery_io_failure_blocks_successful_replay(self):
        self.commit_gift()
        self.external(True)
        before, saved = self.snapshot(), self.path.read_bytes()
        replace = native_inventory_store.atomic_replace

        def fail_role(source, target):
            if Path(target) == self.path:
                raise OSError('sister gift recovery role replacement failed')
            return replace(source, target)

        with patch('native_inventory_store.atomic_replace', side_effect=fail_role):
            self.rejected(*self.send())
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertTrue((self.root / saves._FAMILY_JOURNAL).exists())

    def test_external_pending_new_gift_never_overwrites_committed_peer_change(self):
        peer = self.external(True)
        before = self.snapshot()
        self.rejected(*self.send())
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(digest(self.path), peer['committed_sha256'])
        self.attach()
        self.commit_gift()
        self.assertEqual(self.fact()['wallet'], peer['expected_wallet'])
        self.assertEqual(self.fact()['trust'], peer['expected_trust'] + native_children.TRUST_GAIN)
        self.assertEqual(self.fact()['bonus_count'], 1)


def main():
    sys.addaudithook(temp_write_guard)
    if len(sys.argv) == 3 and sys.argv[1] in ('--external-pending', '--external-commit'):
        print(json.dumps(external_update(Path(sys.argv[2]), sys.argv[1] == '--external-pending')))
        return 0
    before, started = input_hashes(), time.monotonic()
    run_dir = Path(tempfile.mkdtemp(prefix='sister_gift_pending_'))
    selected = [argument for argument in sys.argv[1:] if argument.startswith('test_')]
    suite = (unittest.TestSuite(SisterGiftPendingTests(name) for name in selected) if selected
        else unittest.defaultTestLoader.loadTestsFromTestCase(SisterGiftPendingTests))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    after = input_hashes()
    report = dict(schema='sister-gift-pending-run-20261126-v1',
        mode='consumer_callsite_guard_simulation' if USE_STORE_GUARD else 'unmodified_production',
        store_version=saves.VERSION, tests_run=result.testsRun, success=result.wasSuccessful(),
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
