"""同进程验证旋转根完整动作和存档事务，并审计源、QA及解释适配器。"""
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
from time import perf_counter
import unittest

from static.mall import inspect_villa_rotated_root_sequence_20261203 as native
from static.mall import inspect_villa_cross_root_sequence_20261203 as cross


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
REPORT = HERE/'villa_rotated_root_regression_20261203.json'
LOG = HERE/'villa_rotated_root_regression_20261203.log'
MODULES = ('static.mall.test_housing_villa_rotated_root_sequence_20261203',
           'static.mall.test_housing_villa_merge_rotation',
           'static.mall.test_housing_villa_placement')


def main():
    suite = unittest.defaultTestLoader.loadTestsFromNames(MODULES)
    add = native.add
    decoder, rows, adapter = add.interpreter.instruction, add.world.ROWS, add.interpreted
    paths = {Path(__file__).resolve()}
    for module in tuple(sys.modules.values()):
        filename = getattr(module, '__file__', None)
        if filename:
            path = Path(filename).resolve()
            if path.suffix == '.py' and path.is_relative_to(ROOT):
                paths.add(path)
    before = {str(p): sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}
    qa = ROOT/'villa_client_verify_20261128/offline_inventory.mall.json'
    qa_before = sha256(qa.read_bytes()).hexdigest()
    started = perf_counter()
    native.main()
    cross.main()
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    elapsed = perf_counter()-started
    LOG.write_text(stream.getvalue(), encoding='utf-8')
    after = {str(p): sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}
    qa_after = sha256(qa.read_bytes()).hexdigest()
    restored = (add.interpreter.instruction is decoder and add.world.ROWS is rows
                and add.interpreted is adapter)
    contract = json.loads(native.REPORT.read_bytes())
    report = dict(schema='villa-rotated-root-regression-v1', as_of='2026-12-03', goal_status='active',
        modules=MODULES, tests=result.testsRun, failures=len(result.failures), errors=len(result.errors),
        skipped=len(result.skipped), passed=result.wasSuccessful(), seconds=elapsed,
        source_hashes_before=before, source_hashes_after=after, sources_stable=before==after,
        adapters_restored=restored,
        qa=dict(path=str(qa), before=qa_before, after=qa_after, unchanged=qa_before==qa_after),
        native_contract=dict(path=str(native.REPORT), sha256=sha256(native.REPORT.read_bytes()).hexdigest(),
            cases=len(contract['cases']), dispatchers=contract['dispatcher_count'],
            setup_dispatchers=contract['setup_dispatcher_count']),
        cross_root_contract=dict(path=str(cross.REPORT), sha256=sha256(cross.REPORT.read_bytes()).hexdigest(),
                                 candidate_applied_to_production=False),
        scope=dict(production_changed=False, game_started=False, production_role_saves_modified=False),
        boundaries=contract['boundaries'])
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    if json.loads(REPORT.read_bytes()) != json.loads(json.dumps(report)):
        raise ValueError('rotated-root regression readback differs')
    ok = result.wasSuccessful() and before==after and restored and qa_before==qa_after
    print(json.dumps(dict(path=str(REPORT), tests=result.testsRun, failures=len(result.failures),
        errors=len(result.errors), skipped=len(result.skipped), seconds=elapsed,
        sources=len(paths), passed=ok), ensure_ascii=False))
    if not ok:
        print(stream.getvalue())
        raise SystemExit(1)


if __name__ == '__main__':
    main()
