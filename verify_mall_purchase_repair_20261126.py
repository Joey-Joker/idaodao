"""复核原149条脚本与20条用途缺口；验证只写临时角色档。"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'static'))
import native_inventory_store as inventory
from native_mall_catalog import CatalogError, MallCatalog
from native_purchase_store import VERSION
import test_mall_script_checkout_20261126 as scripts
import test_native_mall as mall_tests
import test_mall_sale_time as sale_tests
import test_qizhen_milestone_consumer_20261126 as qizhen_tests
import test_three_pending_gift_evidence as gift_evidence
import verify_mall_purchase_conditions_20261126 as condition_tests
import test_ship_paint_supported_operation_20261127 as paint_tests
import test_mall_ship_paint_checkout_20261127 as paint_checkout_tests
import test_mall_remaining_consumers_20261127 as consumer_matrix_tests
from static.mall import test_gender_change_success_20261127 as gender_tests
from static.mall import test_gender_change_input_guards_20261127 as gender_guard_tests
from static.mall import test_gender_item_cooldown_20261127 as gender_cd_tests
from static.mall import test_gender_common_cd_contract_20261127 as gender_cd_evidence
from static.mall import test_gender_change_commit_boundary_20261127 as gender_commit_tests
from static.mall import test_mall_gender_change_checkout_20261127 as gender_checkout_tests
from static.mall import test_role_face_reset as face_compatibility_tests
from static.mall import test_gender_session_rules_20261127 as gender_session_tests
from static.mall import test_mall_gender_change_supported_session_20261127 as gender_supported_tests
from static.mall import test_mall_gender_change_deferred_scheduler_20261127 as gender_scheduler_tests
from static.learning import test_terrain_disguise_bridge_20261127 as disguise_bridge_tests
from static.learning import test_status_disguise_reader_20261127 as disguise_reader_tests
from static.mall import test_mall_vip_source_checkout_phase9_20261127 as vip_checkout_tests
from static.mall import test_vip_terrain_boundary_phase9_20261127 as vip_boundary_tests
from static.learning import test_status_vip_observer_20261127 as vip_observer_tests
from static.mall import career_shared_delta_review_phase7_20261127 as child_delta_tests
import test_npc_terrain as terrain_tests
import test_npc_terrain_history as terrain_history_tests
import test_native_terrain_session as terrain_session_tests
import test_native_terrain_routes as terrain_route_tests
from static.test_career_session_integration import CareerSessionTests


def main(destination=None, *, child_source_sha256='c558dad0f444546a24d0d261deaf5514edec1c56e8944e1695856748acb8e6f0',
         additional_modules=(), additional_sources=()):
    names = ['native_mall.py', 'native_mall_catalog.py', 'mall_purchase_conditions.py',
             'native_purchase_store.py', 'static/mall/catalog.json',
             'native_item_lifetime.py', 'native_fitting_lottery.py',
             'native_ship_refit.py', 'native_ship_parts.py', 'native_ship_owner.py',
             'native_role_face.py', 'native_role_store.py', 'native_item_cooldowns.py', 'career_session.py',
             'native_inventory_store.py', 'native_growth_profile.py',
             'gender_session_rules.py', 'npc_terrain.py', 'native_social.py',
             'native_raid_team.py', 'native_solo_team.py', 'native_career_public_combat.py',
             'native_dungeon_units.py', 'native_gameplay.py', 'career_profiles.py',
             'native_entry_skills.py', 'fashion_youyu_cast.py',
             'native_local_server.py', 'native_terrain_routes.py',
             'native_fashion_summons.py', 'native_starlight_summons.py', 'native_fashion_spatial_cast.py',
             'static/npc/terrain_bridge.js', 'static/learning/status_disguise_reader.js',
             'static/learning/status_water_reader.js', 'static/learning/status_battle_reader.js',
             'static/learning/status_vip_observer_20261127.js',
             'static/learning/test_status_vip_observer_20261127.py',
             'static/learning/test_status_vip_observer_20261127.js',
             'static/learning/youyu_follow_mode_reader.js',
             'static/world_mobs/world_mob_name_bridge.js',
             'child_combined_combat.py', 'native_children.py', 'fashion_child_delivery.py',
             'static/mall/career_shared_delta_review_phase7_20261127.py',
             'backups/official_five_20261126/child_combined/round2/career_session.py',
             '../protect/out/client_text_nr2.bin', '../protect/out/client_text_nr2.map.json',
             '../mall_purchase_repair_five_agents_20261126/phase9_joint_runner_20261127.py',
             'static/mall/test_mall_vip_source_checkout_phase9_20261127.py',
             'static/mall/test_vip_terrain_boundary_phase9_20261127.py',
             'static/mall/test_vip_endpoint_proof_phase9_20261127.js',
             'static/npc/test_terrain_vip_sampling_phase9_20261127.js',
             'static/mall/item_lifetimes.json',
             'static/mall/original_ship_hulls_20261121.json',
             'static/mall/original_ship_part_items_20261121.json',
             'static/mall/ship_sail_refit_original_contract_20261121.json',
             'static/mall/qizhen_token_original_draw_20261119.json',
             'static/test_mall_script_checkout_20261126.py', 'static/test_native_mall.py',
             'static/test_mall_sale_time.py', 'static/test_qizhen_milestone_consumer_20261126.py',
             'static/test_three_pending_gift_evidence.py', 'verify_mall_purchase_conditions_20261126.py',
             'static/test_ship_paint_supported_operation_20261127.py',
             'static/test_mall_ship_paint_checkout_20261127.py',
             'static/test_mall_remaining_consumers_20261127.py',
             'static/mall/test_gender_change_success_20261127.py',
             'static/mall/test_gender_change_input_guards_20261127.py',
             'static/mall/test_gender_item_cooldown_20261127.py',
             'static/mall/test_gender_common_cd_contract_20261127.py',
             'static/mall/test_gender_change_commit_boundary_20261127.py',
             'static/mall/test_mall_gender_change_checkout_20261127.py',
             'static/mall/test_role_face_reset.py', 'static/test_career_session_integration.py',
             'static/mall/test_gender_session_rules_20261127.py',
             'static/mall/test_mall_gender_change_supported_session_20261127.py',
             'static/mall/test_mall_gender_change_deferred_scheduler_20261127.py',
             'static/learning/test_terrain_disguise_bridge_20261127.py',
             'static/learning/test_status_disguise_reader_20261127.py',
             'static/learning/test_status_disguise_reader_20261127.js',
             'static/learning/test_status_water_reader.js', 'static/learning/test_status_battle_reader.js',
             'static/npc/test_terrain_disguise_sampling_20261127.js',
             'static/movement/test_terrain_history.js', 'static/movement/test_terrain_fresh_origin_candidate.js',
             'static/test_npc_terrain.py', 'static/test_npc_terrain_history.py',
             'static/test_native_terrain_session.py', 'static/test_native_terrain_routes.py',
             'static/mall/gender_change_commit_evidence_20261127.json',
             'static/mall/gender_common_cd_contract_20261127.json',
             'static/mall/gender_disguise_guard_expansion_20261127.json',
             'static/mall/gender_disguise_guard_owner_20261127.json',
             'verify_mall_purchase_repair_20261126.py']
    names.extend(additional_sources)
    names.extend(Path(module.__file__).resolve().relative_to(ROOT).as_posix() for module in additional_modules)
    sources = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}
    saves = [ROOT / name for name in ('offline_roles.json', 'offline_inventory.json',
             'offline_inventory.mall.json', 'offline_inventory.migration.json') if (ROOT / name).exists()]
    saves.extend(ROOT.glob('role_inventory_*.mall.json'))
    before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in saves}
    writes = set()
    temporary = Path(tempfile.gettempdir()).resolve()
    replace = inventory.atomic_replace

    def temporary_only(source, target):
        path = Path(target).resolve()
        if not path.is_relative_to(temporary):
            raise AssertionError(f'验证禁止写入真实角色档：{path}')
        writes.add(str(path))
        return replace(source, target)

    modules = (scripts, mall_tests, sale_tests, qizhen_tests, gift_evidence, condition_tests,
               paint_tests, paint_checkout_tests, consumer_matrix_tests, gender_tests, gender_guard_tests,
               gender_cd_tests, gender_cd_evidence, gender_commit_tests, gender_checkout_tests, face_compatibility_tests,
               gender_session_tests, gender_supported_tests, gender_scheduler_tests, disguise_bridge_tests, disguise_reader_tests,
               terrain_tests, terrain_history_tests, terrain_session_tests, terrain_route_tests,
               vip_checkout_tests, vip_boundary_tests, vip_observer_tests) + tuple(additional_modules)
    suites = [unittest.defaultTestLoader.loadTestsFromModule(module) for module in modules]
    test_counts = {module.__name__: suite.countTestCases() for module, suite in zip(modules, suites)}
    suites.append(unittest.TestSuite([CareerSessionTests(
        'test_gender_change_unavailable_preserves_the_role_and_paid_orders')]))
    test_counts['gender_target_and_paid_receipt_compatibility'] = 1
    child_suite = unittest.defaultTestLoader.loadTestsFromTestCase(child_delta_tests.ChildGenderDeltaTests)
    test_counts['child_gender_interaction'] = child_suite.countTestCases()
    suites.append(child_suite)
    suite = unittest.TestSuite(suites)
    with patch.object(inventory, 'atomic_replace', side_effect=temporary_only), patch.object(
            child_delta_tests, 'CURRENT',
            child_source_sha256):
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    node = shutil.which('node')
    if node is None:
        raise RuntimeError('node is required for native status bridge verification')
    node_checks = [dict(path='static/learning/test_status_vip_observer_20261127.js',
        exit_code=0, covered_by='static.learning.test_status_vip_observer_20261127',
        result=vip_observer_tests.VipObserverTests.node)]
    for name in ('static/npc/test_terrain_disguise_sampling_20261127.js',
                 'static/learning/test_status_battle_reader.js', 'static/learning/test_status_water_reader.js',
                 'static/movement/test_terrain_history.js', 'static/movement/test_terrain_fresh_origin_candidate.js'):
        check = subprocess.run([node, str(ROOT / name)], cwd=ROOT, text=True,
                               capture_output=True, timeout=20, check=True)
        node_checks.append(dict(path=name, exit_code=check.returncode, stdout=check.stdout.strip()))
    from native_local_server import connect_hook
    connection_hook = connect_hook(61234)
    name = 'static/mall/test_vip_endpoint_proof_phase9_20261127.js'
    check = subprocess.run([node, str(ROOT / name)], cwd=ROOT, input=connection_hook.encode('utf-8'),
                           capture_output=True, timeout=20, check=True)
    node_checks.append(dict(path=name, exit_code=check.returncode, stdout=check.stdout.decode('utf-8').strip(),
                           input_sha256=hashlib.sha256(connection_hook.encode('utf-8')).hexdigest()))
    from npc_terrain import build_hook
    hook = build_hook()
    name = 'static/npc/test_terrain_vip_sampling_phase9_20261127.js'
    check = subprocess.run([node, str(ROOT / name)], cwd=ROOT, input=hook.encode('utf-8'),
                           capture_output=True, timeout=20, check=True)
    node_checks.append(dict(path=name, exit_code=check.returncode, stdout=check.stdout.decode('utf-8').strip(),
                           input_sha256=hashlib.sha256(hook.encode('utf-8')).hexdigest()))
    check = subprocess.run([node, '--check', '-'], input=hook.encode('utf-8'),
                           capture_output=True, timeout=20, check=True)
    node_checks.append(dict(path='npc_terrain.build_hook()', exit_code=check.returncode,
                           sha256=hashlib.sha256(hook.encode('utf-8')).hexdigest()))
    catalog = MallCatalog()
    baseline_path = ROOT / 'static/mall/purchase_audit_six_agents_store255_final_20261126.json'
    baseline = json.loads(baseline_path.read_bytes())
    assert sources['static/mall/catalog.json'] == baseline['source_hashes'][str(Path('static/mall/catalog.json'))], \
        '原商品目录与Store255基线不同'
    targets = [row for row in baseline['product_details'] if row.get('reason') not in
               (None, 'sale_ended', 'off_sell')]
    assert len(targets) == 169
    current = []
    for row in targets:
        reason = None
        try:
            catalog.quote(dict(commodity_id=row['id'], count=1, price=row['unit_price'],
                               price_type=row['currency']), level=200, role_model='00000001',
                          completed_achievements={}, rally_available=True)
        except CatalogError as error:
            reason = str(error)
        current.append(dict(id=row['id'], name=row['name'], baseline_reason=row['reason'],
                            current_reason=reason, quote_supported=reason is None,
                            original_off_sell=catalog.products[row['id']]['off_sell']))
    scripted = [row for row in current if row['baseline_reason'] == 'scripted_or_unknown_condition']
    consumers = [row for row in current if row['baseline_reason'] != 'scripted_or_unknown_condition']
    capability = consumer_matrix_tests.capability_report()
    assert {row['id'] for row in consumers} == {row['product_id'] for row in capability['matrix']}
    gender_enabled = sorted(set(capability['conditionally_supported']) & {2796, 2797})
    unchanged = all(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == value
                    for name, value in sources.items())
    assert unchanged, '验证期间被测源码发生变化，请在集成稳定后重新验证'
    saves_stable = all(hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest
                       for name, digest in before.items())
    assert saves_stable, '真实角色档发生变化'
    document = dict(schema='mall-purchase-repair-five-agents-v1', store_version=VERSION,
        tests=result.testsRun, test_module_counts=test_counts,
        baseline_sha256=hashlib.sha256(baseline_path.read_bytes()).hexdigest(),
        scripted_records=len(scripted), script_current_reasons=dict(Counter(row['current_reason'] for row in scripted)),
        consumer_records=len(consumers), consumer_current_reasons=dict(Counter(row['current_reason'] for row in consumers)),
        consumer_conditionally_supported=capability['conditionally_supported'],
        consumer_implementation_pending=capability['implementation_pending'],
        consumer_capability_matrix=capability,
        paint_supported_scope='自有船帆栏位已解锁、有合格船帆及尚未解锁的付费配色；原20条的默认审计夹具无此资产，因此两条仍以缺目标拒绝。',
        gender_component_scope='原cost/type2冷却与双档事务接入真实会话；类别1完整RID登记的只读易容reader接入TerrainBridge；组队、佳人、战斗、易容、门派及闲置任务重验后才允许购买与0x6DC5使用。',
        gender_session_integrated=gender_enabled == [2796, 2797], gender_products_newly_enabled=gender_enabled,
        gender_session_scope=dict(careers=sorted(gender_session_tests.SUPPORTED_CAREERS),
            idle_session_only=True, native_status_source='explicit_external_boundary_fixture_not_live_capture',
            real_scene_load_handler=True, live_native_memory_sampling_verified=False),
        native_status_node_checks=node_checks,
        vip_source_scope=dict(connected_observer=True, live_native_memory_sampling_verified=False,
            source='same confirmed primary endpoint, complete RID, observed VIP36 copy and primary clock calibration',
            simulated_boundary_tests=True, provider_per_new_order=True, paid_replay_revalidates=False,
            newly_enabled_products=[], original_delisted_products=149),
        disguise_reader_cases=disguise_reader_tests.StatusDisguiseReaderTests.node['cases'],
        original_catalog_unchanged=True, real_role_saves_unchanged=saves_stable,
        real_role_save_hashes=before,
        source_hashes=sources, inventory_write_scope=dict(enforced_system_temp=True, destinations=sorted(writes)),
        game_window_verified=False,
        qizhen_fixture_scope='累计领取测试使用临时档已有累计次数夹具，未运行或放行奇珍随机抽取。',
        interpretation='具体状态缺失、下架和未解析分别计数；拒绝原因改变不等于功能完成。部分事务用例仅在内存夹具解除下架以验证六条四盟商品；磁盘原目录不改，保留原有效期。',
        target_details=current)
    destination = Path(destination) if destination is not None else ROOT / 'static/mall/purchase_repair_five_agents_20261126.json'
    destination.write_text(json.dumps(document, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: document[key] for key in ('tests', 'script_current_reasons',
        'consumer_current_reasons', 'real_role_saves_unchanged')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
