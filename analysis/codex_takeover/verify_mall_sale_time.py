"""商城售卖期的隔离事务与源身份验证。"""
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
import test_mall_sale_time as tests
from native_purchase_store import VERSION


if __name__ == '__main__':
    names = ['verify_mall_sale_time.py', 'mall_sale_time.py', 'mall_promotions.py', 'static/mall/commodity_promotions_20261112.json', 'native_mall_catalog.py', 'native_mall.py',
             'native_purchase_store.py', 'native_inventory_store.py', 'native_items.py', 'mall_period_policy.py',
             'mall_protocol.py', 'static/test_mall_sale_time.py', 'static/test_native_mall.py',
             'static/mall/sale_windows_20261112.json', 'static/mall/catalog.json',
             'static/mall/item_catalog.json', 'static/mall/item_lifetimes.json',
             'static/mall/sale_resources/commodity_decoding_verification_20261112.json']
    hashes = {name: hashlib.sha256((HERE/name).read_bytes()).hexdigest() for name in names}
    writes = set()
    writer = store_io.atomic_replace

    def guarded(source, target):
        destination = Path(target).resolve()
        if not destination.is_relative_to(Path(tempfile.gettempdir()).resolve()):
            raise AssertionError('Non-temporary sale-time inventory write: '+str(destination))
        writes.add(str(destination))
        return writer(source, target)

    with patch.object(store_io, 'atomic_replace', side_effect=guarded):
        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(tests))
    if not result.wasSuccessful():
        raise SystemExit(1)
    assert all(hashlib.sha256((HERE/name).read_bytes()).hexdigest() == value for name, value in hashes.items())
    proof = dict(schema='mall-sale-time-transaction-verification-v1', store_version=VERSION,
        tests=result.testsRun, fixture_only=True, real_role_written=False, source_hashes=hashes,
        original_fixed_windows=4795, original_relative_windows=2,
        purchase_policy='固定日期以UTC+08:00计算，start<=now<start+原小时数*3600；展示预告不开放购买',
        native_scope='原客户端展示判断的小时单位及预告含义；购买起点采用明确的离线服务策略，不冒称原服务端例程',
        relative_clock='原两款均下架；开服时钟未恢复，仍拒绝购买',
        verified=['4795条原日期的前/起/末/截止边界与小时长度', '原11559在历史窗口内购买、重载与截止后的已付款重放',
                  '截止后新订单拒绝；未开始或已结束的一行令整车无扣款', '原价、币种及限购不因窗口开放而跳过'],
        inventory_write_scope=dict(enforced_system_temp=True, destinations=sorted(writes)))
    (HERE/'static/mall/sale_time_verification_20261112.json').write_text(json.dumps(proof, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(tests=result.testsRun, store_version=VERSION, destinations=len(writes))))
