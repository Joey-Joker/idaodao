"""真实 Mall/Store 切磋 pending 交叉；存档写入仅系统 Temp。"""
import ast
import base64
import copy
from datetime import datetime, timezone, timedelta
import difflib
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
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[1]
SCRIPT = Path(__file__).resolve()
PREFIX = CORE / 'static/mall/mall_duel_pending_cross_20261126'
REPORT, LOG, MANIFEST = (PREFIX.with_suffix(s) for s in ('.json', '.log', '.sha256'))
EXPECTED = {
    'native_purchase_store.py': '1611dc01d05f0f2a1a33ab782cb60e51e146db0d58cfb9af65e4dabe5f759bd1',
    'achievement_duel_store.py': '3f6980027dc183e57f05bfbf323052fd72d8498dbe93dd3d0407a9e7ed1bc928',
}
ACTOR, OTHER = 0x1000000000091, 0x1000000000092
NONCE = 'mall-duel-pending-cross-original-nonce'
WALLETS = {'points': 100000, 'bound_points': 100000, 'score': 0}
ITEM, PRICE = 9554009, 4800
EVIDENCE = []
ZONE = timezone(timedelta(hours=8))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class TempBoundary:
    def __init__(self):
        self.root = Path(tempfile.gettempdir()).resolve()
        self.outputs = {REPORT.resolve(), LOG.resolve(), MANIFEST.resolve()}
        self.inputs, self.writes, self.rename_targets = {}, set(), set()
        self.blocked, self.hashing = [], False

    def require_temp(self, path):
        path = Path(os.fsdecode(path)).resolve()
        if not path.is_relative_to(self.root):
            self.blocked.append(str(path))
            raise AssertionError('fixture write outside system Temp: ' + str(path))
        return path

    def __call__(self, event, args):
        if event == 'open' and isinstance(args[0], (str, bytes, os.PathLike)):
            path = Path(os.fsdecode(args[0])).resolve()
            writing = any(c in (args[1] or '') for c in 'wax+') or bool(
                args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
            if writing:
                if path not in self.outputs:
                    self.require_temp(path)
                self.writes.add(str(path))
            elif (not self.hashing and path.is_relative_to(CORE)
                  and path not in self.outputs and path not in self.inputs and path.is_file()):
                self.hashing = True
                try:
                    self.inputs[path] = digest(path)
                finally:
                    self.hashing = False
        elif event == 'os.rename':
            self.require_temp(args[0])
            self.rename_targets.add(str(self.require_temp(args[1])))
        elif event in ('os.remove', 'os.rmdir', 'os.mkdir'):
            self.require_temp(args[0])
        elif event == 'subprocess.Popen':
            raise AssertionError('this test must not launch a service or subprocess')


def source_review():
    old = CORE / 'tmp/story_five_agents_round12_parent_20261126/files/native_purchase_store.py'
    current = CORE / 'native_purchase_store.py'
    old_text, new_text = (p.read_text(encoding='utf-8-sig') for p in (old, current))

    def functions(text):
        found = {}

        def walk(node, prefix=''):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    name = prefix + child.name
                    if not isinstance(child, ast.ClassDef):
                        found[name] = hashlib.sha256(
                            ast.dump(child, include_attributes=False).encode()).hexdigest()
                    walk(child, name + '.')
                else:
                    walk(child, prefix)

        walk(ast.parse(text))
        return found

    before, after = functions(old_text), functions(new_text)
    changed = sorted(name for name in before.keys() & after.keys() if before[name] != after[name])
    assert changed == ['PurchaseStore.__init__', 'PurchaseStore._commit',
                       'PurchaseStore.recover_duel_victories']
    assert before.keys() == after.keys() and len(before) == 37
    assert digest(old) == '1af48031bf4c61c65257ca686fcddb089526a3022c946be01b8f3672fd5fc616'
    provenance = CORE / 'static/story_round12_integration_review_20261126.json'
    return {
        'old_path': str(old), 'old_sha256': digest(old),
        'current_path': str(current), 'current_sha256': digest(current),
        'byte_delta': len(current.read_bytes()) - len(old.read_bytes()),
        'function_count': len(before), 'unchanged_function_count': len(before) - len(changed),
        'changed_functions': {name: {'before_ast_sha256': before[name],
                                     'after_ast_sha256': after[name]} for name in changed},
        'unchanged_functions': sorted(name for name in before if before[name] == after[name]),
        'unified_diff': ''.join(difflib.unified_diff(old_text.splitlines(True),
                            new_text.splitlines(True), fromfile=str(old), tofile=str(current))),
        'provenance_path': str(provenance), 'provenance_sha256': digest(provenance),
        'provenance': json.loads(provenance.read_text(encoding='utf-8-sig'))['external_input_review'],
        'scope': '切磋pending消费启用时点；购买/回执/序列化方法AST保持；具名作者未确认',
    }


class MallDuelPendingCrossTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from native_mall_catalog import MallCatalog
        cls.catalog = MallCatalog()
        row = cls.catalog.products[80]
        assert row['items'] == [{'template_id': ITEM, 'count': 1}]
        assert row['price'] == PRICE and row['currency_id'] == 0
        assert 80 not in cls.catalog.promotions

    def setUp(self):
        from native_purchase_store import PurchaseStore
        import native_inventory_store as store_io
        directory = tempfile.TemporaryDirectory(prefix='mall-duel-pending-cross-')
        self.addCleanup(directory.cleanup)
        self.root = BOUNDARY.require_temp(directory.name)
        self.events, self.atomic_calls, self.failure = [], [], None
        writer = store_io.atomic_replace

        def guarded(source, target):
            source = BOUNDARY.require_temp(source)
            target = BOUNDARY.require_temp(target)
            call = {'source': str(source), 'target': str(target), 'outcome': 'real_writer'}
            self.atomic_calls.append(call)
            if self.failure is not None and target == self.failure['target'] and not self.failure['fired']:
                from achievement_duel_store import JOURNAL_FILE
                journal = self.root / JOURNAL_FILE
                self.assertTrue(journal.is_file())
                self.failure.update(fired=True, journal_sha256=digest(journal))
                call['outcome'] = 'injected_OSError_after_durable_journal'
                raise OSError('mall-duel-cross: winner target replace after durable claim journal')
            return writer(source, target)

        self.guard = patch.object(store_io, 'atomic_replace', guarded)
        self.guard.start()
        self.addCleanup(self.guard.stop)
        self.mall = self.open_mall()
        self.assertIs(type(self.mall.store), PurchaseStore)
        self.mall.store._commit(copy.deepcopy(self.mall.store.state))
        self.loser = PurchaseStore(self.root / 'other-duel-player.data', OTHER, {})
        self.loser._commit(copy.deepcopy(self.loser.state))
        body = struct.pack('>Bi', 0, 1) + struct.pack('>iiiB', 80, 1, PRICE, 0)
        body += bytes(5) + struct.pack('>ii', -1, 0)
        self.packet = struct.pack('>IIIIQI', 28 + len(body), 0x3a6b, 0, 19, ACTOR, 0x3a6b) + body
        self.token = NONCE + ':' + hashlib.sha256(self.packet).hexdigest()

    def open_mall(self):
        from native_mall import Mall
        from native_purchase_store import PurchaseStore
        effect = SimpleNamespace(powers={0: (280, 280), 1: (500, 500)},
                                 ready_at={}, clock=lambda: 100.)
        items = SimpleNamespace(actor=ACTOR, save_path=self.root / 'buyer.legacy.json',
                    bag=SimpleNamespace(items={}, effect_handler=effect),
                    transfers=SimpleNamespace(stack_limits={}))
        mall = Mall(items, NONCE, lambda event, **kw: self.events.append((event, kw)),
                    catalog=self.catalog, wallets=WALLETS)
        mall.store.wall_clock = lambda: 1795658400.
        self.assertIs(type(mall), Mall)
        self.assertIs(type(mall.store), PurchaseStore)
        self.assertEqual(mall.store.path, self.root / 'buyer.legacy.mall.json')
        return mall

    def publish(self):
        from achievement_duel_store import OUTBOX_FILE
        self.loser._commit(copy.deepcopy(self.loser.state),
            duel_victory=('a' * 32, ACTOR, 30.001, self.mall.store.path.name))
        pending = (self.root / OUTBOX_FILE).read_bytes()
        self.assertEqual(json.loads(pending), [['a' * 32, ACTOR, 31, self.mall.store.path.name]])
        self.assertEqual(self.loser.state.achievements['counters']['253'], 1)
        return pending

    def buy(self, mall, new_commit):
        replies = mall.handle_request(0x3a6b, self.packet)
        ack = [packet for packet in replies if int.from_bytes(packet[4:8], 'big') == 0x3a6c]
        self.assertEqual(len(ack), 1)
        self.assertEqual(struct.unpack_from('>i', ack[0], 12)[0], 0)
        event, data = self.events[-1]
        self.assertEqual(event, 'mall_purchase')
        self.assertIs(data['new_commit'], new_commit)
        self.assertEqual(data['error'], 0)
        return {'ack_mid': '0x3a6c', 'ack_error': 0, 'ack_sha256': hashlib.sha256(ack[0]).hexdigest(),
                'new_commit': data['new_commit']}

    def assert_paid_once(self, mall):
        state = mall.store.state
        self.assertEqual(state.wallets, {**WALLETS, 'points': WALLETS['points'] - PRICE})
        self.assertEqual(set(state.receipts), {self.token})
        lines = state.receipts[self.token]['lines']
        self.assertEqual(len(lines), 1)
        self.assertEqual((lines[0]['template_id'], lines[0]['quantity'],
                          lines[0]['currency'], lines[0]['unit_price']), (ITEM, 1, 'points', PRICE))
        self.assertEqual(len(state.items), 1)
        self.assertEqual((state.items[0].template_id, state.items[0].count), (ITEM, 1))
        self.assertEqual(list(mall.items.bag.items.values()), state.items)
        self.assertEqual(mall.consume(), PRICE)

    def assert_wins(self, mall, expected):
        counters = mall.store.state.achievements.get('counters', {})
        self.assertEqual(counters.get('8', 0), expected)
        self.assertEqual(counters.get('5', 0), expected)
        self.assertEqual(counters.get('253', 0), 0)
        if expected:
            self.assertEqual(counters['254'], 31)

    def save_files(self):
        return {str(p.relative_to(self.root)): p.read_bytes()
                for p in self.root.rglob('*') if p.is_file()}

    def record(self, stages):
        EVIDENCE.append({'test': self.id(), 'root': str(self.root),
            'store_type': type(self.mall.store).__module__ + '.' + type(self.mall.store).__name__,
            'buyer_path': str(self.mall.store.path), 'producer_path': str(self.loser.path),
            'producer': 'real PurchaseStore._commit(..., duel_victory=(token,winner,elapsed,winner_file))',
            'nonce': NONCE, 'request_sha256': hashlib.sha256(self.packet).hexdigest(),
            'receipt_key': self.token, 'commodity': 80, 'template_id': ITEM, 'price': PRICE,
            'stages': stages, 'atomic_replace_calls': self.atomic_calls})

    def test_disabled_purchase_replay_then_explicit_recovery_is_once(self):
        from achievement_duel_store import JOURNAL_FILE, OUTBOX_FILE
        mall = self.mall
        self.assertFalse(mall.store._duel_recovery_enabled)
        pending = self.publish()
        ack = self.buy(mall, True)
        self.assert_paid_once(mall)
        self.assert_wins(mall, 0)
        self.assertEqual((self.root / OUTBOX_FILE).read_bytes(), pending)
        self.assertFalse((self.root / JOURNAL_FILE).exists())
        after_purchase = self.save_files()
        replay = self.buy(mall, False)
        self.assertEqual(self.save_files(), after_purchase)
        receipt, item = copy.deepcopy(mall.store.state.receipts), mall.store.state.items[0]
        mall.store.recover_duel_victories()
        self.assertTrue(mall.store._duel_recovery_enabled)
        self.assert_paid_once(mall)
        self.assert_wins(mall, 1)
        self.assertEqual(mall.store.state.items[0], item)
        self.assertEqual(mall.store.state.receipts, receipt)
        self.assertEqual(json.loads((self.root / OUTBOX_FILE).read_bytes()), [])
        after_claim = self.save_files()
        mall.store.recover_duel_victories()
        self.buy(mall, False)
        self.assertEqual(self.save_files(), after_claim)
        cold = self.open_mall()
        self.assertFalse(cold.store._duel_recovery_enabled)
        cold.store.recover_duel_victories()
        self.buy(cold, False)
        self.assert_paid_once(cold)
        self.assert_wins(cold, 1)
        self.assertEqual(self.save_files(), after_claim)
        self.record({'disabled_checkout': {**ack, 'pending_preserved': True, 'wins': 0},
                     'same_owner_original_nonce_replay': replay,
                     'explicit_recovery': {'wins': 1, 'pending_rows': 0, 'receipt_unchanged': True},
                     'repeated_recovery_and_new_mall_original_nonce_replay':
                         {'files_unchanged': True, 'wins': 1, 'paid_points': PRICE, 'granted_count': 1}})

    def test_active_checkout_finish_io_then_new_owner_recovers_order_and_win_once(self):
        from achievement_duel_store import JOURNAL_FILE, OUTBOX_FILE
        mall = self.mall
        mall.store.recover_duel_victories()
        self.assertTrue(mall.store._duel_recovery_enabled)
        pending = self.publish()
        before = mall.store.path.read_bytes()
        self.failure = {'target': mall.store.path, 'fired': False}
        ack = self.buy(mall, True)
        self.assertTrue(self.failure['fired'])
        self.assertEqual(sum(call['outcome'].startswith('injected_') for call in self.atomic_calls), 1)
        self.assert_paid_once(mall)
        self.assert_wins(mall, 1)
        self.assertEqual(mall.store.path.read_bytes(), before)
        self.assertEqual((self.root / OUTBOX_FILE).read_bytes(), pending)
        journal = self.root / JOURNAL_FILE
        rows = json.loads(journal.read_bytes())
        self.assertEqual([row[0] for row in rows], [mall.store.path.name, OUTBOX_FILE])
        planned_bytes = base64.b64decode(rows[0][3], validate=True)
        planned = json.loads(planned_bytes)
        self.assertEqual(planned['wallets'], mall.store.state.wallets)
        self.assertEqual(planned['receipts'], mall.store.state.receipts)
        self.assertEqual(planned['achievements'], mall.store.state.achievements)
        self.assertEqual(json.loads(base64.b64decode(rows[1][3], validate=True)), [])
        self.assertEqual(hashlib.sha256(planned_bytes).hexdigest(), mall.store.persisted_sha256)
        cold = self.open_mall()
        self.assertFalse(journal.exists())
        self.assertEqual(cold.store.path.read_bytes(), planned_bytes)
        self.assertEqual(cold.store.state, mall.store.state)
        self.assertEqual(json.loads((self.root / OUTBOX_FILE).read_bytes()), [])
        self.assert_paid_once(cold)
        self.assert_wins(cold, 1)
        recovered = self.save_files()
        replay = self.buy(cold, False)
        cold.store.recover_duel_victories()
        cold.store.recover_duel_victories()
        next_owner = self.open_mall()
        self.buy(next_owner, False)
        self.assert_paid_once(next_owner)
        self.assert_wins(next_owner, 1)
        self.assertEqual(self.save_files(), recovered)
        self.assertEqual(self.loser.state.achievements['counters']['253'], 1)
        self.record({'active_checkout_with_one_finish_io': {**ack,
                         'fault': 'atomic_replace(source,target=buyer) after durable duel journal',
                         'fault_count': 1, 'journal_sha256': self.failure['journal_sha256'],
                         'live_paid_receipt_and_win_committed': True, 'actor_file_still_before': True,
                         'outbox_still_pending': True},
                     'new_mall_constructor_recovery': {'actor_bytes_equal_journal': True,
                         'pending_rows': 0, 'journal_removed': True, 'wins': 1,
                         'receipt_count': 1, 'paid_points': PRICE, 'granted_count': 1},
                     'original_nonce_replay': replay,
                     'repeated_recovery_and_second_new_owner': {'files_unchanged': True, 'wins': 1}})


def main():
    global BOUNDARY
    previous = json.loads(REPORT.read_text(encoding='utf-8')) if REPORT.exists() else {'runs': []}
    BOUNDARY = TempBoundary()
    sys.addaudithook(BOUNDARY)
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(CORE))
    run = {'started_at': datetime.now(ZONE).isoformat(timespec='milliseconds'),
           'script_sha256': digest(SCRIPT), 'command': [sys.executable, '-B', str(SCRIPT)],
           'context_only_sha256_before': {'career_session.py': digest(CORE / 'career_session.py')}}
    start = time.monotonic()
    with LOG.open('a', encoding='utf-8', newline='\n') as stream:
        stream.write('\nRUN_START ' + json.dumps(run, ensure_ascii=False) + '\n')
        stream.flush()
        actual = {name: digest(CORE / name) for name in EXPECTED}
        if actual != EXPECTED:
            raise AssertionError('requested Store/duel source identity changed: ' + repr(actual))
        review = source_review()
        with tempfile.TemporaryDirectory(prefix='mall-duel-cross-runtime-') as runtime:
            sys.pycache_prefix = str(Path(runtime) / 'pycache')
            suite = unittest.defaultTestLoader.loadTestsFromTestCase(MallDuelPendingCrossTests)
            result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
        after = {path: digest(path) for path in list(BOUNDARY.inputs)}
        drifts = {str(path): {'before': before, 'after': after[path]}
                  for path, before in BOUNDARY.inputs.items() if after[path] != before}
        run.update(finished_at=datetime.now(ZONE).isoformat(timespec='milliseconds'),
            elapsed_seconds=round(time.monotonic() - start, 3), tests_run=result.testsRun,
            failures=[{'test': str(test), 'traceback': failure} for test, failure in result.failures],
            errors=[{'test': str(test), 'traceback': error} for test, error in result.errors],
            successful=result.wasSuccessful() and not drifts and not BOUNDARY.blocked,
            expected_source_sha256=EXPECTED, source_sha256_after={name: digest(CORE / name) for name in EXPECTED},
            context_only_sha256_after={'career_session.py': digest(CORE / 'career_session.py')},
            career_session_imported='career_session' in sys.modules,
            input_sha256_before={str(path): value for path, value in sorted(BOUNDARY.inputs.items())},
            input_sha256_after={str(path): value for path, value in sorted(after.items())},
            input_drifts=drifts, evidence=EVIDENCE,
            boundary={'system_temp': str(BOUNDARY.root), 'blocked': BOUNDARY.blocked,
                'write_paths': sorted(BOUNDARY.writes),
                'actual_os_replace_targets': sorted(BOUNDARY.rename_targets),
                'atomic_replace_guard': 'source,target; assert target in system Temp; writer(source,target)',
                'artifact_output_exceptions': sorted(str(path) for path in BOUNDARY.outputs),
                'formal_role_read': False, 'formal_role_write': False, 'shared_service_restarted': False,
                'subprocess_used': False, 'new_owner_boundary': 'new real Mall/PurchaseStore in same Python process'})
        stream.write('RUN_END ' + json.dumps({key: run[key] for key in
                     ('finished_at', 'elapsed_seconds', 'tests_run', 'successful', 'input_drifts')}, ensure_ascii=False) + '\n')
    report = {'schema': 'mall-duel-pending-cross-20261126.v1', 'review': review,
        'status': 'passed' if run['successful'] else 'failed', 'production_changed': False,
        'scope': '真实Mall.handle_request(0x3a6b)/PurchaseStore；冷态保留/显式领取/原nonce重放/一次journal后IO及新owner恢复',
        'not_run': ['Euclid原Mall正常方法', 'Euclid原Mall IO方法', '八书学习专项', '全商城回归'],
        'serializer_substitution': False, 'store_subclass_used': False,
        'fault_contract': 'journal为持久提交点；finish目标写入失败后成功ACK由journal支撑，新owner先恢复再读盘',
        'limits': ['未模拟操作系统进程崩溃；新owner为同进程新建真实Mall/Store',
                   '仅注入一次领取finish的目标文件替换OSError，不声称覆盖其他故障点',
                   'CareerSession仅记录前后身份；未导入/执行activate，不声称其整体通过'],
        'script_path': str(SCRIPT), 'log_path': str(LOG), 'log_sha256': digest(LOG),
        'runs': previous['runs'] + [run]}
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    MANIFEST.write_text(''.join(digest(path) + '  ' + str(path.relative_to(CORE)).replace('\\', '/') + '\n'
                                for path in (SCRIPT, REPORT, LOG)), encoding='utf-8')
    print(json.dumps({'status': report['status'], 'tests_run': result.testsRun,
                      'elapsed_seconds': run['elapsed_seconds'], 'report': str(REPORT),
                      'failures': len(result.failures), 'errors': len(result.errors),
                      'input_drifts': len(drifts)}, ensure_ascii=False))
    return 0 if run['successful'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
