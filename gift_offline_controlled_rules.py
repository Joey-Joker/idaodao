"""646项已批准离线规则中的角色累计独控，复用原奖励事务。"""
from copy import deepcopy
import re

CONTROL_IDS = frozenset(('127', '302', '303', '304', '305', '306', '307', '290', '291', '292', '293', '294', '295', '393', '394', '395', '396',
                         '397', '398', '418', '419', '420', '421', '422', '423', '444', '445',
                         '446', '457', '458', '459', '466', '467', '468', '475', '502', '503', '504'))



CONTROL_IDS = CONTROL_IDS | frozenset(('260', '265', '266', '267', '268', '269', '288', '289', '454', '455', '456', '463', '464', '465', '519', '520', '521'))

CONTROL_IDS = CONTROL_IDS | frozenset(('327', '328', '329', '330', '331', '332', '333', '334', '335', '336', '337', '338', '555', '556', '557'))

def compile_source(row, items, audit, pools, restored, use_limits, *, conditional_bindings):
    from gift_cached_random_rules import compile_cached
    from gift_local_control_rules import MODE

    pool_ids = set(map(int, re.findall(r'LuaActorUseRandomBox\(\s*(\d+)', row['other_effect'])))
    decoded = {pid: deepcopy(pools[pid]) for pid in pool_ids}
    for pool in decoded.values():
        for parcel in pool['m_vecNpcDropParcels']:
            for group in parcel['m_vecNpcDropItemGroups']:
                group['m_nDropCtrlId'] = 0
                for node in group['m_vecNpcDropItems']:
                    node['m_nIndepDropCtrlId'] = 0
    rule = compile_cached(row, items, audit, decoded_pools=decoded, restored_lifetimes=restored,
        restored_use_limits=use_limits, allow_random_counts=True, conditional_bindings=conditional_bindings,
        additional_money_types=(5, 11, 17))
    for pool in rule['cached_pools']:
        original = pools[pool['pool_id']]
        for group in pool['groups']:
            old = original['m_vecNpcDropParcels'][group['parcel_index']]['m_vecNpcDropItemGroups'][group['group_index']]
            group['control_id'] = old['m_nDropCtrlId']
            for choice in group['choices']:
                choice['control_id'] = old['m_vecNpcDropItems'][choice['index']]['m_nIndepDropCtrlId']
            group['control_ids'] = sorted(({group['control_id']} | {c['control_id'] for c in group['choices']}) - {0})
    rule.update(mode=MODE, batch_script=row['other_batch_effect'], batch_max=row['batch_max'],
        local_control_policy='approved646_original_weights_role_cumulative_control_ids_no_unknown_global_quota')
    return rule
