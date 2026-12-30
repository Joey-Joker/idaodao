"""帮派俸禄配置和贡献礼的原奖励脚本。"""
import copy
import json
from functools import cache
from pathlib import Path


@cache
def resources():
    path = Path(__file__).parent / 'static/social/family_salary_rewards.json'
    return json.loads(path.read_bytes())


def salary(level):
    return resources()['salaries'][level - 1]


@cache
def xiuwei_max(level):
    from native_daily_calendar import CATALOG

    return json.loads(CATALOG.read_bytes())['growth'][str(level)]['ullMaxXiuwei']


def compile_gifts(items, policies, scripts, limits):
    from family_manor_treasure import SALARY_REWARD
    from gift_cached_random_rules import compile_cached
    from gift_simple_rules import XIUWEI_LIMIT_SOURCE, compile_xiuwei

    source = resources()
    pools = {}
    for row in source['pools']:
        # 4304 的外部清单含独立掉落控制，保留这条原脚本等待控制规则接入。
        if row['m_nId'] == 4304:
            continue
        pool = copy.deepcopy(row)
        for parcel in pool['m_vecNpcDropParcels']:
            for group in parcel['m_vecNpcDropItemGroups']:
                group['m_vecNpcDropItems'] = source['item_lists'][str(group['m_nItemListId'])]
                group['m_nItemListId'] = 0
        pools[pool['m_nId']] = pool
    pools.update((row['m_nId'], row) for row in source['silver_pools'])
    trade_box = SALARY_REWARD[0]
    trade_bands = ((1, 3012), (41, 3013), (51, 3014), (61, 3015), (71, 3016), (80, 3017))
    trade_pool_ids = {pool_id for _, pool_id in trade_bands}
    drop_path = Path(__file__).parent / 'static/gifts/npc401_resources_20261112/NpcDropTableClient_Retail_rows.json'
    pools.update((pool['m_nId'], pool) for pool in json.loads(drop_path.read_bytes()) if pool['m_nId'] in trade_pool_ids)
    targets = (1000053, 1000054, 1000055, 1000056, 1000058, 1000059,
               2500063, 2500064, 2500065, 1000674, 1000675)
    reward_ids = {10701018, 10701019, 10701020, 10701028, 150019, trade_box, *targets}
    for pool in pools.values():
        for parcel in pool['m_vecNpcDropParcels']:
            for group in parcel['m_vecNpcDropItemGroups']:
                reward_ids.update(row['m_nItemId'] for row in group['m_vecNpcDropItems'])
    audit = dict(npc_drop_client={'matches': []}, money_limits=limits, item_policies={})
    for template in reward_ids:
        key = str(template)
        if items[key]['kind'] == 'equipment':
            # 这些装备均由绑定掉落组发放，沿用普通装备的无时效交付。
            audit['item_policies'][key] = dict(binding=0, expire_type=0, expire_duration=0,
                                              expire_type2=0, expire_duration2=0, count_limit_id=0,
                                              expire_cron_bytes=[], expire_cron2_bytes=[])
        else:
            policy = policies[key]
            audit['item_policies'][key] = dict(policy, expire_cron_bytes=policy['expire_cron'],
                                              expire_cron2_bytes=policy['expire_cron2'])
    rules = {template: compile_cached(scripts[str(template)], items, audit, decoded_pools=pools,
                                      restored_lifetimes=source['silver_lifetimes'])
             for template in targets}
    trade = scripts[str(trade_box)]
    expected = 'if ' + ' elseif '.join(f'CheckActorMinLevel({level}) then LuaActorUseRandomBox({pool_id})'
                                       for level, pool_id in reversed(trade_bands[1:]))
    expected += f' else LuaActorUseRandomBox({trade_bands[0][1]}) end'
    if trade['other_effect'] != expected:
        raise ValueError('贸易通鉴礼盒原分档改变。')
    variants = []
    ceilings = [level-1 for level, _ in trade_bands[1:]] + [200]
    for (minimum, pool_id), maximum in zip(trade_bands, ceilings, strict=True):
        rule = compile_cached(dict(trade, other_effect=f'LuaActorUseRandomBox({pool_id})'),
                              items, audit, decoded_pools=pools)
        variants.append(dict(min_level=minimum, max_level=maximum, rule=dict(rule, script=expected)))
    rules[trade_box] = dict(variants[-1]['rule'], level_variants=variants)
    xiuwei_limits = json.loads(XIUWEI_LIMIT_SOURCE.read_bytes())['tables']['xiuwei_limits']
    rules[150019] = compile_xiuwei(scripts['150019'], items, {150019: policies['150019']['binding']}, xiuwei_limits)
    return rules
