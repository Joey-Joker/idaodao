"""仅补 city 三种合法工作状态的回执预留边界；真实 owner 操作，系统临时档。"""
from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone, timedelta
import hashlib
import importlib.util
import io
import json
import os
import struct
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
                raise PermissionError('city verifier must not load formal saves: ' + str(path))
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
            raise PermissionError('city verifier write outside system temp: ' + str(path))


class CityReservationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        owner_fixture.CityTests.setUpClass()
        OBS['fixture'] = dict(source='static/identity/test_native_identity_city.py',
                              reused_helpers=['setUpClass', 'setUp', 'enter', 'start', 'tick'],
                              existing_test_methods_run=0, manual_receipts_or_jobs_seeded=0)

    def setUp(self):
        STAGES[self.id()] = 'owner_fixture'
        self.f = owner_fixture.CityTests()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.assertTrue(self.f.path.resolve().is_relative_to(TEMP_ROOT))
        self.observation = {}
        OBS[self._testMethodName] = self.observation
        self.f.enter()

    def produce(self, requested):
        before = set(self.f.host.state['history'])
        self.f.start(requested)
        self.f.tick(300)
        city = self.f.a.state
        self.assertEqual(city['selected'], 26000102)
        self.assertIs(type(city['selected']), int)
        self.assertEqual(set(city['roles']), {'260001:26000102'})
        job = city['roles']['260001:26000102']['job']
        self.assertEqual((job['owner'], job['completed'], job['requested']),
                         (self.f.mall.actor, 5, requested))
        self.assertEqual(job['status'], 'running' if requested > 5 else 'claimable')
        self.assertEqual(len(self.f.host.state['history']) - len(before), 1)
        self.observation.update(owner=self.f.mall.actor, role_key='260001:26000102',
                                real_connected_fixture_seconds=300,
                                requested_units=requested, completed_units=5,
                                setup_receipts=len(self.f.host.state['history']),
                                polling_adds_identity_receipts=False,
                                role_save=str(self.f.path))

    def send(self, mid, body, flow, label, operation=None, ack=None, error=0):
        raw = self.f.raw(mid, body, flow)
        old = deepcopy(self.f.host.state['history'])
        out = self.f.a.handle_request(mid, raw)
        history = self.f.host.state['history']
        added = set(history) - set(old)
        row = dict(test=self._testMethodName, stage=STAGES[self.id()], label=label,
                   request_mid=hex(mid), flow=flow, before_receipts=len(old), after_receipts=len(history),
                   new_operations=[history[k]['operation'] for k in sorted(added)],
                   receipt_capacity=identity_state.remaining_receipt_capacity(self.f.host.state))
        ROUTES.append(row)
        for token, receipt in old.items():
            self.assertEqual(history[token], receipt)
        self.assertEqual(row['new_operations'], [] if operation is None else [operation])
        if ack is not None:
            replies = [p for p in out if int.from_bytes(p[4:8], 'big') == ack]
            self.assertEqual(len(replies), 1, label)
            row['ack_error'] = struct.unpack_from('>i', replies[0], 12)[0]
            self.assertEqual(row['ack_error'], error, label)
        return raw, out

    def boundary(self, reserved):
        progress = self.f.host.state
        rules.validate_state(progress['activities']['city'])
        identity_state.validate_progress(progress)
        no_jobs = deepcopy(progress)
        for role in no_jobs['activities']['city']['roles'].values():
            role['job'] = {}
        count = len(progress['history'])
        original_maximum = identity_state.MAX_HISTORY
        self.assertEqual(original_maximum, 4096)
        self.assertEqual(identity_state.remaining_receipt_capacity(no_jobs), original_maximum - count)
        self.assertEqual(identity_state.remaining_receipt_capacity(no_jobs) -
                         identity_state.remaining_receipt_capacity(progress), reserved)
        cap = count + reserved
        self.observation.update(boundary_history=count, city_reserved_receipts=reserved,
                                original_maximum=original_maximum, modeled_maximum=cap,
                                selected=progress['activities']['city']['selected'],
                                jobs={k: v['job'].get('status') for k, v in progress['activities']['city']['roles'].items()},
                                other_activity_reservations=0)
        STAGES[self.id()] = 'reduced_capacity_real_operations'
        return patch.object(identity_state, 'MAX_HISTORY', cap)

    def reject_unrelated_receipt(self):
        self.assertEqual(identity_state.remaining_receipt_capacity(self.f.host.state), 0)
        saved, mtime = self.f.path.read_bytes(), self.f.path.stat().st_mtime_ns
        before = deepcopy(self.f.store.state)
        npc = self.f.a.state['selected']
        self.send(0x8af2, struct.pack('>3i', 0, rules.SCRIPT, npc), 700,
                  'valid-exit-reset-rejected-preserving-pending-receipts', ack=0x8af3, error=-120008)
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertEqual(self.f.path.stat().st_mtime_ns, mtime)
        self.assertTrue(any(event == 'identity_city_rejected' and
                            detail.get('reason') == 'Identity receipts full; pending settlements reserved'
                            for event, detail in self.f.events))
        self.observation['unrelated_new_receipt_rejected_disk_unchanged'] = True

    def reward(self):
        self.assertEqual(identity_state.remaining_receipt_capacity(self.f.host.state), 0)
        wallet, bag = deepcopy(self.f.store.state.wallets), deepcopy(self.f.store.state.items)
        raw, _ = self.send(0x8b3f, struct.pack('>i', 277001), 703, 'reward',
                           operation='city_work_reward', ack=0x8b40)
        role = rules.current(self.f.a.state)
        self.assertEqual(role['job'], {})
        self.assertEqual(role['items'], {'99001': 10})
        self.assertEqual(role['skills']['277001']['points'], 5)
        self.assertEqual(self.f.store.state.wallets, wallet)
        self.assertEqual(self.f.store.state.items, bag)
        self.assertEqual(len(self.f.host.state['history']), identity_state.MAX_HISTORY)
        self.assertEqual(identity_state.remaining_receipt_capacity(self.f.host.state), 0)
        saved, mtime = self.f.path.read_bytes(), self.f.path.stat().st_mtime_ns
        before = deepcopy(self.f.store.state)
        replay, _ = self.send(0x8b3f, struct.pack('>i', 277001), 703, 'exact-reward-replay', ack=0x8b40)
        self.assertEqual(replay, raw)
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertEqual(self.f.path.stat().st_mtime_ns, mtime)
        self.assertEqual(json.loads(saved)['identity'], self.f.host.state)
        self.observation.update(reward_private_currency=10, reward_skill_points=5,
                                main_wallet_and_bag_unchanged=True,
                                persisted_history_at_modeled_limit=True, exact_reward_replay_no_write=True)

    def test_running_reserves_manual_stop_then_reward(self):
        self.produce(10)
        with self.boundary(2):
            self.reject_unrelated_receipt()
            self.send(0x8b3d, struct.pack('>2i', 277001, 1), 701, 'manual-stop-after-earned-minimum',
                      operation='city_work_stop', ack=0x8b3e)
            self.assertEqual(rules.current(self.f.a.state)['job']['status'], 'claimable')
            self.assertEqual(identity_state.remaining_receipt_capacity(self.f.host.state), 0)
            self.reward()
        self.observation['required_new_identity_operations'] = ['city_work_stop', 'city_work_reward']

    def test_claimable_selected_reserves_only_reward(self):
        self.produce(5)
        with self.boundary(1):
            self.reject_unrelated_receipt()
            self.reward()
        self.observation['required_new_identity_operations'] = ['city_work_reward']

    def test_claimable_unselected_reserves_select_then_reward(self):
        self.produce(5)
        STAGES[self.id()] = 'owner_fixture_switch_away'
        self.send(0x4e2f, bytes(4), 90, 'actual-city-return', ack=0x4e30)
        self.assertIsNone(self.f.store.state.travel['instance'])
        self.assertTrue(self.f.travel.loaded(10011, 'return-scene'))
        self.f.c.scene_ready = True
        self.send(0x8af8, struct.pack('>2i', rules.SCRIPT, 26000101), 91,
                  'select-other-unlocked-role', operation='city_select', ack=0x8af9)
        city = self.f.a.state
        self.assertEqual(city['selected'], 26000101)
        self.assertEqual(set(city['roles']), {'260001:26000101', '260001:26000102'})
        self.assertEqual(city['roles']['260001:26000102']['job']['status'], 'claimable')
        self.assertEqual(city['roles']['260001:26000101']['job'], {})
        with self.boundary(2):
            self.reject_unrelated_receipt()
            self.send(0x8af8, struct.pack('>2i', rules.SCRIPT, 26000102), 701,
                      'select-claimable-job-owner', operation='city_select', ack=0x8af9)
            self.assertEqual(self.f.a.state['selected'], 26000102)
            self.assertEqual(identity_state.remaining_receipt_capacity(self.f.host.state), 0)
            travel_history = len(self.f.store.state.travel['history'])
            self.send(0x8ad9, bytes(4), 702, 'actual-enter-without-extra-select-or-attributes', ack=0x8ada)
            self.assertIsNotNone(self.f.store.state.travel['instance'])
            self.assertIsNotNone(self.f.store.state.travel['pending'])
            self.assertTrue(self.f.travel.loaded(rules.MAP, self.f.c.npcs.scene))
            self.f.c.scene_ready = True
            self.assertGreater(len(self.f.store.state.travel['history']), travel_history)
            self.assertEqual(identity_state.remaining_receipt_capacity(self.f.host.state), 0)
            self.reward()
        self.observation.update(required_new_identity_operations=['city_select', 'city_work_reward'],
                                actual_travel_return_and_enter_verified=True,
                                travel_operations_add_identity_receipts=False)


METHODS = (
    'test_running_reserves_manual_stop_then_reward',
    'test_claimable_selected_reserves_only_reward',
    'test_claimable_unselected_reserves_select_then_reward',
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
    global BUSY, CAPTURE, owner_fixture, identity_state, rules
    started_at, start = now(), time.perf_counter()
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))
    sys.path.insert(1, str(ROOT / 'static' / 'identity'))
    INPUT_JOURNAL.write_text('', encoding='utf-8')
    sys.addaudithook(audit)
    snapshots = []
    for relative in ('identity_state.py', 'identity_city.py', 'native_identity_city.py',
                     'identity_city_protocol.py', 'identity_transaction.py', 'native_identity.py',
                     'native_purchase_store.py', 'static/identity/test_native_identity_city.py',
                     'static/identity/test_native_identity_contracts.py'):
        path = ROOT / relative
        raw = path.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        target = Path(str(PREFIX) + '.' + path.stem + '.before.py')
        target.write_bytes(raw)
        assert target.read_bytes() == raw
        snapshots.append(dict(source=str(path), sha256=sha, snapshot=str(target), captured_at=now()))
    meta = dict(captured_before_production_imports=True, snapshots=snapshots,
                input_journal=str(INPUT_JOURNAL),
                contract='Actual workspace input SHA appended before first use; cached bytecode and its source both captured.')
    Path(str(PREFIX) + '.snapshot.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    import test_native_identity_city as owner_fixture
    import identity_state
    import identity_city as rules
    stream = io.StringIO()
    test_started_at, test_start = now(), time.perf_counter()
    result = unittest.TextTestRunner(stream=stream, verbosity=2, resultclass=TimedResult).run(
        unittest.TestSuite(CityReservationTests(name) for name in METHODS))
    test_seconds = time.perf_counter() - test_start
    CAPTURE = False
    BUSY = True
    after = {p: digest(p) if Path(p).is_file() else None for p in INPUTS}
    BUSY = False
    drift = [dict(path=p, before=INPUTS[p], after=after[p]) for p in INPUTS if INPUTS[p] != after[p]]
    snapshot_matches = all(INPUTS[row['source']] == row['sha256'] for row in snapshots)
    frozen = not drift and snapshot_matches
    code = 0 if result.wasSuccessful() and frozen and not VIOLATIONS and not FORMAL_READ_ATTEMPTS else 1
    report = dict(schema='phase13-identity-city-reservation-v1', started_at=started_at,
                  test_started_at=test_started_at, finished_at=now(),
                  command='E:/Python315/python.exe -B -X utf8 static/mall/phase13_identity_city_reservation_20261128.py',
                  tests_run=result.testsRun,
                  successes=result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped),
                  failures=[dict(test=t.id(), traceback=tb, stage=STAGES.get(t.id())) for t, tb in result.failures],
                  errors=[dict(test=t.id(), traceback=tb, stage=STAGES.get(t.id())) for t, tb in result.errors],
                  skipped=[dict(test=t.id(), reason=why) for t, why in result.skipped],
                  unittest_success=result.wasSuccessful(), test_seconds=test_seconds, total_seconds=time.perf_counter() - start,
                  durations=DURATIONS, execution_snapshots=meta, snapshots_match_first_inputs=snapshot_matches,
                  input_hashes_before=INPUTS, input_hashes_after=after, input_count=len(INPUTS), input_drift=drift,
                  source_and_input_frozen=frozen, coverage_claim_valid_on_frozen_inputs=result.wasSuccessful() and frozen,
                  verifier_sha256=digest(__file__), observations=OBS, native_city_route_calls=ROUTES,
                  native_city_route_call_count=len(ROUTES),
                  new_identity_transactions_observed_in_route_calls=sum(len(r['new_operations']) for r in ROUTES),
                  runtime_mutation_paths=sorted(WRITE_PATHS), system_temp_root=str(TEMP_ROOT),
                  runtime_write_scope_violations=VIOLATIONS, formal_save_read_attempts=FORMAL_READ_ATTEMPTS,
                  production_files_modified=[], existing_tests_modified=[], formal_saves_modified=False,
                  existing_test_methods_run=0, previous_3_31_335_rerun=False, agents_created_or_closed=0,
                  count_boundary='Three new unittest methods only. Owner setup, 300 fake-clock seconds per method, receipt arithmetic, replay, blocked calls and Travel callbacks are not extra test methods or mall purchase tests.',
                  evidence_boundary=[
                      'Uses current legitimate City owner fixture and actual production City/IdentityTransaction/PurchaseStore/Travel operations; terrain is the existing fixture, no game process.',
                      'No fabricated successful receipts, job outcomes or original rules. Jobs and history are produced by real owner methods before capacity is reduced.',
                      'Only identity_state.MAX_HISTORY is patched in process to history plus expected reservation. This tests the actual admission/settlement chain at a small equivalent boundary; it does not execute 4096 transactions or claim actual full-size history coverage.',
                      'running=2 is sufficient for the supported manual-stop-after-minimum plus reward chain; automatic accrual/close may consume fewer identity receipts and is not claimed to require two.',
                      'Claimable unselected role needs a real role selection receipt and reward receipt; private-scene return/enter uses its independent Travel journal.',
                      'City original AI/quests/server settlement are not recovered by this test; supported offline work policy remains unchanged.',
                      'Parent-reported changes after the earlier three-method execution are post-execution drift, not this run input drift; no earlier test is rerun.'
                  ], exit_code=code)
    PREFIX.with_suffix('.log').write_text(stream.getvalue(), encoding='utf-8')
    out = PREFIX.with_suffix('.json')
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    checked = json.loads(out.read_text(encoding='utf-8'))
    print(json.dumps(dict(report=str(out), tests_run=checked['tests_run'], successes=checked['successes'],
                          failures=checked['failures'], errors=checked['errors'], test_seconds=test_seconds,
                          total_seconds=checked['total_seconds'],
                          identity_sha256=snapshots[0]['sha256'], input_count=len(INPUTS), input_drift=drift,
                          frozen=frozen, observations=OBS, route_calls=len(ROUTES),
                          scope_violations=VIOLATIONS, exit_code=code), ensure_ascii=False))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
