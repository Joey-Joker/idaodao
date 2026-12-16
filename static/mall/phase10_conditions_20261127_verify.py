"""只运行本轮资格解析修复相关的有界测试并保存实际结果。"""
from collections import Counter
from datetime import datetime
import difflib
import hashlib
import io
import json
from pathlib import Path
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
PREFIX = ROOT / 'static/mall/phase10_conditions_20261127'
INPUTS = (
    'mall_purchase_conditions.py', 'verify_mall_purchase_conditions_20261126.py',
    'static/mall/phase10_conditions_20261127_test.py',
    'static/mall/phase10_conditions_20261127_verify.py',
    'static/test_native_mall.py', 'native_mall.py', 'native_mall_catalog.py',
    'native_purchase_store.py', 'static/mall/catalog.json',
    'static/mall/condition_inventory.json',
    'static/mall/purchase_audit_six_agents_store255_final_20261126.json',
    'static/companions/common_scripts/Common_164135335.lua',
)


def main():
    def hashes():
        return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                for name in INPUTS}

    before = hashes()
    started = datetime.now().astimezone().isoformat()
    from static.mall.phase10_conditions_20261127_test import ConditionWhitespaceTests
    from verify_mall_purchase_conditions_20261126 import PurchaseConditionTests

    loader = unittest.TestLoader()
    suite = loader.loadTestsFromTestCase(ConditionWhitespaceTests)
    selected = [name for name in loader.getTestCaseNames(PurchaseConditionTests)
                if name != 'test_native_vip_static_source_identity']
    suite.addTests(PurchaseConditionTests(name) for name in selected)
    test_ids = [test.id() for test in suite]
    output = io.StringIO()
    stamp = time.perf_counter()
    result = unittest.TextTestRunner(stream=output, verbosity=2).run(suite)
    elapsed = time.perf_counter() - stamp
    after = hashes()
    drift = [name for name in INPUTS if before[name] != after[name]]
    source = (ROOT / 'mall_purchase_conditions.py').read_text(encoding='utf-8')
    original = Path(str(PREFIX) + '.before.py').read_text(encoding='utf-8')
    delta = ''.join(difflib.unified_diff(original.splitlines(True), source.splitlines(True),
                                       fromfile='before', tofile='after'))
    Path(str(PREFIX) + '.diff').write_text(delta, encoding='utf-8')
    Path(str(PREFIX) + '.log').write_text(output.getvalue(), encoding='utf-8')
    seal_path = ROOT / 'static/mall/phase6_conditions/seal_direct_sync.json'
    seal = json.loads(seal_path.read_bytes())
    authority_path = ROOT / 'static/mall/phase5_purchase_condition_authority_20261127.json'
    authority = json.loads(authority_path.read_bytes())
    authority_alliance = next(row for row in authority['new_findings']
                             if row['family'] == 'alliance')
    counts = Counter(decode_condition(p['buy_condition'])['kind']
                     for p in ConditionWhitespaceTests.targets)
    report = dict(
        schema='phase10-mall-conditions-bounded-repair-v1',
        started_at=started, finished_at=datetime.now().astimezone().isoformat(),
        command='E:/Python315/python.exe -B -X utf8 static/mall/phase10_conditions_20261127_verify.py',
        test_result=dict(tests_run=result.testsRun, failures=len(result.failures),
                         errors=len(result.errors), skipped=len(result.skipped),
                         seconds=elapsed, passed=result.wasSuccessful(), test_ids=test_ids),
        input_scope='列明12份输入的前后摘要，不是全部传递依赖冻结或全仓验收',
        input_hashes_before=before, input_hashes_after=after, inputs_changed=drift,
        reproduction=dict(command='E:/Python315/python.exe -B -X utf8 -m unittest '
            'static.mall.phase10_conditions_20261127_test.ConditionWhitespaceTests.'
            'test_malformed_script_rejects_single_and_mixed_carts_without_temp_save_changes -v',
            exit_code=1, tests_run=1, failed_subtests=8,
            observation='修复前4种非Lua空白输入的单品/混合车均返回0；仅临时档及内存脚本夹具',
            log='static/mall/phase10_conditions_20261127_before.log'),
        production_changes=['mall_purchase_conditions.py'],
        repair='等级返回正则与空白归一化仅接受ASCII空白，禁止Unicode strip消去额外字符',
        original_targets=dict(count=len(ConditionWhitespaceTests.targets), kinds=dict(counts),
                              all_off_sell_1=all(p['off_sell'] == 1
                                  for p in ConditionWhitespaceTests.targets)),
        saved_evidence=dict(
            seal=dict(path=str(seal_path.relative_to(ROOT)),
                sha256=hashlib.sha256(seal_path.read_bytes()).hexdigest(),
                messages=seal['direct_messages'], receiver=seal['native_receiver'],
                missing=seal['missing'], raw_binary_revalidated_this_run=False),
            alliance=dict(path=str(authority_path.relative_to(ROOT)),
                sha256=hashlib.sha256(authority_path.read_bytes()).hexdigest(),
                finding=authority_alliance, raw_binary_revalidated_this_run=False)),
        new_qualification_source=False, newly_supported_products=[],
        live_sampling=False, service_restarted=False, game_launched_or_attached=False,
        formal_role_files_accessed=False, historical_phase9_282_reused_as_current=False,
        notes=['资格布尔值仅在解析器单元夹具使用，不注入任何正式状态。',
               '没有实现缺乏权威owner/赛季记录/计日边界的数据转换。',
               '不声称正式档与历史一致；不运行全仓或全商品交易审计。'])
    Path(str(PREFIX) + '.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(output.getvalue(), end='')
    print(json.dumps(dict(tests_run=result.testsRun, passed=result.wasSuccessful(),
                          inputs_changed=drift, report=str(PREFIX) + '.json'), ensure_ascii=False))
    return 0 if result.wasSuccessful() and not drift else 1


if __name__ == '__main__':
    from mall_purchase_conditions import decode_condition
    raise SystemExit(main())
