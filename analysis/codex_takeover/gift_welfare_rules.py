"""只合并已读回的会员礼包及其固定货币道具，不改变其他礼包规则。"""
from pathlib import Path
import json,struct
from gift_cached_random_rules import compile_cached
from gift_simple_rules import compile_simple,compile_xiuwei,XIUWEI_LIMIT_SOURCE
ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'static/welfare/25051243a1b0468d81948f9f9adbfe31_membership_gift_resources.json'

def apply_welfare_rules(doc):
    snapshot=json.loads(SOURCE.read_bytes())
    if not snapshot['read_only']or not snapshot['capture_complete']or snapshot['missing_items']:raise ValueError('会员礼包原始物品规则快照不完整')
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    audit['item_policies']={**audit['item_policies'],**snapshot['item_policies']}
    audit['npc_drop_client']=snapshot['npc_drop_client']
    # 用户明确选择：原概率、原奖励，三项官方稀有掉落限额暂不启用。
    controls=[]
    for pool in audit['npc_drop_client']['matches']:
        if pool['id']!=30328:raise ValueError('会员礼盒掉落池改变')
        for parcel in pool['parcels']:
            for group in parcel['item_groups']:
                for node in group['items']:
                    raw=bytearray.fromhex(node['raw_hex']);control=struct.unpack_from('<i',raw,0x40)[0]
                    if control:
                        controls.append((struct.unpack_from('<i',raw,0x28)[0],control))
                        struct.pack_into('<i',raw,0x40,0);node['raw_hex']=raw.hex()
    if sorted(controls)!=[(1410009,553),(1801195,552),(2220169,554)]:raise ValueError('已授权的三项会员礼盒限额配置改变')
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    events=[json.loads(line)['payload']for line in(ROOT/'static/feature_resources/runtime_20261030_150404/items.jsonl').read_text(encoding='utf8').splitlines()]
    rows={r['id']:r for e in events if e.get('kind')=='gift_item_rows'for r in e['rows']}
    bindings={int(k):p['binding']for k,p in audit['item_policies'].items()}
    row=rows[1002371]
    if row['condition']!='return JudgeActorFreeBag(3)':raise ValueError('会员每日礼包空位条件改变')
    medicines=json.loads((ROOT/'static/identity/identity_vitality_items_catalog.json').read_bytes())
    if medicines['items']['9554070']['count_limit_id']!=10 or medicines['count_limits']['10']['week_limit']!=10:raise ValueError('会员礼盒活力药原周使用限制改变')
    rule=compile_cached(dict(row,condition=''),items,audit,restored_use_limits={9554070:10})
    rule.update(condition=row['condition'],required_free_slots=3,policy='原始会员每日礼盒概率与奖励；用户授权暂不启用官方独立掉落限额552/553/554。')
    doc['items']['1002371']=rule;doc['unsupported'].pop('1002371',None)
    for tid in(1002372,1002373,1002374,1002375,1002376,18010100,1001851):
        row=rows[tid]
        rule=compile_simple(row,items,bindings,money_limits=audit['money_limits'])
        doc['items'][str(tid)]=rule;doc['unsupported'].pop(str(tid),None)
    row=rows[18021000]
    expected='if LuaCanAddActorXiuwei(1000000*GetItemBatchUseCount()) then return true else LuaSendNotice("空余修为槽不足") return false end'
    if row['other_effect']!='LuaAddActorXiuwei(1000000*GetItemBatchUseCount())'or row['condition']!=expected:raise ValueError('会员礼盒修为丹完整脚本改变')
    growth=json.loads(XIUWEI_LIMIT_SOURCE.read_bytes())
    if not growth['read_only']or not growth['capture_complete']:raise ValueError('原生修为上限快照不完整')
    rule=compile_xiuwei(row,items,bindings,growth['tables']['xiuwei_limits'])
    doc['items']['18021000']=rule;doc['unsupported'].pop('18021000',None)
