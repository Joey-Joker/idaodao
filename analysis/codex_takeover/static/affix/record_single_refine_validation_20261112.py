"""记录本轮已运行的临时档验证与来源；不操作真实角色。"""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import ast, hashlib, json, py_compile, re, sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from affix_catalog import resources
from native_purchase_store import VERSION
import offline_prototype as owned


def sha(path):
    return hashlib.sha256((ROOT/path).read_bytes()).hexdigest()


logs = [f'static/affix/affix_single_refine_{part}_20261112.log' for part in (
    'fast', '2150', 'prior_regression', 'integration', 'inventory_regression',
    'query_target', 'late_retry', '132_profiles', 'current_route')]
methods = set()
for path in logs:
    text = (ROOT/path).read_text(encoding='utf-8-sig')
    assert text.rstrip().endswith('OK'), path
    methods.update(re.findall(r'^test_\S+ \(([^)]+)\) \.\.\. ok$', text, re.M))
declared = {node.name for node in ast.walk(ast.parse((ROOT/'static/test_affix_refine.py').read_text(encoding='utf-8')))
            if isinstance(node, ast.FunctionDef) and node.name.startswith('test_')}
assert len(declared) == 16 and len(methods) == 122, (len(declared), len(methods))
assert declared <= {name.rsplit('.', 1)[1] for name in methods}
route = json.loads((ROOT/'static/affix/affix_single_refine_current_route_20261112.json').read_bytes())
assert route['passed'] and route['stable'] and route['before'] == route['after']
assert all(sha(path) == digest for path, digest in route['after'].items()), 'Shared source changed after route validation'
audit_path = 'static/mall/usage_audit_20261111.json'
audit = json.loads((ROOT/audit_path).read_bytes())
assert not audit['failures'] and audit['character_hashes_stable']
assert all(sha(path) == digest for path, digest in audit['source_hashes'].items()), 'Source changed after usage audit'
sources = set(route['after']) | {
    'affix_catalog.py', 'affix_card_item.py', 'audit_mall_all.py',
    'native_inventory_store.py', 'native_inventory_transfer.py', 'native_bag_sort.py', 'native_inventory_discard.py',
    'static/test_affix_refine.py', 'static/test_affix_upgrade.py', 'static/test_affix_assembly.py',
    'static/test_affix_card_item.py', 'static/test_pet_cage_inventory.py',
    'static/affix/record_single_refine_validation_20261112.py', audit_path,
    'static/affix/refine_original_rule_text_proof_20261112.json',
    'static/affix/refine_repeated_query_native_20261112.txt',
    'static/affix/refine_repeated_result_codec_native_20261112.txt',
    'static/affix/affix_refine_complete_resources_20261112.json',
    'static/affix/affix_single_refine_current_route_20261112.json',
    'static/mall/pending_gift_diagnostic_20261112.json',
}
for path in sources:
    if path.endswith('.py'):
        py_compile.compile(str(ROOT/path), doraise=True)
data = resources()
rules = {key: dict(attribute_id=row['iAffixAttrId'], quality_score=data['quality_scores'][int(key)],
                   required_quality=row['iCondQuality'], unit_cap=row['iCondMaxItemNum'],
                   slot_cap=row['upgradeCostItemSlotMaxCnt'], silver_cost=row['iCostMoney'], output=row['OutputItem'])
         for key, row in data['items'].items() if row['OutputItem']}
gated = [int(key) for key, row in rules.items() if row['required_quality'] > 200*row['unit_cap']]
assert len(rules) == 991 and len(gated) == 24
compiled = 'static/affix/affix_upgrade_expanded_compiled_rules_20261112.json'
(ROOT/compiled).write_text(json.dumps(dict(read_only=True, original_rule_count=len(rules),
    verified_quality_maximum=200, original_gate_unattainable_with_verified_materials=gated,
    material_scores={tid:data['quality_scores'][tid] for tid in data['material_ids']}, rules=rules),
    ensure_ascii=False, indent=2), encoding='utf-8')
sources.add(compiled)
sources.update(logs)
sources.update(audit['source_hashes'])
role_path = ROOT/'role_inventory_281475032260659.mall.json'
raw_role = role_path.read_bytes()
role = json.loads(raw_role)
latest = max(owned.RUNS.glob('*.json'), key=lambda p:p.stat().st_mtime)
runtime = owned.load_record(latest)
handle = owned.owned_handle(runtime['game'])
if handle:
    owned.close(handle)
report = dict(
    recorded_at=datetime.now(timezone(timedelta(hours=8))).isoformat(),
    status='单次词缀洗练、维持/替换及幸运值事务通过临时档验证；批量与全商城剩余用途继续',
    implementation=dict(schema=VERSION, full_card_rules=3166, ordinary_cards=2150,
        reachable_ordinary_cards=1412, upgrade_rules=991, upgrade_successes=967, original_gate_refusals=24,
        operations=['4342单次洗练', '4344维持/替换', '4346幸运值查询', '437B真实空批量缓存查询'],
        lifetime='一张使用绑定；堆叠源仅拆出使用的1张；满包、缺料或落盘失败不扣资源',
        replay='迟到旧洗练/确认不重放旧候选；旧装配/升级应答后恢复当前候选；所有重送不再次扣费',
        pending='候选随原GUID冷重载，移动后可确认，维持或替换只结束本次候选'),
    original_rules=dict(proof='static/affix/refine_original_rule_text_proof_20261112.json',
        confirmed=['31级开放；仅一号位12品以下', '低于7品铸神令，7品及以上高级铸神令，每次1个',
                   '9品及以下随机候选，10/11品未满时只累计幸运值',
                   '满额后下一次高1品；出高品时当即清零；原部位/角色/品级门槛保留'],
        boundaries=['抽取使用原配置相对权重；原服务端RNG和完整抽取函数未取得',
                    'iCost_tid使用本地实际已支付材料模板；未恢复原服务端该字段的生成函数',
                    '卸下返卡和货币先碎银后银两沿用既有离线规则，不宣称完整官方服务端行为']),
    tests=dict(distinct=122, single_refine=16, prior_affix=22, inventory_and_cultivation=84,
        logs=logs, methods=sorted(methods),
        covered=['2150张普通卡逐项保底→确认→冷重载', '132部位/品级组合正常抽取上下边界264次',
                 '全部991升级规则及原门槛拒绝', '原773卡绑定/未绑定装卸及2831属性来源',
                 '104格真实角色临时副本保留其他进度', '实际Coordinator移动→确认→装配及14门派初始化',
                 '磁盘失败、缺料、满包、重复/迟到请求、旧版本严格迁移'],
        latest_shared_route_stable=True, py_compile=True),
    audit=dict(report=audit_path, purchase_validation=audit['purchase_validation']['mode'],
        character_hashes_stable=True, note='本轮仅更新使用路径，购买数字保留历史完整实测，不冒充schema38重新购买'),
    real_role=dict(path=role_path.name, version=role['version'], bag_slots=role['bag_slots'],
        installed_bags=len(role['installed_bags']), sha256=hashlib.sha256(raw_role).hexdigest(), written_by_phase=False),
    runtime=dict(session=latest.stem, game_live=bool(handle), started=runtime['started'],
        restarted_by_phase=False, human_refine_acceptance=False,
        note='仅归属进程存活检查，不代表实际画面操作或已逐字节比对运行代码'),
    remaining=['批量洗练4377/4379与非空缓存', '83种复杂礼包', '324其他消费者、107效果、197装备、19受限养成等'],
    source_hashes={path:sha(path) for path in sorted(sources)})
destination = ROOT/'static/mall/affix_single_refine_repair_manifest_20261112.json'
destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
assert role_path.read_bytes() == raw_role
print(json.dumps(dict(manifest=str(destination.relative_to(ROOT)), distinct_tests=len(methods),
    schema=VERSION, upgrade_rules=len(rules), game_live=bool(handle), real_role_unchanged=True),ensure_ascii=False))
