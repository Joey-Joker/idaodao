"""附赠礼包完整链路验证；只允许最终库存路径落入系统临时目录。"""
from pathlib import Path
from unittest.mock import patch
import hashlib
import json
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE/'static'))
import native_inventory_store as store_io
import test_bonus_gift_roots as tests
from native_purchase_store import VERSION


if __name__ == '__main__':
    names = ['verify_mall_bonus_gift_roots.py','mall_promotions.py','gift_catalog.py','gift_simple_rules.py',
             'gift_gender_rules.py','gift_equipment_rules.py','gift_weighted_rules.py','gift_cached_random_rules.py',
             'native_gifts.py','native_purchase_store.py','native_inventory_store.py','native_items.py',
             'native_mall.py','native_mall_catalog.py','mall_protocol.py','money_protocol.py','gift_cooldowns.py',
             'static/test_bonus_gift_roots.py','static/test_simple_gift_rewards.py','static/test_native_mall.py',
             'static/mall/commodity_promotions_20261112.json','static/mall/catalog.json','static/mall/item_catalog.json',
             'static/mall/original_resource_audit_20261111.json','static/gifts/item_gift_rows.json',
             'static/items/reported_discard_input_20261111.json','static/mall/sale_resources/CommodityTable_rows_20261112.json',
             'static/mall/sale_resources/commodity_decoding_verification_20261112.json']
    hashes = {name:hashlib.sha256((HERE/name).read_bytes()).hexdigest() for name in names}
    writer = store_io.atomic_replace; writes = set()

    def guarded(source, target):
        destination = Path(target).resolve()
        if not destination.is_relative_to(Path(tempfile.gettempdir()).resolve()):
            raise AssertionError('Non-temporary bonus gift inventory target: '+str(destination))
        writes.add(str(destination))
        return writer(source, target)

    with patch.object(store_io,'atomic_replace',side_effect=guarded):
        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(tests))
    if not result.wasSuccessful():
        raise SystemExit(1)
    assert all(hashlib.sha256((HERE/name).read_bytes()).hexdigest()==digest for name,digest in hashes.items())
    proof = dict(schema='mall-bonus-gift-roots-transaction-verification-v1',store_version=VERSION,
        tests=result.testsRun,fixture_only=True,real_role_written=False,source_hashes=hashes,
        products={10651:dict(effective_unit_price=28800,bonus_count=3),10652:dict(effective_unit_price=16800,bonus_count=2)},
        source_item=2491283,control_id=1102,fixed_item=2491278,fixed_count_per_use=1,weights=[5,30,30,20,10,5],
        cashout_items=tests.POINTS,verified=[
            '原63字段全部主商品/普通附赠/首购附赠根集合一致，控制5与缺401池继续拒绝',
            '两款原折扣价商城购买→赠品→批量开袋→单个点券道具到账→冷重登',
            '六项原权重区间两端，0/1来源绑定，原内在绑定2仍发绑定奖励',
            '原批量99、下游单次1限制、200ms冷却、重放不重抽或重复入账',
            '背包不足、钱包上溢、磁盘失败无部分扣料或奖励，104格完整角色副本其他进度保留'],
        random_policy='离线按完整原控制1普通行权重抽取；沿用已验证实现，原服务端随机函数未恢复',
        game_window_verified=False,inventory_write_scope=dict(enforced_system_temp=True,
            checked_argument='atomic_replace(source,target): target',destinations=sorted(writes)))
    (HERE/'static/mall/bonus_gift_roots_verification_20261112.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(tests=result.testsRun,store_version=VERSION,final_destinations=len(writes))))
