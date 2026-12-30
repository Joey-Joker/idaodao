from contextlib import redirect_stdout
from datetime import datetime
import hashlib
import importlib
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
INPUTS, WRITES = {}, set()
BUSY, CAPTURE = False, True


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def record(path):
    global BUSY
    path = Path(path).resolve()
    if path.suffix == '.pyc' and path.parent.name == '__pycache__':
        path = Path(importlib.util.source_from_cache(str(path)))
    key = str(path)
    if not path.is_relative_to(ROOT) or key in INPUTS or not path.is_file():
        return
    BUSY = True
    try:
        INPUTS[key] = digest(path)
    finally:
        BUSY = False


def audit(event, args):
    if BUSY:
        return
    write_paths = []
    if event == 'open' and isinstance(args[0], (str, bytes, os.PathLike)):
        path, mode, flags = args
        writing = (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (
            isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
        if writing:
            write_paths = [path]
        elif CAPTURE:
            record(os.fsdecode(path))
    elif event in ('os.remove','os.rmdir','os.mkdir','os.chmod','os.utime'):
        write_paths = [args[0]]
    elif event == 'os.rename':
        write_paths = list(args[:2])
    for value in write_paths:
        if not isinstance(value, (str, bytes, os.PathLike)):
            continue
        path = Path(os.fsdecode(value)).resolve()
        if str(path) in (str(PREFIX)+'.json', str(PREFIX)+'.log'):
            continue
        if not path.is_relative_to(TEMP):
            raise PermissionError('Joint transaction test write outside system temp: ' + str(path))
        WRITES.add(str(path))


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


checkpoint = json.loads((ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase12_start_checkpoint_20261128.json').read_bytes())
formal_before = {p:digest(p) for p in checkpoint['formal_saves']}
if Path(str(PREFIX)+'.json').exists() or Path(str(PREFIX)+'.log').exists():
    raise FileExistsError('Preserve previous joint evidence')
sys.addaudithook(audit)
record(__file__)
claims = load('phase12_joint_claims', 'static/mall/phase12_fitting_claim_replay_20261128_test.py')
gifts = load('phase12_joint_gifts', 'static/mall/phase12_gift_cold_replay_20261128_test.py')
yanxin = load('phase12_joint_yanxin', 'static/mall/phase12_yanxin_transaction_20261128_test.py')
shared = load('phase12_joint_shared', 'static/mall/phase12_shared_state_verify_20261128.py')
shared.fixtures = importlib.import_module('test_native_mall')
shared.legacy_fixture = importlib.import_module('test_jingmai_legacy_store')
shared.persistence = importlib.import_module('native_purchase_store')
shared.cultivation_state = importlib.import_module('cultivation_state')
shared.route_for = importlib.import_module('native_travel_catalog').route
classes = [claims.FittingClaimReplayTests, claims.fixture.Transactions,
           gifts.GiftJournalColdReplayTests, yanxin.YanxinTransactionTests,
           shared.SharedStateVerification]
loader = unittest.TestLoader()
suite = unittest.TestSuite(loader.loadTestsFromTestCase(cls) for cls in classes)
planned = suite.countTestCases()
if planned != 31:
    raise ValueError(f'Unexpected joint collection count: {planned}')
log = io.StringIO()
started_at = datetime.now().astimezone().isoformat()
start = time.perf_counter()
with redirect_stdout(log):
    result = unittest.TextTestRunner(stream=log,verbosity=2).run(suite)
elapsed = time.perf_counter() - start
CAPTURE, BUSY = False, True
after = {p:digest(p) for p in INPUTS}
formal_after = {p:digest(p) for p in formal_before}
BUSY = False
drift = [p for p in INPUTS if INPUTS[p]!=after[p]]
formal_drift = [p for p in formal_before if formal_before[p]!=formal_after[p]]
ok = result.wasSuccessful() and not drift and not formal_drift
report = dict(schema='phase12-joint-v1',started_at=started_at,
    finished_at=datetime.now().astimezone().isoformat(),tests_run=result.testsRun,
    passed=result.wasSuccessful(),seconds=elapsed,exit_code=0 if ok else 1,
    groups=[dict(name=cls.__name__,tests=loader.loadTestsFromTestCase(cls).countTestCases()) for cls in classes],
    failures=[dict(test=t.id(),traceback=tb) for t,tb in result.failures],
    errors=[dict(test=t.id(),traceback=tb) for t,tb in result.errors],
    input_count=len(INPUTS),input_hashes_before=INPUTS,input_hashes_after=after,input_drift=drift,
    formal_before=formal_before,formal_after=formal_after,formal_drift=formal_drift,
    formal_drift_since_start=[p for p in formal_after if formal_after[p]!=checkpoint['formal_saves'][p]],
    runtime_temp_writes=sorted(WRITES),shared_state_observations=shared.OBSERVATIONS,
    mall_route_calls=shared.ROUTES,yanxin_observations=yanxin.OBSERVATIONS,
    limitation='31 current-source scoped methods; does not replace or add numerically to the historical 335 run. No game or service lifecycle operations.')
with Path(str(PREFIX)+'.json').open('x',encoding='utf-8') as out:
    json.dump(report,out,ensure_ascii=False,indent=2)
with Path(str(PREFIX)+'.log').open('x',encoding='utf-8') as out:
    out.write(log.getvalue())
checked = json.loads(Path(str(PREFIX)+'.json').read_bytes())
print(json.dumps({k:checked[k] for k in ('tests_run','passed','seconds','exit_code','groups','input_count','input_drift','formal_drift','formal_drift_since_start')},ensure_ascii=False))
if not ok:
    print(log.getvalue())
raise SystemExit(0 if ok else 1)
