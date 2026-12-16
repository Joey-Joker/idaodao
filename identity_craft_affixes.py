"""Locally designed crafting affixes backed by retained original tables."""
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / 'static/mall/tiger_craft_affix_20261126.json'
AFFIX_TABLE = ROOT / 'static/mall/tiger_affix_resources_20261126/AffixTable_Retail.decoded.json'
ITEM_CATALOG = ROOT / 'static/mall/item_catalog.json'
PROBABILITY_DENOMINATOR = 1000
MAX_AFFIXES = 3
GOOD_LUCK_EFFECT_BONUS = {0: 0, 500: 5, 1000: 10, 2000: 20, 3000: 30, 4000: 40}


@lru_cache(maxsize=1)
def _resources():
    report = json.loads(REPORT.read_text(encoding='utf-8'))
    if report.get('schema') != 'mall-tiger-craft-affix-original-evidence-20261126-v1':
        raise ValueError('Unsupported crafting affix report')
    groups = {row['iID']: row for row in report['affix_gen']['rows']}
    affixes = {row['iID']: row for row in json.loads(AFFIX_TABLE.read_text(encoding='utf-8'))}
    items = json.loads(ITEM_CATALOG.read_text(encoding='utf-8'))['items']
    if len(groups) != len(report['affix_gen']['rows']) or len(affixes) != 3971:
        raise ValueError('Crafting affix resource count mismatch')
    return groups, affixes, items


def is_equipment(template_id):
    _, _, items = _resources()
    row = items.get(str(template_id))
    return row is not None and row['kind'] == 'equipment'


@lru_cache(maxsize=1)
def affix_type_names():
    _, affixes, _ = _resources()
    return frozenset(row['szName'] for row in affixes.values() if row['szName'])


def luck_bonus_percentage_points(effect_value):
    if type(effect_value) is not int or effect_value not in GOOD_LUCK_EFFECT_BONUS:
        raise ValueError('Unknown pet crafting-luck effect')
    return min(10, GOOD_LUCK_EFFECT_BONUS[effect_value])


def _integer_weights(values, label):
    result = []
    for value in values:
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError('Invalid ' + label + ' weight')
        weight = int((Decimal(str(value)) * 1_000_000).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        result.append(weight)
    if not result or not any(result):
        raise ValueError('Empty ' + label + ' weights')
    return result


@lru_cache(maxsize=1)
def _base_groups():
    groups, affixes, _ = _resources()
    mapping = {}
    for group_id in range(1, 21):
        group = groups.get(group_id)
        if group is None:
            continue
        ids = group['iAffix1IDArray'] + group['iAffix2IDArray']
        skill_types = {affixes[affix_id]['enSkillType'] for affix_id in ids}
        if len(skill_types) != 1:
            raise ValueError('Ambiguous base crafting affix group')
        skill_type = next(iter(skill_types))
        if skill_type in mapping:
            raise ValueError('Duplicate base crafting affix group')
        mapping[skill_type] = group_id
    return mapping


def generation_group_id(skill_type, recipe_level):
    if type(skill_type) is not int or type(recipe_level) is not int or recipe_level < 1:
        raise ValueError('Invalid crafting affix skill/level')
    base_group = _base_groups().get(skill_type)
    if base_group is None:
        raise ValueError('Missing base crafting affix group')
    return base_group + 20 * (recipe_level - 1)


def _eligible(group, key, skill_type, item_level):
    _, table, _ = _resources()
    rows = []
    for affix_id in group[key]:
        row = table[affix_id]
        if (row['enSkillType'] != skill_type or row['iMinEquipLevel'] > item_level
                or row['bSpecial'] or row['bNeedLearn'] or row['FybattleOnly']
                or not row['iEquipAdditionIDArray']):
            continue
        weights = row['fEquipAdditionWeightArray']
        if len(weights) != len(row['iEquipAdditionIDArray']):
            raise ValueError('Affix addition/weight length mismatch')
        rows.append(row)
    if not rows:
        return (), ()
    weights = _integer_weights([row['fProb'] for row in rows], 'affix')
    return tuple(rows), tuple(weights)


def _pick(rows, weights, ticket, label):
    total = sum(weights)
    if type(ticket) is not int or not 0 <= ticket < total:
        raise ValueError('Invalid ' + label + ' ticket')
    for row, weight in zip(rows, weights):
        if ticket < weight:
            return row
        ticket -= weight
    raise ValueError('Invalid ' + label + ' selection')


def _addition_weights(row):
    return _integer_weights(row['fEquipAdditionWeightArray'], 'equipment addition')


def random_tickets(skill_type, recipe_level, template_id, rng):
    groups, _, items = _resources()
    item = items.get(str(template_id))
    if item is None or item['kind'] != 'equipment':
        raise ValueError('Affix output is not equipment')
    group_id = generation_group_id(skill_type, recipe_level)
    group = groups.get(group_id)
    if group is None:
        raise ValueError('Missing local crafting affix group')
    first, first_weights = _eligible(group, 'iAffix1IDArray', skill_type, item['level_min'])
    second, second_weights = _eligible(group, 'iAffix2IDArray', skill_type, item['level_min'])
    first_candidate = rng.randrange(sum(first_weights)) if first else 0
    first_row = _pick(first, first_weights, first_candidate, 'first affix') if first else None
    first_add_weights = _addition_weights(first_row) if first_row else (1,)
    if second:
        second_candidate = rng.randrange(sum(second_weights))
        second_row = _pick(second, second_weights, second_candidate, 'second affix')
        second_add_weights = _addition_weights(second_row)
    else:
        second_candidate = 0
        second_add_weights = (1,)
    return {
        'first_probability': rng.randrange(PROBABILITY_DENOMINATOR),
        'first_candidate': first_candidate,
        'first_addition': rng.randrange(sum(first_add_weights)),
        'second_probability': rng.randrange(PROBABILITY_DENOMINATOR),
        'second_candidate': second_candidate,
        'second_addition': rng.randrange(sum(second_add_weights)),
    }


def roll(skill_type, recipe_level, template_id, luck_bonus_percentage_points, tickets):
    if type(luck_bonus_percentage_points) is not int or not 0 <= luck_bonus_percentage_points <= 10:
        raise ValueError('Invalid crafting-luck bonus')
    groups, table, items = _resources()
    item = items.get(str(template_id))
    if item is None or item['kind'] != 'equipment':
        raise ValueError('Affix output is not equipment')
    group_id = generation_group_id(skill_type, recipe_level)
    group = groups.get(group_id)
    if group is None:
        raise ValueError('Missing local crafting affix group')
    first, first_weights = _eligible(group, 'iAffix1IDArray', skill_type, item['level_min'])
    second, second_weights = _eligible(group, 'iAffix2IDArray', skill_type, item['level_min'])
    keys = {'first_probability', 'first_candidate', 'first_addition',
            'second_probability', 'second_candidate', 'second_addition'}
    if type(tickets) is not dict or set(tickets) != keys:
        raise ValueError('Invalid crafting affix ticket fields')
    for key in ('first_probability','second_probability'):
        if type(tickets[key]) is not int or not 0 <= tickets[key] < PROBABILITY_DENOMINATOR:
            raise ValueError('Invalid affix probability ticket')
    first_probability = group['iAffix1Prob']
    second_base = group['iAffix2Prob']
    if type(first_probability) is not int or not 0 <= first_probability <= PROBABILITY_DENOMINATOR:
        raise ValueError('Invalid first affix probability')
    if type(second_base) is not int or not 0 <= second_base <= PROBABILITY_DENOMINATOR:
        raise ValueError('Invalid second affix probability')
    second_effective = min(PROBABILITY_DENOMINATOR,
                           second_base + luck_bonus_percentage_points * (PROBABILITY_DENOMINATOR // 100))
    selected = []
    if first and tickets['first_probability'] < first_probability:
        selected.append((_pick(first, first_weights, tickets['first_candidate'], 'first affix'),
                         tickets['first_addition']))
    if selected and second and tickets['second_probability'] < second_effective:
        selected.append((_pick(second, second_weights, tickets['second_candidate'], 'second affix'),
                         tickets['second_addition']))
    if len(selected) > MAX_AFFIXES:
        raise ValueError('Generated affix count exceeds native item limit')
    ids = []
    additions = []
    for row, addition_ticket in selected:
        weights = _addition_weights(row)
        addition = _pick(row['iEquipAdditionIDArray'], weights, addition_ticket, 'equipment addition')
        ids.append(row['iID'])
        additions.append(addition)
    return {
        'group_id': group_id,
        'base_second_probability': second_base,
        'effective_second_probability': second_effective,
        'luck_bonus_percentage_points': luck_bonus_percentage_points,
        'affixes': ids,
        'additions': additions,
        'affix_types': sorted({row['szName'] for row, _ in selected}),
    }


def validate_item_fields(affixes, additions, reset_id):
    if type(affixes) not in (tuple, list) or type(additions) not in (tuple, list):
        raise ValueError('Equipment affix fields must be sequences')
    if len(affixes) > MAX_AFFIXES or len(additions) != len(affixes):
        raise ValueError('Equipment affix count mismatch')
    if type(reset_id) is not int or not 0 <= reset_id <= 2**32 - 1:
        raise ValueError('Equipment affix reset ID bounds')
    if not affixes and reset_id:
        raise ValueError('Reset ID requires equipment affixes')
    if not affixes:
        return
    _, table, _ = _resources()
    seen = set()
    for affix_id, addition_id in zip(affixes, additions):
        if type(affix_id) is not int or affix_id not in table or affix_id in seen:
            raise ValueError('Invalid or duplicate equipment affix ID')
        if type(addition_id) is not int or addition_id not in table[affix_id]['iEquipAdditionIDArray']:
            raise ValueError('Equipment affix addition does not belong to affix')
        seen.add(affix_id)
