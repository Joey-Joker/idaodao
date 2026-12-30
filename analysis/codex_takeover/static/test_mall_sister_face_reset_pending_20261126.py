"""洗颜丸7B27真实pending边界；所有角色与运行产物仅写系统临时目录。"""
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
from native_system_chat import SYSTEM_NOTICE
from role_appearance_store import store_path

ACTOR = 0x10000034FA055
STAMP = 1795680000
PILL, BONUS = 150400, 1001305
POLICIES = {tid: saves.ItemPolicy('normal', 9999, allowed_flags=(0, 1))
            for tid in (PILL, BONUS)}
TEMP_ROOT = Path(tempfile.gettempdir()).resolve()
WRITES, EVIDENCE = set(), {}


def temp_write_guard(event, args):
    def allowed(path):
        if isinstance(path, (str, bytes, os.PathLike)):
            path = Path(os.fsdecode(path)).resolve()
            if not path.is_relative_to(TEMP_ROOT):
                raise PermissionError('洗颜丸专项仅可写系统临时目录：' + str(path))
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
        'role_appearance_store.py', 'achievement_events.py', 'career_session.py',
        'static/test_mall_sister_face_reset_pending_20261126.py',
        'static/companions/test_native_children.py', 'static/companions/offline_child_model.json']
    paths.extend(p.relative_to(ROOT).as_posix()
                 for p in sorted((ROOT / 'static/companions').glob('Child*_0_rows.json')))
    return {path: digest(ROOT / path) for path in paths}


def changed_model(model, value):
    result = bytearray.fromhex(model)
    struct.pack_into('>f', result, 36, value)
    return bytes(result)


def external_update(path, pending):
    store = saves.PurchaseStore(path, ACTOR, POLICIES, wall_clock=lambda: STAMP)
    before = path.read_bytes()
    proposed = deepcopy(store.state)
    proposed.wallets['bound_points'] += 13
    child = proposed.children['children'][0]
    child['powers'][10][0] += 7
    child['model'] = changed_model(child['model'], 0.75).hex()
    proposed.items.append(NormalItem(BONUS, 101, 1, 10, flags=1))
    proposed.next_guid = max(proposed.next_guid, 102)
    replace = native_inventory_store.atomic_replace

    def fail_role(source, target):
        if Path(target) == path:
            raise OSError('face reset isolated final role replacement failed')
        return replace(source, target)

    with patch('native_inventory_store.atomic_replace', side_effect=fail_role if pending else replace):
        try:
            with saves.purchase_save_guard:
                saves.commit_family_saves(path.parent, [(store, proposed)])
        except saves.FamilySavePending:
            if not pending:
                raise
        else:
            assert not pending, 'expected durable pending transaction'
    journal = path.parent / saves._FAMILY_JOURNAL
    assert journal.exists() == pending
    if pending:
        assert path.read_bytes() == before
    return dict(before_sha256=hashlib.sha256(before).hexdigest(),
        committed_sha256=store.persisted_sha256, on_disk_sha256=digest(path),
        journal_path=str(journal), journal_sha256=digest(journal) if pending else None,
        wallet=proposed.wallets['bound_points'], trust=child['powers'][10][0],
        model=child['model'], pending=pending, store_version=saves.VERSION,
        input_hashes=input_hashes(), write_destinations=sorted(WRITES))


class SisterFaceResetPendingTests(unittest.TestCase):
    def setUp(self):
        EVIDENCE[self.id()] = []

    def seed(self):
        temporary = tempfile.TemporaryDirectory(prefix='sister_face_reset_role_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = store_path(self.root, ACTOR)
        self.events = []
        self.attach((NormalItem(PILL, 1, 3, 0, flags=1),))
        proposed = deepcopy(self.store.state)
        child = child_adoption.new_child(dict(name='洗颜隔离', nickname='师兄',
            trend=3, powers=[6, 9]), slot=1, rid=0x100000020055, now=STAMP, career=5)
        child['flavor'] = [1, 0, 14, STAMP]
        sibling = deepcopy(child)
        sibling.update(index=2, rid=child['rid'] + 1, name='旁观师妹')
        proposed.children['children'].extend([child, sibling])
        proposed.children['care_updated'] = {str(c['rid']): child_care.daily_boundary(STAMP)
                                            for c in (child, sibling)}
        self.store._commit(proposed)
        self.mall._restore()
        self.raw = self.request(101, 0.25)

    def attach(self, initial=()):
        effect = SimpleNamespace(powers={0: (280, 280), 1: (500, 500)},
                                 ready_at={}, clock=lambda: STAMP)
        items = SimpleNamespace(actor=ACTOR, save_path=self.path.with_suffix(''),
            bag=SimpleNamespace(items={(i.container, i.position): i for i in initial}, effect_handler=effect),
            transfers=SimpleNamespace(stack_limits={}))
        emit = lambda event, **fields: self.events.append(dict(event=event, **fields))
        self.mall = Mall(items, 'sister-face-pending-isolation', emit,
            catalog=SimpleNamespace(policies=POLICIES, products={}),
            role=dict(actor_id=ACTOR, career=5, level=120))
        self.store = self.mall.store
        self.assertEqual(self.store.path, self.path)
        self.store.wall_clock = lambda: STAMP
        self.service = native_children.NativeChildren(self.mall,
            dict(actor_id=ACTOR, career=5, level=120), emit)

    def request(self, sequence, value):
        model = changed_model(self.store.state.children['children'][0]['model'], value)
        body = struct.pack('>i', 1) + model + struct.pack('>i', PILL)
        return struct.pack('>IIQQI', 28 + len(body), protocol.RESET_MODEL_REQ,
                           sequence, ACTOR, protocol.RESET_MODEL_REQ) + body

    def snapshot(self):
        return deepcopy(self.store.state), deepcopy(self.mall.items.bag.items)

    def fact(self):
        disk = json.loads(self.path.read_text(encoding='utf-8'))
        state = self.store.state
        child = state.children['children'][0]
        return dict(on_disk_sha256=digest(self.path), session_sha256=self.store.persisted_sha256,
            journal_exists=(self.root / saves._FAMILY_JOURNAL).exists(),
            pill_count=sum(i.count for i in state.items if i.template_id == PILL),
            bonus_count=sum(i.count for i in state.items if i.template_id == BONUS),
            trust=child['powers'][10][0], model=child['model'],
            wallet=state.wallets['bound_points'], disk_wallet=disk['wallets']['bound_points'],
            disk_model=disk['children']['children'][0]['model'],
            disk_trust=disk['children']['children'][0]['powers'][10][0],
            disk_bonus_count=sum(i['count'] for i in disk['items'] if i['template_id'] == BONUS),
            receipt_count=sum(key.startswith('child.face.') for key in state.receipts))

    def send(self):
        before = self.fact()
        packets = self.service.handle_request(protocol.RESET_MODEL_REQ, self.raw)
        reply, = [p for p in packets if int.from_bytes(p[4:8], 'big') == protocol.RESET_MODEL_RSP]
        self.assertTrue(all(int.from_bytes(p[:4], 'big') == len(p) for p in packets))
        result = struct.unpack_from('>ii', reply, 12)
        observation = dict(before=before, after=self.fact(), request_hex=self.raw.hex(),
            index=result[0], result=result[1], reply_hex=reply.hex(),
            opcodes=[hex(int.from_bytes(p[4:8], 'big')) for p in packets],
            model_syncs=[p[16:].hex() for p in packets if int.from_bytes(p[4:8], 'big') == protocol.MODEL_SYNC])
        EVIDENCE[self.id()].append(dict(request=observation))
        return packets, observation

    def success(self, packets, observation):
        self.assertEqual((observation['index'], observation['result']), (1, 0), observation)
        self.assertEqual(observation['model_syncs'], [self.fact()['model']])
        self.assertIn(protocol.build_model_sync(self.store.state.children['children'][0]), packets)
        self.assertTrue(all(p in packets for p in self.mall.snapshot_packets()))

    def rejected(self, packets, observation):
        self.assertEqual((observation['index'], observation['result']), (1, -120008), observation)
        self.assertEqual(observation['opcodes'], ['0x7b28', hex(SYSTEM_NOTICE)])
        self.assertEqual(observation['model_syncs'], [])

    def paid(self):
        before = self.fact()
        self.success(*self.send())
        self.assertEqual(self.fact()['pill_count'], before['pill_count'] - 1)
        self.assertEqual(self.fact()['receipt_count'], before['receipt_count'] + 1)

    def external(self, pending):
        output = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(Path(__file__).resolve()),
            '--external-pending' if pending else '--external-commit', str(self.path)],
            capture_output=True, text=True, encoding='utf-8', check=True)
        fact = json.loads(output.stdout)
        EVIDENCE[self.id()].append(dict(external_process=fact))
        self.assertEqual(fact['before_sha256'], self.store.persisted_sha256)
        self.assertNotEqual(fact['committed_sha256'], self.store.persisted_sha256)
        self.assertEqual(fact['input_hashes'], input_hashes())
        return fact

    def test_normal_exact_replay_and_cold_login_preserve_latest_model_once_only(self):
        self.seed()
        sibling = deepcopy(self.store.state.children['children'][1])
        self.paid()
        original = self.raw
        before, saved = self.snapshot(), self.path.read_bytes()
        self.success(*self.send())
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.raw = self.request(102, 0.5)
        self.paid()
        self.raw = original
        self.attach()
        before, saved = self.snapshot(), self.path.read_bytes()
        self.success(*self.send())
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.fact()['pill_count'], 1)
        self.assertEqual(self.store.state.children['children'][1], sibling)
        self.assertEqual(struct.unpack_from('>f', bytes.fromhex(self.fact()['model']), 36)[0], 0.5)

    def test_external_completed_commit_rejects_new_and_exact_replay(self):
        for paid in (False, True):
            with self.subTest(paid=paid):
                self.seed()
                if paid:
                    self.paid()
                peer = self.external(False)
                before, saved = self.snapshot(), self.path.read_bytes()
                self.rejected(*self.send())
                self.assertEqual(self.snapshot(), before)
                self.assertEqual(self.path.read_bytes(), saved)
                self.attach()
                if paid:
                    self.success(*self.send())
                    self.assertEqual(self.fact()['model'], peer['model'])
                else:
                    self.paid()
                self.assertEqual(self.fact()['wallet'], peer['wallet'])
                self.assertEqual(self.fact()['trust'], peer['trust'])
                self.assertEqual(self.fact()['bonus_count'], 1)

    def test_pending_new_request_recovers_then_rejects_without_overwriting_external_progress(self):
        self.seed()
        peer = self.external(True)
        before = self.snapshot()
        self.rejected(*self.send())
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(digest(self.path), peer['committed_sha256'])
        self.attach()
        self.paid()
        self.assertEqual(self.fact()['wallet'], peer['wallet'])
        self.assertEqual(self.fact()['trust'], peer['trust'])
        self.assertEqual(self.fact()['bonus_count'], 1)

    def test_pending_exact_replay_recovers_then_rejects_stale_model_and_inventory(self):
        self.seed()
        self.paid()
        peer = self.external(True)
        before = self.snapshot()
        self.rejected(*self.send())
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(digest(self.path), peer['committed_sha256'])
        self.attach()
        before, saved = self.snapshot(), self.path.read_bytes()
        self.success(*self.send())
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.fact()['model'], peer['model'])
        self.assertEqual(self.fact()['bonus_count'], 1)

    def test_pending_recovery_io_rejects_new_and_replay_without_snapshot(self):
        for paid in (False, True):
            with self.subTest(paid=paid):
                self.seed()
                if paid:
                    self.paid()
                peer = self.external(True)
                before, saved = self.snapshot(), self.path.read_bytes()
                replace = native_inventory_store.atomic_replace

                def fail_role(source, target):
                    if Path(target) == self.path:
                        raise OSError('face reset recovery role replacement failed')
                    return replace(source, target)

                with patch('native_inventory_store.atomic_replace', side_effect=fail_role):
                    self.rejected(*self.send())
                self.assertEqual(self.snapshot(), before)
                self.assertEqual(self.path.read_bytes(), saved)
                journal = self.root / saves._FAMILY_JOURNAL
                self.assertTrue(journal.exists())
                self.assertEqual(digest(journal), peer['journal_sha256'])
                self.rejected(*self.send())
                self.assertEqual(digest(self.path), peer['committed_sha256'])

    def test_read_io_rejects_new_and_replay_and_retry_preserves_state(self):
        for paid in (False, True):
            with self.subTest(paid=paid):
                self.seed()
                if paid:
                    self.paid()
                before, saved = self.snapshot(), self.path.read_bytes()
                original = Path.open
                failures = []

                def failed_open(path, *args, **kwargs):
                    mode = args[0] if args else kwargs.get('mode', 'r')
                    if path == self.path and mode == 'rb':
                        failures.append(str(path))
                        raise OSError('face reset authoritative read failed')
                    return original(path, *args, **kwargs)

                with patch.object(Path, 'open', new=failed_open):
                    packets = self.service.handle_request(protocol.RESET_MODEL_REQ, self.raw)
                self.assertEqual(failures, [str(self.path)])
                self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets], [protocol.RESET_MODEL_RSP, SYSTEM_NOTICE])
                self.assertEqual(packets[0][12:], struct.pack('>ii', 1, -120008))
                EVIDENCE[self.id()].append(dict(paid=paid, read_failures=failures,
                    opcodes=['0x7b28', hex(SYSTEM_NOTICE)], result=-120008))
                self.assertEqual(self.snapshot(), before)
                self.assertEqual(self.path.read_bytes(), saved)
                self.success(*self.send())
                self.assertEqual(self.fact()['pill_count'], 2)

    def test_encoding_and_configuration_errors_keep_original_propagation_contract(self):
        self.seed()
        with patch.object(protocol, 'build_model_sync', side_effect=struct.error('face sync encoding failure')):
            with self.assertRaisesRegex(struct.error, 'face sync encoding failure'):
                self.service.handle_request(protocol.RESET_MODEL_REQ, self.raw)
        self.assertEqual((self.fact()['pill_count'], self.fact()['receipt_count']), (2, 1))
        before, saved = self.snapshot(), self.path.read_bytes()
        with patch.object(self.store, '_receipt_lines', side_effect=KeyError('receipt configuration')):
            with self.assertRaisesRegex(KeyError, 'receipt configuration'):
                self.service.handle_request(protocol.RESET_MODEL_REQ, self.raw)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.success(*self.send())
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.raw = self.request(103, 0.5)
        with patch.object(self.store, '_consume_exchange_items', side_effect=KeyError('item configuration')):
            with self.assertRaisesRegex(KeyError, 'item configuration'):
                self.service.handle_request(protocol.RESET_MODEL_REQ, self.raw)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.path.read_bytes(), saved)
        EVIDENCE[self.id()].append(dict(struct_error_propagated_after_original_commit=True,
            exact_retry_does_not_consume_again=True, replay_and_new_key_errors_propagated=True))


def main():
    sys.addaudithook(temp_write_guard)
    if len(sys.argv) == 3 and sys.argv[1] in ('--external-pending', '--external-commit'):
        print(json.dumps(external_update(Path(sys.argv[2]), sys.argv[1] == '--external-pending')))
        return 0
    before, started = input_hashes(), time.monotonic()
    run_dir = Path(tempfile.mkdtemp(prefix='sister_face_reset_pending_'))
    if '--legacy-reset' in sys.argv:
        sys.path.insert(0, str(ROOT / 'static/mall'))
        sys.path.insert(0, str(ROOT / 'static/companions'))
        from test_native_children import NativeChildrenTests
        suite = unittest.TestSuite([NativeChildrenTests(
            'test_shop_face_pill_only_changes_selected_child_and_replays_without_consuming')])
    else:
        selected = [arg for arg in sys.argv[1:] if arg.startswith('test_')]
        suite = (unittest.TestSuite(SisterFaceResetPendingTests(name) for name in selected) if selected
                 else unittest.defaultTestLoader.loadTestsFromTestCase(SisterFaceResetPendingTests))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    after = input_hashes()
    report = dict(schema='sister-face-reset-pending-run-20261126-v1',
        mode='actual_production_source', legacy_reset='--legacy-reset' in sys.argv,
        store_version=saves.VERSION, tests_run=result.testsRun, success=result.wasSuccessful(),
        elapsed_seconds=round(time.monotonic() - started, 3),
        failures=[dict(test=str(test), traceback=trace) for test, trace in result.failures],
        errors=[dict(test=str(test), traceback=trace) for test, trace in result.errors],
        source_hashes_before=before, source_hashes_after=after, sources_stable=before == after,
        system_temp_only_enforced=True, write_destinations=sorted(WRITES), evidence=EVIDENCE)
    target = run_dir / 'results.json'
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + chr(10), encoding='utf-8')
    print('RESULT_JSON=' + str(target), flush=True)
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
