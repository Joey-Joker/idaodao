"""汇总基部风水修复回归、来源审计及隔离QA档不变检查。"""
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
from time import perf_counter
import unittest


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
REPORT = HERE/'villa_bag_base_fs_regression_20261203.json'
LOG = HERE/'villa_bag_base_fs_regression_20261203.log'
MODULES = tuple('static.mall.'+p.stem for p in sorted(HERE.glob('test_housing_villa*.py'))) + (
    'static.test_native_purchase_store',
    'static.items.test_furniture_fs',
    'static.items.test_bag_expansion_catalog',
    'static.items.test_bag_expansion',
    'static.items.test_equipment_protocol',
    'static.items.test_native_bag_sort',
    'static.items.test_original_bag_layout',
    'static.items.test_special_bag_operations',
    'static.mall.test_housing_placement_protocol',
)


def main():
    contract_path = HERE/'villa_bag_base_fs_contract_20261203.json'
    contract = json.loads(contract_path.read_bytes())
    for row in contract['sources']:
        if sha256(Path(row['path']).read_bytes()).hexdigest() != row['sha256']:
            raise ValueError(('native contract source drift',row['path']))
    qa_record = json.loads((HERE/'villa_computer_control_progress_20261203.json').read_bytes())['qa']
    qa_path = Path(qa_record['path'])
    qa_before = sha256(qa_path.read_bytes()).hexdigest()
    if qa_before != qa_record['sha256']:
        raise ValueError('QA save changed before regression')
    suite = unittest.defaultTestLoader.loadTestsFromNames(MODULES)
    from static.mall import emulate_empty_actor as interpreter
    from static.mall import inspect_villa_world_merge_rotation_20261202 as world
    from static.mall import inspect_villa_add_complete_20261203 as add
    decoder, rows, adapter = interpreter.instruction, world.ROWS, add.interpreted
    paths = {Path(__file__).resolve(), contract_path, ROOT/'static/mall/villa_original_catalog_20261128.json'}
    for module in tuple(sys.modules.values()):
        path = getattr(module,'__file__',None)
        if path:
            path = Path(path).resolve()
            if path.suffix == '.py' and path.is_relative_to(ROOT):
                paths.add(path)
    before = {str(path):sha256(path.read_bytes()).hexdigest() for path in sorted(paths)}
    started = perf_counter()
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    elapsed = perf_counter()-started
    LOG.write_bytes(stream.getvalue().encode('utf-8'))
    after = {str(path):sha256(path.read_bytes()).hexdigest() for path in sorted(paths)}
    qa_after = sha256(qa_path.read_bytes()).hexdigest()
    report = dict(schema='villa-bag-base-fs-regression-v1',as_of='2026-12-03',
        tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),
        skipped=len(result.skipped),passed=result.wasSuccessful(),seconds=elapsed,modules=MODULES,
        source_hashes_before=before,source_hashes_after=after,sources_stable=before==after,
        decoder_restored=interpreter.instruction is decoder,arithmetic_rows_restored=world.ROWS is rows,
        add_adapter_restored=add.interpreted is adapter,
        contract=dict(path=str(contract_path),sha256=before[str(contract_path)],cases=contract['case_count']),
        qa=dict(path=str(qa_path),before=qa_before,after=qa_after,unchanged=qa_before==qa_after),
        scope=dict(game_started=False,production_role_saves_modified=False,
            native_input_or_flash_verified=False,gpu_verified=False),
        notes=['测试使用临时真实PurchaseStore档案和原协议解释解码；未运行当前游戏。',
               '来源稳定性针对测试加载后登记的本地Python模块及明确资源；不声称覆盖整个项目。'])
    REPORT.write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    if json.loads(REPORT.read_bytes()) != json.loads(json.dumps(report)):
        raise ValueError('regression report readback mismatch')
    ok = all(report[key] for key in ('passed','sources_stable','decoder_restored',
                                    'arithmetic_rows_restored','add_adapter_restored')) and qa_before==qa_after
    print(json.dumps(dict(path=str(REPORT),sha256=sha256(REPORT.read_bytes()).hexdigest(),
        tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),seconds=elapsed,
        modules=len(MODULES),sources=len(paths),passed=ok),ensure_ascii=False))
    if not ok:
        for test, details in result.failures+result.errors:
            print(str(test)+'\n'+details)
        raise SystemExit(1)


if __name__ == '__main__':
    main()
