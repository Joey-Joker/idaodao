"""丢弃回执、会话新鲜度和真实存档故障；库存最终写入仅限系统临时目录。"""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import base64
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
from native_inventory_discard import Discard, discard_rules
from native_items import NormalItem, build_result
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer, PurchaseStore
import native_inventory_store
import native_purchase_store as saves
from role_appearance_store import store_path

ACTOR = 281475032260659
NONCE = 'discard-freshness-20261126'
TEMP = Path(tempfile.gettempdir()).resolve()
REPORT = ROOT / 'static/mall/discard_freshness_20261126.json'
BACKUP = ROOT / 'backups/mall_six_agents_20261125/discard_freshness_20261126'
OBSERVATIONS = {}
WRITE_TARGETS = set()


def temp_writes_only(event, args):
    paths = []
    if event == 'open':
        path, mode, flags = args
        if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            paths = [path]
    elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
        paths = args[:1]
    elif event in ('os.rename', 'os.replace'):
        paths = args[:2]
    for value in paths:
        if isinstance(value, (str, bytes, os.PathLike)):
            path = Path(os.fsdecode(value)).resolve()
            if path != REPORT and not path.is_relative_to(TEMP):
                raise PermissionError('Discard test write outside system temp: ' + str(path))
            WRITE_TARGETS.add(str(path))


def request(count=3, *, position=7, tick=1, actor=ACTOR, callback=77):
    body = struct.pack('>BBHii', 2, 2, position, count, callback)
    return struct.pack('>IIIIQI', 40, 0x3e80, 0, tick, actor, 0x3e80) + body


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


def peer_proposal(peer):
    draft = deepcopy(peer.state)
    draft.wallets['bound_points'] += 37
    draft.items = [i for i in draft.items if (i.container, i.position) != (2, 7)]
    guid = draft.next_guid
    peer._deliver(draft, Offer('discard.external', 1001305, 4, 'points', 0, 1), 1)
    draft.items = [replace(i, position=7) if i.guid == guid else i for i in draft.items]
    return draft


def stage_pending(path, policies):
    peer = PurchaseStore(path, ACTOR, policies)
    draft = peer_proposal(peer)
    original = native_inventory_store.atomic_replace

    def fail_role(source, target):
        if Path(target) == path:
            raise OSError('discard fixture role save failure after durable journal')
        return original(source, target)

    with patch('native_inventory_store.atomic_replace', side_effect=fail_role):
        with saves.purchase_save_guard:
            try:
                saves.commit_family_saves(path.parent, [(peer, draft)])
            except saves.FamilySavePending:
                pass
            else:
                raise AssertionError('Expected a real durable pending transaction')
    journal = path.parent / saves._FAMILY_JOURNAL
    rows = json.loads(journal.read_bytes())
    assert len(rows) == 1 and rows[0][0] == ACTOR
    return dict(committed_sha256=rows[0][2], journal_sha256=hashlib.sha256(journal.read_bytes()).hexdigest())


class DiscardFreshnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        assert discard_rules()[1001913] and discard_rules()[1001305]

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='mall_discard_freshness_')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.events = []
        self.mall, self.handler = self.open()
        self.store = self.mall.store
        self.store._commit(deepcopy(self.store.state))
        self.mall._restore()
        self.raw = request()

    def open(self):
        effect = SimpleNamespace(powers={0: (100, 280), 1: (100, 500)}, ready_at={}, clock=lambda: 100.)
        item = NormalItem(1001913, 5, 12, 7, flags=1)
        owner = SimpleNamespace(actor=ACTOR,
            save_path=store_path(self.root, ACTOR).with_suffix('').with_suffix('.json'),
            bag=SimpleNamespace(items={(2, 7): item}, effect_handler=effect), transfers=SimpleNamespace(stack_limits={}))
        mall = Mall(owner, NONCE, lambda *a, **kw: None, catalog=self.catalog)
        handler = Discard(mall, NONCE, lambda event, **kw: self.events.append((event, kw)))
        self.assertEqual(mall.store.path, store_path(self.root, ACTOR))
        self.assertTrue(mall.store.path.is_relative_to(TEMP))
        return mall, handler

    def snapshot(self, mall=None):
        mall = mall or self.mall
        return (deepcopy(mall.store.state), deepcopy(mall.items.bag.items),
            mall.store.path.read_bytes() if mall.store.path.exists() else None, mall.store.persisted_sha256)

    def send(self, label, raw=None, *, mall=None, handler=None):
        mall, handler = mall or self.mall, handler or self.handler
        raw = self.raw if raw is None else raw
        before = self.snapshot(mall)
        fact = dict(request_hex=raw.hex())
        OBSERVATIONS[self._testMethodName + '.' + label] = fact
        try:
            replies = handler.handle_request(0x3e80, raw)
        except (ValueError, OSError) as error:
            fact.update(raised=type(error).__name__, reason=str(error))
            raise
        else:
            fact.update(opcodes=[hex(opcode(p)) for p in replies],
                results=[struct.unpack_from('>BiIi', p, 12) for p in replies if opcode(p) == 0x3e81],
                snapshot_matches_current_store=[p for p in replies if opcode(p) != 0x3e81] == mall.snapshot_packets())
            for packet in replies:
                self.assertEqual(int.from_bytes(packet[:4], 'big'), len(packet))
            return replies
        finally:
            after = self.snapshot(mall)
            fact.update(state_unchanged=before[0] == after[0], live_bag_unchanged=before[1] == after[1],
                file_unchanged=before[2] == after[2], memory_matches_live_bag=mall.items.bag.items == {(i.container, i.position): i for i in mall.store.state.items},
                persisted_sha256=mall.store.persisted_sha256,
                file_sha256=hashlib.sha256(after[2]).hexdigest() if after[2] is not None else None,
                external_item_in_state=any(i.template_id == 1001305 for i in mall.store.state.items),
                bound_points=mall.store.state.wallets['bound_points'])

    def assert_success(self, replies, tid=1001913, callback=77):
        self.assertEqual(replies[-1], build_result(2, 0, tid, callback))

    def assert_failure(self, replies, callback=77):
        self.assertEqual([opcode(p) for p in replies], [0x3e81])
        action, error, tid, actual_callback = struct.unpack_from('>BiIi', replies[0], 12)
        self.assertEqual((action, error, actual_callback), (2, -120008, callback))

    def fail_reads(self):
        return patch('native_purchase_store._read_purchase_bytes', side_effect=OSError('discard authoritative inventory read failure'))

    def peer_commit(self):
        peer = PurchaseStore(self.store.path, ACTOR, self.catalog.policies)
        peer._commit(peer_proposal(peer))
        return peer

    def pending(self, *, external=True):
        if external:
            result = subprocess.run([sys.executable, '-B', str(Path(__file__).resolve()), '--stage-pending', str(self.store.path)],
                cwd=self.root, check=True, capture_output=True, text=True, encoding='utf-8')
            fact = json.loads(result.stdout)
        else:
            fact = stage_pending(self.store.path, self.catalog.policies)
        journal = self.root / saves._FAMILY_JOURNAL
        self.assertTrue(journal.exists())
        self.assertEqual(hashlib.sha256(journal.read_bytes()).hexdigest(), fact['journal_sha256'])
        OBSERVATIONS[self._testMethodName + '.pending'] = dict(external_process=external, **fact)
        return fact

    def test_current_partial_full_discard_exact_replay_and_cold_load(self):
        self.assert_success(self.send('partial'))
        self.assertEqual(self.store.state.items, [NormalItem(1001913, 5, 9, 7, flags=1)])
        before = self.snapshot()
        self.assert_success(self.send('exact_replay'))
        self.assertEqual(self.snapshot(), before)
        mall, handler = self.open()
        before = self.snapshot(mall)
        self.assert_success(self.send('cold_replay', mall=mall, handler=handler))
        self.assertEqual(self.snapshot(mall), before)
        self.assert_success(self.send('whole_stack', request(0, tick=2), mall=mall, handler=handler))
        self.assertEqual(mall.store.state.items, [])

    def test_committed_replay_uses_current_same_session_slot_contents(self):
        self.assert_success(self.send('commit'))
        self.store._commit(peer_proposal(self.store))
        self.mall._restore()
        before = self.snapshot()
        replies = self.send('reused_slot')
        self.assert_success(replies)
        self.assertEqual(replies[:-1], self.mall.snapshot_packets())
        self.assertEqual(self.snapshot(), before)

    def test_stale_committed_replay_rejects_then_cold_load_uses_current_inventory(self):
        self.assert_success(self.send('commit'))
        self.peer_commit()
        before = self.snapshot()
        self.assert_failure(self.send('stale_replay'))
        self.assertEqual(self.snapshot(), before)
        mall, handler = self.open()
        before = self.snapshot(mall)
        self.assert_success(self.send('cold_replay', mall=mall, handler=handler))
        self.assertEqual(self.snapshot(mall), before)
        self.assertEqual(mall.store.state.items[0].template_id, 1001305)

    def test_stale_new_discard_never_overwrites_peer_inventory_or_wallet(self):
        self.peer_commit()
        before = self.snapshot()
        self.assert_failure(self.send('stale_new'))
        self.assertEqual(self.snapshot(), before)

    def test_new_request_read_io_failure_has_explicit_failure(self):
        before = self.snapshot()
        with self.fail_reads():
            self.assert_failure(self.send('read_failure'))
        self.assertEqual(self.snapshot(), before)

    def test_committed_replay_read_io_failure_has_explicit_failure(self):
        self.assert_success(self.send('commit'))
        before = self.snapshot()
        with self.fail_reads():
            self.assert_failure(self.send('read_failure'))
        self.assertEqual(self.snapshot(), before)

    def test_missing_save_new_request_does_not_recreate_or_discard(self):
        self.store.path.unlink()
        before = self.snapshot()
        self.assert_failure(self.send('missing_new'))
        self.assertEqual(self.snapshot(), before)

    def test_missing_save_committed_replay_never_sends_old_success(self):
        self.assert_success(self.send('commit'))
        self.store.path.unlink()
        before = self.snapshot()
        self.assert_failure(self.send('missing_replay'))
        self.assertEqual(self.snapshot(), before)

    def test_write_failure_preserves_inventory_then_exact_retry_commits_once(self):
        before = self.snapshot()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('discard atomic replacement failure')) as writer:
            self.assert_failure(self.send('write_failure'))
            self.assertEqual(writer.call_count, 1)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(any(event == 'inventory_discard_committed' for event, kw in self.events))
        self.assert_success(self.send('retry'))
        self.assertEqual(self.store.state.items[0].count, 9)
        before = self.snapshot()
        self.assert_success(self.send('retry_deduplicated'))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(len(self.store.state.receipts), 1)

    def test_external_pending_transaction_recovers_before_committed_replay(self):
        self.assert_success(self.send('commit'))
        fact = self.pending()
        old_state, old_bag = deepcopy(self.store.state), deepcopy(self.mall.items.bag.items)
        self.assert_failure(self.send('recover_before_replay'))
        self.assertEqual((self.store.state, self.mall.items.bag.items), (old_state, old_bag))
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(hashlib.sha256(self.store.path.read_bytes()).hexdigest(), fact['committed_sha256'])
        mall, handler = self.open()
        before = self.snapshot(mall)
        self.assert_success(self.send('cold_replay', mall=mall, handler=handler))
        self.assertEqual(self.snapshot(mall), before)

    def test_external_pending_transaction_recovers_before_new_discard(self):
        fact = self.pending()
        self.assert_failure(self.send('recover_before_new'))
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(hashlib.sha256(self.store.path.read_bytes()).hexdigest(), fact['committed_sha256'])
        mall, handler = self.open()
        wallet = dict(mall.store.state.wallets)
        self.assert_success(self.send('current_new', request(1, tick=9), mall=mall, handler=handler), 1001305)
        self.assertEqual(mall.store.state.wallets, wallet)
        self.assertEqual(mall.store.state.items[0].count, 3)

    def test_pending_recovery_write_failure_blocks_committed_replay(self):
        self.assert_success(self.send('commit'))
        self.pending()
        before = self.snapshot()
        journal = self.root / saves._FAMILY_JOURNAL
        raw = journal.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('discard pending recovery write failure')):
            self.assert_failure(self.send('pending_failure'))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(journal.read_bytes(), raw)
        self.assert_failure(self.send('recovered_stale'))
        self.assertFalse(journal.exists())

    def test_pending_recovery_write_failure_blocks_new_discard(self):
        self.pending()
        before = self.snapshot()
        journal = self.root / saves._FAMILY_JOURNAL
        raw = journal.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('discard pending recovery write failure')):
            self.assert_failure(self.send('pending_failure'))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(journal.read_bytes(), raw)

    def test_registered_live_pending_replay_recovers_and_restores_live_bag(self):
        self.assert_success(self.send('commit'))
        fact = self.pending(external=False)
        self.assertNotEqual(self.mall.items.bag.items, {(i.container, i.position): i for i in self.store.state.items})
        replies = self.send('registered_replay')
        self.assert_success(replies)
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(hashlib.sha256(self.store.path.read_bytes()).hexdigest(), fact['committed_sha256'])
        self.assertEqual(replies[:-1], self.mall.snapshot_packets())
        self.assertEqual(self.mall.items.bag.items, {(i.container, i.position): i for i in self.store.state.items})

    def test_registered_live_pending_new_request_preserves_peer_progress(self):
        self.pending(external=False)
        wallet = dict(self.store.state.wallets)
        self.assert_success(self.send('registered_new'), 1001305)
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(self.store.state.wallets, wallet)
        self.assertEqual(self.store.state.items[0].count, 1)
        self.assertEqual(self.mall.items.bag.items, {(i.container, i.position): i for i in self.store.state.items})

    def test_foreign_and_malformed_requests_do_not_read_owned_save(self):
        before = self.snapshot()
        with self.fail_reads():
            for raw in (request(actor=ACTOR + 1), self.raw + bytes(1)):
                with self.subTest(raw=raw.hex()), self.assertRaises(ValueError):
                    self.handler.handle_request(0x3e80, raw)
        self.assertEqual(self.snapshot(), before)

    def test_encoding_error_still_exposes_contract_error_before_commit(self):
        before = self.snapshot()
        with patch.object(self.mall, 'snapshot_packets', side_effect=ValueError('discard packet encoding failure')):
            with self.assertRaisesRegex(ValueError, 'packet encoding failure'):
                self.handler.handle_request(0x3e80, self.raw)
        self.assertEqual(self.snapshot(), before)

    def test_real_career_session_returns_owned_failures_and_preserves_runtime(self):
        from static.test_career_session_integration import CareerSessionTests
        case = CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = case.session.roles.roles[0]
        case.select(case.session, role)
        session = case.session
        mall = session.active[2]
        source = mall.store.state.items[0]
        self.assertTrue(discard_rules()[source.template_id])
        raw = request(1, position=source.position, actor=role['actor_id'])
        self.assert_success(session.handle_request(0x3e80, raw), source.template_id)
        peer = PurchaseStore(mall.store.path, role['actor_id'], self.catalog.policies)
        draft = deepcopy(peer.state)
        draft.wallets['bound_points'] += 13
        peer._commit(draft)
        before, profile = self.snapshot(mall), deepcopy(session.profile)
        role_bytes = (case.root / 'offline_roles.json').read_bytes()
        for label, packet in [('stale_replay', raw), ('stale_new', request(1, position=source.position, tick=2, actor=role['actor_id']))]:
            replies = session.handle_request(0x3e80, packet)
            OBSERVATIONS[self._testMethodName + '.' + label] = dict(opcodes=[hex(opcode(p)) for p in replies])
            self.assert_failure(replies)
        with self.fail_reads():
            self.assert_failure(session.handle_request(0x3e80, raw))
        self.assertEqual(self.snapshot(mall), before)
        self.assertEqual(session.profile, profile)
        self.assertEqual((case.root / 'offline_roles.json').read_bytes(), role_bytes)
        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        mall = cold.active[2]
        before, profile = self.snapshot(mall), deepcopy(cold.profile)
        source = mall.store.state.items[0]
        packet = request(1, position=source.position, tick=3, actor=role['actor_id'])
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('discard full-session write failure')):
            self.assert_failure(cold.handle_request(0x3e80, packet))
        self.assertEqual(self.snapshot(mall), before)
        self.assertEqual(cold.profile, profile)
        self.assertEqual((case.root / 'offline_roles.json').read_bytes(), role_bytes)
        OBSERVATIONS[self._testMethodName + '.runtime_and_files_unchanged'] = True


if __name__ == '__main__':
    sys.addaudithook(temp_writes_only)
    if '--stage-pending' in sys.argv:
        print(json.dumps(stage_pending(Path(sys.argv[-1]), MallCatalog().policies)))
    else:
        phase = sys.argv[sys.argv.index('--phase') + 1] if '--phase' in sys.argv else 'after'
        started = time.perf_counter()
        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(DiscardFreshnessTests))
        if '--write-evidence' in sys.argv:
            data = json.loads(REPORT.read_bytes()) if REPORT.exists() else {}
            manifest = json.loads((BACKUP / 'manifest.json').read_bytes())
            sources = ['native_inventory_discard.py', *[r['path'] for r in manifest['readonly_sources']]]
            dependencies = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in manifest['purchase_dependency_paths']}
            run = dict(tests_run=result.testsRun, failures=len(result.failures), errors=len(result.errors), passed=result.wasSuccessful(),
                seconds=round(time.perf_counter() - started, 3), observations=OBSERVATIONS,
                failures_and_errors=[dict(test=t.id(), traceback=trace) for t, trace in [*result.failures, *result.errors]],
                source_hashes={p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in sources},
                purchase_dependency_drift={p: dict(before=manifest['purchase_dependency_snapshots'][p], current=h) for p, h in dependencies.items() if manifest['purchase_dependency_snapshots'][p] != h},
                inventory_final_targets_system_temp_only=True, production_consumer_methods_replaced=False,
                actual_write_targets=sorted(WRITE_TARGETS - {str(REPORT)}), live_saves_used=False, shared_service_restarted=False)
            data.update(task='discard_freshness_20261126', backup=BACKUP.relative_to(ROOT).as_posix(),
                actual_modified_paths=['native_inventory_discard.py', 'static/test_mall_discard_freshness_20261126.py', 'static/mall/discard_freshness_20261126.json'],
                test_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
            data.setdefault('runs', {})[phase] = run
            REPORT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + chr(10), encoding='utf-8')
        raise SystemExit(0 if result.wasSuccessful() else 1)
