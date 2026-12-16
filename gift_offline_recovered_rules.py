"""按完整原奖池和已批准的离线时效、功力规则接入整批来源。"""
from functools import cache
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'static/gifts/offline_recovered_batch_20261207.json'
SOURCE_SHA256 = '4a5a03eb62556cdafbf8f7a4745067fc71c4a60926fd54438a57a9bcafccf615'


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Frozen offline recovered gift batch changed')
    return json.loads(raw)


def date_lifetimes():
    return resources()['date_lifetimes']


def apply_rules(catalog):
    from gift_cached_random_rules import LIFETIME, compile_cached
    from gift_dynamic_power_rules import compile_source
    from gift_inventory_rules import resources as inventory_resources
    from native_item_lifetime import rules as lifetime_rules, registered_source_lifetimes

    data = resources()
    if not data['conditional_binding_policy_approved']:
        raise ValueError('Conditional binding gift policy requires user approval')
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    for key, policy in data['policies'].items():
        if policies[key] != policy:
            raise ValueError('Original offline recovered item policy changed: ' + key)
        if key not in items:
            items[key] = dict(kind=policy['kind'])
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    audit['item_policies'] = policies
    audit['npc_drop_client']['matches'] = []
    pools = {int(key): deepcopy(entry['row']) for key, entry in data['pools'].items()}
    for pid, pool in pools.items():
        # 冻结来源统一沿用获批的离线无未知全服配额规则；原选择值
        # 留在资源记录中，既不把它当次数，也不据其数值创造重置周期。
        pool['is_limitplay'] = 0
        for parcel in pool['m_vecNpcDropParcels']:
            for group in parcel['m_vecNpcDropItemGroups']:
                if group['m_nItemListId']:
                    if group['m_vecNpcDropItems']:
                        raise ValueError('Mixed offline recovered reward references')
                    group['m_vecNpcDropItems'] = data['drop_item_lists'][str(group['m_nItemListId'])]
                    group['m_nItemListId'] = 0
    restored = {k: {f: v[f] or 0 for f in LIFETIME[:-1]} for k, v in lifetime_rules().items()}
    limits = dict(inventory_resources()['item_use_limits'])
    limits.update({k: v['id'] for k, v in registered_source_lifetimes()['item_use_limits'].items()})
    limits = {int(k): v for k, v in limits.items()}
    compiled = {}
    for key, entry in data['sources'].items():
        if rows[key] != entry['row']:
            raise ValueError('Original offline recovered source changed: ' + key)
        if entry['compiler'] in ('dynamic_power', 'dynamic_local_control'):
            rule = compile_source(rows[key], items, audit, pools, restored, limits,
                allow_random_counts=True,
                conditional_bindings={int(k): v for k, v in data['conditional_bindings'].items()},
                additional_money_types=(5, 11, 17), local_controls=entry['compiler'] == 'dynamic_local_control')
        elif entry['compiler'] == 'source_bound_power':
            from gift_source_binding_rules import compile_source as compile_source_binding
            rule = compile_source_binding(rows[key], items, audit, pools, restored, limits,
                conditional_bindings={int(k): v for k, v in data['conditional_bindings'].items()})
        elif entry['compiler'] == 'original_level_or_capacity':
            from gift_conditional_binding_batch_rules import compile_source as compile_original_branch
            rule = compile_original_branch(rows[key], items, audit, pools, restored, limits,
                conditional_bindings={int(k): v for k, v in data['conditional_bindings'].items()})
        elif entry['compiler'] == 'local_control':
            from gift_offline_controlled_rules import compile_source as compile_controlled
            rule = compile_controlled(rows[key], items, audit, pools, restored, limits,
                conditional_bindings={int(k): v for k, v in data['conditional_bindings'].items()})
        else:
            rule = compile_cached(rows[key], items, audit, decoded_pools=pools,
                restored_lifetimes=restored, restored_use_limits=limits, allow_random_counts=True,
                conditional_bindings={int(k): v for k, v in data['conditional_bindings'].items()},
                additional_money_types=(5, 11, 17))
        if rule != entry['expected_rule']:
            raise ValueError('Offline recovered gift compiled contract changed: ' + key)
        compiled[key] = rule
    catalog['items'].update(compiled)
    for key in compiled:
        catalog['unsupported'].pop(key, None)
