"""用户授权的灵琳阁迎宾礼本地递增概率；固定奖励沿用原脚本。"""
import json
from pathlib import Path

from gift_catalog import compile_row
from gift_simple_rules import compile_simple


ROOT = Path(__file__).resolve().parent
GIFT, POOL = 2491234, 30304
FIXED_SCRIPT = ('LuaAddActorMoney(1,500000);AddGoods(10701029,20,true);'
                'AddGoods(2490057,1,true);LuaAddActorMoney(19,50);')
SCRIPT = FIXED_SCRIPT + 'LuaActorUseRandomBox(30304);'
REQUIRED = (GIFT, 10701029, 2490057, 2490908, 2460146, 40103050)
LIFETIME = ('expire_type', 'expire_duration', 'expire_type2', 'expire_duration2',
            'expire_cron_bytes', 'expire_cron2_bytes', 'count_limit_id')
NODES = ((0, 2490908, 1, 200, 324, True),
         (1, 2460146, 1, 5, 325, False),
         (2, 40103050, 1, 600, 326, True))
POLICY = (
    '用户授权本地规则：每盒必出一个随机项，仅2460146夜耀之盒定义为稀有。'
    '稀有初始5%，每次未中增加5个百分点，第20次必出，命中后清零；'
    '普通2490908与40103050沿用200:600权重，稀有保留权重5。'
    '各源独立持久化，同请求重放不推进。替代原组概率与324/325/326独控，'
    '不声称恢复原算法；未知levelboundseal不决定本地资格，'
    '三个奖励均由原节点绑定或模板binding=2保证绑定。'
)


def compile_welcome(row, pool, items, policies, money_limits):
    from offline_gift_probability import COUNTER_KEYS, MODE

    if (row['id'], row['other_effect'], row['min_level'], row['max_level'],
            row['batch_max'], row['cooldown'], row['active_open'],
            row['extra_type'], row['extra_param']) != (GIFT, SCRIPT, 1, 0, 1, 200, 0, 0, 0):
        raise ValueError('Unexpected original welcome script or use limits')
    bindings = {tid: policies[str(tid)]['binding'] for tid in REQUIRED}
    if bindings[GIFT] != 2:
        raise ValueError('Unexpected original welcome source binding')
    if any(policies[str(tid)][field] for tid in REQUIRED for field in LIFETIME):
        raise ValueError('Unrecovered welcome lifetime or use limit')
    if (pool['m_nId'] != POOL or pool['m_eGroupType'] != 0 or pool['m_fPosibility'] != 1
            or pool['m_enDispatchMode'] != 0
            or (pool['m_fDispatchParam1'], pool['m_fDispatchParam2']) != (1, 1)
            or pool['m_ePracticePlayType'] != -1 or pool['m_iActivityArray']
            or pool['is_limitplay'] or pool['m_training_nodrop']
            or pool['m_bNeedCheckPickCondion'] or len(pool['m_vecNpcDropParcels']) != 1):
        raise ValueError('Unexpected original welcome pool controls')
    parcel = pool['m_vecNpcDropParcels'][0]
    if (parcel['m_nId'] != 0 or parcel['m_eDurationType'] != 0 or parcel['m_fPosibility'] != 1
            or parcel['m_nEntityID'] or parcel['m_enParcelType'] != 0
            or parcel['m_nItemGroupListId'] or len(parcel['m_vecNpcDropItemGroups']) != 1):
        raise ValueError('Unexpected original welcome parcel controls')
    group = parcel['m_vecNpcDropItemGroups'][0]
    if (group['m_nId'] != 0 or group['m_fPosibility'] != 0.008050000295042992
            or group['m_nRound'] != 1 or any(group[field] for field in (
                'm_nItemListId', 'm_iBoundSvrLevel', 'm_iBoundSealLevel',
                'm_bPracticePlayDeco', 'm_nDropCtrlId', 'm_iMinSvrLevel', 'm_iMaxSvrLevel'))):
        raise ValueError('Unexpected original welcome item group controls')
    nodes = group['m_vecNpcDropItems']
    identity = tuple((node['m_nId'], node['m_nItemId'], node['m_nCount'],
                      node['m_nWeight'], node['m_nIndepDropCtrlId'], node['m_bBound'])
                     for node in nodes)
    if identity != NODES:
        raise ValueError('Unexpected original welcome reward identities or weights')
    scripts = []
    for node in nodes:
        tid = node['m_nItemId']
        if (node['m_enType'] != 0 or node['m_enMoneyType'] != 1
                or items[str(tid)]['kind'] != 'normal' or any(node[field] for field in (
                    'm_nExtCount', 'm_nValueLevelMin', 'm_nValueLevelMax',
                    'm_eEquipPosition', 'm_eEquipType'))):
            raise ValueError('Unexpected original welcome item reward')
        bound = bool(pool['m_bBound'] or parcel['m_bBound'] or group['m_bBound'] or node['m_bBound'])
        if ((pool['m_iBoundSvrLevel'] or pool['m_iBoundSealLevel'])
                and not (bound or bindings[tid] == 2)):
            raise ValueError('Unrecovered welcome reward binding')
        scripts.append(f'AddGoods({tid},{node["m_nCount"]},{str(bound).lower()})')
    grants = compile_row(dict(row, other_effect=';'.join(scripts)), items, bindings)['grants']
    rule = compile_simple(dict(row, other_effect=FIXED_SCRIPT), items, bindings,
                          money_limits=money_limits)
    rule.update(script=SCRIPT, mode=MODE, progress_key=COUNTER_KEYS[GIFT],
                progressive_choices=[
                    dict(choice_id=node['m_nId'], weight=node['m_nWeight'],
                         rare=node['m_nItemId'] == 2460146, grants=[grant], wallets=[])
                    for node, grant in zip(nodes, grants, strict=True)], policy=POLICY)
    return rule


def apply_rules(catalog):
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    pools = json.loads((ROOT /
        'static/gifts/npc401_resources_20261112/NpcDropTableClient_Retail_rows.json').read_bytes())
    pool = next(pool for pool in pools if pool['m_nId'] == POOL)
    rule = compile_welcome(rows[str(GIFT)], pool, items, audit['item_policies'], audit['money_limits'])
    catalog['items'][str(GIFT)] = rule
    catalog['unsupported'].pop(str(GIFT), None)
