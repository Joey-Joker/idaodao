"""仅运行奇珍专项，记录实际结果及本次输入摘要。"""
import datetime
import hashlib
import json
from pathlib import Path
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
PREFIX = ROOT / 'static/mall/phase10_qizhen_20261127'
INPUTS = (
    'native_fitting_lottery.py', 'fitting_lottery_state.py', 'fitting_lottery_protocol.py',
    'native_purchase_store.py', 'native_inventory_store.py', 'native_mall.py',
    'native_mall_catalog.py', 'career_session.py', 'npc_terrain.py',
    'verify_mall_purchase_repair_20261126.py',
    'static/test_career_session_integration.py',
    'static/test_qizhen_milestone_consumer_20261126.py',
    'static/test_mall_fitting_draw_replay_20261126.py',
    'static/mall/qizhen_token_original_draw_20261119.json',
    'static/mall/paint_lottery_original_activity14_20261120.json',
    'static/fitting_lottery/runtime_catalog.json',
    'static/mall/phase10_qizhen_20261127_test.py',
    'static/mall/phase10_qizhen_20261127_verify.py',
)


def hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in INPUTS}


if __name__ == '__main__':
    modules = sys.argv[1:] or ['static.mall.phase10_qizhen_20261127_test']
    started = datetime.datetime.now(datetime.timezone.utc).isoformat()
    before = hashes()
    begin = time.monotonic()
    suite = unittest.defaultTestLoader.loadTestsFromNames(modules)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    elapsed = time.monotonic() - begin
    after = hashes()
    report = dict(
        scope='qizhen_activity_15_claim_replay_only', modules=modules, started_utc=started,
        finished_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        tests_run=result.testsRun, failures=len(result.failures), errors=len(result.errors),
        skipped=len(result.skipped), successful=result.wasSuccessful(), elapsed_seconds=elapsed,
        input_hashes_before=before, input_hashes_after=after,
        changed_during_run=[name for name in INPUTS if before[name] != after[name]],
        test_failures=[dict(test=str(test), traceback=trace) for test, trace in result.failures],
        test_errors=[dict(test=str(test), traceback=trace) for test, trace in result.errors],
        observations=sys.modules['static.mall.phase10_qizhen_20261127_test'].OBSERVATIONS,
        production_write_set=['native_fitting_lottery.py'],
        historical_282_not_reused=True, formal_save_hash_comparison_performed=False,
        transaction_stores='system TemporaryDirectory via existing CareerSession fixture',
        qizhen_draw_enabled=False, qizhen_ticket_checkout_enabled=False,
    )
    path = PREFIX.with_name(PREFIX.name + '_result.json')
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: report[k] for k in ('tests_run', 'failures', 'errors', 'skipped',
        'successful', 'elapsed_seconds', 'changed_during_run')}, ensure_ascii=False))
    raise SystemExit(0 if result.wasSuccessful() else 1)
