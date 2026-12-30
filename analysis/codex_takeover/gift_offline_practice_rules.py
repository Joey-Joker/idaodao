"""已授权离线玩法修正：原奖池参数、熟练度快照与原奖励事务。"""
from copy import deepcopy
from fractions import Fraction
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'static/gifts/offline_practice_pools_20261207.json'
SOURCE_SHA256 = '9e7de5d59355023a27876aa289a53455d7845e4027adb6e61b9ec384f8857f0e'
POLICY = 'approved646-local-practice-relative-group-probability-v1'


def compile_source(row, items, audit, pools, restored, limits, *, conditional_bindings):
    from gift_offline_dynamic_pool_rules import compile_source as compile_original
    bindings = deepcopy(conditional_bindings)
    pids = set(map(int, re.findall(r'LuaActorUseRandomBox\(\s*(\d+)', row['other_effect'])))
    decoded = {pid: deepcopy(pools[pid]) for pid in pids}
    boolean_pools = set(map(int, re.findall(r'LuaActorUseRandomBox\(\s*(\d+)\s*,\s*false\s*\)', row['other_effect'])))
    if boolean_pools:
        if '历史最高功力小于' not in row['explain'] or '奖励将变为绑定状态' not in row['explain']:
            raise ValueError('original_practice_gift_boolean_binding_description_missing')
        for pid in boolean_pools:
            for pi, parcel in enumerate(decoded[pid]['m_vecNpcDropParcels']):
                for gi, group in enumerate(parcel['m_vecNpcDropItemGroups']):
                    for ii, node in enumerate(group['m_vecNpcDropItems']):
                        coordinate = f'{pi}:{gi}:{ii}'
                        bindings.setdefault(pid, {}).setdefault(coordinate, False)
    for pool in decoded.values():
        if pool['m_ePracticePlayType'] not in (-1, 6, 9):
            raise ValueError('unsupported_original_gift_practice_type')
        pool['m_ePracticePlayType'] = -1
        for parcel in pool['m_vecNpcDropParcels']:
            for group in parcel['m_vecNpcDropItemGroups']:
                group['m_bPracticePlayDeco'] = False
    family = re.findall(r'LuaAddFamilyContWithoutSum\(\s*(\d+)\s*\)\s*;?', row['other_effect'])
    if len(family) > 1:
        raise ValueError('multiple_original_practice_gift_family_calls')
    source = dict(row, other_effect=re.sub(r'LuaAddFamilyContWithoutSum\(\s*\d+\s*\)\s*;?', '', row['other_effect'])) if family else row
    rule = compile_original(source, items, audit, decoded, restored, limits, conditional_bindings=bindings)
    for variant in [rule, *rule.get('power_variants', [])]:
        variant.update(script=row['other_effect'], offline_practice_policy=POLICY, original_server_equivalence=False)
        if family:
            variant['family_contribution'] = int(family[0])
        if boolean_pools:
            variant['offline_practice_binding_policy'] = 'original-power-boolean-and-fixed-flags-no-unknown-server-seal'
        for pool in variant['cached_pools']:
            original = pools[pool['pool_id']]
            pool['practice_play_type'] = original['m_ePracticePlayType']
            for group in pool['groups']:
                old = original['m_vecNpcDropParcels'][group['parcel_index']]['m_vecNpcDropItemGroups'][group['group_index']]
                group['practice_deco'] = old['m_bPracticePlayDeco']
    return rule


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Frozen offline practice gift resources changed')
    return json.loads(raw)


def resolve_rule(row, identity):
    from native_purchase_store import PurchaseError
    result = deepcopy(row)
    practice = identity['activities'].get('practice')
    ratios = resources()['practice_ratios']
    for pool in result['cached_pools']:
        play_type = pool['practice_play_type']
        ratio = Fraction(1)
        if play_type != -1 and any(g['practice_deco'] for g in pool['groups']):
            level = practice['rows'][play_type]['practice_level'] if practice else 1
            levels = ratios[str(play_type)]
            if str(level) not in levels:
                raise PurchaseError('gift_practice_level_outside_original_table')
            ratio = Fraction(levels[str(level)]) / Fraction(levels['1'])
        for group in pool['groups']:
            if group['practice_deco']:
                p = group['probability']
                effective = min(Fraction(1), Fraction(p['numerator'], p['denominator']) * ratio)
                group['probability'] = dict(numerator=effective.numerator, denominator=effective.denominator)
    return result


def apply_rules(catalog):
    from gift_cached_random_rules import LIFETIME
    from gift_inventory_rules import resources as inventory_resources
    from identity_practice import resources as practice_resources
    from native_item_lifetime import rules as lifetime_rules, registered_source_lifetimes
    data = resources()
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    for key, frozen in data['policies'].items():
        if policies[key] != frozen:
            raise ValueError('Original practice gift item policy changed:' + key)
        if key not in items:
            items[key] = dict(kind=frozen['kind'])
    original_levels = practice_resources()['levels']
    for play, levels in data['practice_ratios'].items():
        for level, value in levels.items():
            if original_levels[int(play), int(level)]['fDropPossibilityRatio'] != value:
                raise ValueError('Original practice gift probability ratio changed')
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    audit.update(item_policies=policies, npc_drop_client=dict(matches=[]))
    pools = {int(key): deepcopy(entry['pool']) for key, entry in data['pools'].items()}
    for pool in pools.values():
        pool['is_limitplay'] = 0
        for parcel in pool['m_vecNpcDropParcels']:
            for group in parcel['m_vecNpcDropItemGroups']:
                if group['m_nItemListId']:
                    if group['m_vecNpcDropItems']:
                        raise ValueError('Mixed original practice gift item references')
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
            raise ValueError('Original practice gift source changed:' + key)
        rule = compile_source(rows[key], items, audit, pools, restored, limits, conditional_bindings=bindings)
        if rule != entry['expected_rule']:
            raise ValueError('Offline practice gift contract changed:' + key)
        compiled[key] = rule
    if compiled.keys() & catalog['items'].keys():
        raise ValueError('Offline practice gift source already registered')
    catalog['items'].update(compiled)
    for key in compiled:
        catalog['unsupported'].pop(key, None)
