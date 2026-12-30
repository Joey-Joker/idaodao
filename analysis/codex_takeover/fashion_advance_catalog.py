"""Original deterministic wardrobe growth, milestone gifts and timed variants."""
from functools import lru_cache
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parent
GROWTH_SOURCE = ROOT / 'static/mall/fashion_advance_original_growth_20261119.json'
REWARD_SOURCE = ROOT / 'static/mall/fashion_advance_original_reward_sources_20261119.json'


@lru_cache(maxsize=1)
def resources():
    growth = json.loads(GROWTH_SOURCE.read_bytes())
    reward = json.loads(REWARD_SOURCE.read_bytes())
    wardrobe = json.loads((ROOT / 'static/mall/fashion_resources/fashion_catalog.json').read_bytes())['fashions']
    equipment = reward['equipment_templates']
    gifts = {}
    for gift in reward['original_gift_templates']:
        script = gift['OtherEffect']
        match = re.fullmatch(r'LuaAddActorMoney\(3,([1-9]\d*)\);AddGoods\(([1-9]\d*),1\);', script)
        if match is None or any(gift[k] for k in (
            'enumExpireType', 'nExpireDuration', 'enumExpireType2', 'nExpireDuration2',
            'ExpireCronArray', 'ExpireCron2Array',
        )):
            raise ValueError('Unexpected original wardrobe growth gift')
        amount, target = map(int, match.groups())
        gifts[gift['dwStringID']] = (gift, amount, target, equipment[str(target)]['enumBinding'])

    recipes = {}
    aliases = {}
    lifetimes = {}
    for row in growth['growth_rows']:
        if not row['nCostItemIDArray']:
            continue
        fid = row['nFashionID']
        definition = wardrobe[str(fid)]
        material, = row['nCostItemIDArray']
        if (row['nCostItemNumArray'], row['nGrowProbArray'], row['nGrowValueArray'],
                row['nAdvanceFashionID']) != ([1], [100000], [1], 0):
            raise ValueError(f'Unexpected original growth rule for fashion {fid}')
        tiers = []
        for reward_id in row['nRewardDisplayArray']:
            item_reward = reward['rewards'][str(reward_id)]
            tid, = item_reward['m_nItemIdArray']
            if item_reward['m_nItemNumArray'] != [1] or item_reward['m_nItemBindArray'] != [1]:
                raise ValueError(f'Unexpected original fashion milestone {reward_id}')
            tiers.append(tid)
        thresholds = row['nBonusValueArray']
        if (row['nRewardDisplayArray'][:-1] != row['nBonusRewardArray']
                or len(thresholds) != len(tiers) - 1 or tiers[-1] != definition['item_id']):
            raise ValueError(f'Unexpected original wardrobe completion for fashion {fid}')
        recipes[fid] = dict(material=material, maximum=row['nFullGrowValue'],
                            gifts=dict(zip(thresholds, tiers[:-1])))

        canonical = equipment[str(tiers[-1])]
        for tid in tiers[:-1]:
            variant = gifts[tid][2] if tid in gifts else tid
            timed = equipment[str(variant)]
            differing_fields = {key for key, value in timed.items()
                                if not key.startswith('_') and value != canonical[key]}
            if (differing_fields != {'szName', 'dwStringID', 'nExpireDuration', 'enumExpireType'}
                    or timed['enumExpireType'] != 3 or timed['nExpireDuration'] not in (604800, 1209600)
                    or any(timed[k] for k in ('enumExpireType2', 'nExpireDuration2', 'ExpireCronArray',
                                               'ExpireCron2Array'))):
                raise ValueError(f'Unexpected original timed variant {variant}')
            aliases[str(variant)] = dict(template_id=variant, canonical_template=tiers[-1],
                name=timed['szName'], fashion_id=fid, kind='mount' if material == 180936 else 'weapon',
                positions=timed['szPositionArray'], duration=timed['nExpireDuration'],
                raw_sha256=timed['_row_sha256'], canonical_raw_sha256=canonical['_row_sha256'])
            lifetimes[str(variant)] = dict(expire_type=timed['enumExpireType'],
                expire_duration=timed['nExpireDuration'], expire_type2=0, expire_duration2=0,
                expire_cron_bytes=0, expire_cron2_bytes=0)
    return recipes, aliases, lifetimes, gifts


def validate_progress(progress):
    if type(progress) is not dict:
        raise ValueError('Invalid wardrobe growth state')
    if progress:
        recipes = resources()[0]
        for fid, uses in progress.items():
            if (type(fid) is not int or fid not in recipes or type(uses) is not list
                    or not 1 <= len(uses) <= recipes[fid]['maximum']
                    or any(type(key) is not str or not re.fullmatch('[0-9a-f]{64}', key) for key in uses)
                    or len(set(uses)) != len(uses)):
                raise ValueError(f'Invalid wardrobe growth state for fashion {fid}')


def apply_gift_rules(catalog):
    from gift_catalog import compile_row

    _, _, _, gifts = resources()
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    for tid, (original, amount, target, target_binding) in gifts.items():
        key = str(tid)
        row = rows[key]
        if row['other_effect'] != original['OtherEffect'] or row['batch_max'] != 1:
            raise ValueError(f'Unexpected original growth gift {tid}')
        rule = compile_row(dict(row, other_effect=f'AddGoods({target},1)'), items,
                           {tid: original['enumBinding'], target: target_binding})
        rule.update(script=original['OtherEffect'], mode='native_simple_rewards',
                    batch_max=1, wallet_grants=[dict(currency='score', count=amount)])
        catalog['items'][key] = rule
        catalog['unsupported'].pop(key, None)
