from contextlib import redirect_stdout
from datetime import datetime
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path(__file__).with_suffix('')
TEMP = Path(tempfile.gettempdir()).resolve()
sys.path.insert(0, str(ROOT))
sys.path.insert(1, str(ROOT / 'static'))
INPUTS, WRITES, VIOLATIONS = {}, set(), []
BUSY, CAPTURE = False, True
DURATIONS = []


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


checkpoint = json.loads((ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase13_validated_checkpoint_20261128.json').read_bytes())
formal_before = {p: digest(p) for p in checkpoint['formal_eight_hashes']}
FORMAL = {Path(p).resolve() for p in formal_before}
for suffix in ('.json', '.log'):
    if Path(str(PREFIX) + suffix).exists():
        raise FileExistsError('Preserve prior verification: ' + str(PREFIX) + suffix)


def record(path):
    global BUSY
    path = Path(path).resolve()
    if path.suffix == '.pyc' and path.parent.name == '__pycache__':
        path = Path(importlib.util.source_from_cache(str(path)))
    if not path.is_relative_to(ROOT) or str(path) in INPUTS or not path.is_file():
        return
    BUSY = True
    try:
        INPUTS[str(path)] = digest(path)
    finally:
        BUSY = False


def audit(event, args):
    if BUSY:
        return
    targets = []
    if event == 'open' and isinstance(args[0], (str, bytes, os.PathLike)):
        path = Path(os.fsdecode(args[0])).resolve()
        mode, flags = args[1:3]
        writing = (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (
            isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
        if writing:
            targets = [path]
        else:
            if path in FORMAL or (path.parent == ROOT and (path.name.startswith('role_inventory_') or path.name in (
                    'offline_roles.json', 'offline_inventory.json', 'offline_inventory.mall.json', 'offline_inventory.migration.json'))):
                VIOLATIONS.append(dict(event='formal_save_read', path=str(path)))
                raise PermissionError('Transaction tests must not read formal saves: ' + str(path))
            if CAPTURE:
                record(path)
    elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
        targets = [args[0]]
    elif event in ('os.rename', 'os.replace'):
        targets = list(args[:2])
    for value in targets:
        if not isinstance(value, (str, bytes, os.PathLike)):
            continue
        path = Path(os.fsdecode(value)).resolve()
        if str(path) in (str(PREFIX) + '.json', str(PREFIX) + '.log'):
            continue
        if not path.is_relative_to(TEMP):
            VIOLATIONS.append(dict(event=event, path=str(path)))
            raise PermissionError('Transaction write outside system Temp: ' + str(path))
        WRITES.add(str(path))


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


sys.addaudithook(audit)
record(__file__)
new_claim = load('phase14_joint_new_claim', 'static/mall/phase14_qizhen_claim_wallet_20261128_test.py')
paint = load('phase14_joint_paint', 'static/mall/phase14_paint_unmount_20261128_test.py')
claims = load('phase14_joint_previous_claim', 'static/mall/phase12_fitting_claim_replay_20261128_test.py')
milestone = new_claim.milestone
hair = paint.fixtures
loader = unittest.TestLoader()
selection = [
    (new_claim.QizhenFirstClaimWalletTests, ['test_first_claim_after_pending_wallet_commit_synchronizes_wallet_bytes'], 'new'),
    (milestone.QizhenMilestoneConsumerTests, [
        'test_actual_route_claims_six_rewards_and_opens_them_to_original_materials',
        'test_identical_packet_across_nonce_change_and_cold_login_cannot_duplicate_claim',
        'test_claim_does_not_enable_unknown_draws_or_create_unearned_progress',
        'test_real_season_draw_never_supplies_qizhen_count'], 'existing'),
    (claims.FittingClaimReplayTests, ['test_pending_recovery_and_projection_share_lock_and_never_regrant'], 'existing'),
    (paint.UnmountReceiptBoundaryTests, loader.getTestCaseNames(paint.UnmountReceiptBoundaryTests), 'new'),
    (hair.HairPaletteTransactionsTests, [
        'test_unmount_write_failure_retry_and_replay_after_reload',
        'test_stale_mount_unmount_and_decompose_requests_and_receipts_are_rejected',
        'test_unmount_expired_material_rejects_without_clearing_hair'], 'existing'),
]
suite = unittest.TestSuite(cls(name) for cls, names, _ in selection for name in names)
if suite.countTestCases() != 13:
    raise ValueError('Expected thirteen scoped methods')


class TimedResult(unittest.TextTestResult):
    def startTest(self, test):
        self._start = time.perf_counter()
        super().startTest(test)

    def stopTest(self, test):
        DURATIONS.append(dict(test=test.id(), seconds=time.perf_counter() - self._start))
        super().stopTest(test)
        print('completed ' + test.id(), file=sys.__stderr__, flush=True)


log = io.StringIO()
started_at = datetime.now().astimezone().isoformat()
started = time.perf_counter()
with redirect_stdout(log):
    result = unittest.TextTestRunner(stream=log, verbosity=2, resultclass=TimedResult).run(suite)
seconds = time.perf_counter() - started
CAPTURE, BUSY = False, True
after = {p: digest(p) for p in INPUTS}
formal_after = {p: digest(p) for p in formal_before}
BUSY = False
drift = [p for p in INPUTS if INPUTS[p] != after[p]]
formal_drift = [p for p in formal_after if formal_after[p] != formal_before[p]]
since_previous = [p for p in formal_after if formal_after[p] != checkpoint['formal_eight_hashes'][p]]
ok = result.wasSuccessful() and not drift and not formal_drift and not since_previous and not VIOLATIONS
report = dict(schema='phase14-scoped-joint-v1', started_at=started_at,
    finished_at=datetime.now().astimezone().isoformat(), tests_run=result.testsRun,
    passed=result.wasSuccessful(), seconds=seconds, exit_code=0 if ok else 1,
    groups=[dict(name=cls.__name__, tests=len(names), methods=names, origin=origin) for cls, names, origin in selection],
    new_methods=5, existing_methods=8, durations=DURATIONS,
    failures=[dict(test=t.id(), traceback=tb) for t, tb in result.failures],
    errors=[dict(test=t.id(), traceback=tb) for t, tb in result.errors],
    input_count=len(INPUTS), input_hashes_before=INPUTS, input_hashes_after=after, input_drift=drift,
    formal_before=formal_before, formal_after=formal_after, formal_drift=formal_drift,
    formal_drift_since_previous=since_previous, violations=VIOLATIONS,
    runtime_temp_writes=sorted(WRITES), qizhen_first_claim_observations=new_claim.OBSERVATIONS,
    updated_existing_test_contract='The shared replay assertion now requires exactly one correct wallet pair in the original success too, and compares all remaining packets unchanged. The pre-edit test is retained.',
    limitation='Thirteen current-source scoped methods, not a rerun of the historical 335 or 31. Five new method definitions include the four paint methods already run alone; do not add those twice. No real account eligibility or game execution.')
with Path(str(PREFIX) + '.json').open('x', encoding='utf-8') as stream:
    json.dump(report, stream, ensure_ascii=False, indent=2)
with Path(str(PREFIX) + '.log').open('x', encoding='utf-8') as stream:
    stream.write(log.getvalue())
checked = json.loads(Path(str(PREFIX) + '.json').read_bytes())
print(json.dumps({k: checked[k] for k in ('tests_run', 'passed', 'seconds', 'exit_code', 'input_count', 'input_drift', 'formal_drift', 'formal_drift_since_previous', 'violations')}, ensure_ascii=False))
if not ok:
    print(log.getvalue())
raise SystemExit(0 if ok else 1)
