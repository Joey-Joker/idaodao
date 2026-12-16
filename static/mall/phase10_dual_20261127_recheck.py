"""两处并行变更后只补跑5项衍武/照性关键链，不重跑20项资格或源码扫描。"""
from datetime import datetime
import difflib
import json
from pathlib import Path
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from static.mall import phase10_dual_20261127 as base


def main():
    if not sys.dont_write_bytecode:
        raise ValueError('请使用-B')
    original = json.loads(base.REPORT.read_bytes())
    prefix = Path(__file__).with_suffix('')
    report_path, log_path = prefix.with_suffix('.json'), prefix.with_suffix('.log')
    if report_path.exists() or log_path.exists():
        raise FileExistsError('保留已有补验结果')
    names = (*base.SOURCES, str(Path(__file__).relative_to(ROOT)).replace('\\', '/'))
    before = {name: base.digest(ROOT/name) for name in names}
    diffs = []
    for name, backup in (
            ('career_transfer_store.py', 'static/mall/phase10_career_transfer_20261127_store.before.py'),
            ('native_gifts.py', 'static/mall/phase10_gifts_20261127_native_gifts.before.py')):
        if base.digest(ROOT/backup) != original['source_before'][name]:
            raise ValueError('并行任务备份身份不匹配: ' + name)
        diffs.append({'path': name, 'before_backup': backup, 'before_sha256': base.digest(ROOT/backup),
                      'after_sha256': before[name],
                      'diff': ''.join(difflib.unified_diff(
                          (ROOT/backup).read_text(encoding='utf-8-sig').splitlines(True),
                          (ROOT/name).read_text(encoding='utf-8-sig').splitlines(True),
                          fromfile=backup, tofile=name))})
    tests = (base.TESTS[0], *base.TESTS[2:])
    base.REPORT, base.LOG = report_path, log_path
    sys.addaudithook(base.audit)
    started_at = datetime.now().astimezone().isoformat()
    started = time.perf_counter()
    with log_path.open('x', encoding='utf-8', buffering=1) as log:
        suite = unittest.defaultTestLoader.loadTestsFromNames(tests)
        print('START selected=' + str(suite.countTestCases()), flush=True)
        outcome = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
    after = {name: base.digest(ROOT/name) for name in names}
    drift = [name for name in before if before[name] != after[name]]
    tests_result = dict(run=outcome.testsRun, successful=outcome.wasSuccessful(),
                        failures=[dict(test=str(test), traceback=trace) for test, trace in outcome.failures],
                        errors=[dict(test=str(test), traceback=trace) for test, trace in outcome.errors],
                        skipped=[dict(test=str(test), reason=why) for test, why in outcome.skipped])
    report = dict(
        schema='mall-phase10-dual-gender-scoped-recheck-v1', started_at=started_at,
        finished_at=datetime.now().astimezone().isoformat(), seconds=round(time.perf_counter()-started, 6),
        command='E:/Python315/python.exe -B -u -X utf8 static/mall/phase10_dual_20261127_recheck.py',
        earlier_report='static/mall/phase10_dual_20261127.json',
        earlier_report_sha256=base.digest(ROOT/'static/mall/phase10_dual_20261127.json'),
        earlier_25_preserved=True, earlier_20_qualification_tests_rerun=False,
        source_before=before, source_after=after, source_drift_during_run=drift,
        inspected_concurrent_diffs=diffs, selected_tests=tests, tests=tests_result,
        transaction_writes_temp_only=all(Path(path).is_relative_to(base.TEMP) or Path(path)==log_path for path in base.WRITES),
        write_destinations=sorted(base.WRITES), log_sha256=base.digest(log_path),
        production_edits=[], new_products_supported=[], full_audit_or_282_rerun=False,
        no_formal_save_history_equality_claim=True,
        scope='仅5项当前关键链，29个明确输入摘要；不把补验累加成30项独立覆盖，不扩大门派/实体/实机范围。',
        status='PASSED_5_CURRENT_SCOPED_TESTS_STABLE' if outcome.wasSuccessful() and not outcome.skipped and not drift else 'RESULTS_REQUIRE_REVIEW')
    with report_path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps({key: report[key] for key in ('status', 'tests', 'seconds', 'source_drift_during_run')}, ensure_ascii=False), flush=True)
    return 0 if report['status']=='PASSED_5_CURRENT_SCOPED_TESTS_STABLE' else 1


if __name__=='__main__':
    raise SystemExit(main())
