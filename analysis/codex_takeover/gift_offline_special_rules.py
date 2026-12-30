"""用户授权的周享、珍藏递增概率，以及下游质料本地等概率规则。"""
import json
from pathlib import Path
import re

from gift_catalog import compile_row
from gift_simple_rules import compile_simple


ROOT = Path(__file__).resolve().parent
POOLS = {2491252: 30324, 2491253: 30325}
LIFETIME = ('expire_type', 'expire_duration', 'expire_type2', 'expire_duration2',
            'expire_cron_bytes', 'expire_cron2_bytes', 'count_limit_id')
POLICY = (
    '用户授权本地规则：每盒选择一个奖励，稀有初始5%，每次未中增加5个百分点，'
    '第20次必出，命中后清零；各源独立持久化，批量逐盒更新，同请求重放不推进。'
    '原m_nIndepDropCtrlId非零项定义为稀有，其余为普通；分区内沿用原正权重。'
    '替代原组概率、is_limitplay及缺失的独立控制算法，不声称复现原服概率。'
)


def apply_rules(catalog):
    from offline_gift_probability import COUNTER_KEYS, MODE

    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    pools = {p['m_nId']: p for p in json.loads((ROOT /
        'static/gifts/npc401_resources_20261112/NpcDropTableClient_Retail_rows.json').read_bytes())}
    policies = audit['item_policies']
    bindings = {int(k): p['binding'] for k, p in policies.items()}
    rules = {}
    required = {2491102, *POOLS}
    for tid, pool_id in POOLS.items():
        row = rows[str(tid)]
        suffix = f'LuaActorUseRandomBox({pool_id},true,GetItemBatchUseCount())'
        if row['batch_max'] != 99 or not row['other_effect'].endswith(suffix):
            raise ValueError('Unexpected original special offer script or batch limit')
        prefix = row['other_effect'][:-len(suffix)]
        rule = compile_simple(dict(row, other_effect=prefix), items, bindings,
                              money_limits=audit['money_limits'])
        pool = pools[pool_id]
        if len(pool['m_vecNpcDropParcels']) != 1:
            raise ValueError('Special offer requires separate parcel rules')
        parcel = pool['m_vecNpcDropParcels'][0]
        if len(parcel['m_vecNpcDropItemGroups']) != 1:
            raise ValueError('Special offer requires separate item group rules')
        group = parcel['m_vecNpcDropItemGroups'][0]
        if (group['m_nRound'] != 1 or any(group[f] for f in (
                'm_nItemListId', 'm_iBoundSvrLevel', 'm_iBoundSealLevel',
                'm_bPracticePlayDeco', 'm_nDropCtrlId', 'm_iMinSvrLevel', 'm_iMaxSvrLevel'))):
            raise ValueError('Unexpected special offer item group controls')
        nodes = group['m_vecNpcDropItems']
        scripts = []
        for node in nodes:
            if (node['m_enType'] != 0 or node['m_nWeight'] <= 0 or any(node[f] for f in (
                    'm_nExtCount', 'm_nValueLevelMin', 'm_nValueLevelMax',
                    'm_eEquipPosition', 'm_eEquipType'))):
                raise ValueError('Unexpected special offer item reward')
            bound = bool(pool['m_bBound'] or parcel['m_bBound'] or group['m_bBound'] or node['m_bBound'])
            if ((pool['m_iBoundSvrLevel'] or pool['m_iBoundSealLevel'])
                    and not (bound or bindings[node['m_nItemId']] == 2)):
                raise ValueError('Unrecovered special offer reward binding')
            scripts.append(f'AddGoods({node["m_nItemId"]},{node["m_nCount"]},{str(bound).lower()})')
        grants = compile_row(dict(row, other_effect=';'.join(scripts)), items, bindings)['grants']
        choices = [dict(choice_id=node['m_nId'], weight=node['m_nWeight'],
                        rare=bool(node['m_nIndepDropCtrlId']), grants=[grant], wallets=[])
                   for node, grant in zip(nodes, grants, strict=True)]
        if {c['rare'] for c in choices} != {False, True}:
            raise ValueError('Special offer requires ordinary and rare rewards')
        if len({c['choice_id'] for c in choices}) != len(choices):
            raise ValueError('Duplicate special offer choice identity')
        rule.update(script=row['other_effect'], mode=MODE, progress_key=COUNTER_KEYS[tid],
                    progressive_choices=choices, policy=POLICY)
        rules[str(tid)] = rule
        required.update(g['template_id'] for g in rule['grants'])
        required.update(g['template_id'] for g in grants)

    row = rows['2491102']
    branch = r'(AddGoods[(][0-9]+,[0-9]+,true[)])'
    match = re.fullmatch(r'local a = LuaRandomInt[(]99[)] if a>=66 then ' + branch
                         + r' elseif a>=33 then ' + branch + r' else ' + branch + r' end',
                         row['other_effect'])
    if match is None or row['batch_max'] != 1:
        raise ValueError('Unexpected original random material branches')
    rule = compile_row(dict(row, other_effect=';'.join(match.groups())), items, bindings)
    choices = rule.pop('grants')
    required.update(g['template_id'] for g in choices)
    rule.update(script=row['other_effect'], mode='offline_equal_choice', batch_max=1,
                random_choices=[[grant] for grant in choices],
                policy='用户授权本地等概率三选一，沿用原脚本三分支奖励；不声称复现LuaRandomInt(99)端点或分布。')
    rules['2491102'] = rule
    for tid in required:
        if any(policies[str(tid)][field] for field in LIFETIME):
            raise ValueError('Unrecovered special offer reward lifetime or use limit')
    catalog['items'].update(rules)
    for key in rules:
        catalog['unsupported'].pop(key, None)
