import argparse
from datetime import datetime
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import time
import types
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
parser = argparse.ArgumentParser()
parser.add_argument('--previous', action='store_true')
parser.add_argument('--only-new', action='store_true')
args = parser.parse_args()
source_path = ROOT / 'native_fitting_lottery.py'
source = source_path.read_bytes()
source_sha = hashlib.sha256(source).hexdigest()
if source_sha != 'd4e18decfbf5f4cee5a8810439713b8eade3c9b137d645592f714d97c22f220f':
    raise ValueError('Shared production input changed again; inspect before verifying')
checkpoint = json.loads((ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase12_start_checkpoint_20261128.json').read_bytes())
formal_before = {p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
                 for p in checkpoint['formal_saves']}
inputs = ['native_fitting_lottery.py', 'native_purchase_store.py',
    'fitting_lottery_protocol.py', 'fitting_lottery_state.py', 'fitting_lottery_shop.py',
    'native_mall_catalog.py', 'static/fitting_lottery/test_transactions.py',
    'static/test_mall_fitting_draw_replay_20261126.py',
    'static/mall/phase12_fitting_claim_replay_20261128_test.py']
before = {p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in inputs}
tested_sha = source_sha
if args.previous:
    eol = bytes((13,10))
    a = b'        if previous is not None:'+eol+b'            with transaction_lock(store):'
    b = b'        if previous is not None and (mid==DRAW_REQ or mid==REWARD_REQ and request[0]==QIZHEN_ACTIVITY):'+eol+b'            with transaction_lock(store):'
    c = b'                    if mid==REWARD_REQ and request[0]==QIZHEN_ACTIVITY:packets.extend((self.mall.account(),self.mall.money()))'
    d = b'                    if mid==REWARD_REQ:packets.extend((self.mall.account(),self.mall.money()))'
    point = b'        before=store.state'+eol+b'        proposed=copy.deepcopy(before)'
    oldpoint = b'        if previous is not None:return [*self.mall.snapshot_packets(),previous,*self.shop.condition_updates(),self.initial()]'+eol+point
    if (source.count(a), source.count(c), source.count(point)) != (1,1,1):
        raise ValueError('Shared patch shape does not match recorded local change')
    previous = source.replace(a,b,1).replace(c,d,1).replace(point,oldpoint,1)
    tested_sha = hashlib.sha256(previous).hexdigest()
    if tested_sha != '5896821f64e944606dc61f0b8368fcee8143d66668ef534724e0139561eb9dba':
        raise ValueError('Reconstructed source is not the exact phase10/phase12-start source')
    module = types.ModuleType('native_fitting_lottery')
    module.__file__ = str(source_path)
    sys.modules[module.__name__] = module
    exec(compile(previous, '<verified-phase12-previous-5896821f>', 'exec'), module.__dict__)
target = ROOT / 'static/mall/phase12_fitting_claim_replay_20261128_test.py'
spec = importlib.util.spec_from_file_location('phase12_claim_tests', target)
tests = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = tests
spec.loader.exec_module(tests)
loader = unittest.TestLoader()
if args.previous:
    suite = loader.loadTestsFromName('FittingClaimReplayTests.test_external_commit_rejects_cached_success_without_overwriting_new_save', tests)
elif args.only_new:
    suite = loader.loadTestsFromTestCase(tests.FittingClaimReplayTests)
else:
    suite = unittest.TestSuite([loader.loadTestsFromTestCase(tests.FittingClaimReplayTests),
                               loader.loadTestsFromTestCase(tests.fixture.Transactions)])
stream = io.StringIO()
started = time.perf_counter()
result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
seconds = time.perf_counter() - started
after = {p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in inputs}
formal_after = {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in formal_before}
record = dict(recorded_at=datetime.now().astimezone().isoformat(),
    mode='exact_previous_source_in_test_process' if args.previous else 'current_shared_source',
    production_sha256=source_sha, tested_source_sha256=tested_sha,
    production_written_by_this_runner=False, tests_run=result.testsRun, seconds=seconds,
    success=result.wasSuccessful(), failures=[dict(test=t.id(), traceback=tb) for t,tb in result.failures],
    errors=[dict(test=t.id(), traceback=tb) for t,tb in result.errors],
    input_hashes_before=before, input_hashes_after=after,
    input_drift=[p for p in inputs if before[p]!=after[p]],
    formal_before=formal_before, formal_after=formal_after,
    formal_drift=[p for p in formal_before if formal_before[p]!=formal_after[p]],
    formal_drift_since_start=[p for p,v in formal_after.items() if v!=checkpoint['formal_saves'][p]],
    limitation='Scoped fixture-based Python tests using temporary saves, not a full 335 rerun or game execution.')
suffix = '.previous' if args.previous else '.current_followup' if args.only_new else '.current'
prefix = Path(__file__).with_suffix('')
report = Path(str(prefix)+suffix+'.json')
log = Path(str(prefix)+suffix+'.log')
with report.open('x', encoding='utf-8') as out:
    json.dump(record,out,ensure_ascii=False,indent=2)
with log.open('x',encoding='utf-8') as out:
    out.write(stream.getvalue())
readback = json.loads(report.read_bytes())
print(json.dumps({k:readback[k] for k in ('mode','tests_run','seconds','success','input_drift','formal_drift','formal_drift_since_start')}, ensure_ascii=False))
print(stream.getvalue())
raise SystemExit(0 if result.wasSuccessful() and not record['input_drift'] and not record['formal_drift'] else 1)
