"""五种旧版帮派酒：原奖池、驻地区域、醉侠积分和共享限次。"""
from functools import cache
from hashlib import sha256
import json
from pathlib import Path

from native_purchase_store import PurchaseError

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'static/gifts/offline_family_wines5_20261207.json'
SOURCE_SHA256 = '6905867767693635b4fad53229c7c3f68df104becd9a0e4e816bd231c608b0dd'


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Original family score wine resources changed')
    data = json.loads(raw)
    for name, digest in data['evidence'].items():
        if sha256((ROOT / name).read_bytes()).hexdigest() != digest:
            raise ValueError('Original family score wine evidence changed: ' + name)
    return data


def item_lifetimes():
    return resources()['lifetimes']


def apply_rules(catalog):
    from gift_cached_random_rules import compile_cached
    from native_identity_cook_boxes import resources as count_resources
    from native_item_lifetime import rules as lifetime_rules

    data = resources()
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    audit.update(item_policies=policies, npc_drop_client=dict(matches=[]))
    for key, frozen in data['policies'].items():
        if policies[key] != frozen:
            raise ValueError('Original family score wine policy changed: ' + key)
    if any(count_resources()['limits'][k] != v for k, v in data['limits'].items()):
        raise ValueError('Original family score wine shared limits changed')
    compiled = {}
    for key, entry in data['sources'].items():
        row = rows[key]
        if row != entry['row']:
            raise ValueError('Original family score wine source changed: ' + key)
        pid = entry['pool_id']
        limit = data['limits'][str(policies[key]['count_limit_id'])]
        rule = compile_cached(dict(row, condition='', other_effect=f'LuaActorUseRandomBox({pid})'),
            items, audit, decoded_pools={pid: data['pools'][str(pid)]},
            restored_lifetimes=lifetime_rules(), restored_use_limits={int(key): limit['id']})
        rule.update(script=row['other_effect'], condition=row['condition'], item_use_limit=limit,
            family_wine_score=entry['score'], presentation=[dict(kind='notice', text=entry['notice'])])
        if rule != entry['expected_rule']:
            raise ValueError('Original family score wine compiled contract changed: ' + key)
        compiled[key] = rule
    catalog['items'].update(compiled)
    for key in compiled:
        catalog['unsupported'].pop(key, None)


def record(context, proposed, row):
    from identity_fishing_regions import contains_row

    region = resources()['region']
    instance = context.instances.context
    if (not context.scene_ready or instance is None
            or instance['map_id'] != region['map_id'] or instance['plane_id'] != region['plane']
            or instance['phase'] != 'active' or proposed.travel['pending'] is not None):
        raise PurchaseError('请到帮派驻地醉侠活动区域饮用。')
    npcs = context.npcs
    sample = npcs.terrain.player_sample(npcs.scene, context.social.mall.actor, region['map_id']) if npcs.terrain else None
    if (sample is None or sample['position'][3] != region['layer']
            or not contains_row(region, sample['physical_position'])):
        raise PurchaseError('请到帮派驻地醉侠活动区域饮用。')
    social = context.social
    family = social.family_for(social.mall.actor)
    if family is None:
        raise PurchaseError('加入帮派后才能增加醉侠积分，酒已保留。')
    key = f"{family['id']:016x}"
    scores = proposed.social['wine_scores']
    scores[key] = scores.get(key, 0) + row['family_wine_score']
    if sum(social.wine_scores(family['id'], current_social=proposed.social).values()) >= 2**31:
        raise PurchaseError('帮派醉侠积分已达上限。')


def snapshot(context):
    from family_drunk_protocol import score_packet

    social = context.social
    with social.lock:
        family = social.family_for(social.mall.actor)
        scores = social.wine_scores(family['id']) if family is not None else {}
        return score_packet(scores)
