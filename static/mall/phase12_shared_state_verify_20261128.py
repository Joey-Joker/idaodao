"""Bounded shared-state verification; all role saves/journals use system temp."""
from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone, timedelta
import argparse
import errno
import hashlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path(__file__).with_suffix('')
TEMP_ROOT = Path(tempfile.gettempdir()).resolve()
BEFORE = {}
FIRST_READ = {}
WRITE_EVENTS = []
SCOPE_VIOLATIONS = []
OBSERVATIONS = {}
ROUTES = []
BUSY = False
CAPTURE = True


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def record_input(path):
    global BUSY
    path = Path(path).resolve()
    if path.suffix == '.pyc' and path.parent.name == '__pycache__':
        path = Path(importlib.util.source_from_cache(str(path)))
    if (not path.is_relative_to(ROOT) or str(path).startswith(str(PREFIX))
            or str(path) in BEFORE or not path.is_file()):
        return
    BUSY = True
    try:
        BEFORE[str(path)] = digest(path)
        FIRST_READ[str(path)] = datetime.now(timezone(timedelta(hours=8))).isoformat()
    finally:
        BUSY = False


def audit_open(event, args):
    if event != 'open' or BUSY or not isinstance(args[0], (str, bytes, os.PathLike)):
        return
    path = Path(os.fsdecode(args[0])).resolve()
    mode, flags = args[1], args[2]
    writing = (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (
        isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
    if writing:
        if str(path).startswith(str(PREFIX)):
            return
        WRITE_EVENTS.append(str(path))
        if not path.is_relative_to(TEMP_ROOT):
            SCOPE_VIOLATIONS.append(str(path))
            raise PermissionError('phase12 runtime write outside system TemporaryDirectory: ' + str(path))
    elif CAPTURE:
        record_input(path)


class SharedStateVerification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Reuse only fixture construction, never load the existing test suite.
        cls.catalog = fixtures.MallCatalog()
        legacy_fixture.JingmaiLegacyStoreTests.setUpClass()
        cls.legacy = deepcopy(legacy_fixture.JingmaiLegacyStoreTests.legacy)
        cls.selections = deepcopy(legacy_fixture.JingmaiLegacyStoreTests.selections)

    def setUp(self):
        self.case = fixtures.MallTests()
        self.case.catalog = self.catalog
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.assertTrue(Path(self.case.tmp.name).resolve().is_relative_to(TEMP_ROOT))

    def travel(self, pending=False):
        origin = dict(map_id=10001, x=269200, y=362800, z=100, layer=0, direction=0.)
        cooldown = dict(until_ms=123456789, duration_ms=90000)
        progress = dict(location=deepcopy(origin), pending=None,
                        history={'a' * 64: 'complete', 'b' * 64: 'refunded'},
                        instance=None, entries={'39:2026-W48': 2},
                        map_teleport_cooldown=deepcopy(cooldown))
        if pending:
            route = route_for(39)
            progress['pending'] = dict(token='c' * 64, origin=deepcopy(origin),
                                       target=deepcopy(route['location']),
                                       costs={'bound_silver': route['cost']},
                                       teleport_id=39, skip_cd=0, scope='world',
                                       map_teleport_cooldown=deepcopy(cooldown))
        return progress

    def seed(self, *, pending=False, jingmai=None):
        self.seed_mall = self.case.attach(nonce='phase12-seed')
        self.seed_store = self.seed_mall.store
        draft = deepcopy(self.seed_store.state)
        draft.cultivation['jingmai'] = deepcopy(self.legacy if jingmai is None else jingmai)
        draft.travel = self.travel(pending)
        self.expected = deepcopy(draft.cultivation)
        if 'selections' not in self.expected['jingmai']:
            self.expected['jingmai']['selections'] = deepcopy(self.selections)
        self.expected_travel = deepcopy(draft.travel)
        self.path = self.seed_store.path
        self.assertTrue(self.path.resolve().is_relative_to(Path(self.case.tmp.name).resolve()))
        # This matches test_jingmai_legacy_store: serialize a historical shape,
        # without falsifying the save version or committing a fake purchase.
        self.path.write_bytes(self.seed_store._serialize(draft))
        self.raw = self.path.read_bytes()
        self.original_mtime = self.path.stat().st_mtime_ns
        return draft

    def cold(self):
        return persistence.PurchaseStore(
            self.path, self.seed_mall.actor, self.seed_store.policies,
            wall_clock=self.seed_store.wall_clock, mono_clock=self.seed_store.mono_clock)

    def assert_old_disk(self):
        self.assertEqual(self.path.read_bytes(), self.raw)
        self.assertEqual(self.path.stat().st_mtime_ns, self.original_mtime)

    def send(self, mall, packet, label):
        before = deepcopy(mall.store.state.wallets)
        receipts = set(mall.store.state.receipts)
        replies = mall.handle_request(0x3a6b, packet)
        result = self.case.error(replies)
        ROUTES.append(dict(test=self.id(), label=label, result=result,
                           point_debit=before['points'] - mall.store.state.wallets['points'],
                           new_receipts=len(set(mall.store.state.receipts) - receipts)))
        return result

    def test_cold_load_restores_selections_readonly_and_idempotently(self):
        self.seed()
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=AssertionError('cold load must not write')) as writer:
            first, second = self.cold(), self.cold()
        writer.assert_not_called()
        self.assertEqual(first.state.cultivation, self.expected)
        self.assertEqual(second.state.cultivation, self.expected)
        self.assertEqual(first.state.travel, self.expected_travel)
        self.assertEqual(first.persisted_sha256, hashlib.sha256(self.raw).hexdigest())
        self.assert_old_disk()
        original = json.loads(self.raw)['cultivation']
        original_copy = deepcopy(original)
        migrated = cultivation_state.migrate_progress(original, persistence.VERSION)
        self.assertEqual(original, original_copy)
        self.assertEqual(migrated, self.expected)
        self.assertEqual(cultivation_state.migrate_progress(deepcopy(migrated), persistence.VERSION), migrated)
        OBSERVATIONS['cold_load'] = dict(readonly=True, idempotent=True,
                                         pages=len(self.selections),
                                         selected_gems=sum(map(len, self.selections)))

    def test_existing_selections_survive_cold_load(self):
        current = deepcopy(self.legacy)
        current['selections'] = deepcopy(self.selections)
        self.seed(jingmai=current)
        loaded = self.cold()
        self.assertEqual(loaded.state.cultivation, self.expected)
        self.assertEqual(loaded.state.travel, self.expected_travel)
        self.assert_old_disk()
        OBSERVATIONS['existing_selections'] = dict(preserved=True, readonly=True)

    def test_mall_purchase_reopen_and_exact_replay_keep_shared_state(self):
        self.seed()
        mall = self.case.attach(nonce='phase12-order')
        mall.role = dict(level=146)
        self.assert_old_disk()
        self.assertEqual(mall.store.state.cultivation, self.expected)
        before_points = mall.store.state.wallets['points']
        packet = fixtures.request([(80, 1, 4800, 0)], tick=1201)
        self.assertEqual(self.send(mall, packet, 'new-order'), 0)
        self.assertEqual(mall.store.state.wallets['points'], before_points - 4800)
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id == 9554009), 1)
        saved = self.path.read_bytes()
        doc = json.loads(saved)
        self.assertEqual(doc['cultivation'], self.expected)
        self.assertEqual(doc['travel'], self.expected_travel)
        reopened = self.case.attach(nonce='phase12-order')
        reopened.role = dict(level=146)
        self.assertEqual(reopened.store.state.cultivation, self.expected)
        self.assertEqual(reopened.store.state.travel, self.expected_travel)
        self.assertEqual(reopened.store.state.wallets, mall.store.state.wallets)
        self.assertEqual(sorted(reopened.store.state.items, key=lambda x: x.guid),
                         sorted(mall.store.state.items, key=lambda x: x.guid))
        self.assertEqual(self.send(reopened, packet, 'cold-exact-replay'), 0)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(reopened.store.state.wallets['points'], before_points - 4800)
        OBSERVATIONS['purchase_roundtrip'] = dict(product=80, paid_once=True,
                                                  cold_replay_no_write=True,
                                                  cultivation_preserved=True, travel_preserved=True)

    def test_pending_world_travel_survives_store_commit_and_reopen(self):
        self.seed(pending=True)
        store = self.cold()
        proposed = deepcopy(store.state)
        proposed.cultivation['jingmai']['page'] = 1
        proposed.wallets['points'] -= 1
        store._commit(proposed)
        loaded = self.cold()
        self.assertEqual(loaded.state.travel, self.expected_travel)
        self.assertEqual(loaded.state.cultivation, proposed.cultivation)
        self.assertEqual(loaded.state.wallets, proposed.wallets)
        self.assertEqual(json.loads(self.path.read_bytes())['travel'], self.expected_travel)
        OBSERVATIONS['pending_travel'] = dict(pending_preserved=True, cooldown_preserved=True,
                                              history_preserved=True, entries_preserved=True)

    def test_invalid_travel_commit_preserves_memory_disk_and_digest(self):
        self.seed()
        store = self.cold()
        original = store.state
        before = deepcopy(original)
        proposed = deepcopy(original)
        proposed.wallets['points'] -= 1
        proposed.travel['map_teleport_cooldown']['duration_ms'] = 0
        with patch('native_purchase_store._replace_purchase_bytes') as writer:
            with self.assertRaisesRegex(persistence.PurchaseError, 'map teleport cooldown'):
                store._commit(proposed)
        writer.assert_not_called()
        self.assertIs(store.state, original)
        self.assertEqual(store.state, before)
        self.assertEqual(store.persisted_sha256, hashlib.sha256(self.raw).hexdigest())
        self.assert_old_disk()
        self.assertEqual(self.cold().state.travel, self.expected_travel)
        OBSERVATIONS['invalid_travel'] = dict(rejected_before_write=True, atomic=True)

    def test_mall_replace_failure_then_retry_preserves_shared_state(self):
        self.seed()
        mall = self.case.attach(nonce='phase12-retry')
        mall.role = dict(level=146)
        original = deepcopy(mall.store.state)
        persisted = mall.store.persisted_sha256
        packet = fixtures.request([(80, 1, 4800, 0)], tick=1202)
        with patch('native_inventory_store.os.replace',
                   side_effect=OSError(errno.EIO, 'phase12 temporary replace failure')) as replace:
            self.assertLess(self.send(mall, packet, 'failed-replace'), 0)
        replace.assert_called_once()
        self.assertEqual(mall.store.state, original)
        self.assertEqual(mall.store.persisted_sha256, persisted)
        self.assert_old_disk()
        self.assertEqual(self.send(mall, packet, 'retry-new-order'), 0)
        saved = self.path.read_bytes()
        self.assertEqual(self.send(mall, packet, 'warm-exact-replay'), 0)
        self.assertEqual(self.path.read_bytes(), saved)
        loaded = self.cold()
        self.assertEqual(loaded.state.wallets['points'], original.wallets['points'] - 4800)
        self.assertEqual(loaded.state.cultivation, self.expected)
        self.assertEqual(loaded.state.travel, self.expected_travel)
        self.assertEqual(sum(i.count for i in loaded.state.items if i.template_id == 9554009), 1)
        OBSERVATIONS['failed_replace'] = dict(rejected=True, memory_and_disk_unchanged=True,
                                              retry_paid_once=True, replay_no_write=True)

    def test_legacy_unopened_page_attachment_rejects_without_disk_write(self):
        invalid = deepcopy(self.legacy)
        invalid['gems'][0]['attachments'][len(invalid['pages'])] = invalid['gems'][0]['attachments'][0][:]
        self.seed(jingmai=invalid)
        with patch('native_purchase_store._replace_purchase_bytes') as writer:
            with self.assertRaisesRegex(ValueError, 'attachment page'):
                self.cold()
        writer.assert_not_called()
        self.assert_old_disk()
        OBSERVATIONS['unopened_page'] = dict(rejected=True, readonly=True)

    def test_missing_attached_legacy_level_is_a_value_error_without_writes(self):
        invalid = deepcopy(self.legacy)
        del invalid['gems'][0]['level']
        self.seed(jingmai=invalid)
        try:
            self.cold()
        except Exception as error:
            OBSERVATIONS['missing_level'] = dict(exception_type=type(error).__name__,
                                                 message=str(error),
                                                 expected_family='ValueError/PurchaseError')
            self.assert_old_disk()
            self.assertIsInstance(error, ValueError,
                                  'malformed persisted gem must reject through the established ValueError family')
        else:
            self.fail('malformed attached legacy gem was accepted')


METHODS = [
    'test_cold_load_restores_selections_readonly_and_idempotently',
    'test_existing_selections_survive_cold_load',
    'test_mall_purchase_reopen_and_exact_replay_keep_shared_state',
    'test_pending_world_travel_survives_store_commit_and_reopen',
    'test_invalid_travel_commit_preserves_memory_disk_and_digest',
    'test_mall_replace_failure_then_retry_preserves_shared_state',
    'test_legacy_unopened_page_attachment_rejects_without_disk_write',
    'test_missing_attached_legacy_level_is_a_value_error_without_writes',
]


class TimedResult(unittest.TextTestResult):
    def startTest(self, test):
        self.started = time.perf_counter()
        super().startTest(test)

    def stopTest(self, test):
        DURATIONS.append(dict(test=test.id(), seconds=time.perf_counter() - self.started))
        super().stopTest(test)


def main():
    global CAPTURE, BUSY, fixtures, legacy_fixture, persistence, cultivation_state, route_for, DURATIONS
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('methods', nargs='*')
    args = parser.parse_args()
    unknown = [name for name in args.methods if name not in METHODS]
    if unknown:
        parser.error('unknown methods: ' + ', '.join(unknown))
    started_at = datetime.now(timezone(timedelta(hours=8))).isoformat()
    outer_start = time.perf_counter()
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))
    sys.path.insert(1, str(ROOT / 'static'))
    sys.addaudithook(audit_open)
    for rel in ('cultivation_state.py', 'travel_state.py', 'native_purchase_store.py',
                'native_mall.py', 'native_mall_catalog.py', 'static/test_native_mall.py',
                'static/test_jingmai_legacy_store.py', 'static/mall/catalog.json',
                'static/jingmai/resource_tables.json'):
        record_input(ROOT / rel)
    import test_native_mall as fixtures
    import test_jingmai_legacy_store as legacy_fixture
    import native_purchase_store as persistence
    import cultivation_state
    from native_travel_catalog import route as route_for
    methods = args.methods or METHODS
    DURATIONS = []
    suite = unittest.TestSuite(SharedStateVerification(name) for name in methods)
    stream = io.StringIO()
    test_started_at = datetime.now(timezone(timedelta(hours=8))).isoformat()
    run_start = time.perf_counter()
    result = unittest.TextTestRunner(stream=stream, verbosity=2, resultclass=TimedResult).run(suite)
    test_seconds = time.perf_counter() - run_start
    CAPTURE = False
    BUSY = True
    after = {p: digest(p) if Path(p).is_file() else None for p in BEFORE}
    BUSY = False
    changed = [p for p in BEFORE if BEFORE[p] != after[p]]
    test_success = result.wasSuccessful()
    report = dict(
        schema='phase12-shared-state-verification-v1', started_at=started_at,
        test_started_at=test_started_at,
        finished_at=datetime.now(timezone(timedelta(hours=8))).isoformat(),
        command='E:/Python315/python.exe -B -X utf8 static/mall/phase12_shared_state_verify_20261128.py'
                + ((' ' + ' '.join(args.methods)) if args.methods else ''),
        tests_run=result.testsRun, successes=result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped),
        failures=[dict(test=t.id(), traceback=tb) for t, tb in result.failures],
        errors=[dict(test=t.id(), traceback=tb) for t, tb in result.errors],
        skipped=[dict(test=t.id(), reason=reason) for t, reason in result.skipped],
        unittest_success=test_success, test_seconds=test_seconds,
        total_seconds=time.perf_counter() - outer_start, durations=DURATIONS,
        input_hashing='Core inputs hashed before production imports; every additional workspace read/import source is hashed before its first open via the audit hook; all captured inputs rehashed after tests.',
        input_hashes_before=BEFORE, input_first_read_at=FIRST_READ, input_hashes_after=after,
        input_drift=changed, input_count=len(BEFORE), verifier_sha256=digest(__file__),
        observations=OBSERVATIONS, mall_route_calls=ROUTES,
        mall_route_call_count=len(ROUTES),
        real_paid_orders=sum(x['result'] == 0 and x['point_debit'] == 4800 and x['new_receipts'] == 1 for x in ROUTES),
        runtime_write_paths=sorted(set(WRITE_EVENTS)), system_temp_root=str(TEMP_ROOT),
        runtime_write_scope_violations=SCOPE_VIOLATIONS,
        production_files_modified=[], existing_tests_modified=[], formal_saves_accessed=False,
        services_restarted=False, game_launched_or_attached=False, agents_created_or_closed=0,
        joint_335_rerun=False, node_checks_run=0,
        count_boundary='Tests are method counts; fixture setup and route/replay calls are not additional test methods. Existing fixture construction is reused without loading existing suites.',
        remaining_scope='Only world travel state, pending world reservation and map cooldown are exercised; no claim for active dungeon instances, yulingong branches or qizhen/transfer-specific recovery.',
    )
    report['exit_code'] = 0 if test_success and not changed and not SCOPE_VIOLATIONS else 1
    PREFIX.with_suffix('.log').write_text(stream.getvalue(), encoding='utf-8')
    out = PREFIX.with_suffix('.json')
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    checked = json.loads(out.read_text(encoding='utf-8'))
    print(json.dumps(dict(report=str(out), tests_run=checked['tests_run'], successes=checked['successes'],
                          failures=len(checked['failures']), errors=len(checked['errors']),
                          test_seconds=checked['test_seconds'], total_seconds=checked['total_seconds'],
                          input_count=checked['input_count'], input_drift=checked['input_drift'],
                          mall_route_calls=checked['mall_route_call_count'], real_paid_orders=checked['real_paid_orders'],
                          scope_violations=checked['runtime_write_scope_violations'],
                          observations=checked['observations'], exit_code=checked['exit_code']), ensure_ascii=False))
    return report['exit_code']


if __name__ == '__main__':
    raise SystemExit(main())

