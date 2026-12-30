"""保存别业成长回归、基线问题、来源和隔离存档核验结果。"""

import difflib
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
HERE = ROOT/'static/mall'
BACKUP = ROOT/'backups/villa_progression_20261203/1796287197240835100'
MODULES = tuple('static.mall.'+name for name in (
    'test_housing_villa_progression', 'test_housing_villa_auction', 'test_housing_villa_transfer',
    'test_housing_villa_placement', 'test_housing_villa_scene', 'test_housing_villa_union',
    'test_housing_villa_public_furniture_20261203', 'test_housing_villa_level_craft')) + (
    'static.test_native_purchase_store', 'static.social.test_family',
    'static.social.test_family_warehouse', 'static.welfare.test_welfare',
    'static.calendar.test_activity_events', 'static.calendar.test_weekly_income',
    'static.calendar.test_experience_rewards')
KNOWN = 'static.welfare.test_welfare.WelfareTests.test_older_save_migrates_without_changing_other_features'


def main():
    qa = ROOT/'villa_client_verify_20261128/offline_inventory.mall.json'
    qa_before = sha256(qa.read_bytes()).hexdigest()
    suite = unittest.defaultTestLoader.loadTestsFromNames(MODULES)
    paths = {Path(__file__).resolve(), ROOT/'static/test_villa_progression_session_20261203.py'}
    for module in tuple(sys.modules.values()):
        filename = getattr(module, '__file__', None)
        if filename:
            path = Path(filename).resolve()
            if path.suffix == '.py' and path.is_relative_to(ROOT):
                paths.add(path)
    before = {str(path): sha256(path.read_bytes()).hexdigest() for path in sorted(paths)}
    from static.mall import emulate_empty_actor as decoder
    decoder_before = decoder.instruction
    log = HERE/'villa_progression_regression_20261203.log'
    started = perf_counter()
    with log.open('w', encoding='utf8') as stream:
        result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    elapsed = perf_counter()-started
    after = {str(path): sha256(path.read_bytes()).hexdigest() for path in sorted(paths)}
    errors = [dict(test=test.id(), detail=detail) for test, detail in result.failures+result.errors]
    baseline = HERE/'villa_progression_legacy_baseline_20261203.log'
    baseline_text = baseline.read_text('utf8')
    baseline_confirmed = (KNOWN in baseline_text
        and "PurchaseError: Invalid purchase schema fields" in baseline_text
        and all('SHA256='+sha256((BACKUP/name).read_bytes()).hexdigest() in baseline_text
                for name in ('native_purchase_store.py', 'native_welfare.py')))
    unexpected = [row for row in errors if row['test'] != KNOWN or not baseline_confirmed
                  or 'PurchaseError: Invalid purchase schema fields' not in row['detail']]
    qa_after = sha256(qa.read_bytes()).hexdigest()
    manifest = json.loads((BACKUP/'manifest.json').read_bytes())
    diff, changes = [], []
    for name, digest in manifest.items():
        if sha256((BACKUP/name).read_bytes()).hexdigest() != digest:
            raise ValueError(('progression backup drift', name))
        if name == 'VILLA_REPAIR_CURRENT.txt':
            continue
        old, new = (BACKUP/name).read_text('utf8'), (ROOT/name).read_text('utf8')
        if old != new:
            changes.append(dict(path=name, kind='test' if name.startswith('static/') else 'production',
                before=digest, after=sha256((ROOT/name).read_bytes()).hexdigest()))
            diff.extend(difflib.unified_diff(old.splitlines(), new.splitlines(),
                fromfile='before/'+name, tofile='after/'+name, lineterm=''))
    new_path = ROOT/'housing_villa_progression.py'
    diff.extend(difflib.unified_diff([], new_path.read_text('utf8').splitlines(),
        fromfile='/dev/null', tofile='after/housing_villa_progression.py', lineterm=''))
    (HERE/'villa_progression_repair_20261203.diff').write_text('\n'.join(diff)+'\n', encoding='utf8')
    report = dict(schema='villa-progression-verification-v1', as_of='2026-12-03', goal_status='active',
        policy=dict(source='explicit user answer in this conversation',
            rule='每日签到领取原表资材，达本级门槛扣除升级，按明确等级要求解锁家具',
            entry='existing native 0x52CA daily signin; normal login sends the request automatically',
            upgrade='automatic; deduct current level threshold only when a next level exists',
            ownership='land retains level and supplies on transfer; actor keeps learned recipes',
            daily='one claim per actor per Asia/Shanghai calendar day; no backdated claims',
            cap='level 20 retains supplies and continues daily output',
            missing_unlock_info='ten missing-threshold recipes are not guessed or granted',
            native_server_rules_restored=False),
        original_levels=__import__('housing_villa_catalog').levels(),
        unlocks=dict(explicit=165, missing_threshold=10, first_level=21, second_level=25),
        modules=MODULES,
        regression=dict(tests=result.testsRun, failures=len(result.failures), errors=len(result.errors),
            skipped=len(result.skipped), passed=result.wasSuccessful(), seconds=elapsed,
            known_baseline_errors=[row for row in errors if row not in unexpected], unexpected=unexpected, log=str(log)),
        legacy_baseline=dict(path=str(baseline), sha256=sha256(baseline.read_bytes()).hexdigest(),
            reproduced_with_original_backed_up_modules=baseline_confirmed,
            note='旧测试把当前版本存档直接改标30，残留新字段；修改前同样失败。未修改生产兼容校验或旧测试。'),
        source_hashes_before=before, source_hashes_after=after, sources_stable=before == after,
        decoder_adapter_restored=decoder.instruction is decoder_before,
        qa=dict(path=str(qa), before=qa_before, after=qa_after, unchanged=qa_before == qa_after),
        production_changes=changes, new_module=dict(path=str(new_path), sha256=sha256(new_path.read_bytes()).hexdigest()),
        backup=str(BACKUP), scope=dict(game_started=False, production_role_saves_modified=False,
            real_mouse_verified=False, gpu_verified=False),
        remaining=['真实鼠标、原输入链和GPU画面', '跨根物理附着、公摊底板和高Z几何实机',
                   '独立修边关联及完整别业最终验收'])
    report['affected_checks_passed'] = (not unexpected and before == after and decoder.instruction is decoder_before
        and qa_before == qa_after and not result.skipped)
    target = HERE/'villa_progression_regression_20261203.json'
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    if json.loads(target.read_bytes()) != json.loads(json.dumps(report)):
        raise ValueError('progression regression report readback mismatch')
    print(json.dumps(dict(report=str(target), sha256=sha256(target.read_bytes()).hexdigest(),
        tests=result.testsRun, passed=result.testsRun-len(errors)-len(result.skipped),
        known_baseline_errors=len(errors)-len(unexpected), unexpected=len(unexpected),
        seconds=elapsed, affected_checks_passed=report['affected_checks_passed']), ensure_ascii=False), flush=True)
    for row in unexpected:
        print(row['detail'], flush=True)
    if not report['affected_checks_passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
