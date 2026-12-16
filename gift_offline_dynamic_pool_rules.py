"""原动态功力分支与奖池绑定；复用获批本地功力输入及奖励事务。"""
from copy import deepcopy
from functools import cache
from fractions import Fraction
from hashlib import sha256
from math import gcd, lcm
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'static/gifts/offline_dynamic_pool_20261207.json'
SOURCE_SHA256 = '08ce60fe5b1b498b03028ebd34e1ebf4bd412688ce1b810ea868f4ad9abed8be'
STONE_SOURCE = SOURCE.with_name('yulingong_stone_original_pools_20261211.json')
STONE_SOURCE_SHA256 = 'e6c9bdfa2c5f8d11f4aaf1cf37ccbc4926bd5dbc0809c6f6fb662bb598afb7ef'


def compile_source(row, items, audit, pools, restored, limits, *, conditional_bindings):
    from gift_dynamic_power_rules import split_source
    from gift_offline_controlled_rules import compile_source as compile_controlled
    from gift_cached_random_rules import compile_cached

    dynamic = 'LuaGetServerTopAvgRecord' in row['other_effect']
    parsed = split_source(row) if dynamic else dict(scripts=[row['other_effect']])
    if dynamic and parsed['kind'] != 'branch_script':
        raise ValueError('expected_original_dynamic_reward_branches')
    if row['batch_max'] > 1:
        if row['other_batch_effect'].replace('LuaActorBatchUseRandomBox(', 'LuaActorUseRandomBox(') != row['other_effect']:
            raise ValueError('original_dynamic_batch_differs_from_single')
    elif row['other_batch_effect']:
        raise ValueError('unexpected_original_dynamic_batch_script')
    branches = []
    for script in parsed['scripts']:
        call = re.fullmatch(r'\s*LuaActorUseRandomBox\(\s*(\d+)\s*(?:,\s*(true|false)\s*)?\)\s*;?\s*', script)
        if dynamic and call is None:
            raise ValueError('expected_complete_original_dynamic_pool_call')
        pids = set(map(int, re.findall(r'LuaActorUseRandomBox\(\s*(\d+)', script)))
        decoded = {pid: deepcopy(pools[pid]) for pid in pids}
        force_bound = call is not None and call[2] == 'true'
        if call is not None and call[2] is not None:
            if '历史最高功力小于' not in row['explain'] or '奖励将变为绑定状态' not in row['explain']:
                raise ValueError('original_dynamic_binding_description_missing')
            if force_bound:
                decoded[int(call[1])]['m_bBound'] = True
        parcel_choices = {}
        for pid, pool in decoded.items():
            parcels = pool['m_vecNpcDropParcels']
            if any(p['m_fPosibility'] != 1 for p in parcels):
                if (pool['m_eGroupType'] != 0 or pool['m_fPosibility'] != 1 or len(parcels) < 2
                        or not all(0 < p['m_fPosibility'] <= 1 for p in parcels)):
                    raise ValueError('unsupported_original_probability_parcels')
                fractions = [Fraction.from_float(p['m_fPosibility']) for p in parcels]
                denominator = lcm(*(f.denominator for f in fractions))
                weights = [f.numerator * (denominator // f.denominator) for f in fractions]
                divisor = weights[0]
                for weight in weights[1:]:
                    divisor = gcd(divisor, weight)
                weights = [w // divisor for w in weights]
                parcel_choices[pid] = dict(weights=weights, total=sum(weights),
                    local_policy='approved646-exclusive-original-parcel-relative-weights',
                    source_probabilities=[p['m_fPosibility'] for p in parcels])
                for parcel in parcels:
                    parcel['m_fPosibility'] = 1.
        part = dict(row, condition='' if dynamic else row['condition'],
            other_effect=f'LuaActorUseRandomBox({int(call[1])})' if call else script, other_batch_effect='')
        controlled = any(group['m_nDropCtrlId'] or any(node['m_nIndepDropCtrlId'] for node in group['m_vecNpcDropItems'])
            for pool in decoded.values() for parcel in pool['m_vecNpcDropParcels'] for group in parcel['m_vecNpcDropItemGroups'])
        if controlled and parcel_choices:
            raise ValueError('controlled_probability_parcel_combination_not_restored')
        if controlled:
            rule = compile_controlled(part, items, audit, decoded, restored, limits, conditional_bindings=conditional_bindings)
        else:
            rule = compile_cached(part, items, audit, decoded_pools=decoded, restored_lifetimes=restored,
                restored_use_limits=limits, allow_random_counts=True, conditional_bindings=conditional_bindings,
                additional_money_types=(5, 11, 17))
        for pool in rule['cached_pools']:
            if pool['pool_id'] in parcel_choices:
                pool['parcel_choice'] = parcel_choices[pool['pool_id']]
        rule.update(script=row['other_effect'], condition=row['condition'], batch_script=row['other_batch_effect'],
            batch_max=row['batch_max'], offline_dynamic_force_bound=force_bound)
        if row['batch_max'] > 1 and not controlled:
            rule['cached_batch'] = True
        branches.append(rule)
    if not dynamic:
        result = branches[0]
        result['offline_dynamic_policy'] = 'approved646-original-cached-program-v1'
        result['original_server_equivalence'] = False
        return result
    if len(branches) != 2:
        raise ValueError('original_dynamic_reward_branch_count')
    if any(', true)' in s or ', false)' in s for s in parsed['scripts']):
        if not (not branches[0]['offline_dynamic_force_bound'] and branches[1]['offline_dynamic_force_bound']):
            raise ValueError('original_dynamic_binding_branch_order_changed')
    result = dict(branches[0], power_gate=dict(header=parsed['header'], comparison='>=', kind=parsed['kind']), power_variants=branches)
    result['offline_dynamic_policy'] = 'approved646-original-power-branches-v1'
    result['original_server_equivalence'] = False
    return result


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Frozen dynamic gift resources changed')
    return json.loads(raw)


def compile_yulingong_stone(row, items, audit, restored, limits):
    from yulingong_season import STONE_GIFT, STONE_SEASON_NOTICE

    condition = ('if LuaYLGIsInValidSeason() then return true else '
                 f'LuaSendNotice("{STONE_SEASON_NOTICE}") return false end')
    if row['id'] != STONE_GIFT or row['condition'] != condition or row['batch_max'] != 1:
        raise ValueError('溟泉石母原赛季条件已变更')
    raw = STONE_SOURCE.read_bytes()
    if sha256(raw).hexdigest() != STONE_SOURCE_SHA256:
        raise ValueError('溟泉石母原奖池已变更')
    pools = {int(key): pool for key, pool in json.loads(raw)['pools'].items()}
    for pool in pools.values():
        # 背包开盒按个人直发；练习禁掉落由宿主按真实羽林宫场景检查。
        pool.update(m_enDispatchMode=0, m_fDispatchParam1=1., m_training_nodrop=False)
    rule = compile_source(dict(row, condition=''), items, audit, pools, restored, limits,
                          conditional_bindings={})
    if [branch['cached_pools'][0]['pool_id'] for branch in rule['power_variants']] != [2491, 2490]:
        raise ValueError('溟泉石母原功力分支已变更')
    rule['condition'] = condition
    for branch in rule['power_variants']:
        branch['condition'] = condition
    return rule


def apply_rules(catalog):
    from gift_cached_random_rules import LIFETIME
    from gift_inventory_rules import resources as inventory_resources
    from native_item_lifetime import rules as lifetime_rules, registered_source_lifetimes
    data = resources()
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    for key, frozen in data['policies'].items():
        if policies[key] != frozen:
            raise ValueError('Original dynamic gift item policy changed:' + key)
        if key not in items:
            items[key] = dict(kind=frozen['kind'])
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    audit.update(item_policies=policies, npc_drop_client=dict(matches=[]))
    if audit['money_limits'] != data['money_limits']:
        raise ValueError('Original dynamic gift money limits changed')
    pools = {int(key): deepcopy(entry['pool']) for key, entry in data['pools'].items()}
    for pool in pools.values():
        pool.update(is_limitplay=0, m_enDispatchMode=0, m_fDispatchParam1=1, m_fDispatchParam2=1, m_bNeedCheckPickCondion=False)
        for parcel in pool['m_vecNpcDropParcels']:
            if parcel['m_eDurationType'] == 1:
                parcel['m_eDurationType'] = 0
            for group in parcel['m_vecNpcDropItemGroups']:
                if group['m_nItemListId']:
                    if group['m_vecNpcDropItems']:
                        raise ValueError('Mixed original dynamic gift item references')
                    group['m_vecNpcDropItems'] = data['drop_item_lists'][str(group['m_nItemListId'])]
                    group['m_nItemListId'] = 0
    restored = {key: {field: value[field] or 0 for field in LIFETIME[:-1]} for key, value in lifetime_rules().items()}
    limits = dict(inventory_resources()['item_use_limits'])
    limits.update({key: value['id'] for key, value in registered_source_lifetimes()['item_use_limits'].items()})
    limits = {int(key): value for key, value in limits.items()}
    bindings = {int(key): value for key, value in data['conditional_bindings'].items()}
    compiled = {}
    for key, entry in data['sources'].items():
        if rows[key] != entry['row']:
            raise ValueError('Original dynamic gift source changed:' + key)
        rule = compile_source(rows[key], items, audit, pools, restored, limits, conditional_bindings=bindings)
        if rule != entry['expected_rule']:
            raise ValueError('Original dynamic gift compiled contract changed:' + key)
        compiled[key] = rule
    from yulingong_season import STONE_GIFT
    key = str(STONE_GIFT)
    compiled[key] = compile_yulingong_stone(rows[key], items, audit, restored, limits)
    from fashion_coupon_event import compile_boxes
    compiled.update(compile_boxes(rows, items, policies, audit['money_limits']))
    if compiled.keys() & catalog['items'].keys():
        raise ValueError('Dynamic gift source already registered')
    catalog['items'].update(compiled)
    for key in compiled:
        catalog['unsupported'].pop(key, None)
