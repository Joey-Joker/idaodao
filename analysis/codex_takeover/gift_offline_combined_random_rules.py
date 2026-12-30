"""完整原奖池的离线直领、固定绑定与角色累计独控。"""
from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'static/gifts/offline_combined_random_20261207.json'
SOURCE_SHA256 = 'e6742cd286d190eb774578666c2009bcc0a498ec1e42b231f2f3a04d391a458a'


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Frozen combined offline random gift resources changed')
    return json.loads(raw)


def compile_sources(data, rows, items, audit, restored, limits):
    from gift_cached_random_rules import compile_cached
    from gift_offline_controlled_rules import compile_source as compile_controlled

    pools = {int(key): deepcopy(entry['pool']) for key, entry in data['pools'].items()}
    for pool in pools.values():
        pool.update(is_limitplay=0, m_enDispatchMode=0, m_fDispatchParam1=1,
            m_fDispatchParam2=1, m_bNeedCheckPickCondion=False)
        for parcel in pool['m_vecNpcDropParcels']:
            if parcel['m_eDurationType'] == 1:
                parcel['m_eDurationType'] = 0
            for group in parcel['m_vecNpcDropItemGroups']:
                if group['m_nItemListId']:
                    if group['m_vecNpcDropItems']:
                        raise ValueError('Mixed combined offline reward references')
                    group['m_vecNpcDropItems'] = data['drop_item_lists'][str(group['m_nItemListId'])]
                    group['m_nItemListId'] = 0
    bindings = {int(key): value for key, value in data['conditional_bindings'].items()}
    compiled = {}
    for key, entry in data['sources'].items():
        if rows[key] != entry['row']:
            raise ValueError('Original combined offline source changed: ' + key)
        if entry['controlled']:
            rule = compile_controlled(rows[key], items, audit, pools, restored, limits,
                conditional_bindings=bindings)
        else:
            rule = compile_cached(rows[key], items, audit, decoded_pools=pools,
                restored_lifetimes=restored, restored_use_limits=limits,
                allow_random_counts=True, conditional_bindings=bindings,
                additional_money_types=(5, 11, 17))
        rule.update(offline_combined_policy=data['local_policy']['id'],
            original_server_distribution_equivalence=False)
        if rule != entry['expected_rule']:
            raise ValueError('Combined offline compiled contract changed: ' + key)
        compiled[key] = rule
    return compiled


def apply_rules(catalog):
    from gift_cached_random_rules import LIFETIME
    from gift_inventory_rules import resources as inventory_resources
    from native_item_lifetime import rules as lifetime_rules, registered_source_lifetimes

    data = resources()
    if not data['local_policy']['approved']:
        raise ValueError('Combined offline gift policy requires authorization')
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    for key, frozen in data['policies'].items():
        if policies[key] != frozen:
            raise ValueError('Original combined offline item policy changed: ' + key)
        if key not in items:
            items[key] = dict(kind=frozen['kind'])
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    if audit['money_limits'] != data['money_limits']:
        raise ValueError('Original combined offline money limits changed')
    audit.update(item_policies=policies, npc_drop_client=dict(matches=[]))
    restored = {key: {field: row[field] or 0 for field in LIFETIME[:-1]}
        for key, row in lifetime_rules().items()}
    limits = dict(inventory_resources()['item_use_limits'])
    limits.update({key: row['id'] for key, row in registered_source_lifetimes()['item_use_limits'].items()})
    limits = {int(key): value for key, value in limits.items()}
    for key, frozen in data['registered_lifetimes'].items():
        if restored[key] != frozen:
            raise ValueError('Combined offline registered lifetime changed: ' + key)
    for key, frozen in data['registered_use_limits'].items():
        if limits[int(key)] != frozen:
            raise ValueError('Combined offline registered use limit changed: ' + key)
    compiled = compile_sources(data, rows, items, audit, restored, limits)
    if compiled.keys() & catalog['items'].keys():
        raise ValueError('Combined offline sources already registered')
    catalog['items'].update(compiled)
    for key in compiled:
        catalog['unsupported'].pop(key, None)
