"""恢复原10104完整池并验证旧随机礼包；最终库存目标仅限系统临时目录。"""
from pathlib import Path
from unittest.mock import patch
import hashlib,json,sys,tempfile,unittest

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'static'))
import native_inventory_store as store_io
import test_recovered_cached_pool as recovered
import test_cached_random_gifts as cached
import test_cached_timed_gift as timed
import test_offline_equal_gifts as equal
import test_gm_gift_labels as labels
import test_guaranteed_gift_chain as guaranteed
from native_purchase_store import VERSION


if __name__=='__main__':
    names=['verify_mall_recovered_cached_pool.py','gift_cached_random_rules.py','gift_decoded_cached_rules.py',
        'gift_catalog.py','gift_guaranteed_rules.py','gift_offline_rules.py','gift_simple_rules.py','mall_promotions.py',
        'native_gifts.py','native_mall.py','native_mall_catalog.py','native_purchase_store.py','native_inventory_store.py',
        'native_items.py','select_gift_catalog.py','native_item_lifetime.py','timed_fashion_catalog.py','gm_server.py',
        'static/test_recovered_cached_pool.py','static/test_cached_random_gifts.py','static/test_cached_timed_gift.py',
        'static/test_offline_equal_gifts.py','static/test_gm_gift_labels.py','static/test_guaranteed_gift_chain.py',
        'static/test_simple_gift_rewards.py','static/test_native_mall.py','static/test_native_select_gifts.py',
        'static/gifts/item_gift_rows.json','static/gifts/recovered_cached_pools_20261112.json',
        'static/gifts/offline_equal_catalog.json','static/gifts/guaranteed_gift_catalog.json',
        'static/mall/catalog.json','static/mall/item_catalog.json','static/mall/original_resource_audit_20261111.json',
        'static/items/reported_discard_input_20261111.json',
        'static/gifts/npc401_resources_20261112/NpcDropTableClient_Retail_rows.json',
        'static/gifts/npc401_resources_20261112/decoding_progress.json']
    hashes={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in names}
    writer=store_io.atomic_replace;targets=set()
    def guarded(source,target):
        destination=Path(target).resolve()
        if not destination.is_relative_to(Path(tempfile.gettempdir()).resolve()):
            raise AssertionError('Non-temporary recovered pool target: '+str(destination))
        targets.add(str(destination));return writer(source,target)
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromModule(m)for m in(recovered,cached,timed,equal,labels,guaranteed))
    with patch.object(store_io,'atomic_replace',side_effect=guarded):
        result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise SystemExit(1)
    assert all(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest for name,digest in hashes.items())
    report=dict(schema='mall-recovered-cached-pool-transaction-verification-v1',store_version=VERSION,
        tests=result.testsRun,fixture_only=True,real_role_written=False,game_window_verified=False,
        source_hashes=hashes,product_id=10498,unit_price=3980,source_item=45110104,pool_id=10104,
        guaranteed=dict(template_id=45110005,count=4,bound=True),
        extra_probability=dict(numerator=9395241,denominator=268435456),extra_weights=[10,10,5,5,5],
        extra_items=list(recovered.RARE),remaining_offline_compatibility_rules=4,
        verified=['原完整表SHA及所选池相等，旧10101..10103两种独立格式编译一致，仅45110104从临时规则升级',
            '原3980点券购买→固定4个自选盒+额外五项→自选与额外道具全部下游使用→冷重载',
            '原binary32概率边界、每个权重区间两端、两种来源绑定、单次1及200ms冷却',
            '重放不重抽，背包与磁盘失败不部分扣除，完整104格角色副本保留其他进度',
            '旧完整随机礼包、时效盒、等概率兼容、旧固定兼容构造器及GM标签回归'],
        inventory_write_scope=dict(enforced_system_temp=True,checked_argument='atomic_replace(source,target): target',
            destinations=sorted(targets)))
    (ROOT/'static/mall/recovered_cached_pool_verification_20261112.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(tests=result.testsRun,store_version=VERSION,final_destinations=len(targets))))
