"""汇总三维体素回归、完整离线会话、来源稳定性及隔离QA档。"""
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter
import unittest

from static.mall.verify_villa_bag_base_fs_20261203 import MODULES

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent


def main():
    contract = HERE/'villa_upper_voxel_contract_20261203.json'
    for source in json.loads(contract.read_bytes())['sources']:
        if sha256(Path(source['path']).read_bytes()).hexdigest() != source['sha256']:
            raise ValueError(('upper voxel contract source drift', source['path']))
    qa = ROOT/'villa_client_verify_20261128/offline_inventory.mall.json'
    qa_before = sha256(qa.read_bytes()).hexdigest()
    suite = unittest.defaultTestLoader.loadTestsFromNames(MODULES)
    from static.mall import emulate_empty_actor as interpreter
    from static.mall import inspect_villa_world_merge_rotation_20261202 as world
    from static.mall import inspect_villa_add_complete_20261203 as add
    from static.mall import inspect_villa_wall_add_complete_20261203 as wall
    decoder, rows = interpreter.instruction, world.ROWS
    add_adapter, wall_adapter = add.interpreted, wall.interpreted
    session_path = ROOT/'static/test_mall_villa_template_application_20261126.py'
    paths = {Path(__file__).resolve(), contract, session_path}
    for module in tuple(sys.modules.values()):
        filename = getattr(module, '__file__', None)
        if filename:
            path = Path(filename).resolve()
            if path.suffix == '.py' and path.is_relative_to(ROOT):
                paths.add(path)
    before = {str(p): sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}
    stream = io.StringIO()
    started = perf_counter()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    elapsed = perf_counter()-started
    log = HERE/'villa_upper_voxel_regression_20261203.log'
    log.write_bytes(stream.getvalue().encode('utf8'))
    regression_passed = result.wasSuccessful()
    session = None
    if regression_passed:
        started = perf_counter()
        executed = subprocess.run([sys.executable, '-B', str(session_path)], cwd=ROOT,
            capture_output=True, text=True, encoding='utf8')
        seconds = perf_counter()-started
        session = dict(exit_code=executed.returncode, seconds=seconds,
            stdout=executed.stdout, stderr=executed.stderr)
        if executed.returncode == 0:
            observed = json.loads(executed.stdout.split('VILLA_TEMPLATE_EVIDENCE=')[-1])
            session['observed'] = observed
            session['passed'] = (observed['temporary_directory_removed']
                and observed['upper_voxels']['real_career_session_dispatch']
                and observed['upper_voxels']['water_and_lower_layers_preserved'])
        else:
            session['passed'] = False
        session_file = HERE/'villa_upper_voxel_session_20261203.json'
        session_file.write_bytes((json.dumps(session, ensure_ascii=False, indent=2)+chr(10)).encode('utf8'))
    after = {str(p): sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}
    qa_after = sha256(qa.read_bytes()).hexdigest()
    report = dict(schema='villa-upper-voxel-regression-v1', as_of='2026-12-03', goal_status='active',
        modules=MODULES, tests=result.testsRun, failures=len(result.failures), errors=len(result.errors),
        skipped=len(result.skipped), seconds=elapsed, passed=regression_passed,
        source_hashes_before=before, source_hashes_after=after, sources_stable=before == after,
        decoder_restored=interpreter.instruction is decoder, arithmetic_rows_restored=world.ROWS is rows,
        add_adapter_restored=add.interpreted is add_adapter, wall_adapter_restored=wall.interpreted is wall_adapter,
        qa=dict(path=str(qa), before=qa_before, after=qa_after, unchanged=qa_before == qa_after),
        session=None if session is None else dict(passed=session['passed'], seconds=session['seconds'],
            exit_code=session['exit_code'], path=str(session_file)),
        scope=dict(game_started=False, production_role_saves_modified=False, native_input_verified=False,
                   gpu_verified=False),
        boundaries=['原体素构造器和7216应用为历史指令解释；真实持久化及CareerSession均使用临时档。',
                    '当前base brush只产生z=0；15层内存契约不证明所有层都由原UI生成。',
                    '未修改正式角色档及实机QA档，未执行实机鼠标或画面验收。'])
    path = HERE/'villa_upper_voxel_regression_20261203.json'
    path.write_bytes((json.dumps(report, ensure_ascii=False, indent=2)+chr(10)).encode('utf8'))
    if json.loads(path.read_bytes()) != json.loads(json.dumps(report)):
        raise ValueError('upper voxel verification readback differs')
    ok = all(report[k] for k in ('passed', 'sources_stable', 'decoder_restored',
        'arithmetic_rows_restored', 'add_adapter_restored', 'wall_adapter_restored')) and qa_before == qa_after
    ok = ok and session is not None and session['passed']
    print(json.dumps(dict(path=str(path), tests=result.testsRun, failures=len(result.failures),
        errors=len(result.errors), skipped=len(result.skipped), modules=len(MODULES), sources=len(paths),
        seconds=elapsed, session=report['session'], passed=ok), ensure_ascii=False))
    if not ok:
        for test, details in result.failures+result.errors:
            print(str(test)+chr(10)+details)
        if session is not None and not session['passed']:
            print(session['stderr'])
        raise SystemExit(1)


if __name__ == '__main__':
    main()
