"""只读交叉核对既有报告、JSON与源码；不导入生产模块或执行测试。"""
import ast
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
PREFIX = 'phase10_yanxin_review_scope_20261127'
NINE = '../mall_purchase_repair_nine_agents_20261127/'
FIVE = '../mall_purchase_repair_five_agents_20261126/'
inputs = {}
checks = []


def read(name):
    if name not in inputs:
        inputs[name] = (ROOT / name).read_bytes()
    return inputs[name]


def document(name):
    return json.loads(read(name))


def check(name, passed, observed):
    checks.append(dict(name=name, passed=bool(passed), observed=observed))


def literal(tree, name):
    node, = [n for n in tree.body if isinstance(n, ast.Assign)
             and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)]
    return ast.literal_eval(node.value)


progress = read(NINE + 'PROGRESS.md').decode('utf-8-sig')
start = document(NINE + 'phase10_start_checkpoint.json')
interrupted = document(NINE + 'phase10_interrupted_run.json')
matrix = document(FIVE + 'remaining_consumer_matrix.json')
baseline = document('static/mall/purchase_audit_six_agents_store255_final_20261126.json')
historical = document('static/mall/purchase_repair_five_agents_20261126.phase9.json')
conditions = document('static/mall/phase10_conditions_20261127.json')
catalog = document('static/mall/catalog.json')
products = {r['id']: r for r in catalog['products']}
expected_supported = [2796, 2797, 3500, 3501]
check('phase10_start_scope', (start['initial_supported_products'], start['initial_implementation_pending'],
      start['initial_missing_qualification']) == (expected_supported, 16, 147),
      dict(supported=start['initial_supported_products'], pending=start['initial_implementation_pending'],
           missing_qualification=start['initial_missing_qualification']))
rows = matrix['matrix']
supported = sorted(r['product_id'] for r in rows if r['capability'] == 'implemented_requires_eligible_target')
pending = [r for r in rows if r['capability'] == 'implementation_pending']
pending_ids = sorted(r['product_id'] for r in pending)
reasons = dict(Counter(r['with_eligible_target']['reason'] for r in pending))
check('matrix_twenty_unique_rows', len(rows) == len({r['product_id'] for r in rows}) == matrix['original_records'] == 20, len(rows))
check('matrix_supported_four', supported == matrix['conditionally_supported'] == expected_supported, supported)
check('matrix_pending_sixteen', len(pending) == matrix['implementation_pending'] == 16, pending_ids)
check('matrix_pending_reason_totals', reasons == matrix['pending_reasons'] and sum(reasons.values()) == 16, reasons)
check('matrix_pending_never_pass_in_either_fixture', all(not r[context]['quote_supported']
      and r[context]['reason'] for r in pending for context in ('with_eligible_target', 'without_target')), pending_ids)
check('matrix_supported_still_require_target', all(r['with_eligible_target']['quote_supported']
      and r['with_eligible_target']['reason'] is None and not r['without_target']['quote_supported']
      and r['without_target']['reason'] for r in rows if r['product_id'] in supported), supported)
check('matrix_mixed_carts_cover_pending_only', sorted(matrix['mixed_cart_rejections']) == pending_ids, matrix['mixed_cart_rejections'])
check('matrix_does_not_claim_qizhen_draw', matrix['qizhen_count_created'] is False
      and matrix['qizhen_draw_enabled'] is False, {k: matrix[k] for k in ('qizhen_count_created', 'qizhen_draw_enabled')})

matrix_tree = ast.parse(read('static/test_mall_remaining_consumers_20261127.py'))
pending_source = literal(matrix_tree, 'PENDING')
check('current_matrix_test_pending_constants_match', pending_source == {r['product_id']: r['with_eligible_target']['reason'] for r in pending}, pending_source)
check('current_matrix_test_supported_constants_match', sorted(literal(matrix_tree, 'PAINT_PRODUCTS')
      + literal(matrix_tree, 'GENDER_PRODUCTS')) == expected_supported, expected_supported)

original_consumer_reasons = set(reasons) | {'ship_sail_dyeing_pending', 'gender_change_runtime_unavailable'}
original_twenty = sorted(r['id'] for r in baseline['product_details'] if r.get('reason') in original_consumer_reasons)
check('matrix_matches_original_twenty_ids', sorted(r['product_id'] for r in rows) == original_twenty, original_twenty)
script_ids = sorted(r['id'] for r in baseline['product_details'] if r.get('reason') == 'scripted_or_unknown_condition')
script_rows = [r for r in historical['target_details'] if r['baseline_reason'] == 'scripted_or_unknown_condition']
script_reasons = dict(Counter(r['current_reason'] for r in script_rows))
expected_script_reasons = dict(native_vip_0_required=142, last_alliance_rank_required=4, seal_after_10_30_required=1, off_sell=2)
check('original_scripted_149_same_ids', len(script_ids) == 149 and sorted(r['id'] for r in script_rows) == script_ids, len(script_ids))
check('current_catalog_all_original_149_remain_delisted', all(products[pid]['off_sell'] == 1 for pid in script_ids), len(script_ids))
baseline_catalog_sha = {k.replace('\\', '/'): v for k, v in baseline['source_hashes'].items()}['static/mall/catalog.json']
check('current_original_catalog_sha_unchanged', hashlib.sha256(read('static/mall/catalog.json')).hexdigest() == baseline_catalog_sha, baseline_catalog_sha)
check('historical_149_reason_snapshot', script_reasons == historical['script_current_reasons'] == expected_script_reasons, script_reasons)
missing = sum(script_reasons[k] for k in ('native_vip_0_required', 'last_alliance_rank_required', 'seal_after_10_30_required'))
check('missing_qualification_147_excludes_pure_level_two', missing == 147 and script_reasons['off_sell'] == 2, dict(missing=missing, level_only_still_delisted=2))
expected_kinds = dict(native_vip_and_level=142, last_alliance_rank_and_merit=4, seal_and_maximum_level=1, minimum_level=2)
check('phase10_conditions_report_retains_149', conditions['original_targets'] == dict(count=149, kinds=expected_kinds, all_off_sell_1=True), conditions['original_targets'])
check('phase10_conditions_bounded_run_passed', conditions['test_result']['passed']
      and conditions['test_result']['tests_run'] == 20 and conditions['test_result']['failures'] == conditions['test_result']['errors'] == 0, conditions['test_result'])
check('phase10_conditions_added_no_authority_or_products', conditions['new_qualification_source'] is False
      and conditions['newly_supported_products'] == [], dict(new_authority=conditions['new_qualification_source'], newly_supported=conditions['newly_supported_products']))
check('phase10_conditions_tested_parser_is_current', hashlib.sha256(read('mall_purchase_conditions.py')).hexdigest()
      == conditions['input_hashes_after']['mall_purchase_conditions.py'], conditions['input_hashes_after']['mall_purchase_conditions.py'])

legacy_source = matrix['verification_source']
legacy_joint = document(legacy_source['path'].replace('\\', '/'))
check('legacy_matrix_source_identity', hashlib.sha256(read(legacy_source['path'].replace('\\', '/'))).hexdigest()
      == legacy_source['sha256'] and legacy_joint['tests'] == legacy_source['joint_tests'] == 235, legacy_source)
new_support = sorted(set(supported) - set(start['initial_supported_products']))
check('scope_delta_new_supported_zero', new_support == [], new_support)
check('scope_delta_pending_zero', start['initial_implementation_pending'] - len(pending) == 0, 0)
check('scope_delta_qualification_zero', start['initial_missing_qualification'] - missing == 0, 0)
check('interrupted_joint_not_passed', interrupted['interrupted'] is True
      and interrupted['complete'] is False and interrupted['terminal_exit_code'] != 0, interrupted)

repairs = [
    ('VIP观察失效撤销', 'static/mall/phase10_vip_observer_20261127.md'),
    ('礼包步步/极乐花回执同步', 'static/mall/phase10_gifts_20261127_report.md'),
    ('奇珍累计领取重放核验', 'static/mall/phase10_qizhen_20261127_report.md'),
    ('绘板分解提交后异常边界', 'static/mall/phase10_gift_review_hair_20261127.md'),
    ('家园时间入锁', 'static/mall/phase10_house_20261127_handoff.md'),
    ('转职回转选丹', 'static/mall/phase10_career_transfer_20261127.md'),
    ('条件解析ASCII空白', 'static/mall/phase10_conditions_20261127.md'),
]
repair_scope = []
for name, path in repairs:
    read(path)
    repair_scope.append(dict(repair=name, evidence=path, consumer_support_delta=0, qualification_source_delta=0,
                             verification='reported_bounded_result_only_not_reexecuted_by_reviewer'))
read('static/mall/phase10_transfer_review_qizhen_20261127.md')
read('static/mall/phase10_dual_20261127_report.md')
read('static/mall/phase10_yanxin_20261127.md')
wallet_log_path = 'static/mall/phase10_qizhen_20261127_walletfix_parent.after.log'
wallet_log = read(wallet_log_path).decode('utf-8-sig')
wallet_run, = re.findall(r'Ran (\d+) tests in ([0-9.]+)s', wallet_log)
check('wallet_followup_log_reports_four_passes_only', int(wallet_run[0]) == 4
      and wallet_log.rstrip().endswith('OK'), dict(log=wallet_log_path, tests=int(wallet_run[0]),
      seconds=float(wallet_run[1]), executed_by_reviewer=False))
repair_scope.append(dict(repair='奇珍journal恢复后当前钱包回包', state='bounded_followup_log_reports_4_passes_final_joint_not_claimed',
    evidence=wallet_log_path, consumer_support_delta=0, qualification_source_delta=0,
    consumer='已有累计奖励领取的显示恢复，不是随机draw或新购券用途'))

verifier_path = 'verify_mall_purchase_repair_20261126.py'
verifier_lines = read(verifier_path).decode('utf-8-sig').splitlines()
field_lines = [dict(line=i, text=line.strip()) for i, line in enumerate(verifier_lines, 1)
               if 'gender_enabled =' in line or 'gender_products_newly_enabled=' in line]
runner_tree = ast.parse(read(NINE + 'phase10_joint_runner.py'))
module_names = literal(runner_tree, 'MODULES')
module_counts = {}
for name in module_names:
    tree = ast.parse(read(name.replace('.', '/') + '.py'))
    module_counts[name] = sum(1 for cls in tree.body if isinstance(cls, ast.ClassDef)
        for method in cls.body if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef))
        and method.name.startswith('test_'))

findings = [
    dict(id='legacy_matrix_not_a_phase10_result', severity='scope_note', evidence=legacy_source,
         conclusion='现存remaining_consumer_matrix源为235项历史联合；只作范围基线，不当作本轮冻结源码验收。'),
    dict(id='gender_newly_enabled_field_is_cumulative', severity='reporting_ambiguity',
         evidence=dict(path=verifier_path, lines=field_lines),
         conclusion='字段取当前支持集合与2796/2797的交集，并非与phase10起点求差；本轮增量必须另算为0。'),
    dict(id='do_not_count_repair_sites_as_products', severity='scope_note',
         conclusion='7处生产修复及追加钱包同步共8处缺陷修复，不对应147资格或16消费者的完成数量。'),
    dict(id='interrupted_327_not_an_acceptance', severity='scope_note',
         conclusion='首次联合中止且complete=false，不能累计为327项通过。钱包补测后的计划数量也必须以最终实际输出为准。'),
]
final_path = 'static/mall/purchase_repair_nine_agents_20261127.phase10.json'
final = None
if (ROOT / final_path).exists():
    final = document(final_path)
    check('available_phase10_final_keeps_scope', final['consumer_conditionally_supported'] == expected_supported
          and final['consumer_implementation_pending'] == 16 and final['script_current_reasons'] == expected_script_reasons,
          {k: final[k] for k in ('tests', 'consumer_conditionally_supported', 'consumer_implementation_pending', 'script_current_reasons')})

drift = [name for name, raw in inputs.items() if (ROOT / name).read_bytes() != raw]
report = dict(schema='phase10-yanxin-readonly-scope-review-v1', reviewed_at=datetime.now().astimezone().isoformat(),
    mode='static_read_only_review_no_production_import_no_suite_execution',
    scope_counts=dict(original_scripted=149, missing_qualification=147, original_consumers=20,
        conditionally_supported=supported, implementation_pending=len(pending),
        newly_supported_in_phase10=new_support, qualification_reduction=0, pending_reduction=0),
    checks=checks, failed_checks=[r for r in checks if not r['passed']],
    repair_scope=repair_scope, findings=findings, pending_reasons=reasons, pending_product_ids=pending_ids,
    historical_matrix_verification_source=legacy_source, current_module_ast_method_counts=module_counts,
    current_module_ast_method_total=sum(module_counts.values()),
    module_counts_are_not_executed_tests=True, phase10_final_report_present=final is not None,
    interrupted_joint_evidence=interrupted, review_input_drift=drift,
    inputs=[dict(path=name, sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw)) for name, raw in inputs.items()],
    limits=dict(production_changed=False, full_directory_audit_run=False, tests_run_by_reviewer=0,
        formal_save_files_read=False, historical_282_reused_as_current=False, live_game_used=False,
        sessions_created=0, sessions_closed=0),
    command='E:/Python315/python.exe -B -X utf8 static/mall/' + PREFIX + '.py')
output = HERE / (PREFIX + '.json')
output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
text = f'''# Phase10 衍心独立范围预审

审查时点：{report['reviewed_at']}。仅解析报告、JSON和源码AST；没有导入生产模块，没有执行交易测试、全目录审计或联合测试。

## 结论

- 原149条：142原VIP＋4上赛季四盟＋1封印＝147缺真实资格；另2条纯等级条件已识别但仍下架。当前原目录149条均off_sell=1。
- 原20条：2796/2797/3500/3501为已有条件支持，16条pending。本轮新增支持商品0、资格缺口减少0、pending减少0。
- 7处既有生产修复及追加奇珍钱包同步属于缺陷修复处数，不是新增8个可用商品，也不能从147或16直接相减。各处证据见JSON的repair_scope。
- 本次只读结构核对{len(checks)}项，失败{len(report['failed_checks'])}项；这不是新增unittest通过数。读取期间变化文件：{json.dumps(drift, ensure_ascii=False)}。

## 必须保留的来源边界

1. remaining_consumer_matrix.json仍引用235项历史联合，SHA与引用源对应；本轮只用它核对20/4/16及产品ID集合，不作为phase10当前源码验收。当前矩阵测试源码PENDING与矩阵逐条相符。
2. phase10条件报告实际20项有界通过，原149种类仍142/4/1/2；原目录SHA匹配Store255。该报告明确new_qualification_source=false、newly_supported_products=[]。本审查没有重新调用evaluate或quote。
3. 联合验证器gender_products_newly_enabled字段计算的是当前集合与2796/2797的交集，不是phase10增量；本轮应使用最终consumer_conditionally_supported与起点集合求差，结果应为空。该字段不能再次把历史照性两商品算为新增。本审查未修改共享验证器。
4. 首次327项联合已中止，complete=false、退出非0；不能称327项通过。当前8模块AST方法数{sum(module_counts.values())}只作计划核对，不是实际执行数量。
5. phase10最终联合报告在本次快照中{'已存在，已另核对其范围字段；本审查未重跑' if final is not None else '尚不存在，本报告属于预审，不宣称最终联合通过'}。已读取钱包补修后的父专项日志：4项记录为OK、488.732秒；这是既有日志核对，本审查未重跑，不扩为联合验收或新增商品支持。
6. phase9历史282与正式档历史一致性不沿用。正式档本审查未读取；只读记录中的12份预先源码漂移及1档预先变化不被抹除。

## 16条pending分组

''' + '\n'.join(f'- {reason}：{count}条。' for reason, count in sorted(reasons.items())) + f'''

## 产物及命令

命令：`{report['command']}`。实际读取输入、SHA、逐条核对、7＋1修复范围和字段定位均保存在同前缀JSON。新增仅{PREFIX}.py/.json/.md；未改生产、旧矩阵、共享PROGRESS或其他报告。当前9会话未新建或关闭。
'''
(HERE / (PREFIX + '.md')).write_text(text, encoding='utf-8')
print(json.dumps(dict(checks=len(checks), failed=len(report['failed_checks']), input_drift=drift,
    scope=report['scope_counts'], final_report_present=final is not None,
    current_ast_methods=sum(module_counts.values()), output=str(output)), ensure_ascii=False))
raise SystemExit(0 if not report['failed_checks'] else 1)
