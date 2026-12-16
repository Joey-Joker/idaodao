"""当前 identity 持久化契约的三项独占补验；所有角色及事务写入仅在系统临时目录。"""
from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone, timedelta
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
INPUT_JOURNAL = Path(str(PREFIX) + '.inputs.before.jsonl')
INPUTS = {}
WRITE_PATHS = set()
VIOLATIONS = []
FORMAL_READ_ATTEMPTS = []
OBS = {}
ROUTES = []
DURATIONS = []
STAGES = {}
BUSY = False
CAPTURE = True


def now():
    return datetime.now(timezone(timedelta(hours=8))).isoformat()


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def record_input(path):
    global BUSY
    path = Path(path).resolve()
    if not path.is_relative_to(ROOT) or str(path).startswith(str(PREFIX)):
        return
    if path.suffix == '.pyc' and path.parent.name == '__pycache__':
        source = Path(importlib.util.source_from_cache(str(path)))
        if source.is_file():
            record_input(source)
    if str(path) in INPUTS or not path.is_file():
        return
    BUSY = True
    try:
        row = dict(path=str(path), sha256=digest(path), first_read_at=now())
        INPUTS[str(path)] = row['sha256']
        with INPUT_JOURNAL.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')
    finally:
        BUSY = False


def audit(event, args):
    if BUSY:
        return
    writes = []
    if event == 'open' and isinstance(args[0], (str, bytes, os.PathLike)):
        path = Path(os.fsdecode(args[0])).resolve()
        mode, flags = args[1], args[2]
        writing = (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (
            isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
        if writing:
            writes = [path]
        else:
            if path.parent == ROOT and (path.name.startswith('role_inventory_') or path.name in (
                    'offline_roles.json', 'offline_inventory.json', 'offline_inventory.mall.json', 'offline_inventory.migration.json')):
                FORMAL_READ_ATTEMPTS.append(str(path))
                raise PermissionError('contract verifier must not load formal saves: ' + str(path))
            if CAPTURE:
                record_input(path)
    elif event in ('os.rename', 'os.replace'):
        writes = args[:2]
    elif event in ('os.remove', 'os.rmdir', 'os.mkdir'):
        writes = args[:1]
    for value in writes:
        if not isinstance(value, (str, bytes, os.PathLike)):
            continue
        path = Path(os.fsdecode(value)).resolve()
        if str(path).startswith(str(PREFIX)):
            continue
        WRITE_PATHS.add(str(path))
        if not path.is_relative_to(TEMP_ROOT):
            VIOLATIONS.append(dict(event=event, path=str(path)))
            raise PermissionError('contract verifier write outside system temp: ' + str(path))


class IdentityContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OBS['owner_fixture'] = dict(stage='class_setup', source='static/identity/test_native_identity_music_gain.py:42-75',
                                    reused_methods=['setUpClass', 'setUp', 'play', 'finish'], existing_test_methods_run=0)
        owner_fixture.GainTests.setUpClass()
        fixture = owner_fixture.GainTests()
        cls.addClassCleanup(fixture.doCleanups)
        fixture.setUp()
        if not fixture.path.resolve().is_relative_to(TEMP_ROOT):
            raise AssertionError('owner fixture save must stay in system TemporaryDirectory')
        OBS['owner_fixture']['stage'] = 'producer_start'
        fixture.play()
        OBS['owner_fixture']['stage'] = 'producer_finish'
        fixture.finish()
        if fixture.store.actor != mall_fixture.ACTOR:
            raise AssertionError('existing music and mall fixtures must have the same actor')
        cls.identity = deepcopy(fixture.store.state.identity)
        cls.gain_key = owner_fixture.GAIN_KEY
        cls.lease_count = len(cls.identity['activities'][cls.gain_key]['leases'])
        if cls.lease_count != 1 or not cls.identity['history'] or not cls.identity['core']:
            raise AssertionError('real owner fixture did not produce one persisted lease and actual identity receipts')
        cls.catalog = mall_fixture.MallCatalog()
        OBS['owner_fixture'].update(stage='ready', actor=fixture.store.actor,
                                    gain_key=cls.gain_key, leases=cls.lease_count,
                                    identity_receipts=len(cls.identity['history']),
                                    local_duration_ms=owner_fixture.GAIN_DURATION_MS,
                                    save_path=str(fixture.path),
                                    note='Real production adapter play/finish in an isolated fixture; no hand-built lease, gain or success receipt. This is fixture construction, not an existing test method.')

    def setUp(self):
        STAGES[self.id()] = 'fixture_seed'
        self.case = mall_fixture.MallTests()
        self.case.catalog = self.catalog
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.assertTrue(Path(self.case.tmp.name).resolve().is_relative_to(TEMP_ROOT))
        self.seed_mall = self.case.attach(nonce='phase13-seed')
        self.path = self.seed_mall.store.path
        draft = deepcopy(self.seed_mall.store.state)
        draft.identity = deepcopy(self.identity)
        self.path.write_bytes(self.seed_mall.store._serialize(draft))
        self.raw = self.path.read_bytes()
        self.mtime = self.path.stat().st_mtime_ns
        self.expected_identity = deepcopy(self.identity)
        STAGES[self.id()] = 'production_contract'

    def cold(self, path=None):
        base = self.seed_mall.store
        return persistence.PurchaseStore(self.path if path is None else path, self.seed_mall.actor,
                                         base.policies, wall_clock=base.wall_clock, mono_clock=base.mono_clock)

    def unchanged_disk(self):
        self.assertEqual(self.path.read_bytes(), self.raw)
        self.assertEqual(self.path.stat().st_mtime_ns, self.mtime)

    def send(self, mall, packet, label):
        points = mall.store.state.wallets['points']
        receipts = len(mall.store.state.receipts)
        result = self.case.error(mall.handle_request(0x3a6b, packet))
        ROUTES.append(dict(test=self.id(), label=label, result=result,
                           point_debit=points - mall.store.state.wallets['points'],
                           new_receipts=len(mall.store.state.receipts) - receipts))
        return result

    def test_nonempty_identity_cold_load_is_readonly_and_reserves_music_lease(self):
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=AssertionError('cold load must not write')) as writer:
            first, second = self.cold(), self.cold()
        writer.assert_not_called()
        self.assertEqual(first.state.identity, self.expected_identity)
        self.assertEqual(second.state.identity, self.expected_identity)
        self.assertEqual(first.persisted_sha256, hashlib.sha256(self.raw).hexdigest())
        self.unchanged_disk()
        no_leases = deepcopy(first.state.identity)
        no_leases['activities'][self.gain_key]['leases'] = {}
        reserved_delta = identity_state.remaining_receipt_capacity(no_leases) - identity_state.remaining_receipt_capacity(first.state.identity)
        self.assertEqual(reserved_delta, self.lease_count)
        OBS['cold_load'] = dict(nonempty_core_preserved=True, actual_history_preserved=True,
                                lease_preserved=True, two_opens_readonly=True,
                                music_lease_reserved_receipts=reserved_delta)

    def test_purchase_reopen_and_exact_replay_preserve_nonempty_identity(self):
        mall = self.case.attach(nonce='phase13-contract-order')
        mall.role = dict(level=146)
        self.unchanged_disk()
        self.assertEqual(mall.store.state.identity, self.expected_identity)
        before_receipts = deepcopy(mall.store.state.receipts)
        before_points = mall.store.state.wallets['points']
        before_count = sum(i.count for i in mall.store.state.items if i.template_id == 9554009)
        packet = mall_fixture.request([(80, 1, 4800, 0)], tick=1301)
        self.assertEqual(self.send(mall, packet, 'new-order'), 0)
        self.assertEqual(mall.store.state.wallets['points'], before_points - 4800)
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id == 9554009), before_count + 1)
        self.assertEqual(mall.store.state.identity, self.expected_identity)
        self.assertEqual(len(mall.store.state.receipts), len(before_receipts) + 1)
        self.assertEqual({k: mall.store.state.receipts[k] for k in before_receipts}, before_receipts)
        self.assertEqual(len(set(mall.store.state.receipts) - set(before_receipts)), 1)
        saved = self.path.read_bytes()
        saved_mtime = self.path.stat().st_mtime_ns
        self.assertEqual(json.loads(saved)['identity'], self.expected_identity)
        reopened = self.case.attach(nonce='phase13-contract-order')
        reopened.role = dict(level=146)
        self.assertEqual(reopened.store.state.identity, self.expected_identity)
        self.assertEqual(reopened.store.state.wallets, mall.store.state.wallets)
        self.assertEqual(sorted(reopened.store.state.items, key=lambda i: i.guid),
                         sorted(mall.store.state.items, key=lambda i: i.guid))
        replay_state = deepcopy(reopened.store.state)
        replay_digest = reopened.store.persisted_sha256
        with patch.object(reopened.store, '_commit', side_effect=AssertionError('Exact replay must not commit')) as committer:
            self.assertEqual(self.send(reopened, packet, 'cold-exact-replay'), 0)
        committer.assert_not_called()
        self.assertEqual(reopened.store.state, replay_state)
        self.assertEqual(reopened.store.persisted_sha256, replay_digest)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.path.stat().st_mtime_ns, saved_mtime)
        self.assertEqual(reopened.store.state.identity, self.expected_identity)
        self.assertEqual(reopened.store.state.wallets['points'], before_points - 4800)
        OBS['mall_roundtrip'] = dict(product=80, paid_once=True, actual_history_and_lease_preserved=True,
                                     reopened=True, exact_replay_no_write=True,
                                     one_new_receipt_asserted=True, full_replay_state_equal=True,
                                     exact_replay_commit_not_called=True)

    def test_invalid_identity_cold_load_and_commit_reject_without_writes(self):
        store = self.cold()
        original = store.state
        original_copy = deepcopy(original)
        digest_before = store.persisted_sha256
        rejections = []
        for label in ('orphan_music_lease', 'boolean_pet_show_cooldown'):
            with self.subTest(case=label):
                proposed = deepcopy(original)
                if label == 'orphan_music_lease':
                    music = proposed.identity['activities'][self.gain_key]
                    orphan = 'id_' + 'f' * 64
                    self.assertNotIn(orphan, music['completed'])
                    music['leases'][next(iter(music['leases']))] = orphan
                    message = 'orphan local music lease'
                else:
                    proposed.identity['activities']['pet_show_ready_at_ms'] = True
                    message = 'Invalid saved pet show cooldown'
                proposed.wallets['points'] -= 1
                with patch('native_purchase_store._replace_purchase_bytes') as writer:
                    with self.assertRaisesRegex(persistence.PurchaseError, message) as commit_error:
                        store._commit(proposed)
                writer.assert_not_called()
                self.assertIs(store.state, original)
                self.assertEqual(store.state, original_copy)
                self.assertEqual(store.persisted_sha256, digest_before)
                self.unchanged_disk()
                bad_path = self.path.parent / ('invalid_' + label + '.mall.json')
                doc = json.loads(self.raw)
                doc['identity'] = deepcopy(proposed.identity)
                bad_bytes = json.dumps(doc, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
                bad_path.write_bytes(bad_bytes)
                bad_mtime = bad_path.stat().st_mtime_ns
                with patch('native_purchase_store._replace_purchase_bytes') as writer:
                    with self.assertRaisesRegex(persistence.PurchaseError, message) as load_error:
                        self.cold(bad_path)
                writer.assert_not_called()
                self.assertEqual(bad_path.read_bytes(), bad_bytes)
                self.assertEqual(bad_path.stat().st_mtime_ns, bad_mtime)
                self.assertIs(store.state, original)
                self.assertEqual(store.state, original_copy)
                self.assertEqual(store.persisted_sha256, digest_before)
                self.unchanged_disk()
                rejections.append(dict(case=label, commit_exception=type(commit_error.exception).__name__,
                                       cold_load_exception=type(load_error.exception).__name__, message=message,
                                       original_memory_and_digest_unchanged=True, both_files_unchanged=True))
        self.assertEqual(self.cold().state.identity, self.expected_identity)
        OBS['invalid_identity'] = dict(cases=rejections, rejection_boundary_checks=len(rejections) * 2)


METHODS = (
    'test_nonempty_identity_cold_load_is_readonly_and_reserves_music_lease',
    'test_purchase_reopen_and_exact_replay_preserve_nonempty_identity',
    'test_invalid_identity_cold_load_and_commit_reject_without_writes',
)


class TimedResult(unittest.TextTestResult):
    def startTest(self, test):
        self.started = time.perf_counter()
        super().startTest(test)

    def stopTest(self, test):
        DURATIONS.append(dict(test=test.id(), seconds=time.perf_counter() - self.started,
                              last_stage=STAGES.get(test.id())))
        super().stopTest(test)


def main():
    global BUSY, CAPTURE, mall_fixture, owner_fixture, persistence, identity_state
    started_at, start = now(), time.perf_counter()
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))
    sys.path.insert(1, str(ROOT / 'static'))
    INPUT_JOURNAL.write_text('', encoding='utf-8')
    sys.addaudithook(audit)
    identity_path = ROOT / 'identity_state.py'
    identity_raw = identity_path.read_bytes()
    identity_sha = hashlib.sha256(identity_raw).hexdigest()
    snapshot = Path(str(PREFIX) + '.identity.before.py')
    snapshot.write_bytes(identity_raw)
    snapshot_meta = dict(captured_at=now(), source=str(identity_path), sha256=identity_sha,
                         snapshot=str(snapshot), input_journal=str(INPUT_JOURNAL),
                         journal_contract='Each actual workspace input SHA is appended before its first use; both cached bytecode and corresponding source are recorded when present.')
    snapshot_meta_path = Path(str(PREFIX) + '.snapshot.json')
    snapshot_meta_path.write_text(json.dumps(snapshot_meta, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    assert snapshot.read_bytes() == identity_raw
    for rel in ('native_purchase_store.py', 'native_mall.py', 'native_mall_catalog.py',
                'static/test_native_mall.py', 'static/identity/test_native_identity_music_gain.py',
                'static/identity/test_identity_music_local_gain.py'):
        record_input(ROOT / rel)
    import test_native_mall as mall_fixture
    import static.identity.test_native_identity_music_gain as owner_fixture
    import native_purchase_store as persistence
    import identity_state
    stream = io.StringIO()
    test_started_at, test_start = now(), time.perf_counter()
    result = unittest.TextTestRunner(stream=stream, verbosity=2, resultclass=TimedResult).run(
        unittest.TestSuite(IdentityContractTests(name) for name in METHODS))
    test_seconds = time.perf_counter() - test_start
    CAPTURE = False
    BUSY = True
    after = {p: digest(p) if Path(p).is_file() else None for p in INPUTS}
    BUSY = False
    drift = [dict(path=p, before=INPUTS[p], after=after[p]) for p in INPUTS if INPUTS[p] != after[p]]
    snapshot_matches_input = INPUTS[str(identity_path)] == identity_sha
    frozen = not drift and snapshot_matches_input
    code = 0 if result.wasSuccessful() and frozen and not VIOLATIONS and not FORMAL_READ_ATTEMPTS else 1
    report = dict(schema='phase13-identity-contract-followup-v1', started_at=started_at,
                  test_started_at=test_started_at, finished_at=now(),
                  command='E:/Python315/python.exe -B -X utf8 static/mall/phase13_identity_contract_final_20261128.py',
                  tests_run=result.testsRun,
                  successes=result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped),
                  failures=[dict(test=t.id(), traceback=tb, stage=STAGES.get(t.id(), OBS.get('owner_fixture', {}).get('stage'))) for t, tb in result.failures],
                  errors=[dict(test=t.id(), traceback=tb, stage=STAGES.get(t.id(), OBS.get('owner_fixture', {}).get('stage'))) for t, tb in result.errors],
                  skipped=[dict(test=t.id(), reason=why) for t, why in result.skipped],
                  unittest_success=result.wasSuccessful(), test_seconds=test_seconds, total_seconds=time.perf_counter()-start,
                  durations=DURATIONS, identity_source_snapshot=snapshot_meta, snapshot_matches_input=snapshot_matches_input,
                  input_hashes_before=INPUTS, input_hashes_after=after, input_count=len(INPUTS), input_drift=drift,
                  source_and_input_frozen=frozen, coverage_claim_valid_on_frozen_inputs=result.wasSuccessful() and frozen,
                  verifier_sha256=digest(__file__), observations=OBS, mall_route_calls=ROUTES,
                  mall_route_call_count=len(ROUTES),
                  real_paid_orders=sum(r['result']==0 and r['point_debit']==4800 and r['new_receipts']==1 for r in ROUTES),
                  runtime_mutation_paths=sorted(WRITE_PATHS), system_temp_root=str(TEMP_ROOT),
                  runtime_write_scope_violations=VIOLATIONS, formal_save_read_attempts=FORMAL_READ_ATTEMPTS,
                  production_files_modified=[], existing_tests_modified=[], formal_saves_modified=False,
                  existing_test_methods_run=0, prior_31_or_335_rerun=False, agents_created_or_closed=0,
                  count_boundary='Follow-up execution of the same three methods with stronger receipt and full replay-state assertions. Not three additional distinct methods; not a rerun of historical 31 or 335.',
                  scope='Current supported nonempty identity with real owner-generated music core/history/lease; lease reservation, mall persistence and two malformed-input families. No claim to validate every optional identity activity, original server music TTL, or complete item consumers.',
                  exit_code=code)
    PREFIX.with_suffix('.log').write_text(stream.getvalue(), encoding='utf-8')
    out = PREFIX.with_suffix('.json')
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    checked = json.loads(out.read_text(encoding='utf-8'))
    print(json.dumps(dict(report=str(out), tests_run=checked['tests_run'], successes=checked['successes'],
                          failures=len(checked['failures']), errors=len(checked['errors']),
                          test_seconds=checked['test_seconds'], total_seconds=checked['total_seconds'],
                          identity_sha256=identity_sha, input_count=checked['input_count'], input_drift=drift,
                          frozen=frozen, mall_route_calls=len(ROUTES), real_paid_orders=checked['real_paid_orders'],
                          observations=OBS, scope_violations=VIOLATIONS, exit_code=code), ensure_ascii=False))
    return code


if __name__ == '__main__':
    raise SystemExit(main())

