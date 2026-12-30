"""冻结礼包的个人直领替代：完整原奖池、明确范围及审批边界。"""
from copy import deepcopy
from functools import cache, partial
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'static/gifts/offline_personal_distribution31_20261207.json'
SOURCE_SHA256 = '2622cd3fe597de9cef42a002a8e7b82d74d95e3891677c71a74bd075cdcb650b'


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Frozen personal distribution gift resources changed')
    return json.loads(raw)


def apply_rules(catalog):
    from gift_cached_random_rules import CLIENT_POOL_SHA256, CLIENT_POOL_SOURCE, LIFETIME, compile_cached
    from gift_decoded_cached_rules import QINGLONG_RECRUIT_GIFT, QINGLONG_RECRUIT_POOL
    from gift_dynamic_power_rules import compile_source
    from gift_inventory_rules import resources as inventory_resources
    from native_item_lifetime import rules as lifetime_rules, registered_source_lifetimes

    data = resources()
    if not data['approved']:
        raise ValueError('Personal distribution gift policy requires user approval')
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    for key, frozen in data['policies'].items():
        if policies[key] != frozen:
            raise ValueError('Original personal distribution item policy changed: ' + key)
        if key not in items:
            items[key] = dict(kind=frozen['kind'])
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    if audit['money_limits'] != data['money_limits']:
        raise ValueError('Original personal distribution money limits changed')
    audit.update(item_policies=policies, npc_drop_client=dict(matches=[]))
    inventory = inventory_resources()
    bindings = {}
    for key, frozen in data['binding_proofs'].items():
        if inventory['binding_proofs'][key] != frozen:
            raise ValueError('Original personal distribution binding proof changed: ' + key)
        bindings[int(key)] = {coordinate: proof['bound'] for coordinate, proof in frozen.items()}
    restored = {key: {field: row[field] or 0 for field in LIFETIME[:-1]}
        for key, row in lifetime_rules().items()}
    limits = dict(inventory['item_use_limits'])
    limits.update({key: row['id'] for key, row in registered_source_lifetimes()['item_use_limits'].items()})
    limits = {int(key): value for key, value in limits.items()}
    for key, frozen in data['registered_lifetimes'].items():
        if restored[key] != frozen:
            raise ValueError('Personal distribution registered lifetime changed: ' + key)
    for key, frozen in data['registered_use_limits'].items():
        if limits[int(key)] != frozen:
            raise ValueError('Personal distribution registered use limit changed: ' + key)
    pools = {int(key): deepcopy(entry['pool']) for key, entry in data['pools'].items()}
    original_pools = CLIENT_POOL_SOURCE.read_bytes()
    if sha256(original_pools).hexdigest() != CLIENT_POOL_SHA256:
        raise ValueError('Original client box pool evidence changed')
    pools[QINGLONG_RECRUIT_POOL], = (row for row in json.loads(original_pools)
                                   if row['m_nId'] == QINGLONG_RECRUIT_POOL)
    for pool in pools.values():
        pool['is_limitplay'] = 0
        pool.update(m_enDispatchMode=0, m_fDispatchParam1=1, m_fDispatchParam2=1,
            m_bNeedCheckPickCondion=False)
        for parcel in pool['m_vecNpcDropParcels']:
            if parcel['m_eDurationType'] == 1:
                parcel['m_eDurationType'] = 0
            for group in parcel['m_vecNpcDropItemGroups']:
                if group['m_nItemListId']:
                    if group['m_vecNpcDropItems']:
                        raise ValueError('Mixed personal distribution reward references')
                    group['m_vecNpcDropItems'] = data['original_drop_item_lists'][str(group['m_nItemListId'])]
                    group['m_nItemListId'] = 0
    compile_direct = partial(compile_cached, items=items, audit=audit, decoded_pools=pools,
        restored_lifetimes=restored, restored_use_limits=limits,
        allow_random_counts=True, conditional_bindings=bindings, additional_money_types=(5, 11))
    compiled = {}
    for key, entry in data['sources'].items():
        if rows[key] != entry['row']:
            raise ValueError('Original personal distribution source changed: ' + key)
        if entry['compiler'] == 'dynamic_power':
            rule = compile_source(rows[key], items, audit, pools, restored, limits,
                allow_random_counts=True, conditional_bindings=bindings, additional_money_types=(5, 11))
        else:
            rule = compile_direct(rows[key])
        rule.update(personal_distribution_policy='local-personal-direct-distribution-v1',
            original_server_distribution_equivalence=False)
        if rule != entry['candidate_rule']:
            raise ValueError('Personal distribution compiled contract changed: ' + key)
        compiled[key] = rule

    recruitment_key = str(QINGLONG_RECRUIT_GIFT)
    row = rows[recruitment_key]
    if (row['other_effect'], row['condition'], row['other_batch_effect'], row['batch_max']) != (
            f'LuaActorUseRandomBox({QINGLONG_RECRUIT_POOL})', '', '', 1):
        raise ValueError('Original Qinglong recruitment gift use changed')
    rule = compile_direct(row)
    rule.update(personal_distribution_policy=data['local_policy']['id'],
        original_server_distribution_equivalence=False)
    compiled[recruitment_key] = rule
    catalog['items'].update(compiled)
    for key in compiled:
        catalog['unsupported'].pop(key, None)
