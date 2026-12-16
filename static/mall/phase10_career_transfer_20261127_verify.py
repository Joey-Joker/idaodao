"""Run only the transfer transaction regression and two existing boundaries."""
import difflib
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
PREFIX = ROOT / 'static/mall/phase10_career_transfer_20261127'
TEMP = Path(tempfile.gettempdir()).resolve()
WRITES = set()
active = True


def audit(event, args):
    if not active:
        return
    paths = ()
    if event == 'open':
        path, mode, flags = args
        if ((mode and any(c in mode for c in 'wax+'))
                or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)):
            paths = (path,)
    elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
        paths = args[:1]
    elif event == 'os.rename':
        paths = args[:2]
    for path in paths:
        if isinstance(path, int):
            continue
        resolved = Path(os.fsdecode(path)).resolve()
        if not resolved.is_relative_to(TEMP):
            raise AssertionError(f'transfer test write outside temporary directory: {resolved}')
        WRITES.add(str(resolved))


sys.addaudithook(audit)

from static.mall.phase10_career_transfer_20261127_test import TransferTransactionTests
from static.mall.test_career_transfer_foundation import CareerTransferFoundation

FILES = (
    'career_transfer_protocol.py', 'career_transfer_rules.py', 'career_transfer_store.py',
    'native_purchase_store.py', 'native_role_store.py', 'native_item_lifetime.py',
    'static/mall/career_transfer_original_tables_20261119.json',
    'static/mall/phase10_career_transfer_20261127_test.py',
    'static/mall/test_career_transfer_foundation.py',
)
before = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in FILES}
suite = unittest.defaultTestLoader.loadTestsFromTestCase(TransferTransactionTests)
suite.addTest(CareerTransferFoundation(
    'test_return_confirmation_checks_cooldown_expiry_and_original_gender'))
suite.addTest(CareerTransferFoundation(
    'test_transfer_commit_boundaries_and_reversible_provenance_survive_reload'))
started = time.perf_counter()
result = unittest.TextTestRunner(verbosity=2).run(suite)
seconds = time.perf_counter() - started
after = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in FILES}
active = False
backup = Path(str(PREFIX) + '_store.before.py')
original = backup.read_text(encoding='utf-8')
current = (ROOT / 'career_transfer_store.py').read_text(encoding='utf-8')
Path(str(PREFIX) + '.patch').write_text(''.join(difflib.unified_diff(
    original.splitlines(keepends=True), current.splitlines(keepends=True),
    fromfile='career_transfer_store.py.before', tofile='career_transfer_store.py')), encoding='utf-8')
report = dict(
    schema='phase10-career-transfer-transaction-v1', product=8309,
    command='E:/Python315/python.exe -B -u -X utf8 static/mall/phase10_career_transfer_20261127_verify.py',
    tests=result.testsRun, failures=len(result.failures), errors=len(result.errors),
    skipped=len(result.skipped), seconds=seconds,
    test_success=result.wasSuccessful(), monitored_inputs_stable=before == after,
    before=before, after=after,
    original_store_sha256=hashlib.sha256(backup.read_bytes()).hexdigest(),
    pre_repair=dict(command='E:/Python315/python.exe -B -u -X utf8 -m unittest static.mall.phase10_career_transfer_20261127_test -v',
                    tests=7, failures=2, errors=0, observed_exit_code=1,
                    log='static/mall/phase10_career_transfer_20261127_before.log'),
    guarded_test_write_paths=sorted(WRITES),
    business_migration_implemented=False, production_confirmation_success_wired=False,
    formal_role_or_inventory_used=False, historical_282_claimed_for_current_source=False,
    remaining=['enumUpgradeType1/2 migration consumer and permanent owner contracts remain unavailable',
               '8309 purchase and production confirmation remain blocked by existing shared owners'],
)
Path(str(PREFIX) + '.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({k: report[k] for k in ('tests', 'failures', 'errors', 'skipped',
                                       'seconds', 'test_success', 'monitored_inputs_stable')},
                 ensure_ascii=False))
sys.exit(not (result.wasSuccessful() and before == after))
