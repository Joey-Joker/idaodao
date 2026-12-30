"""每日签到礼的原生分级奖池、外部列表与随机碎银。"""
import copy,json,struct
from pathlib import Path
from gift_cached_random_rules import compile_cached,integer,boolean,probability
from gift_simple_rules import MONEY,bound_silver_capacity
ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'static/welfare/3151aab5fc4e4de4b188774695fee73e_daily_gift_resources.json'
PERMANENT_VITALITY_ITEMS=tuple(range(9554016,9554022))

def wallet_group(group,parcel_index,group_index):
    raw=bytes.fromhex(group['raw_hex'])
    if (integer(raw,0x28)!=1 or any(integer(raw,p)for p in(0x30,0x34,0x38,0x5c,0x60,0x64))or boolean(raw,0x58)):raise ValueError('签到礼碎银组控制字段不符')
    choices=[]
    for i,node in enumerate(group['items']):
        raw=bytes.fromhex(node['raw_hex']);kind=integer(raw,0x24);currency=integer(raw,0x2c);count=integer(raw,0x30);weight=integer(raw,0x3c)
        if(kind!=2 or currency!=1 or count<=0 or weight<=0 or integer(raw,0x28)or not boolean(raw,0x38)or any(integer(raw,p)for p in(0x34,0x40,0x44,0x48,0x4c))):raise ValueError('签到礼随机货币字段不符')
        choices.append(dict(index=i,weight=weight,grants=[],wallet_grants=[dict(currency=MONEY[currency],count=count)]))
    return dict(parcel_index=parcel_index,group_index=group_index,probability=probability(bytes.fromhex(group['raw_hex']),0x24),rounds=1,total_weight=sum(c['weight']for c in choices),choices=choices)

def expanded_pool(pool,lists):
    physical=copy.deepcopy(pool);wallets=[];source_indices=[]
    for pi,parcel in enumerate(physical['parcels']):
        groups=[]
        for gi,group in enumerate(parcel['item_groups']):
            raw=bytearray.fromhex(group['raw_hex']);external=integer(raw,0x30)
            if external:
                if group['items']or external not in lists:raise ValueError('签到礼外部奖励列表缺失或冲突')
                group['items']=copy.deepcopy(lists[external]['items']);struct.pack_into('<i',raw,0x30,0);group['raw_hex']=raw.hex()
            kinds={integer(bytes.fromhex(n['raw_hex']),0x24)for n in group['items']}
            if kinds=={2}:wallets.append(wallet_group(group,pi,gi));continue
            if not kinds or not kinds<={0,1}:raise ValueError('签到礼奖励类型未恢复')
            groups.append(group);source_indices.append((pi,gi))
        parcel['item_groups']=groups
    return physical,wallets,source_indices

def apply_daily_rules(doc):
    snapshot=json.loads(SOURCE.read_bytes())
    if not snapshot['read_only']or not snapshot['capture_complete']or snapshot['missing_items']or snapshot['npc_drop_client']['missing_ids']or snapshot['external_drop_lists']['missing_ids']:raise ValueError('签到礼完整只读配置缺失')
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    audit['item_policies']={**audit['item_policies'],**snapshot['item_policies']}
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    events=[json.loads(line)['payload']for line in(ROOT/'static/feature_resources/runtime_20261030_150404/items.jsonl').read_text(encoding='utf8').splitlines()]
    row=next(r for e in events if e.get('kind')=='gift_item_rows'for r in e['rows']if r['id']==1002392)
    condition='return JudgeActorFreeBag(6) and LuaCanActorUseRandomBox(382) and LuaCanActorUseRandomBox(381) and LuaCanActorUseRandomBox(380) and LuaCanActorUseRandomBox(379) and LuaCanActorUseRandomBox(378) and LuaCanActorUseRandomBox(377)'
    script='if CheckActorMinLevel(80) then LuaActorUseRandomBox(9315) elseif CheckActorMinLevel(71) then LuaActorUseRandomBox(9314) elseif CheckActorMinLevel(61) then LuaActorUseRandomBox(9313) elseif CheckActorMinLevel(51) then LuaActorUseRandomBox(9312) elseif CheckActorMinLevel(41) then LuaActorUseRandomBox(9311) elseif CheckActorMinLevel(1) then LuaActorUseRandomBox(9310) end'
    if row['condition']!=condition or row['other_effect']!=script:raise ValueError('签到礼完整分级脚本发生改变')
    lists={r['id']:copy.deepcopy(r)for r in snapshot['external_drop_lists']['matches']}
    controls=[]
    for node in lists[126]['items']:
        raw=bytearray.fromhex(node['raw_hex']);control=integer(raw,0x40)
        if control:controls.append(control);struct.pack_into('<i',raw,0x40,0);node['raw_hex']=raw.hex()
    if sorted(controls)!=[444,445,446,457,458,459,466,467,468,502,503,504]:raise ValueError('已授权的71至79级签到稀有掉落限额改变')
    # 用户确认：六种原48小时活力药在本地永久保存；不改变使用时的原次数限制。
    for tid in PERMANENT_VITALITY_ITEMS:
        policy=audit['item_policies'][str(tid)]
        if (policy['expire_type'],policy['expire_duration'],policy['count_limit_id'])!=(2,172800,5):raise ValueError('签到限时活力药原配置改变')
        policy.update(expire_type=0,expire_duration=0)
    use_limits={int(k):p['count_limit_id']for k,p in audit['item_policies'].items()if p['count_limit_id']}
    pools={p['id']:p for p in snapshot['npc_drop_client']['matches']};variants=[];starts=[1,41,51,61,71,80]
    for i,minimum in enumerate(starts):
        pool_id=9310+i;pool,wallets,indices=expanded_pool(pools[pool_id],lists)
        local=dict(audit,npc_drop_client=dict(matches=[pool]))
        rule=compile_cached(dict(row,condition='',other_effect=f'LuaActorUseRandomBox({pool_id})'),items,local,restored_use_limits=use_limits)
        groups=rule['cached_pools'][0]['groups']
        for group,(pi,gi)in zip(groups,indices):group.update(parcel_index=pi,group_index=gi)
        groups.extend(wallets);groups.sort(key=lambda g:(g['parcel_index'],g['group_index']))
        if len(wallets)!=1 or [(c['wallet_grants'][0]['count'],c['weight'])for c in wallets[0]['choices']]!=[(1000000,65),(1500000,20),(2000000,10),(3000000,5)]:raise ValueError('签到礼原碎银权重改变')
        rule.update(script=script,condition=condition,required_free_slots=6,cached_wallets=True,
            wallet_capacity_checks=[bound_silver_capacity(audit['money_limits'],3000000)],
            policy='原六档签到礼奖池与碎银权重；用户确认48小时活力药永久保存、71至79级稀有掉落暂不设官方额外限额。')
        variants.append(dict(min_level=minimum,max_level=starts[i+1]-1 if i<5 else 200,rule=rule))
    root=copy.deepcopy(variants[-1]['rule']);root['level_variants']=variants
    doc['items']['1002392']=root;doc['unsupported'].pop('1002392',None)
