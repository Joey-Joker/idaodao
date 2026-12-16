"""原钥匙开箱表及其普通单组掉落；保留原数量和整数权重。"""
from pathlib import Path
import json,struct
from gift_catalog import compile_row
from native_identity_cook_boxes import resources as shared_item_resources

ROOT=Path(__file__).resolve().parent
BREAKTHROUGH_BOX = 1100008
BREAKTHROUGH_KEY = 1100007
LANGWEN_BOX = 180959
LANGWEN_KEYS = (180960, 180965)
LANGWEN_NOTICE = '琅纹宝箱需要两把同类钥匙。定数之钥开出绑定琅纹，流转之钥开出可拍卖的琅纹包装。'
LIFETIME=('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id')


def apply_breakthrough(doc,rows,items,policies):
    # 原活动未列入琅纹钥匙表。普通使用与指定钥匙共用同一份离线奖池。
    key = str(BREAKTHROUGH_BOX)
    source = rows[key]
    targets = {1000657:'荡平龙首山装备礼盒',1000652:'一级材料包'}
    required = {BREAKTHROUGH_BOX:'宝箱',BREAKTHROUGH_KEY:'钥匙',**targets}
    bindings = {i:policies[str(i)]['binding'] for i in required}
    if (source['other_effect'] or source['batch_max'] != 1
            or any(items[str(i)]['name'] != name or items[str(i)]['level_min'] != 31
                   or items[str(i)]['kind'] != 'normal' or bindings[i] != (0 if i==BREAKTHROUGH_KEY else 2)
                   or any(policies[str(i)][f] for f in LIFETIME) for i,name in required.items())):
        raise ValueError('四十级突破活动宝箱、钥匙或奖励的原始条件已变化')
    virtual = ';'.join(f'AddGoods({i},1,true)' for i in targets)
    rule = compile_row(dict(source,other_effect=virtual),items,bindings)
    choices = [dict(grant,weight=1) for grant in rule.pop('grants')]
    rule.update(script='',mode='offline_equal_choice',random_choices=[[g] for g in choices],
                keys=[dict(template_id=BREAKTHROUGH_KEY,cost=1,pool_id=None,choices=choices,total_weight=len(choices))],
                count_limit_id=0,gift_label='四十级突破活动宝箱',
                policy='三十一级起，每箱扣一把活动钥匙，等概率获得绑定的「荡平龙首山装备礼盒」或「一级材料包」。')
    doc['items'][key] = rule
    doc['unsupported'].pop(key,None)


def apply_langwen(doc,rows,items,policies,pools):
    from gift_composite_use_rules import resources as auction_items
    key = str(LANGWEN_BOX)
    source = rows[key]
    parcel, = pools[9996]['m_vecNpcDropParcels']
    group, = parcel['m_vecNpcDropItemGroups']
    pool = group['m_vecNpcDropItems']
    runes = [r['m_nItemId'] for r in pool]
    weights = [r['m_nWeight'] for r in pool]
    wrappers = {link['original_template']:int(k) for k,link in auction_items()['wrappers'].items()}
    parcels = [wrappers[r] for r in runes]
    ids = [LANGWEN_BOX,*LANGWEN_KEYS,*runes,*parcels]
    if (source['other_effect'] or source['min_level'] != 81 or source['batch_max'] != 1
            or rows['1801214']['other_effect'] != 'LuaActorUseRandomBox(9996)'
            or group['m_nRound'] != 1 or len(set(runes)) != 9 or sum(weights) != 19
            or any(r['m_nCount'] != 1 for r in pool)
            or any(policies[str(i)][f] for i in ids for f in LIFETIME)):
        raise ValueError('琅纹宝箱使用条件或随机金色琅纹礼盒奖池已变化')
    script = ';'.join(f'AddGoods({i},1,true)' for i in runes+parcels)
    rule = compile_row(dict(source,other_effect=script),items,{i:policies[str(i)]['binding'] for i in ids})
    rewards = iter(rule.pop('grants'))
    keys = []
    for tid in LANGWEN_KEYS:
        choices = [dict(next(rewards),weight=w) for w in weights]
        keys.append(dict(template_id=tid,cost=2,pool_id=9996,choices=choices,total_weight=sum(weights)))
    rule.update(script='',mode='native_key_box',keys=keys,count_limit_id=0,gift_label='琅纹宝箱',
                policy='八十一级起单开。'+LANGWEN_NOTICE+'每箱按随机金色琅纹礼盒的权重抽取一枚，不占专属宝箱的每周次数。')
    doc['items'][key] = rule
    doc['unsupported'].pop(key,None)


def draw_index(key,randbelow):
    ticket = randbelow(key['total_weight'])
    for index,choice in enumerate(key['choices']):
        if ticket < choice['weight']:
            return index
        ticket -= choice['weight']
    raise ValueError('钥匙宝箱权重与总数不符')


def compile_key_box(box,rows,items,audit):
    if box['binding']!=0:raise ValueError('unrecovered_key_box_binding_mode')
    if not box['key_ids']or not len(box['key_ids'])==len(box['key_counts'])==len(box['drop_ids']):
        raise ValueError('invalid_original_key_box_arrays')
    if len(set(box['key_ids']))!=len(box['key_ids']):raise ValueError('duplicate_key_box_key_template')
    policies=audit['item_policies'];pools={r['id']:r for r in audit['npc_drop_client']['matches']}
    keys=[];virtual=[];required={str(box['box_id']),*map(str,box['key_ids'])}
    for key_id,cost,pool_id in zip(box['key_ids'],box['key_counts'],box['drop_ids']):
        if cost<=0:raise ValueError('invalid_original_key_box_cost')
        if items[str(key_id)]['kind']!='normal':raise ValueError('unsupported_key_item_kind')
        pool=pools[pool_id];raw=bytes.fromhex(pool['raw_hex'])
        if (struct.unpack_from('<i',raw,0x24)[0]!=0 or struct.unpack_from('<f',raw,0x28)[0]!=1
            or struct.unpack_from('<i',raw,0x2c)[0]!=0 or struct.unpack_from('<i',raw,0x3c)[0]!=0
            or struct.unpack_from('<i',raw,0x44)[0]!=-1 or len(pool['parcels'])!=1):
            raise ValueError('unrecovered_key_box_drop_group')
        # LIKE_KEY explicitly supplies binding. The client's unused per-group
        # seal-binding member may be uninitialized and is not a probability,
        # level requirement or key-dependent binding source.
        parcel=pool['parcels'][0];raw=bytes.fromhex(parcel['raw_hex'])
        if (struct.unpack_from('<i',raw,0x24)[0]!=0 or struct.unpack_from('<f',raw,0x28)[0]!=1
            or struct.unpack_from('<i',raw,0x30)[0]!=0 or struct.unpack_from('<i',raw,0x38)[0]!=0
            or len(parcel['item_groups'])!=1):raise ValueError('unrecovered_key_box_parcel')
        group=parcel['item_groups'][0];raw=bytes.fromhex(group['raw_hex'])
        if (struct.unpack_from('<f',raw,0x24)[0]!=1 or struct.unpack_from('<i',raw,0x28)[0]!=1
            or any(struct.unpack_from('<i',raw,off)[0]for off in(0x30,0x34,0x38,0x5c,0x60,0x64))
            or raw[0x58]or not group['items']):raise ValueError('unrecovered_key_box_item_group')
        choices=[]
        for node in group['items']:
            raw=bytes.fromhex(node['raw_hex']);kind,tid,_,count,extra=struct.unpack_from('<5i',raw,0x24)
            weight=struct.unpack_from('<i',raw,0x3c)[0]
            if kind!=0 or extra or not 1<=count<=65535 or weight<=0 or any(struct.unpack_from('<i',raw,off)[0]for off in(0x40,0x44,0x48,0x4c)):
                raise ValueError('unrecovered_key_box_item_control')
            if items[str(tid)]['kind']!='normal':raise ValueError('unsupported_key_box_reward_kind')
            choices.append(dict(template_id=tid,count=count,weight=weight,binding=policies[str(tid)]['binding']))
            required.add(str(tid));virtual.append(f'AddGoods({tid},{count},true)')
        keys.append(dict(template_id=key_id,cost=cost,pool_id=pool_id,choices=choices,total_weight=sum(c['weight']for c in choices)))
    source_id=str(box['box_id']);limit_id=policies[source_id]['count_limit_id']
    limit=shared_item_resources()['limits'].get(str(limit_id))if limit_id else None
    if limit_id and (limit is None or not limit['native_verified']):raise ValueError('unrecovered_key_box_count_limit')
    if any(k not in policies or any(policies[k][f]for f in LIFETIME
        if not(k==source_id and f=='count_limit_id'))for k in required):
        raise ValueError('unrecovered_key_box_lifetime_or_limit')
    source=rows[str(box['box_id'])]
    if source['other_effect']:raise ValueError('unexpected_additional_key_box_script')
    result=compile_row(dict(source,other_effect=';'.join(virtual)),items,{int(k):p['binding']for k,p in policies.items()})
    result.pop('grants');result.update(mode='native_key_box',keys=keys,count_limit_id=limit_id,count_limit=limit,
        policy='Original key-to-pool mapping and normal single-group integer weights; LIKE_KEY binding, plus mandatory target BIND_GET policy.')
    return result


def load_catalog():
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    if audit['schema']!='tianya-mall-original-resource-audit-v1'or not audit['read_only']:
        raise ValueError('Original key-box resource evidence missing')
    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    rules={};unsupported={}
    for box in audit['key_boxes']:
        try:rule=compile_key_box(box,rows,items,audit)
        except ValueError as error:
            unsupported[str(box['box_id'])]=str(error);continue
        if str(rule['id'])in rules:raise ValueError('Duplicate original key-box source')
        rules[str(rule['id'])]=rule
    return dict(items=rules,unsupported=unsupported)
