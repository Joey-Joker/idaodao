"""一个真实Mall/duel提交现场，由独立隔离Python进程冷恢复。"""
import base64
import copy
from datetime import datetime, timezone, timedelta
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

CORE = Path(__file__).resolve().parents[1]
SCRIPT = Path(__file__).resolve()
PREFIX = CORE / 'static/mall/mall_duel_pending_restart_20261126'
REPORT, LOG, MANIFEST = (PREFIX.with_suffix(s) for s in ('.json', '.log', '.sha256'))
PRIOR = [CORE / 'static/test_mall_duel_pending_cross_20261126.py', *[
    CORE / ('static/mall/mall_duel_pending_cross_20261126' + suffix)
    for suffix in ('.json', '.log', '.sha256')]]
EXPECTED = {
    'native_purchase_store.py': '1611dc01d05f0f2a1a33ab782cb60e51e146db0d58cfb9af65e4dabe5f759bd1',
    'achievement_duel_store.py': '3f6980027dc183e57f05bfbf323052fd72d8498dbe93dd3d0407a9e7ed1bc928',
}
SOURCE_NAMES = (*EXPECTED, 'native_mall.py', 'native_mall_catalog.py', 'career_session.py')
ACTOR, OTHER = 0x1000000000093, 0x1000000000094
NONCE = 'mall-duel-pending-restart-original-nonce'
WALLETS = {'points': 100000, 'bound_points': 100000, 'score': 0}
ITEM, PRICE = 9554009, 4800
BUYER_FILE = 'buyer.legacy.mall.json'
OUTBOX = 'offline_achievement_duel.outbox.json'
JOURNAL = 'offline_achievement_duel.pending.json'
NL = chr(10)
ZONE = timezone(timedelta(hours=8))
CASE = {}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class TempBoundary:
    def __init__(self, artifacts=()):
        self.root = Path(tempfile.gettempdir()).resolve()
        self.artifacts = {Path(p).resolve() for p in artifacts}
        self.inputs, self.writes, self.targets = {}, set(), set()
        self.blocked, self.hashing, self.allowed_child = [], False, None

    def require_temp(self, path):
        path = Path(os.fsdecode(path)).resolve()
        if not path.is_relative_to(self.root):
            self.blocked.append(str(path))
            raise AssertionError('outside system Temp: ' + str(path))
        return path

    def __call__(self, event, args):
        if event == 'open' and isinstance(args[0], (str, bytes, os.PathLike)):
            path = Path(os.fsdecode(args[0])).resolve()
            writing = any(c in (args[1] or '') for c in 'wax+') or bool(
                args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
            if writing:
                if path not in self.artifacts:
                    self.require_temp(path)
                self.writes.add(str(path))
            elif (not self.hashing and path.is_relative_to(CORE)
                  and path not in self.artifacts and path not in self.inputs and path.is_file()):
                self.hashing = True
                try:
                    self.inputs[path] = digest(path)
                finally:
                    self.hashing = False
        elif event == 'os.rename':
            self.require_temp(args[0])
            self.targets.add(str(self.require_temp(args[1])))
        elif event in ('os.mkdir', 'os.rmdir', 'os.remove'):
            self.require_temp(args[0])
        elif event == 'subprocess.Popen':
            expected = (subprocess.list2cmdline(self.allowed_child)
                        if self.allowed_child is not None and isinstance(args[1], str)
                        else self.allowed_child)
            if expected is None or args[1] != expected:
                raise AssertionError('unexpected subprocess: ' + repr(args[:2]))

    def evidence(self):
        paths = list(self.inputs)
        after = {path: digest(path) for path in paths}
        return {'system_temp': str(self.root), 'blocked': self.blocked,
            'write_paths': sorted(self.writes), 'actual_os_replace_targets': sorted(self.targets),
            'artifact_exceptions': sorted(map(str, self.artifacts)),
            'input_sha256_before': {str(p): self.inputs[p] for p in paths},
            'input_sha256_after': {str(p): after[p] for p in paths},
            'input_drifts': {str(p): {'before': self.inputs[p], 'after': after[p]}
                             for p in paths if self.inputs[p] != after[p]}}


def packet():
    body = struct.pack('>Bi', 0, 1) + struct.pack('>iiiB', 80, 1, PRICE, 0)
    body += bytes(5) + struct.pack('>ii', -1, 0)
    return struct.pack('>IIIIQI', 28 + len(body), 0x3a6b, 0, 19, ACTOR, 0x3a6b) + body


def receipt_key():
    return NONCE + ':' + hashlib.sha256(packet()).hexdigest()


def open_mall(root, events):
    from native_mall import Mall
    from native_mall_catalog import MallCatalog
    from native_purchase_store import PurchaseStore
    effect = SimpleNamespace(powers={0: (280, 280), 1: (500, 500)},
                             ready_at={}, clock=lambda: 100.)
    items = SimpleNamespace(actor=ACTOR, save_path=root / 'buyer.legacy.json',
                bag=SimpleNamespace(items={}, effect_handler=effect),
                transfers=SimpleNamespace(stack_limits={}))
    catalog = MallCatalog()
    assert catalog.products[80]['items'] == [{'template_id': ITEM, 'count': 1}]
    assert catalog.products[80]['price'] == PRICE and 80 not in catalog.promotions
    mall = Mall(items, NONCE, lambda event, **kw: events.append((event, kw)),
                catalog=catalog, wallets=WALLETS)
    mall.store.wall_clock = lambda: 1795658400.
    assert type(mall) is Mall and type(mall.store) is PurchaseStore
    assert PurchaseStore._serialize.__module__ == 'native_purchase_store'
    assert mall.store.path == root / BUYER_FILE
    return mall


def checkout(mall, events, new_commit):
    replies = mall.handle_request(0x3a6b, packet())
    acks = [p for p in replies if int.from_bytes(p[4:8], 'big') == 0x3a6c]
    assert len(acks) == 1 and struct.unpack_from('>i', acks[0], 12)[0] == 0
    event, data = events[-1]
    assert event == 'mall_purchase' and data['error'] == 0 and data['new_commit'] is new_commit
    return {'mid': '0x3a6c', 'error': 0, 'new_commit': new_commit,
            'sha256': hashlib.sha256(acks[0]).hexdigest()}


def paid_state(mall):
    state = mall.store.state
    assert state.wallets == {**WALLETS, 'points': WALLETS['points'] - PRICE}
    assert set(state.receipts) == {receipt_key()}
    lines = state.receipts[receipt_key()]['lines']
    assert len(lines) == 1
    assert (lines[0]['template_id'], lines[0]['quantity'], lines[0]['unit_price'],
            lines[0]['currency']) == (ITEM, 1, PRICE, 'points')
    assert len(state.items) == 1 and state.items[0].template_id == ITEM and state.items[0].count == 1
    assert list(mall.items.bag.items.values()) == state.items
    counters = state.achievements['counters']
    assert counters['8'] == 1 and counters['5'] == 1 and counters['254'] == 31
    assert counters.get('253', 0) == 0 and mall.consume() == PRICE
    return {'wallets': dict(state.wallets), 'receipt_count': len(state.receipts),
        'receipt_key': receipt_key(), 'receipt': copy.deepcopy(state.receipts[receipt_key()]),
        'paid_points': PRICE, 'item_guid': state.items[0].guid, 'item_template': ITEM,
        'item_count': state.items[0].count, 'wins': counters['8'],
        'achievement_counters': dict(counters)}


def files(root):
    return {str(p.relative_to(root)): {'sha256': digest(p), 'bytes': p.stat().st_size,
                                      'base64': base64.b64encode(p.read_bytes()).decode('ascii')}
            for p in root.rglob('*') if p.is_file()}


def cold_process(root):
    root = BOUNDARY.require_temp(root)
    sys.path.insert(0, str(CORE))
    sys.dont_write_bytecode = True
    sys.pycache_prefix = str(root / 'child-unused-pycache')
    before = {name: digest(CORE / name) for name in SOURCE_NAMES}
    assert all(before[name] == sha for name, sha in EXPECTED.items())
    import native_purchase_store as purchases
    assert len(purchases._live_stores) == 0
    registry_before = len(purchases._live_stores)
    journal_bytes = (root / JOURNAL).read_bytes()
    journal_rows = json.loads(journal_bytes)
    assert [row[0] for row in journal_rows] == [BUYER_FILE, OUTBOX]
    planned_bytes = base64.b64decode(journal_rows[0][3], validate=True)
    prior = json.loads((root / BUYER_FILE).read_bytes())
    assert prior['wallets'] == WALLETS and prior['receipts'] == {} and prior['items'] == []
    pending_before = json.loads((root / OUTBOX).read_bytes())
    assert pending_before == [['b' * 32, ACTOR, 31, BUYER_FILE]]
    events = []
    mall = open_mall(root, events)
    assert not mall.store._duel_recovery_enabled
    assert not (root / JOURNAL).exists()
    assert mall.store.path.read_bytes() == planned_bytes
    assert json.loads((root / OUTBOX).read_bytes()) == []
    recovered = paid_state(mall)
    stable = files(root)
    replay = checkout(mall, events, False)
    assert paid_state(mall) == recovered and files(root) == stable
    mall.store.recover_duel_victories()
    mall.store.recover_duel_victories()
    assert paid_state(mall) == recovered and files(root) == stable
    after = {name: digest(CORE / name) for name in SOURCE_NAMES}
    boundary = BOUNDARY.evidence()
    assert before == after and not boundary['blocked'] and not boundary['input_drifts']
    return {'pid': os.getpid(), 'parent_pid': os.getppid(), 'isolated': bool(sys.flags.isolated),
        'argv': sys.argv, 'live_store_registry_before_first_owner': registry_before,
        'inherited_parent_store_objects': False, 'journal_read_from_disk_sha256': hashlib.sha256(journal_bytes).hexdigest(),
        'pre_recovery_pending_rows': len(pending_before), 'post_recovery_pending_rows': 0,
        'recovery_actor_bytes_equal_journal': True, 'journal_removed': True,
        'recovered_state': recovered, 'original_nonce_replay': replay,
        'replay_and_two_explicit_recoveries_leave_files_identical': True,
        'source_sha256_before': before, 'source_sha256_after': after,
        'career_session_imported': 'career_session' in sys.modules, 'boundary': boundary}


class MallDuelPendingRestartTests(unittest.TestCase):
    def test_durable_ack_restarts_in_fresh_python_and_replays_once(self):
        import native_inventory_store as store_io
        from native_purchase_store import PurchaseStore
        import native_purchase_store as purchases
        directory = tempfile.TemporaryDirectory(prefix='mall-duel-pending-restart-')
        self.addCleanup(directory.cleanup)
        root = BOUNDARY.require_temp(directory.name)
        events, atomic_calls = [], []
        mall = open_mall(root, events)
        mall.store._commit(copy.deepcopy(mall.store.state))
        mall.store.recover_duel_victories()
        loser = PurchaseStore(root / 'other-duel-player.data', OTHER, {})
        loser._commit(copy.deepcopy(loser.state))
        loser._commit(copy.deepcopy(loser.state), duel_victory=('b' * 32, ACTOR, 30.001, BUYER_FILE))
        before = mall.store.path.read_bytes()
        pending = (root / OUTBOX).read_bytes()
        assert json.loads(pending) == [['b' * 32, ACTOR, 31, BUYER_FILE]]
        writer = store_io.atomic_replace
        fault = {'count': 0}

        def guarded(source, target):
            source = BOUNDARY.require_temp(source)
            target = BOUNDARY.require_temp(target)
            call = {'source': str(source), 'target': str(target), 'outcome': 'real_writer'}
            atomic_calls.append(call)
            if target == mall.store.path and fault['count'] == 0:
                assert (root / JOURNAL).is_file()
                fault['count'] += 1
                call['outcome'] = 'injected_OSError_after_durable_journal'
                raise OSError('mall-duel-restart: actor replace after durable journal')
            return writer(source, target)

        with patch.object(store_io, 'atomic_replace', guarded):
            ack = checkout(mall, events, True)
        assert fault['count'] == 1
        parent_paid = paid_state(mall)
        assert mall.store.path.read_bytes() == before and (root / OUTBOX).read_bytes() == pending
        assert (root / JOURNAL).is_file()
        command = [sys.executable, '-I', '-B', str(SCRIPT), '--cold-process', str(root)]
        BOUNDARY.allowed_child = command
        CASE.update(parent_pid=os.getpid(), root=str(root), parent_ack=ack,
            fault_count=fault['count'], atomic_replace_calls=atomic_calls,
            live_store_registry_in_parent=len(purchases._live_stores), parent_paid_state=parent_paid,
            durable_scene_before_child=files(root), command=command,
            child_input_contract='only script mode and Temp root path; actor/nonce/request reconstructed from script')
        child = subprocess.run(command, cwd=str(CORE), capture_output=True, text=True,
            encoding='utf-8', errors='strict', timeout=45,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        CASE.update(child_returncode=child.returncode, child_stdout=child.stdout,
                    child_stderr=child.stderr, scene_after_child=files(root))
        self.assertEqual(child.returncode, 0, child.stdout + child.stderr)
        result = json.loads(child.stdout)
        CASE['child'] = result
        self.assertNotEqual(result['pid'], os.getpid())
        self.assertEqual(result['parent_pid'], os.getpid())
        self.assertTrue(result['isolated'])
        self.assertEqual(result['live_store_registry_before_first_owner'], 0)
        self.assertEqual(result['recovered_state'], parent_paid)
        self.assertEqual(json.loads((root / OUTBOX).read_bytes()), [])
        self.assertFalse((root / JOURNAL).exists())
        saved = json.loads(mall.store.path.read_bytes())
        self.assertEqual(saved['wallets'], parent_paid['wallets'])
        self.assertEqual(saved['receipts'], {receipt_key(): parent_paid['receipt']})
        self.assertEqual(saved['achievements']['counters']['8'], 1)


def main():
    global BOUNDARY
    previous = json.loads(REPORT.read_text(encoding='utf-8')) if REPORT.exists() else {'runs': []}
    prior_before = {str(p): digest(p) for p in PRIOR}
    BOUNDARY = TempBoundary((REPORT, LOG, MANIFEST))
    sys.addaudithook(BOUNDARY)
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(CORE))
    before = {name: digest(CORE / name) for name in SOURCE_NAMES}
    assert all(before[name] == sha for name, sha in EXPECTED.items())
    run = {'started_at': datetime.now(ZONE).isoformat(timespec='milliseconds'),
        'script_sha256': digest(SCRIPT), 'command': [sys.executable, '-B', str(SCRIPT)],
        'source_sha256_before': before}
    started = time.monotonic()
    with LOG.open('a', encoding='utf-8', newline=NL) as stream:
        stream.write(NL + 'RUN_START ' + json.dumps(run, ensure_ascii=False) + NL)
        stream.flush()
        with tempfile.TemporaryDirectory(prefix='mall-duel-restart-runtime-') as runtime:
            sys.pycache_prefix = str(Path(runtime) / 'unused-pycache')
            suite = unittest.defaultTestLoader.loadTestsFromTestCase(MallDuelPendingRestartTests)
            result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
        after = {name: digest(CORE / name) for name in SOURCE_NAMES}
        boundary = BOUNDARY.evidence()
        prior_after = {str(p): digest(p) for p in PRIOR}
        success = result.wasSuccessful() and before == after and not boundary['input_drifts']
        success = success and not boundary['blocked'] and prior_before == prior_after
        run.update(finished_at=datetime.now(ZONE).isoformat(timespec='milliseconds'),
            elapsed_seconds=round(time.monotonic() - started, 3), tests_run=result.testsRun,
            successful=success, failures=[{'test': str(t), 'traceback': e} for t, e in result.failures],
            errors=[{'test': str(t), 'traceback': e} for t, e in result.errors],
            source_sha256_after=after, evidence=CASE, boundary=boundary,
            prior_cross_sha256_before=prior_before, prior_cross_sha256_after=prior_after,
            career_session_imported='career_session' in sys.modules)
        stream.write('RUN_END ' + json.dumps({key: run[key] for key in
            ('finished_at', 'elapsed_seconds', 'tests_run', 'successful')}, ensure_ascii=False) + NL)
    report = {'schema': 'mall-duel-pending-restart-20261126.v1',
        'status': 'passed' if success else 'failed', 'production_changed': False,
        'scope': '一个journal已持久提交、角色替换失败且成功ACK现场；隔离新Python进程真实Mall冷恢复及原nonce重放',
        'serializer_substitution': False, 'store_subclass_used': False,
        'formal_role_read': False, 'formal_role_write': False, 'shared_service_restarted': False,
        'not_run': ['原交叉2方法', 'Euclid两个原Mall方法', '八书学习专项', '全商城回归'],
        'limits': ['仅一次journal后actor替换OSError；不声称其他IO故障覆盖',
                   '未重启真实游戏服务；父测试进程存活，子解释器无继承Store对象',
                   'CareerSession仅SHA旁证，未导入或执行activate'],
        'atomic_replace_contract': 'guarded(source,target) validates target under system Temp and delegates writer(source,target)',
        'script_path': str(SCRIPT), 'log_path': str(LOG), 'log_sha256': digest(LOG),
        'runs': previous['runs'] + [run]}
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + NL, encoding='utf-8')
    MANIFEST.write_text(''.join(digest(p) + '  ' + p.relative_to(CORE).as_posix() + NL
                                for p in (SCRIPT, REPORT, LOG)), encoding='utf-8')
    print(json.dumps({'status': report['status'], 'tests_run': result.testsRun,
        'elapsed_seconds': run['elapsed_seconds'], 'failures': len(result.failures),
        'errors': len(result.errors), 'report': str(REPORT)}, ensure_ascii=False))
    return 0 if success else 1


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--cold-process':
        BOUNDARY = TempBoundary()
        sys.addaudithook(BOUNDARY)
        print(json.dumps(cold_process(Path(sys.argv[2])), ensure_ascii=False))
    else:
        raise SystemExit(main())
