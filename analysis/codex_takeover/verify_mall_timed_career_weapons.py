"""30天双武器外装礼包验证；库存最终写入位置严格限制为系统临时目录。"""
from pathlib import Path
from unittest.mock import patch
import hashlib,json,sys,tempfile,unittest

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'static'))
import native_inventory_store as io
import test_timed_career_weapon_gifts as timed
import test_legacy_timed_appearances as legacy
import test_native_gifts as gifts
from native_purchase_store import VERSION
from native_force_entities import ENTITY_TASKS,DECORATION_TASKS
from force_ordinary_state import catalog as force_catalog


if __name__=='__main__':
    # 冻结本轮已匹配的任务/机关配置，避免共享目录在长测试中更新一半。
    assert (ENTITY_TASKS.keys()|DECORATION_TASKS.keys())<=force_catalog()['tasks'].keys()
    context_names=['native_force_entities.py','static/calendar/resources_force_ordinary_catalog.json','career_session.py']
    context_before={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest()for n in context_names}
    names=['verify_mall_timed_career_weapons.py','serialized_appearance_catalog.py','native_equipment_catalog.py',
        'native_equipment.py','equipment_attributes.py','native_cultivation.py','cultivation_state.py',
        'native_growth_profile.py','native_purchase_store.py','native_inventory_store.py','native_mall.py','native_mall_catalog.py',
        'native_gifts.py','gift_catalog.py','gift_career_rules.py','native_items.py','native_item_lifetime.py',
        'role_fashion_projection.py','role_appearance_protocol.py','equipment_protocol.py','native_equipment_effects.py',
        'static/gifts/build_timed_career_gifts_20261112.py','static/gifts/timed_career_gift_catalog_20261112.json',
        'static/gifts/career_gift_catalog.json','static/gifts/item_gift_rows.json','static/mall/item_catalog.json',
        'static/mall/catalog.json','static/mall/item_lifetimes.json','static/mall/original_resource_audit_20261111.json',
        'static/equipment/legacy_timed_appearances.json','static/equipment/catalog.json',
        'static/test_timed_career_weapon_gifts.py','static/test_legacy_timed_appearances.py','static/test_native_gifts.py']
    folder=ROOT/'static/equipment/timed_weapon_resources_20261112'
    names.extend(str(p.relative_to(ROOT))for p in(folder/'timed_weapon_56_decoded.json',folder/'equipment_decoding_verification.json',
        folder/'equipment_crypto_progress.json',folder/'item233_candidate_fields.json',folder/'decode_equipment_table.py',
        folder/'equipment_static_recovery_provenance.json',folder/'item233_native_schema.json'))
    hashes={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in names}
    original=io.atomic_replace;targets=set()
    def guard(source,target):
        destination=Path(target).resolve()
        if not destination.is_relative_to(Path(tempfile.gettempdir()).resolve()):
            raise AssertionError('Non-temporary timed weapon inventory target: '+str(destination))
        targets.add(str(destination));return original(source,target)
    # Exercise session dispatch before the large standalone equipment matrix.
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromModule(m)for m in(gifts,timed,legacy))
    with patch.object(io,'atomic_replace',side_effect=guard):
        result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise SystemExit(1)
    assert all(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==h for name,h in hashes.items())
    report=dict(schema='mall-timed-career-weapon-transaction-verification-v1',store_version=VERSION,
        tests=result.testsRun,fixture_only=True,real_role_written=False,game_window_verified=False,
        source_hashes=hashes,entry_context_source_hashes=context_before,
        entry_context_drift={n:dict(tested=h,current=hashlib.sha256((ROOT/n).read_bytes()).hexdigest())for n,h in context_before.items()
            if hashlib.sha256((ROOT/n).read_bytes()).hexdigest()!=h},
        gifts=[2490515,2490851],products=[4156,4158,6779,6781],unit_price=19800,
        careers=14,weapon_templates=56,full_new_branch_cases=112,duration=2592000,original_positions=[23,24],
        verified=['完整原18,585装备表233字段解码到EOF，与9,421旧装备1,601,570标量逐字节一致',
            '两款原14门派全部分支、来源绑定0/1、PVE/PVP两页，主副武器原顺序/部位/模型保留',
            '四款真实点券/绑定点券购买→开盒→穿戴，绑定与30天USE首次穿戴启动、卸下跨页重穿不重置',
            '外观模板进入原Avatar投影、普通战斗属性不变、未创建衣柜ID、冷重载与开盒/穿戴重放',
            '原性别/门派/部位门槛、容量/落盘失败原子回滚、原冷却与到期清除',
            '旧174物理外装原356穿戴位置/页场景及所有原固定/门派礼包回归'],
        inventory_write_scope=dict(enforced_system_temp=True,checked_argument='atomic_replace(source,target): target',destinations=sorted(targets)))
    (ROOT/'static/mall/timed_career_weapon_verification_20261112.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(tests=result.testsRun,store_version=VERSION,final_destinations=len(targets))))
