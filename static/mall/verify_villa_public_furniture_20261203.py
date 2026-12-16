"""核验公摊材料归属、别业相关回归及真实离线会话，并保存可读回的证据。"""
import difflib
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter
import unittest

from static.mall.verify_villa_bag_base_fs_20261203 import MODULES as VILLA_MODULES

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BACKUP = ROOT/'backups/villa_public_furniture_20261203/1796283326887485100'
MODULES = VILLA_MODULES+('static.test_native_gifts',)
ROOT_RECHECK = '--root-recheck' in sys.argv
RECHECK = '--recheck' in sys.argv or ROOT_RECHECK
if RECHECK:
    MODULES = tuple('static.mall.'+name for name in (
        'test_housing_villa_placement', 'test_housing_villa_cross_merge', 'test_housing_villa_scene',
        'test_housing_villa_scale', 'test_housing_villa_status', 'test_housing_villa_public_furniture_20261203',
        'test_housing_villa_public_water', 'test_housing_villa_public_paint',
        'test_housing_villa_multi_apply', 'test_housing_villa_scheme_apply',
        'test_housing_villa_scheme_terrain', 'test_housing_villa_voxel_furniture'))
if ROOT_RECHECK:
    MODULES = tuple('static.mall.'+name for name in ('test_housing_villa_public_furniture_20261203',
        'test_housing_villa_scheme_apply', 'test_housing_villa_multi_apply', 'test_housing_villa_scheme_terrain'))


def main():
    qa = ROOT/'villa_client_verify_20261128/offline_inventory.mall.json'
    qa_before = sha256(qa.read_bytes()).hexdigest()
    suite = unittest.defaultTestLoader.loadTestsFromNames(MODULES)
    from static.mall import emulate_empty_actor as decoder
    from static.mall import inspect_villa_world_merge_rotation_20261202 as world
    from static.mall import inspect_villa_add_complete_20261203 as add
    from static.mall import inspect_villa_wall_add_complete_20261203 as wall
    adapters = decoder.instruction, world.ROWS, add.interpreted, wall.interpreted
    session_path = ROOT/'static/test_mall_villa_template_application_20261126.py'
    paths = {Path(__file__).resolve(), session_path}
    for module in tuple(sys.modules.values()):
        filename = getattr(module, '__file__', None)
        if filename:
            path = Path(filename).resolve()
            if path.suffix == '.py' and path.is_relative_to(ROOT):
                paths.add(path)
    before = {str(path):sha256(path.read_bytes()).hexdigest() for path in sorted(paths)}
    started = perf_counter()
    log = HERE/('villa_public_furniture_root_recheck_20261203.log' if ROOT_RECHECK else
               'villa_public_furniture_regression_recheck_20261203.log' if RECHECK else
                'villa_public_furniture_regression_20261203.log')
    with log.open('w', encoding='utf8') as stream:
        result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    seconds = perf_counter()-started
    regression = dict(tests=result.testsRun, failures=len(result.failures), errors=len(result.errors),
                      skipped=len(result.skipped), seconds=seconds, passed=result.wasSuccessful(), log=str(log))
    print(json.dumps(dict(phase='regression', **regression), ensure_ascii=False), flush=True)
    session = None
    if result.wasSuccessful():
        started = perf_counter()
        executed = subprocess.run([sys.executable, '-B', str(session_path)], cwd=ROOT,
            capture_output=True, text=True, encoding='utf8')
        session_seconds = perf_counter()-started
        session_log = HERE/'villa_public_furniture_session_20261203.log'
        session_log.write_bytes((executed.stdout+executed.stderr).encode('utf8'))
        observed = (json.loads(executed.stdout.split('VILLA_TEMPLATE_EVIDENCE=')[-1])
                    if executed.returncode == 0 else None)
        session = dict(exit_code=executed.returncode, seconds=session_seconds, log=str(session_log),
            observed=observed, passed=executed.returncode == 0 and observed['temporary_directory_removed']
                and observed['public_furniture']['returned_to_original_contributor'])
        session_report = HERE/'villa_public_furniture_session_20261203.json'
        session_report.write_bytes((json.dumps(session, ensure_ascii=False, indent=2)+'\n').encode('utf8'))
    after = {str(path):sha256(path.read_bytes()).hexdigest() for path in sorted(paths)}
    qa_after = sha256(qa.read_bytes()).hexdigest()
    restored = [decoder.instruction is adapters[0], world.ROWS is adapters[1],
                add.interpreted is adapters[2], wall.interpreted is adapters[3]]
    manifest = json.loads((BACKUP/'manifest.json').read_bytes())
    diff = []
    changed = []
    for name, digest in manifest.items():
        if name == 'VILLA_REPAIR_CURRENT.txt':
            continue
        original = BACKUP/name;current = ROOT/name
        if sha256(original.read_bytes()).hexdigest() != digest:
            raise ValueError(('public furniture backup drift', name))
        if original.read_bytes() != current.read_bytes():
            changed.append(dict(path=name, before=digest, after=sha256(current.read_bytes()).hexdigest()))
            diff.extend(difflib.unified_diff(original.read_text('utf8').splitlines(), current.read_text('utf8').splitlines(),
                                            fromfile='before/'+name, tofile='after/'+name, lineterm=''))
    (HERE/'villa_public_furniture_20261203.diff').write_bytes(('\n'.join(diff)+'\n').encode('utf8'))
    report = dict(schema='villa-public-furniture-verification-v1', as_of='2026-12-03', goal_status='active',
        policy=dict(source='explicit user reply in this conversation', materials='摆放者出材料，回收返还原摆放者；共建成员均可编辑',
            scheme_placement='新摆公摊家具由应用方案者出材料；旧家具返原提供者；同一提供者跨私地/公摊按净额结算',
            inactive='共建失活保留家具；换权属保留家具及材料提供者，旧回执失效'),
        modules=MODULES, regression=regression, session=session,
        source_hashes_before=before, source_hashes_after=after, sources_stable=before == after,
        decoder_and_arithmetic_adapters_restored=all(restored),
        qa=dict(path=str(qa), before=qa_before, after=qa_after, unchanged=qa_before == qa_after),
        production_changes=changed, backup=str(BACKUP),
        scope=dict(game_started=False, production_role_saves_modified=False, real_mouse_verified=False, gpu_verified=False),
        initial_findings=['首轮75项中2条持久提交恢复失败：仓库回包重读世界账本导致重复触发未完成的恢复；已改用事务结果。',
            '临时档复现旧私地RID与公摊RID重复时覆盖可见实体；现沿既有修复流程重编号私地，保留公摊ID与在线对象。'],
        remaining=['真实鼠标/网络/GPU验收；跨根物理附着和高层几何；独立修复请求；等级解锁及资材获取等完整别业剩余项。'])
    first_valid = True
    if RECHECK:
        first_path = HERE/'villa_public_furniture_regression_first_20261203.json'
        first = json.loads(first_path.read_bytes())
        drift = [path for path, digest in first['source_hashes_after'].items()
                 if path in before and before[path] != digest]
        allowed = {str((ROOT/name).resolve()) for name in ('housing_villa_placement.py',
            'housing_villa_scheme_apply.py', 'static/mall/test_housing_villa_public_furniture_20261203.py')}
        allowed.add(str(Path(__file__).resolve()))
        first_valid = (first['regression']['tests'] == 758 and first['regression']['failures'] == 1
            and first['regression']['errors'] == 0 and first['sources_stable'] and set(drift) <= allowed)
        report['initial_regression'] = dict(path=str(first_path), sha256=sha256(first_path.read_bytes()).hexdigest(),
            result=first['regression'], unchanged_sources_stable=first_valid, changed_since_first=drift,
            correction='保留私地普通实体以当前地块为主的原契约；只为公摊推断其他主目标。',
            failed_test='test_relation_revocation_and_foreign_primary_entities_cannot_change_partner_stock')
    if ROOT_RECHECK:
        previous_path = HERE/'villa_public_furniture_target_recheck_20261203.json'
        previous = json.loads(previous_path.read_bytes())
        previous_valid = (previous['regression']['passed'] and previous['regression']['tests'] == 242
            and previous['sources_stable'] and previous['session']['passed'] and previous['qa']['unchanged'])
        first_valid = first_valid and previous_valid
        report['private_primary_correction_recheck'] = dict(path=str(previous_path),
            sha256=sha256(previous_path.read_bytes()).hexdigest(), result=previous['regression'], passed=previous_valid)
        report['parent_zero_correction'] = '临时档实证合法parent=0方案应用抛KeyError(0)；现显式保持0根节点，公摊和私地均覆盖。'
    passed = (result.wasSuccessful() and session is not None and session['passed']
              and before == after and all(restored) and qa_before == qa_after and first_valid)
    report['passed'] = passed
    target = HERE/'villa_public_furniture_verification_20261203.json'
    target.write_bytes((json.dumps(report, ensure_ascii=False, indent=2)+'\n').encode('utf8'))
    if json.loads(target.read_bytes()) != json.loads(json.dumps(report)):
        raise ValueError('public furniture verification report readback mismatch')
    print(json.dumps(dict(report=str(target), sha256=sha256(target.read_bytes()).hexdigest(), passed=passed,
        tests=result.testsRun, modules=len(MODULES), sources=len(paths), regression_seconds=seconds,
        session_seconds=None if session is None else session['seconds']), ensure_ascii=False), flush=True)
    if not passed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
