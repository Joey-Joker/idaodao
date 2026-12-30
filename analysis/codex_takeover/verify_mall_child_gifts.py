"""Replay original child gift requests against isolated store files."""

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT/'static'), str(ROOT/'static/companions')]
import native_inventory_store
from native_children import (POCKET_MONEY, TOUR_INVITATION, TOUR_LIMIT_GROUP, TOY, TOY_LIMIT_GROUP,
                             TOY_LIMIT_NOTICE, TOY_TRUST_GAIN, TRUST_FULL_NOTICE, TRUST_GAIN, TRUST_POWER)
from native_purchase_store import VERSION
import test_child_protocol
import test_native_children


def main():
    names = (
        'verify_mall_child_gifts.py', 'native_children.py', 'child_protocol.py', 'child_state.py',
        'native_child_catalog.py', 'native_purchase_store.py', 'native_inventory_store.py',
        'native_mall.py', 'native_mall_catalog.py', 'native_system_chat.py', 'career_session.py',
        'static/companions/test_child_protocol.py', 'static/companions/test_native_children.py',
        'static/test_career_session_integration.py', 'static/companions/ChildPowerTypeTable_0_rows.json',
        'static/companions/ChildCommonCfgTable_0_rows.json', 'static/companions/child_decoder_map.json',
        'static/companions/ChildLimitTable_0_rows.json',
        'static/mall/emulate_empty_actor.py', 'static/mall/catalog.json', 'static/mall/item_catalog.json',
        'static/gifts/item_gift_rows.json', 'static/mall/original_resource_audit_20261111.json',
        'native_market.py', 'market_protocol.py', 'static/market/market_catalog.json',
        'static/test_native_market.py',
    )
    source_hashes = {name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in names}
    original_rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    row=original_rows[str(POCKET_MONEY)]
    assert row['id']==POCKET_MONEY and row['extra_type']==2 and row['use_num']==row['batch_max']==1
    assert row['condition']==(
        f'if CheckChildPowerFull({TRUST_POWER}) then LuaSendNotice("{TRUST_FULL_NOTICE}") '
        'return false else return true end')
    assert row['client_effect']==f'ChildAddPower({TRUST_POWER},{TRUST_GAIN})'
    assert row['other_effect']==row['client_effect']+' LuaSendNotice("师妹的信任度增加20")'
    from native_child_catalog import common,index
    cap = index('powers')[11]
    assert cap['ePowerType']=='E_CPT_XinQing' and int(cap['iUpperBound'])==400
    assert (common()['iXinQingDecHour'],common()['iXinQingDecMinute'])==('8','1')
    invitation=original_rows[str(TOUR_INVITATION)]
    assert invitation['extra_type']==2 and invitation['use_num']==invitation['batch_max']==1
    assert invitation['condition'].startswith(f'if ChildLimitCanRaise({TOUR_LIMIT_GROUP})~=true then ')
    assert invitation['client_effect']==f'ChildAddTour() ChildLimitRaise({TOUR_LIMIT_GROUP})'
    assert invitation['other_effect']==invitation['client_effect']+' LuaSendNotice("师妹增加游历次数+1")'
    limit=index('limits')[TOUR_LIMIT_GROUP]
    assert limit['m_iCountType']=='CLCT_WEEK' and int(limit['m_iDailyLimit'])==21
    toy=original_rows[str(TOY)]
    assert toy['extra_type']==2 and toy['use_num']==toy['batch_max']==1
    assert f'ChildLimitCanRaise({TOY_LIMIT_GROUP})~=true then LuaSendNotice("{TOY_LIMIT_NOTICE}")' in toy['condition']
    assert toy['client_effect']==f'ChildAddPower({TRUST_POWER},{TOY_TRUST_GAIN}) ChildLimitRaise({TOY_LIMIT_GROUP})'
    assert toy['other_effect']==toy['client_effect']+' LuaSendNotice("师妹的信任度增加10")'
    limit=index('limits')[TOY_LIMIT_GROUP]
    assert limit['m_iCountType']=='CLCT_WEEK' and int(limit['m_iDailyLimit'])==5
    original = native_inventory_store.atomic_replace
    allowed = Path(tempfile.gettempdir()).resolve()
    targets = set()

    def guard(source,target):
        path=Path(target).resolve()
        if not path.is_relative_to(allowed):
            raise AssertionError(f'Non-temporary child inventory target: {path}')
        targets.add(str(path))
        return original(source,target)

    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromModule(module)
                             for module in (test_child_protocol,test_native_children))
    with patch.object(native_inventory_store,'atomic_replace',side_effect=guard):
        result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    changed=[name for name,digest in source_hashes.items()
             if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=digest]
    assert not changed,changed
    report = dict(schema='mall-child-gift-verification-v1', store_version=VERSION,
        tests=result.testsRun, source_hashes=source_hashes, real_role_written=False,
        game_window_verified=False, inventory_write_scope=dict(enforced_system_temp=True,destinations=sorted(targets)),
        items={str(POCKET_MONEY):dict(product=6709, unit_price=500,currency='bound_points',
            power_type=TRUST_POWER, increase=TRUST_GAIN, original_default_cap=400,
            original_sender='0x3451416', request='0x7b40', request_fields=['iChild_index','iCont_type','iCont_pos'],
            raise_result='0x7b41', power_delta='0x7b42', child_record_sync='0x7b26',
            verification='实际请求买3件并赠送给指定师妹，原生解码、只扣1件、+20、触顶截断、另一位数据不变、重放、冷重登和失败回滚通过。',
            pending_operations=['daily_trust_decay','game_panel_end_to_end']),
            str(TOUR_INVITATION):dict(product=5731,unit_price=300,currency='bound_points',
                increase=1,limit_group=TOUR_LIMIT_GROUP,limit=21,duration_seconds=604800,
                original_limit_check='0x2847758',limit_fields=['iTimestamp','iCount','iGroupid'],
                expiry='原客户端在大于保存时间戳加604800秒时放行，等于边界时仍用该记录判断额度。',
                new_window='本地实现以首笔获准赠送保存新周期时间戳。',
                verification='实际请求购3张、指定师妹游历加1、独立限额、满21次拒绝、七天边界重置、重放、冷重登和失败回滚通过。',
                pending_operations=['daily_tour_replenishment','game_panel_end_to_end']),
            str(TOY):dict(shop_id=6001,shelf_id=7111,unit_price=50,currency='qingmei_tokens',
                power_type=TRUST_POWER,increase=TOY_TRUST_GAIN,limit_group=TOY_LIMIT_GROUP,limit=5,
                duration_seconds=604800,
                verification='原6001货架用100青梅令换2个，赠送指定师妹信任度+10，独立的5次限额到达后原物品保留。',
                pending_operations=['daily_trust_decay','game_panel_end_to_end'])})
    (ROOT/'static/mall/child_gift_verification_20261118.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(tests=result.testsRun,store_version=VERSION,temporary_destinations=len(targets))))


if __name__=='__main__':
    main()
