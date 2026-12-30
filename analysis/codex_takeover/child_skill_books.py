"""Original marketplace-reachable books for the shared child skill library."""

import json
from ctypes import c_float
from functools import cache
from pathlib import Path

from gift_catalog import compile_row


SOURCE = Path(__file__).resolve().parent / 'static/companions/child_mall_skill_books_original_20261119.json'
RANKS = SOURCE.with_name('child_mall_passive_rank_rows_20261119.json')
GOLDEN_SOURCE = SOURCE.with_name('child_golden_exchange_original_20261119.json')
GOLDEN_SHOP = 6003
COMBINED_SHOP = 6002
COMBINED_BOOK = 1090132
LEGACY_BOOKS = frozenset((1083303, 1083306))
LEGACY_NOTICE = '这本旧版师妹技能书缺少当前版本的技能等级配置，暂不能学习，道具未消耗。'
PRACTICE_RATIO_FIRST_RANK = 40101
NEEDS_CHILD = '待领养了师妹后方可学习本技能'
ALREADY_LEARNED = '已学会该技能'


@cache
def combined_book():
    source = json.loads(SOURCE.with_name('child_combined_book_original_20261123.json').read_bytes())
    if (source['schema'] != 'original-child-combined-book-v1' or source['book']['item']['id'] != COMBINED_BOOK
            or set(source['book']['career_skills']) != set(map(str, range(14)))
            or source['shop']['shop_id'] != COMBINED_SHOP):
        raise ValueError('Invalid original combined child skill book')
    return source


@cache
def golden_exchange():
    source = json.loads(GOLDEN_SOURCE.read_bytes())
    if (source['schema'] != 'market-child-golden-books-original-v1' or source['shop']['shop_id'] != GOLDEN_SHOP
            or set(source['books']) != {str(tid) for tid in range(1083401, 1083407)}
            or set(source['ranks']) != {str(skill) for skill in range(40101, 40602, 100)}
            or len(source['shelves']) != 6):
        raise ValueError('Invalid original golden child skill exchange')
    return source


def apply_gift_rules(catalog):
    source = json.loads(SOURCE.read_bytes())
    if source['schema'] != 'mall-child-skill-books-original-v1' or len(source['books']) != 9:
        raise ValueError('Invalid original child skill books')
    for key, entry in {**source['books'], **golden_exchange()['books']}.items():
        item = entry['item']
        item_id, skill_id = item['id'], entry['skill_id']
        condition = (f'if GetActorChildNum()==0 then LuaSendNotice("{NEEDS_CHILD}") return false '
                     f'elseif CanLearnChildSkill({skill_id})~=true then LuaSendNotice("{ALREADY_LEARNED}") '
                     'return false else return true end')
        if (key != str(item_id) or item['condition'] != condition
                or item['other_effect'] != f'LearnChildSkill({skill_id})'
                or item['batch_max'] != 1 or item['extra_type'] != 0 or entry['binding'] != 0
                or entry['collection'] <= 0 or entry['last_rank_id'] < skill_id):
            raise ValueError('Invalid original child skill book: ' + key)
        rule = compile_row(dict(item, condition='', other_effect=f'AddGoods({item_id},1)'),
                           {key: dict(kind='normal')}, {item_id: entry['binding']})
        rule.update(script=item['other_effect'], condition=condition, grants=[], mode='native_child_skill_book',
                    child_skill=skill_id, child_skill_last_rank=entry['last_rank_id'],
                    child_skill_collection=entry['collection'])
        catalog['items'][key] = rule
        catalog['unsupported'].pop(key, None)
    source = combined_book()['book']
    item = source['item']
    binding = source['binding_record']['binding']
    rule = compile_row(dict(item, condition='', other_effect=f'AddGoods({COMBINED_BOOK},1)'),
                       {str(COMBINED_BOOK): dict(kind='normal')}, {COMBINED_BOOK: binding})
    choices = {career: dict(child_skill=skill, child_skill_last_rank=source['ranks'][str(skill)]['last'],
                           child_skill_collection=source['ranks'][str(skill)]['collection'])
               for career, skill in source['career_skills'].items()}
    rule.update(script=item['other_effect'], condition=item['condition'], grants=[],
                mode='native_child_skill_book', child_skill=choices)
    catalog['items'][str(COMBINED_BOOK)] = rule
    catalog['unsupported'].pop(str(COMBINED_BOOK), None)


def learn(children, rule):
    from native_purchase_store import PurchaseError

    if not children['children']:
        raise PurchaseError(NEEDS_CHILD)
    skills = children['skills']
    skill_id = rule['child_skill']
    if any(skill_id <= row[0] <= rule['child_skill_last_rank'] for row in skills['entries']):
        raise PurchaseError(ALREADY_LEARNED)
    if len(skills['entries']) >= 100:
        raise PurchaseError('师妹技能库已满')
    # The original full skill library sends id, skill experience, and breakthrough flag.
    skills['entries'].append([skill_id, 0, 0])
    skills['collect_value'] += rule['child_skill_collection']


@cache
def passive_ranks():
    source = json.loads(RANKS.read_bytes())
    if source['schema'] != 'mall-child-passive-ranks-v1':
        raise ValueError('Invalid original child passive ranks')
    groups = dict(source['groups'])
    groups.update((group, rows['attributes']) for group, rows in golden_exchange()['ranks'].items())
    return {int(group) + level: (int(group), attributes)
            for group, ranks in groups.items() for level, attributes in enumerate(ranks)}


def learned_passive(skills, skill_id):
    ranks = passive_ranks()
    if skill_id not in ranks:
        return None
    group, _ = ranks[skill_id]
    return next((known for known, _, _ in skills['entries']
                 if known in ranks and ranks[known][0] == group), None)


@cache
def combined_groups():
    source = json.loads(SOURCE.with_name('child_combined_skills_original_20261123.json').read_bytes())
    return {int(key): row for key, row in source['groups'].items()}


def learned_combined(skills, skill_id):
    from child_skill_progression import rules
    ranks = rules()[0]
    if skill_id not in ranks or ranks[skill_id][1] not in combined_groups():
        return None
    group = ranks[skill_id][1]
    return next((known for known, _, _ in skills['entries']
                 if known in ranks and ranks[known][1] == group), None)


@cache
def practice_power_ratios():
    from native_child_catalog import rows

    indexes = {row['ePowerType']: int(row['iId']) - 1 for row in rows('powers')}
    return tuple((indexes[row['ePowerType']], int(row['iLowerBound']), int(row['iUpperBound']), c_float(float(value)).value)
                 for row in rows('power_status')
                 for effect, value in zip(row.get('eEffectType', '').split(';'),
                                          row.get('fEffectParam', '').split(';'), strict=True)
                 if effect == 'E_CSET_ATTR_TRANS_RATIO')


def equipped_attributes(children):
    index = children['practice']
    if index <= 0:
        return []
    owner = next((row for row in children['children'] if row['index'] == index), None)
    if owner is None:
        return []
    skills = children['skills']
    page = skills['pages'][skills['selected']]
    entry = next((row for row in page['children'] if row['index'] == index), None)
    from additional_attributes import normalize
    from native_child_catalog import common

    equipped = () if entry is None else zip(entry['passive'], owner['passive_slots'], strict=True)
    learned = dict.fromkeys(learned_passive(skills, skill) for skill, unlocked in equipped if skill and unlocked)
    ranks = passive_ranks()
    ratio = 0.0
    sources = []
    for skill in learned:
        if skill is None:
            continue
        group, row_id = ranks[skill]
        if group == PRACTICE_RATIO_FIRST_RANK:
            row = golden_exchange()['ranks'][str(group)]['rank_costs'][skill - group]
            ratio = c_float(ratio + c_float(float(row['fAttrTransRatio'])).value).value
        else:
            sources.append(normalize(row_id, source_kind='child_passive'))
    ratio = c_float(ratio + c_float(float(common()['iAttrTransRatio'])).value).value
    for power, lower, upper, bonus in practice_power_ratios():
        if lower <= owner['powers'][power][0] <= upper:
            ratio = c_float(ratio + bonus).value
    # The original ShareTips calculation scales each of five prime attributes in float32 and truncates.
    primary = [int(c_float(c_float(value).value * ratio).value) for value in owner['prime'][:5]]
    return [dict(source_key='child_practice', primary=[*primary, 0], fight=[0]*169), *sources]


def collection_attributes(value):
    from native_child_catalog import index

    rule = index('skill_collections')[1]
    units = value // int(rule['iCollectValueUnit'])
    fields = ('iLidao', 'iGengu', 'iYuanqi', 'iShenfa', 'iDongcha')
    return dict(source_key='child_skill_collection', primary=[*(units*int(rule[field]) for field in fields), 0],
                fight=[0]*169)
