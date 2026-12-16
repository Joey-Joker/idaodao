"""商城附赠和首购原子交易验证；所有库存写入限系统临时目录。"""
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
import test_mall_promotions as tests
from native_purchase_store import VERSION, MAX_LINES


if __name__ == '__main__':
    names = ['verify_mall_promotions.py', 'mall_promotions.py', 'native_mall_catalog.py', 'native_mall.py',
             'native_purchase_store.py', 'native_inventory_store.py', 'native_items.py', 'mall_period_policy.py',
             'mall_sale_time.py', 'mall_protocol.py', 'static/test_mall_promotions.py', 'static/test_native_mall.py',
             'static/mall/commodity_promotions_20261112.json', 'static/mall/sale_windows_20261112.json',
             'static/mall/catalog.json', 'static/mall/item_catalog.json', 'static/mall/item_lifetimes.json',
             'static/items/reported_discard_input_20261111.json', 'static/mall/emulate_empty_actor.py',
             'static/mall/build_commodity_promotions_20261112.py',
             'static/mall/sale_resources/commodity_decoding_verification_20261112.json',
             'static/mall/sale_resources/commodity_first_buy_recovery_20261112.json',
             'static/mall/sale_resources/first_buy_price_native_20261112.txt',
             'static/mall/sale_resources/first_buy_handler_native_20261112.txt',
             'static/mall/sale_resources/store_codec_dispatch_20261112.txt',
             'static/mall/sale_resources/first_buy_codecs_native_20261112.txt',
             'static/current_listen_static.py']
    hashes = {name: hashlib.sha256((HERE/name).read_bytes()).hexdigest() for name in names}
    writes = set(); writer = store_io.atomic_replace

    def guarded(source, target):
        destination = Path(target).resolve()
        if not destination.is_relative_to(Path(tempfile.gettempdir()).resolve()):
            raise AssertionError('Non-temporary promotion inventory write: '+str(destination))
        writes.add(str(destination))
        return writer(source, target)

    # 源在临时目录并不能使工作区目标合法；缺失源保证反例不会实际改文件。
    with tempfile.TemporaryDirectory(prefix='mall_guard_contract_') as temporary:
        try:
            guarded(Path(temporary)/'absent.source', HERE/'absent_promotion_guard_canary.json')
        except AssertionError as error:
            assert str(error).startswith('Non-temporary promotion inventory write:')
        else:
            raise AssertionError('Promotion guard did not reject final target outside system temp')

    with patch.object(store_io, 'atomic_replace', side_effect=guarded):
        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(tests))
    if not result.wasSuccessful():
        raise SystemExit(1)
    assert all(hashlib.sha256((HERE/name).read_bytes()).hexdigest() == digest for name, digest in hashes.items())
    proof = dict(schema='mall-promotions-transaction-verification-v1', store_version=VERSION, maximum_cart_lines=MAX_LINES,
        tests=result.testsRun, fixture_only=True, real_role_written=False, source_hashes=hashes,
        current_regular_bonus_products=[311, 4207, 4209, 9579, 10651, 10652], current_first_buy_products=21,
        current_first_buy_product_ids=sorted(tests.PromotionTests.verified_first_products),
        verified=['原附赠六款及21款可售首购逐件主商品/附赠/钱包核对', '首件配置价、其他件普通价、首购附赠一次、重复购物车行只用一次',
                  '原3A71分发器和64字节解码逐位解释、截短拒绝、登录及查询回传',
                  '已支付重放、冷重载、旧单行收据兼容、日限购重置不重置首购',
                  '原104格完整角色副本其他进度不变、容量/余额/磁盘失败不消耗首购或漏扣料'],
        first_buy_persistence='原购买收据不丢弃，主商品身份含商品ID及可选周期，原事务唯一提交后才改变首购位；未写新状态格式或重写历史收据',
        binding_policy='所有附赠沿用该商品唯一bound标记，属于明确的离线交付策略；未声称恢复缺失的原服务端绑定例程',
        original_native_executed=False, game_window_verified=False,
        inventory_write_scope=dict(enforced_system_temp=True, checked_argument='atomic_replace(source,target): target',
                                   outside_target_canary_rejected=True, destinations=sorted(writes)))
    (HERE/'static/mall/promotions_verification_20261112.json').write_text(json.dumps(proof, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(tests=result.testsRun, store_version=VERSION, destinations=len(writes))))
