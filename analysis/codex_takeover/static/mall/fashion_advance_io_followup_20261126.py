"""One CareerSession growth-save fault on the existing temporary fixture."""
from copy import deepcopy
from pathlib import Path
import datetime
import hashlib
import io
import json
import struct
import sys
import tempfile
import traceback
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'static')]

from static import test_native_fashion_advance as fixture
from fashion_advance_catalog import resources
from fashion_protocol import build_advance_result
from native_role_store import save_roles

REPAIR = sys.argv[1:] == ['--repair']
BASE = Path(__file__).with_suffix('')
if REPAIR:
    BASE = BASE.with_name('fashion_advance_io_repair_20261126')
OUTPUTS = [BASE.with_suffix(ext) for ext in ('.json', '.log', '.sha256')]
SOURCE_NAMES = [
    'native_fashion_advance.py', 'native_fashion.py', 'fashion_protocol.py',
    'fashion_advance_catalog.py', 'career_session.py', 'native_purchase_store.py',
    'native_inventory_store.py', 'native_mall.py', 'native_role_store.py',
    'native_gameplay.py', 'static/test_native_fashion_advance.py',
    'static/test_career_session_integration.py',
    'static/mall/fashion_advance_original_growth_20261119.json',
    'static/mall/fashion_advance_original_reward_sources_20261119.json',
    'static/mall/fashion_resources/fashion_catalog.json',
    'static/mall/fashion_advance_io_followup_20261126.py',
]


def identity(path):
    path = Path(path)
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=path.as_posix(), bytes=path.stat().st_size, sha256=digest)


def main():
    for path in OUTPUTS:
        if path.exists():
            raise FileExistsError(path)
    before_sources = [identity(ROOT / name) for name in SOURCE_NAMES]
    checks = []

    def check(label, value):
        if not value:
            raise AssertionError(label)
        checks.append(label)

    case = fixture.roles.CareerSessionTests()
    case.setUp()
    evidence = {}
    try:
        temp_root = case.root.resolve()
        check('fixture_root_is_system_temp', temp_root.is_relative_to(Path(tempfile.gettempdir()).resolve()))
        role = dict(case.session.roles.roles[0], career=1, level=150)
        save_roles(temp_root / 'offline_roles.json', [role])
        client = case.fresh()
        case.login(client)
        case.select(client, role)
        mall = client.active[2]
        store = mall.store
        check('purchase_save_is_inside_fixture_temp', store.path.resolve().is_relative_to(temp_root))
        fid, material, callback = 4572, 180933, 851
        recipe = resources()[0][fid]
        check('existing_weapon_recipe_material', recipe['material'] == material)
        check('first_step_has_no_milestone_reward', 1 not in recipe['gifts'])
        fixture.seed(mall, material, 2, bound=1)
        request = fixture.advance_request(role['actor_id'], fid, tick=20261126, callback=callback)
        key = hashlib.sha256(request).hexdigest()
        check('new_request_has_no_growth_receipt', key not in store.state.fashion_advance.get(fid, []))
        old_state = deepcopy(store.state)
        old_bag = deepcopy(mall.items.bag.items)
        old_bytes = store.path.read_bytes()
        old_digest = store.persisted_sha256
        old_receipts = deepcopy(store.state.receipts)
        fault_calls, route_calls = [], []
        selected = {
            'career_session.py': {'handle_request', '_handle_youyu_request', '_dispatch_request',
                                  '_dispatch_observed_request', '_dispatch_resolved_request'},
            'native_fashion.py': {'handle_request', 'commit_proposal'},
            'native_fashion_advance.py': {'handle'},
            'native_purchase_store.py': {'_commit', '_replace_purchase_bytes'},
        }

        def profile(frame, event, arg):
            if event == 'call':
                path = Path(frame.f_code.co_filename)
                if frame.f_code.co_name in selected.get(path.name, ()):
                    route_calls.append(dict(path=path.as_posix(), function=frame.f_code.co_name,
                                            definition_line=frame.f_code.co_firstlineno))

        def fail_replace(source, target):
            source, target = Path(source).resolve(), Path(target).resolve()
            check('fault_target_is_exact_temp_purchase_save', target == store.path.resolve())
            check('fault_staging_file_is_inside_fixture_temp', source.is_relative_to(temp_root))
            fault_calls.append(dict(source=identity(source), target=target.as_posix()))
            raise OSError('isolated fashion advance save failure 20261126')

        packets = None
        caught = None
        event_start = len(case.events)
        previous_profile = sys.getprofile()
        try:
            sys.setprofile(profile)
            with patch('native_inventory_store.atomic_replace', side_effect=fail_replace):
                packets = client.handle_request(0x48a, request)
        except OSError as error:
            caught = dict(type=type(error).__name__, message=str(error),
                          traceback=[dict(path=frame.filename, line=frame.lineno,
                                          function=frame.name, source=frame.line)
                                     for frame in traceback.extract_tb(error.__traceback__)])
        finally:
            sys.setprofile(previous_profile)
        fault_events = deepcopy(case.events[event_start:])
        check('exactly_one_injected_persistence_fault', len(fault_calls) == 1)
        check('routed_through_fashion_advance_handle', any(
            row['path'].endswith('/native_fashion_advance.py') and row['function'] == 'handle'
            for row in route_calls))
        check('disk_bytes_unchanged_after_failure', store.path.read_bytes() == old_bytes)
        check('entire_store_state_unchanged_after_failure', store.state == old_state)
        check('projected_bag_unchanged_after_failure', mall.items.bag.items == old_bag)
        check('persisted_digest_unchanged_after_failure', store.persisted_sha256 == old_digest)
        check('purchase_receipts_unchanged_after_failure', store.state.receipts == old_receipts)
        check('growth_receipt_absent_after_failure', key not in store.state.fashion_advance.get(fid, []))
        check('staged_temporary_file_removed', not Path(fault_calls[0]['source']['path']).exists())
        failure_ack = None if packets is None else fixture.result(packets, 9)
        if REPAIR:
            check('repaired_CareerSession_does_not_raise', caught is None)
            check('failure_returns_only_exact_native_ACK',
                  packets == [build_advance_result(9, fid, 0, callback, error=-120008)])
            check('failure_emits_rejection_without_commit',
                  [event[0][0] for event in fault_events
                   if event[0][0] in ('fashion_advance_rejected', 'fashion_advance_committed')]
                  == ['fashion_advance_rejected'])
        if caught is not None:
            check('exception_reached_CareerSession_caller', packets is None)
            check('injected_error_is_observed_error', caught['message'] == 'isolated fashion advance save failure 20261126')
            verdict = 'confirmed_persistence_OSError_escapes_CareerSession_without_native_failure_ACK'
        else:
            check('native_failure_ACK_matches_existing_contract', failure_ack == (-120008, 9, fid, 0, 0, 0, callback))
            verdict = 'persistence_OSError_converted_to_existing_native_failure_ACK'

        recovered = client.handle_request(0x48a, request)
        recovered_ack = fixture.result(recovered, 9)
        check('recovery_success_ACK_one_gain_one_progress', recovered_ack == (0, 9, fid, 0, 1, 1, callback))
        check('recovery_consumes_exactly_one_material', fixture.stock(store, material) == 1)
        check('recovery_records_exact_request_once', store.state.fashion_advance[fid] == [key])
        check('recovery_leaves_wallets_unchanged', store.state.wallets == old_state.wallets)
        check('recovery_leaves_purchase_receipts_unchanged', store.state.receipts == old_receipts)
        committed_bytes = store.path.read_bytes()
        repeated = client.handle_request(0x48a, request)
        replay_ack = fixture.result(repeated, 9)
        check('same_session_replay_reports_zero_gain', replay_ack == (0, 9, fid, 0, 0, 1, callback))
        check('same_session_replay_does_not_save_or_consume',
              store.path.read_bytes() == committed_bytes and fixture.stock(store, material) == 1)
        loaded = case.fresh()
        case.login(loaded)
        case.select(loaded, role)
        reloaded_store = loaded.active[2].store
        check('relogin_restores_single_material_and_growth_receipt',
              fixture.stock(reloaded_store, material) == 1 and reloaded_store.state.fashion_advance[fid] == [key])
        before_relogin_replay = reloaded_store.path.read_bytes()
        after_login = loaded.handle_request(0x48a, request)
        relogin_ack = fixture.result(after_login, 9)
        check('relogin_replay_reports_zero_gain', relogin_ack == (0, 9, fid, 0, 0, 1, callback))
        check('relogin_replay_does_not_save_or_consume',
              reloaded_store.path.read_bytes() == before_relogin_replay
              and fixture.stock(reloaded_store, material) == 1)
        contract_only = build_advance_result(9, fid, 0, callback, error=-120008)
        evidence = dict(
            status=verdict, isolated_root=temp_root.as_posix(), save_path=store.path.as_posix(),
            fixture=dict(source='static/test_native_fashion_advance.py',
                         helpers=['seed', 'advance_request', 'result', 'stock'],
                         role=dict(actor=role['actor_id'], career=role['career'], level=role['level']),
                         fashion_id=fid, material=material, initial_bound_material_count=2, recipe=recipe,
                         material_origin='existing fixture.seed -> legal Offer/_deliver/_commit; not a mall purchase replay'),
            request=dict(mid='0x48a', action=9, callback=callback, bytes=request.hex(), sha256=key),
            failure=dict(injected_calls=fault_calls, exception=caught,
                         packets_returned=packets is not None, packet_mids=[] if packets is None else [hex(fixture.roles.op(p)) for p in packets],
                         native_ack=failure_ack, packet_hex=[] if packets is None else [p.hex() for p in packets],
                         events=fault_events, actual_route=route_calls,
                         save_sha256_before=hashlib.sha256(old_bytes).hexdigest(),
                         full_state_unchanged=True, bag_unchanged=True, purchase_receipts_unchanged=True,
                         growth_receipt_absent=True),
            existing_failure_ACK_contract=dict(mid='0x48b', action=9, error=-120008,
                                               fields=fixture.result([contract_only], 9),
                                               bytes=contract_only.hex(),
                                               observation=('returned by repaired faulting request and compared byte-for-byte'
                                                            if REPAIR else 'constructed from current codec only; NOT returned by faulting request')),
            recovery=dict(native_ack=recovered_ack, packet_mids=[hex(fixture.roles.op(p)) for p in recovered],
                          remaining_material=1, growth_receipts=[key],
                          same_session_replay_ack=replay_ack, relogin_replay_ack=relogin_ack,
                          committed_save_sha256=hashlib.sha256(committed_bytes).hexdigest()),
            observed_events=case.events[event_start:],
        )
    finally:
        case.tearDown()
    check('temporary_fixture_removed', not Path(evidence['isolated_root']).exists())
    scenario_checks = len(checks)
    original_methods = None
    if REPAIR:
        method = 'test_huanyi_thresholds_open_original_gifts_collect_expire_and_finish_after_relogin'
        output = io.StringIO()
        result = unittest.TextTestRunner(stream=output, verbosity=2).run(
            unittest.TestSuite([fixture.FashionAdvanceTests(method)]))
        original_methods = dict(
            selected=[f'static.test_native_fashion_advance.FashionAdvanceTests.{method}'],
            methods_run=result.testsRun, successful=result.wasSuccessful(),
            failures=len(result.failures), errors=len(result.errors), skipped=len(result.skipped),
            runner_output=output.getvalue(),
        )
        print(output.getvalue(), end='')
        check('only_one_affected_original_method_run', result.testsRun == 1)
        check('affected_original_method_passed', result.wasSuccessful())
        backup_dir = ROOT / 'backups/mall_six_agents_20261125/fashion_advance_io_20261126'
        backup_manifest = json.loads((backup_dir / 'backup_manifest.json').read_text(encoding='utf-8'))
        for row in backup_manifest['files']:
            check('backup_identity:' + Path(row['source']).name,
                  identity(row['backup'])['sha256'] == row['sha256'])
        for row in backup_manifest['preserved_baseline_outputs']:
            check('baseline_output_preserved:' + Path(row['path']).suffix,
                  identity(row['path'])['sha256'] == row['sha256'])
        before_production = (backup_dir / 'native_fashion_advance.py').read_bytes()
        check('production_diff_is_only_exception_tuple',
              (ROOT / 'native_fashion_advance.py').read_bytes()
              == before_production.replace(b'except PurchaseError as error:',
                                           b'except (PurchaseError, OSError) as error:', 1))
        evidence['baseline_snapshot'] = dict(
            checks_passed=29, meaning='29 direct-script assertions, not 29 test methods; not replayed',
            outputs=backup_manifest['preserved_baseline_outputs'],
            before_identities=backup_manifest['files'],
            backup_manifest=(backup_dir / 'backup_manifest.json').as_posix(),
        )
        evidence['post_repair_tests'] = dict(
            new_direct_scenarios=1, new_direct_scenario_assertions=scenario_checks,
            existing_unittest_methods=original_methods,
            total_unittest_methods_run=result.testsRun,
            full_suites_replayed=False,
        )
    after_sources = [identity(ROOT / name) for name in SOURCE_NAMES]
    drift = [dict(before=a, after=b) for a, b in zip(before_sources, after_sources) if a != b]
    evidence.update(
        schema='fashion_advance_io_repair/v1' if REPAIR else 'fashion_advance_io_followup/v1',
        generated_at=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
        scope=dict(production_read_only=not REPAIR,
                   production_changes=['native_fashion_advance.py: exception tuple only'] if REPAIR else [],
                   actual_IO_failure_scenarios=2 if REPAIR else 1,
                   new_direct_IO_failure_scenarios=1,
                   existing_method_IO_failure_scenarios=1 if REPAIR else 0,
                   fault_injection='native_inventory_store.atomic_replace before replace; exact Temp target asserted',
                   game_or_service_operations=0, formal_character_access=0, prior_full_test_suites_replayed=0,
                   excluded=['native_fashion_upgrade', 'Gifts IO', 'mount upgrade IO']),
        source_identity=dict(before=before_sources, after=after_sources, drift=drift),
        minimal_fix_suggestion=dict(path=(ROOT / 'native_fashion_advance.py').as_posix(),
                                    old='except PurchaseError as error:',
                                    new='except (PurchaseError, OSError) as error:',
                                    reason='Reuse the existing action-specific -120008 result, original progress and callback; keep transaction/rewards unchanged.',
                                    production_patch_applied=REPAIR),
        validation=dict(checks_passed=len(checks), checks=checks, temp_removed=True),
    )
    if REPAIR:
        evidence['applied_repair'] = evidence.pop('minimal_fix_suggestion')
    log_lines = [BASE.name, evidence['status'],
                 ('One new CareerSession fault scenario plus one affected original method; no full suite replay.'
                  if REPAIR else 'One actual CareerSession entry fault; production read only; no old suite replay.'),
                 json.dumps(evidence, ensure_ascii=False, indent=2)]
    log_bytes = ('\n'.join(log_lines) + '\n').encode('utf-8')
    evidence['log_sha256'] = hashlib.sha256(log_bytes).hexdigest()
    evidence['artifacts'] = [__file__, *[p.as_posix() for p in OUTPUTS]]
    report_bytes = (json.dumps(evidence, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    manifest = '\n'.join(f"{hashlib.sha256(data).hexdigest()}  {path.name}"
                         for path, data in ((OUTPUTS[0], report_bytes), (OUTPUTS[1], log_bytes))) + '\n'
    for path, data in ((OUTPUTS[0], report_bytes), (OUTPUTS[1], log_bytes), (OUTPUTS[2], manifest.encode('utf-8'))):
        with path.open('xb') as stream:
            stream.write(data)
        assert path.read_bytes() == data
    assert json.loads(OUTPUTS[0].read_text(encoding='utf-8'))['log_sha256'] == identity(OUTPUTS[1])['sha256']
    print(json.dumps(dict(status=evidence['status'], checks_passed=len(checks), source_drift=drift,
                          artifacts=[identity(p) for p in OUTPUTS]), ensure_ascii=False))


if __name__ == '__main__':
    main()
