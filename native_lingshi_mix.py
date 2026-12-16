"""High-grade Lingshi settlement using the installed client's preview probabilities."""

from copy import deepcopy
from functools import cache
import json
from pathlib import Path

import lingshi_protocol as wire
from native_lingshi_catalog import enum_quality, tables, validate_template_item, weighted_index
from native_lingshi_gold import _expect, _ext, _idle, _power, _stream


COIN = 3333051
SOURCE = Path(__file__).resolve().parent / 'static/mall/lingshi_luck_coin_probability_and_pending_mix_20261120.json'


@cache
def _points():
    report = json.loads(SOURCE.read_bytes())
    return {(row['orange'], row['gold']): row['points'] for row in report['point_table']['rows']}


def composition_weights(left, right, coins):
    """Return ((orange, gold), weight) pairs on the native 10,000 scale."""
    prices = _points()
    base = prices[left] + prices[right]
    total = base + coins * 10
    orange_total = left[0] + right[0]
    rare_total = sum(left) + sum(right)
    if not orange_total:
        low_gold = max(left[1], right[1])
        choices = [(0, count) for count in range(low_gold, min(5, rare_total) + 1)]
    else:
        orange = max(left[0], right[0])
        gold = next((count for count in range(5 - orange, -1, -1)
                     if prices.get((orange, count), 0) < base), 0)
        next_gold = min(rare_total - orange, gold + 1)
        if next_gold + orange > 5:
            next_gold = gold
        choices = list(dict.fromkeys(((orange, gold), (orange, next_gold))))
        if orange < min(3, orange_total):
            third = (orange + 1, max(next_gold - 1, 0))
            if third in prices:
                choices.append(third)
        if base > max(prices[choice] for choice in choices):
            choices = [max(choices, key=prices.__getitem__)]

    if len(choices) == 1:
        return ((choices[0], 10000),)
    low, high = prices[choices[0]], prices[choices[-1]]
    if len(choices) == 2:
        high_weight = int(min(1., (total - low) / (high - low)) * 10000)
        return tuple(zip(choices, (10000 - high_weight, high_weight)))
    middle = prices[choices[1]]
    middle_part = (total - low) * .5 / (middle - low)
    high_part = (total - low) * .5 / (high - low)
    if middle_part + high_part >= 1:
        high_weight = int(min(1., (total - middle) / (high - middle)) * 10000)
        return tuple(zip(choices, (0, 10000 - high_weight, high_weight)))
    middle_weight, high_weight = int(middle_part * 10000), int(high_part * 10000)
    return tuple(zip(choices, (10000 - middle_weight - high_weight, middle_weight, high_weight)))


def validate_pending(pending):
    if (type(pending) is not dict or set(pending) != {'template_id', 'flags', 'choices'}
            or type(pending['flags']) is not int or pending['flags'] not in (0, 1)
            or type(pending['choices']) is not list or len(pending['choices']) != 3):
        raise ValueError('Invalid pending Lingshi mix')
    for choice in pending['choices']:
        validate_template_item(pending['template_id'], choice)
        if choice['identified'] != 1 or choice['refining'] or len(choice['entries']) != 5:
            raise ValueError('Invalid pending Lingshi choice')


@cache
def _entry_catalog():
    return {
        int(row['iEntryId']): (enum_quality(row['eEntryQuality'], True), int(row['iEntryGroupId']),
                              int(row['iDefaultWeight']))
        for row in tables()['LingshiEntryTable']
    }


def _candidate(template, parents, preferred, composition, refine, stream, role):
    # Original entry families and weights. The local settlement keeps compatible
    # inherited traits first, including the selected parent's traits on its tab.
    catalog = _entry_catalog()
    allowed = set(map(int, template['iSubEntryGroupAllow'].split(';')))
    entries = []
    used = set()
    for quality, count in ((5, composition[0]), (4, composition[1]), (3, 5 - sum(composition))):
        for _ in range(count):
            qualities = (1, 2, 3) if quality == 3 else (quality,)
            eligible = [eid for eid in parents if catalog[eid][0] in qualities and catalog[eid][1] in allowed - used]
            favored = [eid for eid in eligible if eid in preferred]
            if favored or eligible:
                options = favored or eligible
                eid = options[stream.below(len(options))]
            else:
                options = [eid for eid, (rank, group, weight) in catalog.items()
                           if rank in qualities and group in allowed - used and weight > 0]
                weights = [catalog[eid][2] for eid in options]
                if not weights:
                    raise ValueError('没有可继承的灵势词条组合')
                eid = options[weighted_index(weights, stream.below(sum(weights)))]
            used.add(catalog[eid][1])
            entries.append({'id': eid, 'refine': refine})
    entries.sort(key=lambda row: -catalog[row['id']][0])
    tid = int(template['iItemId'])
    result = _ext(tid, identified=1)
    result.update(refine=refine, entries=entries)
    result['lingli'] = _power(role, tid, result)
    return validate_template_item(tid, result)


def quote(role, progress, request, wall_now):
    out = deepcopy(progress)
    plan = {'progress': out, 'costs': {}, 'materials': [], 'grants': [],
            'equipment_consumes': [], 'response': []}
    if request['mid'] == wire.MIX_CFM:
        pending = out.pop('pending_mix', None)
        if pending is None:
            raise ValueError('没有待选择的聚灵结果')
        validate_pending(pending)
        plan['grants'] = [
            {'template_id': pending['template_id'], 'count': 1, 'flags': pending['flags'],
             'lingshi': pending['choices'][request['selection']]}
        ]
        plan['response_after_grants'] = {'kind': 'lingshi_mix', 'equipment_count': 1}
        return plan

    _idle(out)
    if 'pending_mix' in out:
        raise ValueError('请先选择上一笔聚灵结果')
    config, = tables()['LingshiCommTable']
    if role['level'] < int(config['iOpenLevel']):
        raise ValueError('角色等级不足，不能聚灵')
    inventory = {row['position']: row for row in role['inventory'] if row['container'] == 2}
    materials = [inventory.get(request[side]) for side in ('left', 'right')]
    if any(row is None or not row.get('lingshi') or row['flags'] not in (0, 1) for row in materials):
        raise ValueError('须选择普通背包中两件灵势')
    definitions = {int(row['iItemId']): row for row in tables()['LingshiTable']}
    templates = [definitions[row['template_id']] for row in materials]
    if (templates[0]['eSlotType'] != templates[1]['eSlotType']
            or any(enum_quality(row['eQualityType']) != 4 for row in templates)):
        raise ValueError('高阶聚灵需要两件同部位绝品灵势')
    extensions = [row['lingshi'] for row in materials]
    if any(ext['identified'] != 1 or ext['refining'] or len(ext['entries']) != 5 for ext in extensions):
        raise ValueError('聚灵材料必须完成鉴定和淬灵确认')
    catalog = _entry_catalog()
    parents = [tuple(entry['id'] for entry in ext['entries']) for ext in extensions]
    counts = [tuple(sum(catalog[eid][0] == rarity for eid in parent) for rarity in (5, 4)) for parent in parents]
    if any(count not in _points() for count in counts):
        raise ValueError('原聚灵点数表缺少此词条组合')
    coins = request['coins']
    plain = composition_weights(*counts, 0)
    if coins:
        maximum = max(_points()[choice] for choice, _ in plain)
        balance = sum(_points()[count] for count in counts)
        effective_limit = (max(0, maximum - balance) + 9) // 10 if min(map(sum, counts)) else 0
        if coins > effective_limit:
            raise ValueError('灵运币超过这两件灵势的有效投入上限')
        plan['materials'] = [{'template_id': COIN, 'count': coins}]
    odds = composition_weights(*counts, coins)
    stream = _stream(role, out, wall_now)
    weights = [weight for _, weight in odds]
    composition = odds[weighted_index(weights, stream.below(10000))][0]
    source = tuple(dict.fromkeys((*parents[0], *parents[1])))
    # Use the higher completed refine level for each candidate, and the same
    # per-entry refine values across the three result tabs.
    refine = max(ext['refine'] for ext in extensions)
    choices = [_candidate(templates[0], source, preferred, composition, refine, stream, role)
               for preferred in ((), parents[0], parents[1])]
    tid = materials[0]['template_id']
    pending = {'template_id': tid, 'flags': max(row['flags'] for row in materials), 'choices': choices}
    validate_pending(pending)
    out['pending_mix'] = pending
    plan['equipment_consumes'] = [{'guid': row['guid'], 'expected': _expect(row)} for row in materials]
    plan['response'] = wire.mix_preview(tid, choices)
    return plan
