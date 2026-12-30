"""0496真实owner入口新鲜度；所有角色、journal和备份仅写系统临时目录。"""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace as NS
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import equipment_protocol as protocol
import native_equipment
import native_inventory_store
import native_purchase_store as saves
from native_cultivation import Cultivation
from native_mall import Mall
from native_mall_catalog import MallCatalog
from role_appearance_store import store_path
from equipment_state import active_container
from static.test_mall_key_box_receipt_freshness_20261126 import temp_writes_only

ACTOR = 281475032260659
NONCE = 'equipment0496-local-20261126'
OBSERVATIONS = []
SOURCES = ('native_cultivation.py', 'native_equipment.py', 'equipment_protocol.py',
           'native_purchase_store.py', 'native_inventory_store.py', 'native_items.py',
           'native_mall.py', 'native_affix.py', 'native_affix_refine.py')


def source_hashes():
    return {name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in SOURCES}


def request(selected=8, tick=101):
    return struct.pack('>IIIIQIB', 29, 0x496, 0, tick, ACTOR, 0x496, selected)


def mid(raw):
    return int.from_bytes(raw[4:8], 'big')


def send(engine, raw):
    return engine.handle_request(0x496, raw)


def attach(root, nonce=NONCE, events=None):
    path = store_path(root, ACTOR)
    effect = NS(powers={0: (100, 280), 1: (100, 500)}, ready_at={}, clock=lambda: 100.)
    owner = NS(actor=ACTOR, save_path=path.with_name(path.name.removesuffix('.mall.json')+'.json'),
               bag=NS(items={}, effect_handler=effect), transfers=NS(stack_limits={}))
    def emit(kind, **fields):
        if events is not None:
            events.append((kind, fields))
    mall = Mall(owner, nonce, emit, catalog=MallCatalog())
    if not path.exists():
        mall.persist()
    engine = Cultivation(mall, dict(actor_id=ACTOR, career=5, level=200), nonce, emit,
                         adapters={'equipment': native_equipment})
    return mall, engine


def checked(engine, raw, selected):
    reply = send(engine, raw)
    ack = next(row for row in reply if mid(row) == 0x497)
    if ack != protocol.switch_page(selected):
        raise AssertionError('real 0496 request rejected: '+ack.hex())
    return reply


def peer_action(root, pending):
    mall, engine = attach(root, 'equipment0496-external-20261126')
    store = mall.store
    assert active_container(store.state.cultivation['equipment']) == 8
    raw = request(1, 202)
    if pending:
        writer = native_inventory_store.atomic_replace
        def fail_role(source, target):
            assert Path(target).resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
            if Path(target).resolve() == store.path.resolve():
                raise OSError('injected role write failure after durable equipment journal')
            return writer(source, target)
        def journal_commit(proposed):
            with saves.purchase_save_guard:
                saves.commit_family_saves(root, [(store, proposed)])
        with patch.object(store, '_commit', side_effect=journal_commit), patch(
                'native_inventory_store.atomic_replace', side_effect=fail_role):
            reply = send(engine, raw)
        assert reply == [protocol.switch_page(1, -120008)]
        assert (root/saves._FAMILY_JOURNAL).is_file()
        assert json.loads(store.path.read_bytes())['cultivation']['equipment']['active_container'] == 8
    else:
        checked(engine, raw, 1)
        assert active_container(store.state.cultivation['equipment']) == 1
    return dict(pending=pending, selected=1, reply_ids=[f'{mid(row):04X}' for row in reply] if pending else ['0497'])


class Equipment0496FreshnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.addaudithook(temp_writes_only)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='mall_equipment0496_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.events = []
        self.mall, self.engine = attach(self.root, events=self.events)
        self.store = self.mall.store
        self.path = self.store.path
        self.raw = request()

    def warm(self):
        return checked(self.engine, self.raw, 8)

    def memory(self):
        return (deepcopy(self.store.state), deepcopy(self.mall.items.bag.items),
                tuple(self.mall.items.equipment), self.mall.items.active_equipment_container,
                self.store.persisted_sha256)

    def external(self, pending=False):
        result = subprocess.run([sys.executable, '-B', str(Path(__file__).resolve()),
                                 '--peer', str(self.root), str(int(pending))],
                                check=True, capture_output=True, text=True, encoding='utf-8')
        return json.loads(result.stdout)

    def rejected(self, reply, selected=8):
        self.assertEqual([mid(row) for row in reply], [0x497])
        self.assertEqual(reply, [protocol.switch_page(selected, -120008)])
        self.assertEqual(len(reply[0]), 17)

    def record(self, **fields):
        OBSERVATIONS.append(dict(test=self._testMethodName, **fields))

    def test_normal_choice_exact_retransmit_same_session_late_retry_and_cold_read(self):
        first = self.warm()
        self.assertEqual(next(row for row in first if mid(row) == 0x492), protocol.page_info(8))
        before, saved = self.memory(), self.path.read_bytes()
        with patch.object(self.store, '_commit', side_effect=AssertionError('exact retry committed')):
            self.assertEqual(send(self.engine, self.raw), first)
        self.assertEqual((self.memory(), self.path.read_bytes()), (before, saved))
        checked(self.engine, request(1, 102), 1)
        latest = self.path.read_bytes()
        replay = send(self.engine, self.raw)
        self.assertEqual(next(row for row in replay if mid(row) == 0x497), protocol.switch_page(1))
        self.assertEqual(next(row for row in replay if mid(row) == 0x492), protocol.page_info(1))
        cold, engine = attach(self.root)
        self.assertEqual(active_container(cold.store.state.cultivation['equipment']), 1)
        with patch.object(cold.store, '_commit', side_effect=AssertionError('cold retry committed')):
            self.assertEqual(send(engine, self.raw), replay)
        self.assertEqual(self.path.read_bytes(), latest)
        self.record(status='healthy_control', ack_length=17, info_length=29, exact_retry_writes=0,
                    late_and_cold_selected=1)

    def test_external_commit_rejects_old_success_receipt(self):
        self.warm()
        self.external()
        self.assertEqual(json.loads(self.path.read_bytes())['cultivation']['equipment']['active_container'], 1)
        before, saved = self.memory(), self.path.read_bytes()
        with patch.object(self.store, '_commit', side_effect=AssertionError('old receipt committed')), patch.object(
                native_equipment, 'quote', side_effect=AssertionError('stale request reached quote')):
            self.rejected(send(self.engine, self.raw))
        self.assertEqual((self.memory(), self.path.read_bytes()), (before, saved))
        cold, engine = attach(self.root)
        self.assertEqual(active_container(cold.store.state.cultivation['equipment']), 1)
        reply = send(engine, self.raw)
        self.assertEqual(next(row for row in reply if mid(row) == 0x497), protocol.switch_page(1))
        self.assertEqual(self.path.read_bytes(), saved)
        self.record(status='fixed_old_receipt', old_memory=8, disk_and_cold=1,
                    reply_hex=protocol.switch_page(8, -120008).hex(), stale_snapshot_packets=0)

    def test_real_pending_recovers_before_rejecting_old_success_receipt(self):
        self.warm()
        self.external(pending=True)
        journal = self.root/saves._FAMILY_JOURNAL
        self.assertTrue(journal.is_file())
        before, saved = self.memory(), self.path.read_bytes()
        self.rejected(send(self.engine, self.raw))
        self.assertFalse(journal.exists())
        self.assertNotEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.memory(), before)
        cold, _ = attach(self.root)
        self.assertEqual(active_container(cold.store.state.cultivation['equipment']), 1)
        self.record(status='fixed_pending_recovery', role_before=8, recovered_and_cold=1,
                    stale_receipt_rejected=True, journal_removed=True)

    def test_pending_recovery_io_failure_preserves_journal_and_rejects(self):
        self.warm()
        self.external(pending=True)
        journal = self.root/saves._FAMILY_JOURNAL
        pending = journal.read_bytes()
        before, saved = self.memory(), self.path.read_bytes()
        writer = native_inventory_store.atomic_replace
        attempts = []
        def fail_role(source, target):
            self.assertTrue(Path(target).resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()))
            if Path(target).resolve() == self.path.resolve():
                attempts.append(str(target))
                raise OSError('injected equipment pending recovery I/O failure')
            return writer(source, target)
        with patch('native_inventory_store.atomic_replace', side_effect=fail_role):
            self.rejected(send(self.engine, self.raw))
        self.assertEqual(len(attempts), 1)
        self.assertEqual((self.memory(), self.path.read_bytes(), journal.read_bytes()), (before, saved, pending))
        self.rejected(send(self.engine, self.raw))
        self.assertFalse(journal.exists())
        cold, _ = attach(self.root)
        self.assertEqual(active_container(cold.store.state.cultivation['equipment']), 1)
        self.record(status='fixed_pending_io_failure', failed_recovery_attempts=1,
                    journal_preserved_on_error=True, recovery_after_io_restored=True)

    def test_role_read_io_failure_rejects_cached_receipt_before_quote(self):
        self.warm()
        before, saved = self.memory(), self.path.read_bytes()
        original_open = Path.open
        attempts = []
        def fail_role(path, *args, **kwargs):
            if path.resolve() == self.path.resolve():
                attempts.append(str(path))
                raise OSError('injected equipment role read I/O failure')
            return original_open(path, *args, **kwargs)
        with patch.object(Path, 'open', new=fail_role), patch.object(
                native_equipment, 'quote', side_effect=AssertionError('quote before read check')):
            self.rejected(send(self.engine, self.raw))
        self.assertEqual(len(attempts), 1)
        self.assertEqual((self.memory(), self.path.read_bytes()), (before, saved))
        self.record(status='fixed_read_io_failure', role_read_attempts=1, stale_snapshot_packets=0)

    def test_invalid_choice_and_role_write_failure_use_original_failure_atomically(self):
        self.warm()
        before, saved = self.memory(), self.path.read_bytes()
        self.rejected(send(self.engine, request(2, 401)), selected=2)
        with patch('native_purchase_store.os.replace', side_effect=OSError('injected equipment save I/O failure')):
            self.rejected(send(self.engine, request(1, 402)), selected=1)
        self.assertEqual((self.memory(), self.path.read_bytes()), (before, saved))
        self.record(status='existing_failure_contract_preserved', invalid_selected=2,
                    role_save_error_returned_as_native_ack=True, role_unchanged=True)

    def test_success_snapshot_binary_encoding_error_still_propagates(self):
        self.warm()
        before, saved = self.memory(), self.path.read_bytes()
        with patch.object(native_equipment, 'page_info', side_effect=struct.error('injected page encoder defect')):
            with self.assertRaisesRegex(struct.error, 'injected page encoder defect'):
                send(self.engine, self.raw)
        self.assertEqual((self.memory(), self.path.read_bytes()), (before, saved))
        self.record(status='encoding_error_exposed', error_type='struct.error')

    def test_failure_encoder_errors_are_not_swallowed(self):
        self.warm()
        before, saved = self.memory(), self.path.read_bytes()
        for kind in (ValueError, OSError):
            with self.subTest(error=kind.__name__), patch.object(self.store, 'assert_current_save',
                    side_effect=OSError('injected preflight read error')), patch.object(
                    native_equipment, 'page_failure', side_effect=kind('injected failure encoder defect')):
                with self.assertRaisesRegex(kind, 'injected failure encoder defect'):
                    send(self.engine, self.raw)
        self.assertEqual((self.memory(), self.path.read_bytes()), (before, saved))
        self.record(status='failure_encoder_errors_exposed', error_types=['ValueError', 'OSError'])


if __name__ == '__main__':
    sys.addaudithook(temp_writes_only)
    if len(sys.argv) > 1 and sys.argv[1] == '--peer':
        print(json.dumps(peer_action(Path(sys.argv[2]), bool(int(sys.argv[3])))))
    else:
        before = source_hashes()
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(Equipment0496FreshnessTests)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        print(json.dumps(dict(tests=result.testsRun, failures=len(result.failures), errors=len(result.errors),
                              observations=OBSERVATIONS, sources_before=before, sources_after=source_hashes()),
                         ensure_ascii=False))
        sys.exit(not result.wasSuccessful())
