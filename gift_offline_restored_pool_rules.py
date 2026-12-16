"""完整分表奖池的本地直领、显式绑定和原子开箱；不补造缺失奖励。"""
from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'static/gifts/offline_restored_pools_20261207.json'
SOURCE_SHA256 = 'f613fc00294e9e9a7d97ed2e87054d1dbba1eece2920007611ff1d09e5277bad'
POLICY = 'approved646-original-split-pools-explicit-binding-atomic-direct-v1'


def prepare_pools(originals, policies, bindings):
    pools = deepcopy(originals)
    bindings = deepcopy(bindings)
    for pid, pool in pools.items():
        pool.update(is_limitplay=0, m_enDispatchMode=0, m_fDispatchParam1=1,
                    m_fDispatchParam2=1, m_bNeedCheckPickCondion=False)
        for pi, parcel in enumerate(pool['m_vecNpcDropParcels']):
            if parcel['m_eDurationType'] == 1:
                parcel['m_eDurationType'] = 0
            for gi, group in enumerate(parcel['m_vecNpcDropItemGroups']):
                for ii, node in enumerate(group['m_vecNpcDropItems']):
                    if node['m_enType'] in (0, 1):
                        target = policies[str(node['m_nItemId'])]
                        explicit = pool['m_bBound'] or parcel['m_bBound'] or group['m_bBound'] or node['m_bBound']
                        if not explicit and target['binding'] != 2 and any(part[field] for part in (pool, group) for field in ('m_iBoundSvrLevel', 'm_iBoundSealLevel')):
                            bindings.setdefault(pid, {}).setdefault(f'{pi}:{gi}:{ii}', False)
    return pools, bindings


def compile_source(row, items, audit, pools, restored, limits, *, conditional_bindings):
    from gift_offline_dynamic_pool_rules import compile_source as compile_dynamic
    original = row
    free = re.fullmatch(r'return JudgeActorFreeBag[(]([0-9]+)[)]', row['condition'])
    can = re.fullmatch(r'return LuaCanActorUseRandomBox[(]([0-9]+)[)]', row['condition'])
    if free or can:
        row = dict(row, condition='')
    if can and re.fullmatch(r'LuaActorUseRandomBox[(]' + can[1] + r'[)];?', row['other_effect']) is None:
        raise ValueError('original_pool_eligibility_condition_identity_mismatch')
    batch = re.fullmatch(r'LuaActorUseRandomBox[(]([0-9]+),true,GetItemBatchUseCount[(][)][)]', row['other_effect'])
    if batch:
        if row['other_batch_effect'] or row['batch_max'] <= 1:
            raise ValueError('original_counted_random_box_batch_contract_changed')
        pools = deepcopy(pools)
        pools[int(batch[1])]['m_bBound'] = True
        row = dict(row, other_effect=f'LuaActorUseRandomBox({batch[1]})', batch_max=1)
    rule = compile_dynamic(row, items, audit, pools, restored, limits, conditional_bindings=conditional_bindings)
    branches = rule.get('power_variants', [rule])
    for branch in branches:
        branch.update(script=original['other_effect'], condition=original['condition'],
                      batch_script=original['other_batch_effect'], batch_max=original['batch_max'],
                      offline_restored_policy=POLICY, original_server_equivalence=False)
        if free:
            branch['required_free_slots'] = int(free[1])
        if can:
            branch['offline_pool_eligibility'] = 'actual_atomic_reward_and_source_preflight_no_unknown_server_quota'
        if batch:
            branch['cached_batch'] = True
    rule.update(script=original['other_effect'], condition=original['condition'],
                batch_script=original['other_batch_effect'], batch_max=original['batch_max'],
                offline_restored_policy=POLICY, original_server_equivalence=False)
    return rule


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Frozen restored split-pool resources changed')
    return json.loads(raw)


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
            raise ValueError('Original restored-pool item policy changed:' + key)
        if key not in items:
            items[key] = dict(kind=frozen['kind'])
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    audit.update(item_policies=policies, npc_drop_client=dict(matches=[]))
    if audit['money_limits'] != data['money_limits']:
        raise ValueError('Original restored-pool money limits changed')
    pools = {int(key): deepcopy(entry['pool']) for key, entry in data['pools'].items()}
    for pool in pools.values():
        for parcel in pool['m_vecNpcDropParcels']:
            for group in parcel['m_vecNpcDropItemGroups']:
                if group['m_nItemListId']:
                    if group['m_vecNpcDropItems']:
                        raise ValueError('Mixed original restored-pool item references')
                    group['m_vecNpcDropItems'] = data['drop_item_lists'][str(group['m_nItemListId'])]
                    group['m_nItemListId'] = 0
    pools, bindings = prepare_pools(pools, policies, {int(k):v for k,v in data['conditional_bindings'].items()})
    restored = {key: {field: value[field] or 0 for field in LIFETIME[:-1]} for key,value in lifetime_rules().items()}
    limits = dict(inventory_resources()['item_use_limits'])
    limits.update({key: value['id'] for key,value in registered_source_lifetimes()['item_use_limits'].items()})
    limits = {int(key):value for key,value in limits.items()}
    compiled = {}
    for key, entry in data['sources'].items():
        if rows[key] != entry['row']:
            raise ValueError('Original restored-pool source changed:' + key)
        rule = compile_source(rows[key], items, audit, pools, restored, limits, conditional_bindings=bindings)
        if rule != entry['expected_rule']:
            raise ValueError('Restored-pool compiled contract changed:' + key)
        compiled[key] = rule
    if compiled.keys() & catalog['items'].keys():
        raise ValueError('Restored-pool source already registered')
    catalog['items'].update(compiled)
    for key in compiled:
        catalog['unsupported'].pop(key, None)
