"""完整原奖池、已批准DATE规则与原共享限次的整批接入。"""
from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'static/gifts/offline_lifetime_limit_followup_20261207.json'
SOURCE_SHA256 = 'db4a071c2e7f85274e86c413a1cde6b2888ef30c40339ab8160346cccfe6c189'


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Frozen gift lifetime and count-limit resources changed')
    return json.loads(raw)


def apply_rules(catalog):
    from gift_cached_random_rules import LIFETIME
    from gift_inventory_rules import resources as inventory_resources
    from gift_offline_dynamic_pool_rules import compile_source
    from native_identity_cook_boxes import resources as shared_resources
    from native_item_lifetime import rules as lifetime_rules, registered_source_lifetimes

    data = resources()
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    for key, frozen in data['policies'].items():
        if policies[key] != frozen:
            raise ValueError('Original gift lifetime or limit policy changed:' + key)
        if key not in items:
            items[key] = dict(kind=frozen['kind'])
    inventory = inventory_resources()
    for field in ('date_lifetimes', 'timed_lifetimes', 'item_use_limits'):
        for key, value in data['registered_metadata'][field].items():
            if inventory[field][key] != value:
                raise ValueError('Registered original gift metadata changed:' + key)
    shared = shared_resources()['limits']
    if any(shared[key] != row for key, row in data['count_limit_rows'].items()):
        raise ValueError('Original shared item count-limit table changed')
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    audit.update(item_policies=policies, npc_drop_client=dict(matches=[]))
    pools = {int(key): deepcopy(value['pool']) for key, value in data['pools'].items()}
    for pool in pools.values():
        pool.update(is_limitplay=0, m_enDispatchMode=0, m_fDispatchParam1=1, m_fDispatchParam2=1, m_bNeedCheckPickCondion=False)
        for parcel in pool['m_vecNpcDropParcels']:
            if parcel['m_eDurationType'] == 1:
                parcel['m_eDurationType'] = 0
            for group in parcel['m_vecNpcDropItemGroups']:
                if group['m_nItemListId']:
                    if group['m_vecNpcDropItems']:
                        raise ValueError('Mixed inline and referenced gift rewards')
                    group['m_vecNpcDropItems'] = data['drop_item_lists'][str(group['m_nItemListId'])]
                    group['m_nItemListId'] = 0
    restored = {key: {field: value[field] or 0 for field in LIFETIME[:-1]} for key, value in lifetime_rules().items()}
    limits = dict(inventory['item_use_limits'])
    limits.update({key: value['id'] for key, value in registered_source_lifetimes()['item_use_limits'].items()})
    limits = {int(key): value for key, value in limits.items()}
    bindings = {int(key): value for key, value in data['conditional_bindings'].items()}
    compiled = {}
    for key, entry in data['sources'].items():
        if rows[key] != entry['row']:
            raise ValueError('Original gift source changed:' + key)
        rule = compile_source(rows[key], items, audit, pools, restored, limits, conditional_bindings=bindings)
        limit_id = policies[key]['count_limit_id']
        if limit_id:
            rule['item_use_limit'] = shared[str(limit_id)]
        if rule != entry['expected_rule']:
            raise ValueError('Original lifetime/limit gift contract changed:' + key)
        compiled[key] = rule
    # 离线版的无档位联盟礼盒沿用同名高档奖池，保留本盒独立的使用条件。
    key = '10512052'
    high = rows['10512060']
    if rows[key] != dict(high, id=int(key), other_effect='') or policies[key]['count_limit_id']:
        raise ValueError('联盟·修罗城礼盒的原始开盒条件已变化')
    source = dict(rows[key], other_effect=high['other_effect'])
    rule = compile_source(source, items, audit, pools, restored, limits, conditional_bindings=bindings)
    rule.update(script='', gift_label='联盟高档礼盒',
                policy='八十级起每盒获得八级琢磨材料四百份、碎银三百金、心法注解残篇·锻两份和心法注解残篇·炼武一份。本盒无每周限次。')
    compiled[key] = rule
    if compiled.keys() & catalog['items'].keys():
        raise ValueError('Gift lifetime/limit source already registered')
    catalog['items'].update(compiled)
    for key in compiled:
        catalog['unsupported'].pop(key, None)
