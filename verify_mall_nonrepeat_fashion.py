"""原不重复外观礼盒的交易和持久化验证，仅写系统临时库存。"""
from pathlib import Path
from unittest.mock import patch
import hashlib,json,sys,tempfile,unittest

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'static'))
sys.path.insert(0,str(ROOT/'static/combat'))
import native_inventory_store as io
import test_nonrepeat_fashion_gift as tests
from test_mall_wardrobe_achievements import WardrobeAchievementTests
from native_purchase_store import VERSION


if __name__=='__main__':
    names=['verify_mall_nonrepeat_fashion.py','gift_nonrepeat_rules.py','gift_catalog.py','gift_weighted_rules.py',
        'native_gifts.py','native_mall.py','native_mall_catalog.py','native_purchase_store.py','native_inventory_store.py',
        'native_items.py','native_fashion.py','fashion_protocol.py','native_system_chat.py','role_fashion_projection.py',
        'wardrobe_achievements.py','wardrobe_title.py','achievement_protocol.py','native_cultivation.py','career_session.py',
        'native_skill_books.py','literal_skill_books.py','native_entry_skills.py',
        'static/mall/tangyun_wardrobe_source_20261118.json','static/mall/wardrobe_charm_claim_sources_20261118.json',
        'static/test_mall_wardrobe_achievements.py','static/test_career_session_integration.py',
        'static/movement/test_mount_speed.py','static/movement/mount_equipment_catalog.json',
        'static/mall/zhufeng_title_source_20261118.json','native_mount_status.py','native_career_speed_owner.py',
        'static/mall/emulate_empty_actor.py','static/npc/select_scene_codec.py',
        'static/combat/audit_normal_skill_routes.py','static/gifts/fixed_gift_catalog.json',
        'gm_server.py','mall_promotions.py','static/test_nonrepeat_fashion_gift.py','static/test_simple_gift_rewards.py',
        'static/test_native_mall.py','static/gifts/item_gift_rows.json','static/gifts/before_nonrepeat_1042_20261112.json',
        'static/gifts/offline_equal_catalog.json','static/gifts/nonrepeat_original_contracts_20261112.json',
        'static/mall/catalog.json','static/mall/item_catalog.json','static/mall/original_resource_audit_20261111.json',
        'static/mall/fashion_resources/fashion_catalog.json','static/items/reported_discard_input_20261111.json']
    hashes={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest()for n in names}
    original=io.atomic_replace;targets=set()
    def guard(source,target):
        destination=Path(target).resolve()
        if not destination.is_relative_to(Path(tempfile.gettempdir()).resolve()):
            raise AssertionError('Non-temporary nonrepeat gift target: '+str(destination))
        targets.add(str(destination));return original(source,target)
    suite=unittest.TestSuite([
        unittest.defaultTestLoader.loadTestsFromTestCase(WardrobeAchievementTests),
        unittest.defaultTestLoader.loadTestsFromModule(tests),
    ])
    with patch.object(io,'atomic_replace',side_effect=guard):
        result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise SystemExit(1)
    changed=[name for name,digest in hashes.items()if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=digest]
    assert not changed,changed
    report=dict(schema='mall-nonrepeat-fashion-transaction-verification-v1',store_version=VERSION,tests=result.testsRun,
        source_hashes=hashes,fixture_only=True,real_role_written=False,game_window_verified=False,
        source_item=2220409,control_id=1042,product=9829,unit_price=5800,currency='bound_points',permanent_purchase_limit=3,
        reward_items=list(tests.TARGETS),fashion_ids=list(tests.FASHIONS),weights=[100,100,100],
        verified_boxes={str(source):dict(control_id=control,reward_count=len(weights),products=list(products))
                        for source,(control,weights,products) in tests.POOLS.items()},
        complete_open_collection_cases=24,remaining_subset_cases=24,remaining_offline_compatibility_rules=4,
        history_policy='复用永久购买Store收据，仅同源use.2220409行及已有收藏/持有物参与排除；所有成功开箱原子记录，不增加schema、不清空历史。不自动补发旧临时等概率规则已接受的历史重复结果。',
        verified=['七个不重复外观礼盒、十二个商品号、32件奖励均验过购买、开箱、收录、穿戴投影与重载',
            '六开出顺序*两来源绑定*开后逐次收藏/先全部开24场景；所有剩余子集与权重区间两端',
            '5800绑定点券每盒、一次买3→三面饰收藏→真实原装备位17外观投影→冷重载与重放',
            '已有收藏/待收藏装备/旧重复开箱与已丢弃奖励/旧v2单行收据均不再重复；耗尽保留礼包并说明原因',
            '购买前扣除已有面饰和未开礼包占用名额，不足按原限购错误拒绝且不扣款；已提交购买重放不受新名额影响',
            '原单次1/200ms、满背包/磁盘失败/收据满无部分变化；104格完整角色其他状态保留'],
        tangyun=dict(products=[9619,9620],wrapper_items=[2490986,2490987,2490988,2490989,2490990],
            base_published_weights=[47,47,47,47,12],original_raw_weights=[25,25,25,25,1],
            original_hidden_step_semantics_verified=False,
            verified=['两种货币购齐五盒，试用五件原绑定中间礼包，全部饰品及动作书都发放。',
                      '五件衣柜魅力累计90，动作书学习、原生单人动作阶段、冷重登通过。',
                      '26400在集齐五件后发放一次谐韵书，未集齐拒绝，磁盘失败可重试，重复请求无重发。',
                      '谐韵学习持久化。已收藏、持有饰品、持有中间礼包和未开的原礼包都计入限制。'],
            remaining=['谐韵需要多人互动299（小乐团），尚未验证实际施放、加入与合奏。',
                       '尚无游戏窗口实测。']),
        summer_mounts=dict(products=[11480,11481],control_id=1155,
            mount_items=list(range(4017499,4017504)),base_weights=[20]*5,
            original_mount_speed=920,collection_title=997,collection_title_verified=True,
            title_decoders={'acquire':'0x3ac1910','select_request':'0x3ac13c0',
                'initial':'0x3939df0','selected':'0x3ac1840'},
            verified='两种货币购买，五匹坐骑逐一开箱、收藏、骑乘；集齐发放称号，佩戴、清除、旧档首登、重登和原生解码通过。',
            remaining='实际游戏画面待验证。'),
        inventory_write_scope=dict(enforced_system_temp=True,checked_argument='atomic_replace(source,target): target',destinations=sorted(targets)))
    (ROOT/'static/mall/nonrepeat_fashion_verification_20261112.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(tests=result.testsRun,store_version=VERSION,final_temp_destinations=len(targets))))
