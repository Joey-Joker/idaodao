"""当前源码下的货币补给礼包与商城等级条件验证，只准写系统临时档。"""
from pathlib import Path
from unittest.mock import patch
import hashlib
import ast
import json
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE/'static'))
import native_inventory_store as store_io
from native_purchase_store import VERSION


def mall_role_wiring():
    calls = []
    for node in ast.walk(ast.parse((HERE/'career_session.py').read_text(encoding='utf8'))):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ('Mall', 'attach_mall'):
            role = next(keyword.value for keyword in node.keywords if keyword.arg == 'role')
            assert isinstance(role, ast.Name) and role.id == 'role'
            calls.append(dict(constructor=node.func.id, role='role'))
    assert sorted(row['constructor'] for row in calls) == ['Mall', 'attach_mall']
    return sorted(calls, key=lambda row: row['constructor'])


if __name__ == '__main__':
    import test_currency_gift_rewards as currency_tests
    import test_song_money_gift as song_tests
    import test_simple_gift_rewards as simple_tests
    import test_native_mall as mall_tests
    import test_xiuwei_item_rewards as xiuwei_tests
    import test_qingmei_gift_rewards as qingmei_tests
    import test_timed_mall_gate as timed_tests
    import test_weighted_gift_rewards as weighted_tests
    import test_cached_random_gifts as cached_tests
    import test_dangjian_currency as dangjian_tests
    import test_dangjian_gongli as gongli_tests
    import test_native_market as market_tests
    names = ['verify_mall_currency_gifts.py', 'gift_simple_rules.py', 'gift_catalog.py', 'native_gifts.py',
             'native_mall.py', 'native_mall_catalog.py', 'mall_sale_time.py', 'mall_promotions.py', 'static/mall/commodity_promotions_20261112.json', 'static/mall/sale_windows_20261112.json', 'native_purchase_store.py',
             'native_inventory_store.py', 'native_items.py', 'money_protocol.py', 'mall_protocol.py',
             'mall_period_policy.py', 'gift_cooldowns.py', 'native_item_lifetime.py',
             'static/test_currency_gift_rewards.py', 'static/test_song_money_gift.py', 'static/test_dangjian_currency.py',
             'static/test_dangjian_gongli.py', 'gongli_achievements.py', 'achievement_protocol.py',
             'wardrobe_achievements.py', 'native_fashion.py',
             'static/test_native_market.py', 'native_market.py', 'static/market/market_catalog.json',
             'static/market/voucher_xinfa_exchange_20261118.json',
             'native_cultivation.py', 'xinfa_items.py', 'xinfa_protocol.py', 'static/xinfa/item_rows.json',
             'island_profit_state.py', 'weekly_calendar_state.py', 'native_attribute_units.py', 'career_profiles.py',
             'actor_detail_protocol.py', 'static/attr_level_rows.json', 'static/attr_definition_original.xml',
             'static/mall/song_money_profit_source_20261118.json', 'static/test_career_session_integration.py',
             'static/mall/dangjian_original_currency_and_shelves_20261118.json',
             'static/mall/dangjian_gongli_achievement_source_20261118.json',
             'static/test_simple_gift_rewards.py', 'static/test_native_mall.py',
             'static/test_xiuwei_item_rewards.py', 'static/test_qingmei_gift_rewards.py', 'static/test_timed_mall_gate.py',
             'static/test_weighted_gift_rewards.py', 'static/test_cached_random_gifts.py', 'gift_weighted_rules.py',
             'gift_cached_random_rules.py', 'gift_gender_rules.py', 'gift_equipment_rules.py',
             'static/mall/currency_gift_capacity_native_20261112.txt', 'static/mall/item_catalog.json',
             'static/mall/catalog.json', 'static/mall/item_lifetimes.json', 'static/gifts/item_gift_rows.json',
             'static/mall/original_resource_audit_20261111.json',
             'static/feature_resources/runtime_20261030_150404/items.jsonl',
             'static/welfare/5295b5be7fc2414b8e0291d9bfba2493_tabs_growth_resources.json']
    hashes = {name: hashlib.sha256((HERE/name).read_bytes()).hexdigest() for name in names}
    wiring = mall_role_wiring()
    writes = set()
    writer = store_io.atomic_replace

    def guarded(source, target):
        destination = Path(target).resolve()
        if not destination.is_relative_to(Path(tempfile.gettempdir()).resolve()):
            raise AssertionError('Non-temporary currency gift inventory write: '+str(destination))
        writes.add(str(destination))
        return writer(source, target)

    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromModule(module)
                              for module in [currency_tests, song_tests, simple_tests, mall_tests, xiuwei_tests,
                                             qingmei_tests, timed_tests, weighted_tests, cached_tests,
                                             dangjian_tests, gongli_tests, market_tests])
    with patch.object(store_io, 'atomic_replace', side_effect=guarded):
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    changed = [name for name, digest in hashes.items() if hashlib.sha256((HERE/name).read_bytes()).hexdigest() != digest]
    assert not changed, changed
    assert mall_role_wiring() == wiring
    proof = dict(schema='mall-currency-gift-transaction-verification-v1', store_version=VERSION,
                 fixture_only=True, real_role_written=False, tests=result.testsRun,
                 source_hashes=hashes, original_min_level_products=58,
                 role_wiring_source='career_session.py', role_wiring=wiring,
                 items={'2490145': dict(product_id=2072, currency='tiankui', money_slot=9, amount=100, maximum=50000, minimum_level=41),
                        '2490147': dict(product_id=2074, currency='native_money_6', money_slot=6, amount=100, maximum=50000, minimum_level=41),
                        '2490845': dict(product_id=6759, currency='native_money_11', money_slot=11, amount=10000,
                                        maximum=100000000, minimum_level=41, weekly_purchase_limit=25,
                                        also_credits_island_profit=10000, base_weekly_profit_cap_from_level90=900000),
                        '2490097': dict(product_id=1400, currency='dangjian', money_slot=5, amount=100,
                                        price=3800, maximum_batch_use=99, redeemed_shop=4038,
                                        dunwu_consumer=dict(template_id=1801609,shop_id=4287,shelf_id=16371,
                                                            unit_cost=100,reward=450014001),
                                        verification='临时角色实测原购买、批量使用、6CD到账、炼武换书学习及功力成就后兑顿悟、重登重放与写入失败。游戏画面待验收。')},
                 verified=['原商城购买至使用到账', '41级以下拒绝、升到41级重试、原每周60个限购',
                           '58款原纯最低等级条件的边界与未知脚本拒绝', '两种绑定状态、精确余额上限、完整6CD元数据',
                           '原104格角色存档临时副本的其他进度完整保留',
                           '宋钱同时增加余额、本周和累计利润，周一零点分别恢复周利润和商城限购',
                           '75个荡剑补给包到7500荡剑币，兑换50张炼武残页并学习心法，另验四个终身限购与两个定时刷新货架',
                           '100000、110000、120000功力边界，原1D6D/1D77领取，40张永久限购、100券换顿悟礼包和残篇收藏',
                           '冷重登、重放、冷却、保存失败无扣料或到账'],
                 manual_acceptance='用户已确认所选天魁或胜负补给礼可买用并增加100。宋钱仅隔离验收。',
                 inventory_write_scope=dict(enforced_system_temp=True, destinations=sorted(writes)))
    (HERE/'static/mall/currency_gift_verification_20261112.json').write_text(json.dumps(proof, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(store_version=VERSION, tests=result.testsRun, items=len(proof['items']), min_level_conditions=58,
                          destinations=len(writes)), ensure_ascii=False))
