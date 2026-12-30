"""Advance IO boundaries through CareerSession; every save stays in system Temp."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import datetime
import difflib
import hashlib
import io
import json
import sys
import tempfile
import traceback
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static')]
from static import test_native_fashion_advance as fixture
import native_fashion_advance as advance
from native_role_store import save_roles

BACKUP = ROOT / 'backups/mall_six_agents_20261125/fashion_advance_io_boundary_refine_20261126'
BASE = ROOT / 'static/mall/fashion_advance_io_boundary_refine_20261126'
PHASE = 'verify'
OBSERVATIONS = []


def identity(path):
    path = Path(path)
    return dict(path=path.as_posix(), bytes=path.stat().st_size,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest())


class AdvanceBoundaryTests(unittest.TestCase):
    def check(self, label, condition):
        self.assertTrue(condition, label)
        self.evidence['checks'].append(label)

    def setUp(self):
        self.evidence = dict(method=self._testMethodName, checks=[],
                             fault_origin='explicit unittest.mock injection', natural_os_failure=False)
        OBSERVATIONS.append(self.evidence)
        self.case = fixture.roles.CareerSessionTests()
        self.case.setUp()
        self.addCleanup(self.cleanup_fixture)
        self.root = self.case.root.resolve()
        self.check('fixture_is_system_temp', self.root.is_relative_to(Path(tempfile.gettempdir()).resolve()))
        self.role = dict(self.case.session.roles.roles[0], career=1, level=150)
        save_roles(self.root / 'offline_roles.json', [self.role])
        self.client = self.enter()
        self.mall = self.client.active[2]
        self.store = self.mall.store
        self.fashion = self.client.fashion
        self.check('exact_save_is_inside_temp', self.store.path.resolve().is_relative_to(self.root))
        self.raw = fixture.advance_request(self.role['actor_id'], 4572, tick=2026112601, callback=851)
        self.key = hashlib.sha256(self.raw).hexdigest()
        self.evidence.update(temp_root=self.root.as_posix(), save_path=self.store.path.as_posix(),
                             request=dict(mid='0x48a', action=9, fashion_id=4572, callback=851,
                                          sha256=self.key, bytes=self.raw.hex()))

    def cleanup_fixture(self):
        self.case.tearDown()
        self.check('temp_fixture_removed', not self.root.exists())

    def enter(self):
        client = self.case.fresh()
        self.case.login(client)
        self.case.select(client, self.role)
        return client

    def attempt(self):
        calls = []
        selected = {'career_session.py': {'handle_request', '_dispatch_resolved_request'},
                    'native_fashion.py': {'handle_request', 'commit_proposal'},
                    'native_fashion_advance.py': {'handle'},
                    'native_purchase_store.py': {'_commit', '_replace_purchase_bytes'}}

        def profile(frame, event, arg):
            if event == 'call':
                name = Path(frame.f_code.co_filename).name
                if frame.f_code.co_name in selected.get(name, ()):
                    calls.append(dict(source=name, function=frame.f_code.co_name,
                                      definition_line=frame.f_code.co_firstlineno))

        packets, error = None, None
        start = len(self.case.events)
        old_profile = sys.getprofile()
        try:
            sys.setprofile(profile)
            packets = self.client.handle_request(0x48a, self.raw)
        except OSError as exc:
            error = dict(type=type(exc).__name__, message=str(exc), traceback=traceback.format_exc())
        finally:
            sys.setprofile(old_profile)
        outcome = dict(exception=error, packet_mids=None if packets is None else [hex(fixture.roles.op(p)) for p in packets],
                       native_ack=None if packets is None else fixture.result(packets, 9), route=calls,
                       events=[dict(event=args[0], fields=kw) for args, kw in self.case.events[start:]
                               if args and args[0].startswith('fashion_advance_')])
        self.evidence['fault_outcome'] = outcome
        self.check('real_career_session_route', any(c['source'] == 'career_session.py' for c in calls))
        self.check('real_advance_handler_route', any(c['source'] == 'native_fashion_advance.py' for c in calls))
        if PHASE == 'baseline' or self._testMethodName == 'test_uncommitted_write_failure':
            self.check('only_native_failure_packet', outcome['packet_mids'] == ['0x48b'])
            self.check('native_failure_preserves_progress_and_callback',
                       tuple(outcome['native_ack']) == (-120008, 9, 4572, 0, 0, self.old_progress, 851))
            self.check('no_exception_escaped', error is None)
        else:
            self.check('injected_oserror_escaped', error is not None and error['type'] == 'OSError')
            self.check('no_failure_ack_returned', packets is None)
            self.check('no_business_rejection_emitted', not outcome['events'])
        return outcome

    def verify_replays(self, expected_keys):
        committed = self.store.path.read_bytes()
        progress = len(expected_keys)
        remaining = 3 - progress
        with patch.object(self.store, '_commit', wraps=self.store._commit) as commit:
            packets = self.client.handle_request(0x48a, self.raw)
        ack = fixture.result(packets, 9)
        self.check('hot_replay_zero_gain', ack == (0, 9, 4572, 0, 0, progress, 851))
        self.check('hot_replay_no_commit', commit.call_count == 0)
        self.check('hot_replay_exact_save_unchanged', self.store.path.read_bytes() == committed)
        self.check('hot_replay_exact_receipts', self.store.state.fashion_advance[4572] == expected_keys)
        loaded = self.enter()
        loaded_store = loaded.active[2].store
        self.check('disk_reload_exact_material_and_receipts',
                   fixture.stock(loaded_store, 180933) == remaining
                   and loaded_store.state.fashion_advance[4572] == expected_keys)
        loaded_bytes = loaded_store.path.read_bytes()
        with patch.object(loaded_store, '_commit', wraps=loaded_store._commit) as commit:
            cold_ack = fixture.result(loaded.handle_request(0x48a, self.raw), 9)
        self.check('cold_replay_zero_gain', cold_ack == (0, 9, 4572, 0, 0, progress, 851))
        self.check('cold_replay_no_commit', commit.call_count == 0)
        self.check('cold_replay_exact_save_unchanged', loaded_store.path.read_bytes() == loaded_bytes)
        self.evidence['replays'] = dict(hot_ack=ack, cold_ack=cold_ack, remaining_material=remaining,
                                       durable_receipts=expected_keys,
                                       save_sha256=hashlib.sha256(committed).hexdigest())

    def test_paid_replay_encoder(self):
        fixture.seed(self.mall, 180933, 3, bound=1)
        first = fixture.result(self.client.handle_request(0x48a, self.raw), 9)
        self.check('setup_paid_once', first == (0, 9, 4572, 0, 1, 1, 851))
        before = deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        self.old_progress = 1
        real_encode = advance.build_advance_result
        fault_calls = []

        def encode(*args, **kw):
            if not kw.get('error', 0):
                fault_calls.append(dict(args=args, kwargs=kw))
                raise OSError('injected already-paid replay encoding failure')
            return real_encode(*args, **kw)

        with patch.object(self.store, '_commit', wraps=self.store._commit) as commit:
            with patch.object(advance, 'build_advance_result', side_effect=encode):
                self.attempt()
        self.check('replay_encoding_fault_once', len(fault_calls) == 1)
        self.check('faulting_paid_replay_no_commit', commit.call_count == 0)
        self.check('faulting_paid_replay_assets_and_receipts_unchanged', self.store.state == before)
        self.check('faulting_paid_replay_disk_unchanged', self.store.path.read_bytes() == saved)
        self.evidence.update(injection_point='native_fashion_advance.build_advance_result on paid replay success encoding',
                             fault_calls=fault_calls, real_commit_calls=commit.call_count)
        self.verify_replays([self.key])

    def committed_fault(self, point):
        fixture.seed(self.mall, 180933, 3, bound=1)
        old_state = self.store.state
        saved = self.store.path.read_bytes()
        self.old_progress = 0
        faults = []
        if point == 'restore':
            real_restore = self.mall._restore

            def restore():
                result = real_restore()
                faults.append('real mall._restore returned, then injected OSError')
                raise OSError('injected post-commit restore failure')

            fault = patch.object(self.mall, '_restore', side_effect=restore)
        else:
            def prepare(proposed):
                self.check('stage_prepared_from_new_proposal', proposed is not old_state)

                def install():
                    self.evidence['synthetic_stage_install_entered'] = True
                    faults.append('injected synthetic stage.install OSError after real commit and restore')
                    raise OSError('injected post-commit effect install failure')

                return SimpleNamespace(install=install)

            fault = patch.object(self.fashion, 'prepare_effects', side_effect=prepare)
        with patch.object(self.store, '_commit', wraps=self.store._commit) as commit:
            with fault:
                self.attempt()
        injected_publish_failures = [row for row in faults if isinstance(row, str)]
        self.check('post_commit_fault_once', len(injected_publish_failures) == 1)
        if point == 'stage.install':
            self.check('synthetic_stage_install_reached_before_injected_error',
                       self.evidence.get('synthetic_stage_install_entered') is True)
        self.check('real_store_commit_once', commit.call_count == 1)
        self.check('store_state_identity_changed_after_commit', self.store.state is not old_state)
        self.check('committed_save_changed', self.store.path.read_bytes() != saved)
        self.check('exact_material_debit_and_receipt_retained', fixture.stock(self.store, 180933) == 2
                   and self.store.state.fashion_advance[4572] == [self.key])
        self.evidence.update(injection_point=point,
                             injection_kind=('natural owner _restore wrapped after it returned' if point == 'restore'
                                             else 'synthetic prepared stage; install raises after real Store commit and mall restore'),
                             fault_calls=faults, real_commit_calls=commit.call_count,
                             committed_file_changed=True, state_identity_changed=True)
        self.verify_replays([self.key])

    def test_post_commit_restore(self):
        self.committed_fault('restore')

    def test_post_commit_stage_install(self):
        self.committed_fault('stage.install')

    def test_uncommitted_write_failure(self):
        fixture.seed(self.mall, 180933, 3, bound=1)
        prior = fixture.advance_request(self.role['actor_id'], 4572, tick=2026112600, callback=851)
        prior_key = hashlib.sha256(prior).hexdigest()
        self.check('setup_prior_progress_one',
                   fixture.result(self.client.handle_request(0x48a, prior), 9) == (0, 9, 4572, 0, 1, 1, 851))
        self.old_progress = 1
        old_state = self.store.state
        before = deepcopy(old_state)
        before_bag = deepcopy(self.mall.items.bag.items)
        saved = self.store.path.read_bytes()
        digest = self.store.persisted_sha256
        calls = []

        def fail_replace(source, target):
            source, target = Path(source).resolve(), Path(target).resolve()
            self.check('fault_target_exact_temp_save', target == self.store.path.resolve())
            self.check('actual_staging_file_inside_temp', source.is_relative_to(self.root) and source.is_file())
            calls.append(dict(source=source.as_posix(), target=target.as_posix()))
            raise OSError('injected uncommitted purchase atomic_replace failure')

        with patch.object(self.store, '_commit', wraps=self.store._commit) as commit:
            with patch('native_inventory_store.atomic_replace', side_effect=fail_replace):
                self.attempt()
        self.check('single_write_failure', len(calls) == 1 and commit.call_count == 1)
        self.check('uncommitted_state_identity_unchanged', self.store.state is old_state)
        self.check('full_assets_receipts_unchanged', self.store.state == before)
        self.check('live_bag_unchanged', self.mall.items.bag.items == before_bag)
        self.check('exact_save_and_digest_unchanged', self.store.path.read_bytes() == saved
                   and self.store.persisted_sha256 == digest)
        self.check('uncommitted_receipt_absent', self.key not in self.store.state.fashion_advance[4572])
        self.check('failed_staging_file_removed', not Path(calls[0]['source']).exists())
        with patch.object(self.store, '_commit', wraps=self.store._commit) as commit:
            recovered = fixture.result(self.client.handle_request(0x48a, self.raw), 9)
        self.check('recovery_same_request_one_real_commit', commit.call_count == 1)
        self.check('recovery_preserves_progress_callback', recovered == (0, 9, 4572, 0, 1, 2, 851))
        self.check('recovery_exact_material_debit', fixture.stock(self.store, 180933) == 1)
        self.evidence.update(injection_point='native_inventory_store.atomic_replace before save replacement',
                             fault_calls=calls, recovery_ack=recovered, real_commit_calls=commit.call_count)
        self.verify_replays([prior_key, self.key])

    def test_purchase_error_original_rejection(self):
        self.evidence.update(fault_origin='natural existing PurchaseError: no material in valid Temp fixture',
                             natural_os_failure=False, injection_point=None)
        before = deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        with patch.object(self.store, '_commit', wraps=self.store._commit) as commit:
            packets = self.client.handle_request(0x48a, self.raw)
        ack = fixture.result(packets, 9)
        self.check('purchaseerror_only_native_failure', [fixture.roles.op(p) for p in packets] == [0x48b])
        self.check('purchaseerror_progress_callback_preserved', ack == (-120008, 9, 4572, 0, 0, 0, 851))
        self.check('purchaseerror_no_commit', commit.call_count == 0)
        self.check('purchaseerror_full_state_and_save_unchanged',
                   self.store.state == before and self.store.path.read_bytes() == saved)
        self.evidence.update(fault_outcome=dict(exception=None, packet_mids=['0x48b'], native_ack=ack, route=[], events=[]),
                             native_ack=ack, real_commit_calls=commit.call_count)


def main():
    global PHASE
    if sys.argv[1:] not in (['--baseline'], ['--verify']):
        raise SystemExit('use --baseline before the repair, then --verify')
    PHASE = sys.argv[1][2:]
    names = ['test_paid_replay_encoder', 'test_post_commit_restore', 'test_post_commit_stage_install']
    if PHASE == 'verify':
        names += ['test_uncommitted_write_failure', 'test_purchase_error_original_rejection']
    base = BACKUP / 'baseline_final3' if PHASE == 'baseline' else BASE
    outputs = [base.with_suffix(ext) for ext in ('.json', '.log', '.sha256')]
    for path in outputs:
        if path.exists():
            raise FileExistsError(path)
    manifest = json.loads((BACKUP / 'backup_manifest.json').read_text(encoding='utf-8'))
    before = [identity(row['path']) for row in manifest['inputs']]
    loaded_source = identity(BACKUP / 'native_fashion_advance.py' if PHASE == 'baseline'
                             else ROOT / 'native_fashion_advance.py')
    if PHASE == 'baseline' and loaded_source['sha256'] != manifest['source']['sha256']:
        raise AssertionError('baseline executable must be the backed-up d292 source')
    stream = io.StringIO()
    repaired_handle = advance.handle
    try:
        if PHASE == 'baseline':
            exec(compile((BACKUP / 'native_fashion_advance.py').read_text(encoding='utf-8'),
                         'backed-up-d292/native_fashion_advance.py', 'exec'), advance.__dict__)
        result = unittest.TextTestRunner(stream=stream, verbosity=2).run(
            unittest.TestSuite([AdvanceBoundaryTests(name) for name in names]))
    finally:
        advance.handle = repaired_handle
    after = [identity(row['path']) for row in manifest['inputs']]
    preserved = [dict(before=row, after=identity(row['path']),
                      unchanged=identity(row['path']) == row) for row in manifest['preserved_artifacts']]
    evidence = dict(schema='fashion_advance_io_boundary_refine/v1', phase=PHASE,
                    recorded_at=datetime.datetime.now().astimezone().isoformat(),
                    production_before=manifest['source'], production_under_test=loaded_source,
                    runtime_implementation_identity=loaded_source,
                    inputs_at_start=before, inputs_at_end=after,
                    input_drift_during_run=[dict(before=a, after=b) for a, b in zip(before, after) if a != b],
                    preserved_previous_deliveries=preserved,
                    backup_manifest=identity(BACKUP / 'backup_manifest.json'),
                    backup_source=identity(BACKUP / 'native_fashion_advance.py'),
                    tests=dict(methods=result.testsRun, checks=sum(len(r['checks']) for r in OBSERVATIONS),
                               successful=result.wasSuccessful(), failures=len(result.failures), errors=len(result.errors),
                               original_methods_replayed=0, full_suites_replayed=False),
                    scenarios=OBSERVATIONS, natural_os_failures_observed=0,
                    scope=dict(production_write_set=['native_fashion_advance.py'],
                               inventory_save_targets='only CareerSessionTests system TemporaryDirectory',
                               shared_service_operations=0, formal_role_writes=0),
                    runner_output=stream.getvalue())
    if PHASE == 'verify':
        baseline_path = BACKUP / 'baseline_final3.json'
        baseline = json.loads(baseline_path.read_text(encoding='utf-8'))
        evidence['before_repair_reproduction'] = dict(artifact=identity(baseline_path),
                                                       tests=baseline['tests'], scenarios=baseline['scenarios'])
        evidence['production_diff'] = ''.join(difflib.unified_diff(
            (BACKUP / 'native_fashion_advance.py').read_text(encoding='utf-8').splitlines(True),
            (ROOT / 'native_fashion_advance.py').read_text(encoding='utf-8').splitlines(True),
            fromfile='backed-up-d292/native_fashion_advance.py', tofile='native_fashion_advance.py'))
        evidence['interpretation'] = (
            'Injected replay encoding and post-commit publication OSError must escape the real CareerSession route. '
            'Only an uncommitted new proposal IO failure returns the existing 48B/action9/-120008. '
            'No natural OS failure was observed; the natural no-material PurchaseError is a separate rejection control.')
    outputs[0].write_text(json.dumps(evidence, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    outputs[1].write_text(stream.getvalue()+'\n'+json.dumps(OBSERVATIONS, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    hashes = [identity(path) for path in [Path(__file__), *outputs[:2], BACKUP / 'native_fashion_advance.py',
                                         BACKUP / 'backup_manifest.json', ROOT / 'native_fashion_advance.py']]
    outputs[2].write_text(''.join(f"{row['sha256']}  {row['path']}\n" for row in hashes), encoding='utf-8')
    print(stream.getvalue(), end='')
    print(json.dumps(dict(phase=PHASE, tests=evidence['tests'], source=before[0],
                          output=identity(outputs[0]),
                          preserved_all=all(row['unchanged'] for row in preserved)), ensure_ascii=False, indent=2))
    if not result.wasSuccessful():
        raise SystemExit(1)
    if before != after or not all(row['unchanged'] for row in preserved):
        raise SystemExit('input drift or prior deliverable changed; inspect report before accepting')


if __name__ == '__main__':
    main()
