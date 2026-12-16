"""同进程回归合法斜向墙、基本墙及家具来源保存，记录来源与适配器。"""
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
from time import perf_counter
import unittest

from static.mall import verify_villa_wall_sequence_20261203 as previous


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
REPORT = HERE/'villa_diagonal_sequence_regression_20261203.json'
LOG = HERE/'villa_diagonal_sequence_regression_20261203.log'
MODULES = ('static.mall.test_housing_villa_diagonal_sequence_20261203', *previous.MODULES)


def main():
    contracts = [HERE/name for name in (
        'villa_diagonal_sequence_contract_20261203.json',
        'villa_diagonal_eligibility_contract_20261203.json',
        'villa_wall_add_complete_contract_20261203.json',
        'villa_wall_edit_sequence_contract_20261203.json',
    )]
    paths = {Path(__file__).resolve(), *contracts}
    for path in contracts:
        for source in json.loads(path.read_bytes())['sources']:
            source_path = Path(source['path'])
            if sha256(source_path.read_bytes()).hexdigest() != source['sha256']:
                raise ValueError(('contract source drift', str(path), str(source_path)))
            paths.add(source_path)
    suite = unittest.defaultTestLoader.loadTestsFromNames(MODULES)
    from static.mall import emulate_empty_actor as interpreter
    from static.mall import inspect_villa_world_merge_rotation_20261202 as world
    from static.mall import inspect_villa_add_complete_20261203 as old_add
    from static.mall import inspect_villa_wall_add_complete_20261203 as wall_add
    decoder, rows = interpreter.instruction, world.ROWS
    old_adapter, wall_adapter = old_add.interpreted, wall_add.interpreted
    for module in tuple(sys.modules.values()):
        filename = getattr(module, '__file__', None)
        if filename:
            path = Path(filename).resolve()
            if path.suffix == '.py' and path.is_relative_to(ROOT):
                paths.add(path)
    qa_path = ROOT/'villa_client_verify_20261128/offline_inventory.mall.json'
    qa_before = sha256(qa_path.read_bytes()).hexdigest()
    before = {str(p): sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}
    stream = io.StringIO()
    started = perf_counter()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    elapsed = perf_counter()-started
    LOG.write_bytes(stream.getvalue().encode('utf-8'))
    after = {str(p): sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}
    qa_after = sha256(qa_path.read_bytes()).hexdigest()
    report = dict(schema='villa-diagonal-sequence-regression-v1', as_of='2026-12-03',
        goal_status='active', modules=MODULES, tests=result.testsRun,
        failures=len(result.failures), errors=len(result.errors), skipped=len(result.skipped),
        passed=result.wasSuccessful(), seconds=elapsed,
        source_hashes_before=before, source_hashes_after=after, sources_stable=before==after,
        decoder_restored=interpreter.instruction is decoder,
        arithmetic_rows_restored=world.ROWS is rows,
        old_add_adapter_restored=old_add.interpreted is old_adapter,
        wall_add_adapter_restored=wall_add.interpreted is wall_adapter,
        qa=dict(path=str(qa_path), before=qa_before, after=qa_after, unchanged=qa_before==qa_after),
        scope=dict(production_changed=False, game_started=False, production_role_saves_modified=False),
        boundaries=['历史原指令解释及真实临时存档事务，不作为当前游戏鼠标、网络或GPU验收。',
                    '第二真实模板使用45度原旋转与对角网格；高Z仍仅证明fixture条件下数据保持。',
                    '本回归独立记录合法斜向序列，不覆盖或改写先前单位姿态连接件差异的历史观察。'])
    REPORT.write_bytes((json.dumps(report, ensure_ascii=False, indent=2)+chr(10)).encode('utf-8'))
    if json.loads(REPORT.read_bytes()) != json.loads(json.dumps(report)):
        raise ValueError('diagonal regression report readback differs')
    ok = all(report[k] for k in ('passed', 'sources_stable', 'decoder_restored',
        'arithmetic_rows_restored', 'old_add_adapter_restored', 'wall_add_adapter_restored')) and qa_before==qa_after
    print(json.dumps(dict(path=str(REPORT), tests=result.testsRun, failures=len(result.failures),
        errors=len(result.errors), skipped=len(result.skipped), seconds=elapsed,
        sources=len(paths), passed=ok), ensure_ascii=False))
    if not ok:
        print(stream.getvalue())
        raise SystemExit(1)


if __name__ == '__main__':
    main()
