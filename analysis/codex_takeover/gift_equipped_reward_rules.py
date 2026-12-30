"""Original career rewards filtered by the worn PVP/PVE page and value level."""
from copy import deepcopy
from functools import cache
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'static/gifts/offline_equipped_rewards_20261207.json'
SOURCE_SHA256 = '96f4bd30f6a26e1260762456eef8f39c35d5a594fd49bdb8a9128531b5471ded'
FIELDS = ('m_nValueLevelMin', 'm_nValueLevelMax', 'm_eEquipPosition', 'm_eEquipType')


@cache
def equipment_values():
    fields = json.loads((ROOT / 'static/items/item_resource_fields.json').read_bytes())
    field, = [row for row in fields if row['name'] == 'nValueLV']
    if (field['offset'], field['size']) != (20, 4):
        raise ValueError('Original equipment value-level layout changed')
    doc = json.loads((ROOT / 'static/equipment/catalog.json').read_bytes())
    return {key: dict(level=struct.unpack_from('<i', bytes.fromhex(row['raw_hex']), 20)[0],
                     equip_type=row['equip_type'], positions=row['allowed_slots'])
            for key, row in doc['items'].items()}


def compile_equipped(row, items, audit, pools, restored, limits, *, conditional_bindings):
    from gift_reward_program_rules import compile_source
    clean = deepcopy(pools)
    filters = {}
    chances = {}
    for pid, pool in clean.items():
        if pool['m_fPosibility'] != 1:
            chance = Fraction.from_float(pool['m_fPosibility'])
            if not 0 <= chance <= 1:
                raise ValueError('Invalid original pool probability')
            chances[pid] = dict(numerator=chance.numerator, denominator=chance.denominator)
            pool['m_fPosibility'] = 1.
        for pi, parcel in enumerate(pool['m_vecNpcDropParcels']):
            for gi, group in enumerate(parcel['m_vecNpcDropItemGroups']):
                for ii, node in enumerate(group['m_vecNpcDropItems']):
                    if any(node[field] for field in FIELDS):
                        if not (node['m_enType'] in (0, 1) and node['m_nValueLevelMin'] >= 1
                                and node['m_nValueLevelMax'] >= 0 and 0 <= node['m_eEquipPosition'] <= 12
                                and node['m_eEquipType'] in (0, 1)):
                            raise ValueError('Unsupported original equipped reward filter')
                        if node['m_enType'] == 1:
                            target = equipment_values()[str(node['m_nItemId'])]
                            if target['equip_type'] != node['m_eEquipType'] + 1 or node['m_eEquipPosition'] not in target['positions']:
                                raise ValueError('Original equipment page/position evidence disagrees')
                        filters[(pid, pi, gi, ii)] = {field: node[field] for field in FIELDS}
                        for field in FIELDS:
                            node[field] = 0
    rule = compile_source(row, items, audit, clean, restored, limits, conditional_bindings=conditional_bindings)
    for leaf in rule['script_leaves']:
        for pool in leaf.get('cached_pools', []):
            if pool['pool_id'] in chances:
                pool['original_probability'] = chances[pool['pool_id']]
                leaf['original_pool_preflight'] = True
            for group in pool['groups']:
                for choice in group['choices']:
                    identity = (pool['pool_id'], group['parcel_index'], group['group_index'], choice['index'])
                    if identity in filters:
                        choice['equipped_filter'] = filters[identity]
                        leaf['original_pool_preflight'] = True
    rule['offline_equipped_policy'] = 'approved646-original-worn-page-and-inclusive-value-level-v1'
    if 'GetActorCareer' in row['other_effect']:
        rule['program_careers'] = sorted(set(map(int, re.findall(r'GetActorCareer[(][)]\s*==\s*([0-9]+)', row['other_effect']))))
    rule['original_server_equivalence'] = False
    return rule


def prepare_original_pools(leaf, equipped, randbelow):
    from native_purchase_store import PurchaseError
    values = equipment_values()
    worn = {(item.container, item.position): values[str(item.template_id)] for item in equipped if item.container in (1, 8) and item.position <= 12}
    result = deepcopy(leaf)
    active_pools, outcomes = [], []
    for pool in result['cached_pools']:
        chance = pool.get('original_probability')
        if chance is not None:
            ticket = randbelow(chance['denominator'])
            passed = ticket < chance['numerator']
            outcomes.append(dict(pool_id=pool['pool_id'], original_probability=chance, ticket=ticket, awarded=passed))
            if not passed:
                continue
        for group in pool['groups']:
            selected = []
            for choice in group['choices']:
                condition = choice.get('equipped_filter')
                if condition is not None:
                    page = 1 if condition['m_eEquipType'] == 0 else 8
                    current = worn.get((page, condition['m_eEquipPosition']))
                    if current is None:
                        continue
                    low, high = condition['m_nValueLevelMin'], condition['m_nValueLevelMax']
                    if current['level'] < low or high and current['level'] > high:
                        continue
                selected.append(choice)
            if not selected:
                raise PurchaseError('No original reward matches the currently worn equipment page and value level')
            group['choices'] = selected
            group['total_weight'] = sum(choice['weight'] for choice in selected)
        active_pools.append(pool)
    result['cached_pools'] = active_pools
    return result, outcomes


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Frozen equipped reward resource changed')
    return json.loads(raw)


def apply_rules(catalog):
    from gift_cached_random_rules import LIFETIME
    from gift_inventory_rules import resources as inventory_resources
    from gift_offline_restored_pool_rules import prepare_pools
    from native_item_lifetime import rules as lifetime_rules, registered_source_lifetimes
    data = resources()
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    for key, frozen in data['policies'].items():
        if policies[key] != frozen:
            raise ValueError('Original equipped reward item policy changed: ' + key)
        items.setdefault(key, dict(kind=frozen['kind']))
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    if audit['money_limits'] != data['money_limits']:
        raise ValueError('Original equipped reward wallet limits changed')
    audit.update(item_policies=policies, npc_drop_client=dict(matches=[]))
    pools = {int(key): deepcopy(pool) for key, pool in data['pools'].items()}
    for pool in pools.values():
        for parcel in pool['m_vecNpcDropParcels']:
            for group in parcel['m_vecNpcDropItemGroups']:
                if group['m_nItemListId']:
                    if group['m_vecNpcDropItems']:
                        raise ValueError('Mixed original equipped reward item references')
                    group['m_vecNpcDropItems'] = data['drop_item_lists'][str(group['m_nItemListId'])]
                    group['m_nItemListId'] = 0
    pools, bindings = prepare_pools(pools, policies, {int(k):v for k,v in data['conditional_bindings'].items()})
    restored = {key: {field: value[field] or 0 for field in LIFETIME[:-1]} for key, value in lifetime_rules().items()}
    limits = dict(inventory_resources()['item_use_limits'])
    limits.update({key: value['id'] for key, value in registered_source_lifetimes()['item_use_limits'].items()})
    limits = {int(key): value for key, value in limits.items()}
    for key, entry in data['sources'].items():
        if rows[key] != entry['row'] or key in catalog['items']:
            raise ValueError('Equipped reward source changed or already registered: ' + key)
        rule = compile_equipped(rows[key], items, audit, pools, restored, limits, conditional_bindings=bindings)
        if rule != entry['expected_rule']:
            raise ValueError('Original equipped reward compiled contract changed: ' + key)
        catalog['items'][key] = rule
        catalog['unsupported'].pop(key, None)
