"""商城派生奖励的真实兑换、使用与消费验证；最终库存写入只限系统临时目录。"""
from pathlib import Path
from unittest.mock import patch
import hashlib,json,sys,tempfile,unittest

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'static'))
import native_inventory_store as io
import test_consumer_reward_roots as tests
from native_purchase_store import VERSION


if __name__=='__main__':
    names=['verify_mall_consumer_rewards.py','gift_reward_roots.py','gift_simple_rules.py','gift_gender_rules.py',
        'gift_equipment_rules.py','gift_weighted_rules.py','gift_cached_random_rules.py','gift_catalog.py','mall_promotions.py',
        'native_gifts.py','native_market.py','market_protocol.py','npc_protocol.py','identity_supply_catalog.py','identity_tools.py',
        'native_cultivation.py','cultivation_adapters.py','jingmai_catalog.py','jingmai_protocol.py',
        'native_purchase_store.py','native_inventory_store.py','native_mall.py','native_mall_catalog.py','native_items.py','money_protocol.py',
        'static/test_consumer_reward_roots.py','static/test_simple_gift_rewards.py','static/test_native_mall.py',
        'static/gifts/consumer_reward_roots_20261112.json','static/gifts/before_consumer_reward_roots_20261112.json',
        'static/gifts/item_gift_rows.json','static/mall/catalog.json','static/mall/item_catalog.json',
        'static/mall/original_resource_audit_20261111.json','static/market/market_catalog.json',
        'static/mall/commodity_promotions_20261112.json','static/mall/market_material_verification_20261112.json',
        'static/mall/craft_material_verification_20261112.json','static/items/reported_discard_input_20261111.json',
        'static/jingmai/resource_tables.json',
        'static/welfare/5295b5be7fc2414b8e0291d9bfba2493_tabs_growth_resources.json',
        'static/mall/general_item_resources_20261112/all_item_policies_39654.json',
        'static/mall/general_item_resources_20261112/all_item_policy_recovery_verification.json']
    hashes={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest()for n in names}
    original=io.atomic_replace;targets=set()
    def guard(source,target):
        p=Path(target).resolve()
        if not p.is_relative_to(Path(tempfile.gettempdir()).resolve()):
            raise AssertionError('Non-temporary consumer reward inventory target: '+str(p))
        targets.add(str(p));return original(source,target)
    with patch.object(io,'atomic_replace',side_effect=guard):
        result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(tests))
    if not result.wasSuccessful():raise SystemExit(1)
    assert all(hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==h for n,h in hashes.items())
    report=dict(schema='mall-consumer-reward-transaction-verification-v1',store_version=VERSION,tests=result.testsRun,
        source_hashes=hashes,fixture_only=True,real_role_written=False,game_window_verified=False,
        base_mall_roots=2031,derived_verified_roots=43,combined_roots=2074,added_rules=[18010500,18023000],
        purchase=dict(product=10653,effective_price=20800,currency='bound_points',gift=2491281,exchange_ticket=3000383,tickets=50),
        exchange=dict(shop=4278,silver_shelf=16164,xiuwei_shelf=16165,ticket_cost_each=2),
        consumers=dict(bound_silver=dict(shop=4190,shelf=10253,amount=10000),xiuwei=dict(request='0x458c',channel=3,position=0,cost=1)),
        verified=['43个已验证兑换/制作/钥匙宝箱产物纳入规则遍历，仅新增两条规则，原规则逐一哈希不变',
            '20800绑定点券购买惠心礼→开得50周享券→真实4278货架兑换两种道具→批量使用→余额可实际消费',
            '500金碎银原5000000单位及300万修为、批量1/3/999或500、来源flags0/1、原额度边界/200ms冷却',
            '原货币与修为同步、冷重登后余额及进度保持、重复请求返回消费后的当前余额',
            '满背包货币使用、完整104格存档副本其他进度保持、超额/过量/磁盘失败完整回滚'],
        inventory_write_scope=dict(enforced_system_temp=True,checked_argument='atomic_replace(source,target): target',destinations=sorted(targets)))
    (ROOT/'static/mall/consumer_reward_verification_20261112.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(tests=result.testsRun,store_version=VERSION,final_destinations=len(targets))))
