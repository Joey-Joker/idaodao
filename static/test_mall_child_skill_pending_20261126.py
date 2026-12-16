"""师妹心法修炼/突破的真实pending边界；所有运行写入仅限系统临时目录。"""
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
from static.test_mall_sister_face_reset_pending_20261126 import temp_write_guard, WRITES

ACTOR = 0x10000034FA057
STAMP = 1795680000
BONUS = 1001305
POLICIES = {tid: saves.ItemPolicy('normal', 9999, allowed_flags=(0, 1))
            for tid in (1083001, 1083002, 1083004, BONUS)}
MODES = (protocol.SKILL_UPGRADE_REQ, protocol.SKILL_BREAK_REQ)
EVIDENCE = {}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def input_hashes():
    paths = ['native_children.py', 'native_purchase_store.py', 'native_inventory_store.py',
        'native_items.py', 'native_mall.py', 'native_gifts.py', 'child_protocol.py',
        'child_skill_books.py', 'child_skill_progression.py', 'child_state.py',
        'child_adoption.py', 'child_care.py', 'achievement_events.py',
        'static/test_mall_child_skill_pending_20261126.py',
        'static/test_mall_sister_face_reset_pending_20261126.py',
        'static/companions/child_mall_skill_books_original_20261119.json',
        'static/companions/child_skill_progression_original_20261119.json']
    return {path: digest(ROOT / path) for path in paths}


def external_update(path, pending):
    store = saves.PurchaseStore(path, ACTOR, POLICIES, wall_clock=lambda: STAMP)
    before = path.read_bytes()
    proposed = deepcopy(store.state)
    proposed.wallets['bound_points'] += 13
    proposed.children['skills']['entries'][0][1] += 2
    proposed.items.append(NormalItem(BONUS, 101, 1, 10, flags=1))
    proposed.next_guid = max(proposed.next_guid, 102)
    replace = native_inventory_store.atomic_replace

    def fail_role(source, target):
        if Path(target) == path:
            raise OSError('child skill isolated final role replacement failed')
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
        journal_sha256=digest(journal) if pending else None,
        source_hashes=input_hashes(), write_destinations=sorted(WRITES))


class ChildSkillPendingTests(unittest.TestCase):
    def setUp(self):
        EVIDENCE[self.id()] = []

    def attach(self, initial=()):
        effect = SimpleNamespace(powers={0: (280, 280), 1: (500, 500)}, ready_at={}, clock=lambda: STAMP)
        items = SimpleNamespace(actor=ACTOR, save_path=self.path.with_suffix(''),
            bag=SimpleNamespace(items={(i.container, i.position): i for i in initial}, effect_handler=effect),
            transfers=SimpleNamespace(stack_limits={}))
        role = dict(actor_id=ACTOR, career=5, level=120)
        self.mall = Mall(items, 'child-skill-pending-isolation', lambda *a, **kw: None,
            catalog=SimpleNamespace(policies=POLICIES, products={}), role=role)
        self.store = self.mall.store
        self.assertEqual(self.store.path, self.path)
        self.store.wall_clock = lambda: STAMP
        self.service = native_children.NativeChildren(self.mall, role, lambda *a, **kw: None)

    def seed(self):
        temporary = tempfile.TemporaryDirectory(prefix='child_skill_pending_role_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = store_path(self.root, ACTOR)
        self.attach(tuple(NormalItem(tid, index + 1, count, index, flags=1)
                          for index, (tid, count) in enumerate(((1083001, 10), (1083002, 10), (1083004, 2)))))
        proposed = deepcopy(self.store.state)
        row = child_adoption.new_child(dict(name='心法隔离', nickname='师兄',
            trend=3, powers=[6, 9]), slot=1, rid=0x100000020057, now=STAMP, career=5)
        proposed.children['children'].append(row)
        child_care.settle(proposed.children, STAMP)
        from child_skill_progression import rules
        ranks, _ = rules()
        collection = sum(r[6] for r in ranks.values()
                         if (r[1] == 20101 and r[0] <= 20101) or (r[1] == 30101 and r[0] <= 30120))
        proposed.children['skills'].update(entries=[[20101, 0, 0], [30120, 0, 0]], collect_value=collection)
        proposed.wallets.update(silver=1_000_000, bound_points=100, bound_silver=42000)
        self.store._commit(proposed)
        self.mall._restore()
        self.raw = {}
        for mid, values in ((MODES[0], (20101, 1)), (MODES[1], (30120,))):
            body = struct.pack('>' + 'i' * len(values), *values)
            self.raw[mid] = struct.pack('>IIQQI', 28 + len(body), mid, 101, ACTOR, mid) + body

    def snapshot(self):
        return deepcopy(self.store.state), deepcopy(self.mall.items.bag.items)

    def fact(self):
        disk = json.loads(self.path.read_bytes())
        return dict(session_sha256=self.store.persisted_sha256, disk_sha256=digest(self.path),
            journal_exists=(self.root / saves._FAMILY_JOURNAL).exists(),
            entries=deepcopy(self.store.state.children['skills']['entries']),
            disk_entries=disk['children']['skills']['entries'],
            wallet=self.store.state.wallets['bound_points'], disk_wallet=disk['wallets']['bound_points'],
            material_counts={str(tid): sum(i.count for i in self.store.state.items if i.template_id == tid)
                             for tid in POLICIES},
            receipts=sum(key.startswith('child.skill.') for key in self.store.state.receipts))

    def send(self, mid, replay=False):
        before = self.fact()
        with patch('native_children.randbelow', return_value=0) as roll:
            packets = self.service.handle_request(mid, self.raw[mid])
        if replay:
            roll.assert_not_called()
        rsp = protocol.SKILL_UPGRADE_RSP if mid == MODES[0] else protocol.SKILL_BREAK_RSP
        reply, = [p for p in packets if int.from_bytes(p[4:8], 'big') == rsp]
        self.assertTrue(all(int.from_bytes(p[:4], 'big') == len(p) for p in packets))
        result = struct.unpack_from('>i', reply, 12)[0]
        EVIDENCE[self.id()].append(dict(mid=hex(mid), result=result, replay=replay, before=before,
            after=self.fact(), request_hex=self.raw[mid].hex(), reply_hex=reply.hex(),
            opcodes=[hex(int.from_bytes(p[4:8], 'big')) for p in packets]))
        return packets, result

    def paid(self, mid):
        silver = self.store.state.wallets['silver']
        packets, result = self.send(mid)
        self.assertEqual(result, 0)
        if mid == MODES[0]:
            self.assertEqual(self.store.state.children['skills']['entries'][0], [20101, 1, 0])
            self.assertEqual(self.store.state.wallets['silver'], silver - 5000)
            self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 1083001), 9)
        else:
            self.assertEqual(self.store.state.children['skills']['entries'][1], [30120, 0, 1])
            self.assertEqual(self.store.state.wallets['silver'], silver)
            self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 1083004), 1)
        self.assertEqual(self.store.state.wallets['bound_silver'], 42000)
        return packets

    def replay_success(self, mid):
        before, saved = self.snapshot(), self.path.read_bytes()
        packets, result = self.send(mid, replay=True)
        self.assertEqual(result, 0)
        self.assertEqual(packets[:-1], [*self.mall.snapshot_packets(), self.mall.money(), self.service.initial()])
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.path.read_bytes(), saved)

    def rejected(self, mid, packets, result):
        self.assertEqual(result, -120008)
        rsp = protocol.SKILL_UPGRADE_RSP if mid == MODES[0] else protocol.SKILL_BREAK_RSP
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets], [rsp, SYSTEM_NOTICE])

    def external(self, pending):
        process = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(Path(__file__).resolve()),
            '--external-pending' if pending else '--external-commit', str(self.path)],
            capture_output=True, text=True, encoding='utf-8', check=True)
        fact = json.loads(process.stdout)
        self.assertEqual(fact['before_sha256'], self.store.persisted_sha256)
        self.assertNotEqual(fact['committed_sha256'], self.store.persisted_sha256)
        self.assertEqual(fact['source_hashes'], input_hashes())
        EVIDENCE[self.id()].append(dict(external_process=fact))
        return fact

    def test_current_consumption_exact_replay_and_cold_login(self):
        for mid in MODES:
            with self.subTest(mid=hex(mid)):
                self.seed()
                self.paid(mid)
                self.replay_success(mid)
                self.attach()
                self.replay_success(mid)

    def test_paid_replay_recovers_pending_before_any_old_snapshot(self):
        for mid in MODES:
            with self.subTest(mid=hex(mid)):
                self.seed()
                self.paid(mid)
                peer = self.external(True)
                before = self.snapshot()
                self.rejected(mid, *self.send(mid, replay=True))
                self.assertEqual(self.snapshot(), before)
                self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
                self.assertEqual(digest(self.path), peer['committed_sha256'])
                self.attach()
                self.replay_success(mid)

    def test_new_request_recovers_pending_without_overwriting_external_skill_progress(self):
        for mid in MODES:
            with self.subTest(mid=hex(mid)):
                self.seed()
                peer = self.external(True)
                before = self.snapshot()
                self.rejected(mid, *self.send(mid))
                self.assertEqual(self.snapshot(), before)
                self.assertEqual(digest(self.path), peer['committed_sha256'])
                self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())

    def test_recovery_io_keeps_journal_and_never_returns_old_snapshot(self):
        for mid in MODES:
            with self.subTest(mid=hex(mid)):
                self.seed()
                self.paid(mid)
                peer = self.external(True)
                before, saved = self.snapshot(), self.path.read_bytes()
                replace = native_inventory_store.atomic_replace

                def fail_role(source, target):
                    if Path(target) == self.path:
                        raise OSError('child skill recovery role replacement failed')
                    return replace(source, target)

                with patch('native_inventory_store.atomic_replace', side_effect=fail_role):
                    self.rejected(mid, *self.send(mid, replay=True))
                self.assertEqual(self.snapshot(), before)
                self.assertEqual(self.path.read_bytes(), saved)
                self.assertEqual(digest(self.root / saves._FAMILY_JOURNAL), peer['journal_sha256'])
                self.rejected(mid, *self.send(mid, replay=True))
                self.assertEqual(digest(self.path), peer['committed_sha256'])

    def test_external_commit_or_read_io_rejects_new_and_paid_requests(self):
        for mid in MODES:
            for paid in (False, True):
                for external in (False, True):
                    with self.subTest(mid=hex(mid), paid=paid, external=external):
                        self.seed()
                        if paid:
                            self.paid(mid)
                        if external:
                            self.external(False)
                        before, saved = self.snapshot(), self.path.read_bytes()
                        if external:
                            self.rejected(mid, *self.send(mid, replay=paid))
                        else:
                            original = Path.open

                            def failed_open(path, *args, **kwargs):
                                if path == self.path and args and args[0] == 'rb':
                                    raise OSError('child skill authoritative read failed')
                                return original(path, *args, **kwargs)

                            with patch.object(Path, 'open', new=failed_open):
                                rsp = protocol.SKILL_UPGRADE_RSP if mid == MODES[0] else protocol.SKILL_BREAK_RSP
                                packets = self.service.handle_request(mid, self.raw[mid])
                            self.rejected(mid, packets, struct.unpack_from('>i', packets[0], 12)[0])
                            self.assertEqual(int.from_bytes(packets[0][4:8], 'big'), rsp)
                        self.assertEqual(self.snapshot(), before)
                        self.assertEqual(self.path.read_bytes(), saved)

    def test_paid_replay_keeps_encoding_and_configuration_errors_visible(self):
        for mid in MODES:
            for error in (struct.error('child skill encoding failure'), KeyError('child skill configuration')):
                with self.subTest(mid=hex(mid), error=type(error).__name__):
                    self.seed()
                    self.paid(mid)
                    before, saved = self.snapshot(), self.path.read_bytes()
                    with patch.object(self.mall, 'snapshot_packets', side_effect=error):
                        with self.assertRaises(type(error)):
                            self.service.handle_request(mid, self.raw[mid])
                    self.assertEqual(self.snapshot(), before)
                    self.assertEqual(self.path.read_bytes(), saved)


def main():
    sys.addaudithook(temp_write_guard)
    if len(sys.argv) == 3 and sys.argv[1] in ('--external-pending', '--external-commit'):
        print(json.dumps(external_update(Path(sys.argv[2]), sys.argv[1] == '--external-pending')))
        return 0
    before, started = input_hashes(), time.monotonic()
    names = [arg for arg in sys.argv[1:] if arg.startswith('test_')]
    suite = (unittest.TestSuite(ChildSkillPendingTests(name) for name in names) if names
             else unittest.defaultTestLoader.loadTestsFromTestCase(ChildSkillPendingTests))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    after = input_hashes()
    report = dict(schema='child-skill-pending-run-20261126-v1', store_version=saves.VERSION,
        tests_run=result.testsRun, success=result.wasSuccessful(),
        elapsed_seconds=round(time.monotonic()-started, 3), sources_stable=before == after,
        source_hashes_before=before, source_hashes_after=after,
        failures=[dict(test=str(t), traceback=trace) for t, trace in result.failures],
        errors=[dict(test=str(t), traceback=trace) for t, trace in result.errors],
        system_temp_only_enforced=True, write_destinations=sorted(WRITES), evidence=EVIDENCE)
    target = Path(tempfile.mkdtemp(prefix='child_skill_pending_run_')) / 'results.json'
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('RESULT_JSON=' + str(target), flush=True)
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
