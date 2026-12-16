"""离线会员、职业装备、货币、周历、双选和天刀助手礼包。"""
from copy import deepcopy
from functools import cache
from hashlib import sha256
from pathlib import Path
import json

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'static/gifts/offline_remaining_consumers_20261207.json'
SOURCE_SHA256='791948d537c1ddb594b3ef35f02d9e56b7847fe54e6ee3162a49dc655b40c1ad'


def member_rule(row,reference_row,reference,policy):
    expected=dict(reference_row,id=row['id'],name=row['name'],min_level=30,explain=row['explain'],
                  other_effect=reference_row['other_effect'].replace('CheckActorMinLevel(1)','CheckActorMinLevel(30)'))
    if row!=expected or policy['binding']!=reference['binding']:
        raise ValueError('会员补给与已恢复六档奖池的原条件不一致')
    result=deepcopy(reference)
    for rule in [result]+[v['rule'] for v in result['level_variants']]:
        rule.update(id=row['id'],name=row['name'],min_level=row['min_level'],max_level=row['max_level'],
                    script=row['other_effect'],condition=row['condition'],cooldown_ms=round(row['cooldown']),
                    offline_pool_eligibility='actual_atomic_reward_and_source_preflight_no_unknown_server_quota')
    result['level_variants'][0]['min_level']=0
    return result


def compile_rules(data,rows,items,policies,restored,limits,reference):
    from gift_offline_restored_pool_rules import prepare_pools,compile_source as compile_restored
    from gift_equipped_reward_rules import compile_equipped
    from gift_reward_program_rules import compile_source as compile_program
    from select_gift_catalog import compile_select
    pools={int(k):deepcopy(v) for k,v in data['pools'].items()}
    for pool in pools.values():
        for parcel in pool['m_vecNpcDropParcels']:
            for group in parcel['m_vecNpcDropItemGroups']:
                if group['m_nItemListId']:
                    if group['m_vecNpcDropItems']:
                        raise ValueError('职业装备原内联与外部列表冲突')
                    group['m_vecNpcDropItems']=data['drop_item_lists'][str(group['m_nItemListId'])]
                    group['m_nItemListId']=0
    pools,bindings=prepare_pools(pools,policies,{int(k):v for k,v in data['conditional_bindings'].items()})
    audit=dict(item_policies=policies,money_limits=data['money_limits'],npc_drop_client=dict(matches=[]))
    compiled={
        '9554013':member_rule(rows['9554013'],data['reference_row'],reference,policies['9554013']),
        '1300044':compile_equipped(rows['1300044'],items,audit,pools,restored,limits,conditional_bindings=bindings),
        '2400208':compile_program(rows['2400208'],items,audit,pools,restored,limits,conditional_bindings=bindings),
        '40103329':compile_restored(rows['40103329'],items,audit,pools,restored,limits,conditional_bindings=bindings),
        '1801151':compile_select(rows['1801151'],items,data['selection_resources'],choices_per_box=2),
    }
    return compiled


def assistant_gift(rows,items,policies,rules,money_limits):
    from gift_catalog import compile_row
    from gift_simple_rules import bound_silver_capacity
    row=rows['88102']
    if row['other_effect'] or '88102' in rules:
        raise ValueError('天刀助手大礼包已存在其他使用规则')
    # 首次领取沿用上班族减负令礼盒的三种令和紫色砭石礼包的原奖池。
    fixed=rows['1000847']['other_effect']+'AddGoods(9554001,1,true);'
    bindings={tid:policies[str(tid)]['binding'] for tid in (88102,9554047,9554049,9554048,9554001)}
    rule=compile_row(dict(row,other_effect=fixed),items,bindings)
    rule.update(script=row['other_effect'],mode='native_cached_random',batch_max=1,
                once_notice='本角色已领取过天刀助手大礼包，礼包已保留。',
                grant_notice='天刀助手大礼包已领取。旧版七天会员券可在商店出售，换取三百一十五绑定点券。',
                cached_pools=deepcopy(rules['1000675']['cached_pools']),
                wallet_grants=[dict(currency='xiuwei',count=500000),dict(currency='bound_silver',count=50000)],
                wallet_capacity_checks=[*deepcopy(rules['150019']['wallet_capacity_checks']),bound_silver_capacity(money_limits)])
    return rule


@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:
        raise ValueError('本批原始奖池及合同发生变化')
    return json.loads(raw)


def apply_rules(catalog):
    from gift_cached_random_rules import LIFETIME
    from gift_inventory_rules import resources as inventory_resources
    from native_item_lifetime import rules as lifetime_rules,registered_source_lifetimes
    data=resources()
    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    policies=json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    for key,original in data['rows'].items():
        if rows[key]!=original or key in catalog['items']:
            raise ValueError('本批来源改变或重复登记:'+key)
    for key,original in data['policies'].items():
        if policies[key]!=original:
            raise ValueError('本批来源/子奖励原政策改变:'+key)
        items.setdefault(key,dict(kind=original['kind']))
    if rows['1002392']!=data['reference_row'] or catalog['items']['1002392']!=data['reference_rule']:
        raise ValueError('会员补给依赖的原六档实现改变')
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    if audit['money_limits']!=data['money_limits']:
        raise ValueError('本批原货币上限改变')
    restored={key:{field:value[field] or 0 for field in LIFETIME[:-1]} for key,value in lifetime_rules().items()}
    limits=dict(inventory_resources()['item_use_limits'])
    limits.update({key:value['id'] for key,value in registered_source_lifetimes()['item_use_limits'].items()})
    compiled=compile_rules(data,rows,items,policies,restored,{int(k):v for k,v in limits.items()},catalog['items']['1002392'])
    if compiled!=data['expected_rules']:
        raise ValueError('本批编译后合同改变')
    compiled['88102']=assistant_gift(rows,items,policies,catalog['items'],audit['money_limits'])
    catalog['items'].update(compiled)
    for key in compiled:
        catalog['unsupported'].pop(key,None)
