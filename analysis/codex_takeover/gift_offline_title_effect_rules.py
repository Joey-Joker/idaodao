"""49种称号的原效果计划与有效状态；消费链未闭合的来源保持拒绝。"""
from copy import deepcopy
from decimal import Decimal
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import re

from weekly_calendar_state import week_start

SOURCE = Path(__file__).with_name('static') / 'gifts/title_scope49_20261207/original_sources_and_effects.json'
SOURCE_SHA256 = '1631ca11795019436d2d89db8e66a87b80e1a7b317eb3c8218b2873fd92aef4b'
SHIP_CONSUMER = 'ship_fraction_effective_value_and_actual_damage_consumer'
LOGIN_CONSUMER = 'login_image_trigger_precedence_publication_withdrawal'
TITLE_PREDICATE = 'LuaCanActorGetTitle_second_argument_0'
WEEK = 7 * 86400


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('49种称号原记录发生变化')
    data = json.loads(raw)
    if data['schema'] != 'original-offline-title-scope49-v1' or len(data['items']) != 49:
        raise ValueError('49种称号资源范围错误')
    return data


@cache
def title_definitions():
    return {str(entry['title']['nTitle_id']): entry['title']
            for entry in resources()['items'].values()}


def deadline(title_id, acquired):
    definition = title_definitions()[str(title_id)]
    calendar = definition['nExpireDateArray']
    hours = definition['nExpireTime']
    if calendar:
        if calendar != [0, 0, 0, 23, 7] or hours:
            raise ValueError('称号日历不属于已批准的周一零点规则')
        return week_start(acquired) + WEEK
    return acquired + hours * 3600 if hours else None


def extend_lifecycles(data):
    """供父席挂入原资源读取器；只补时效，不注册来源或假定特效已恢复。"""
    calendars = {}
    durations = {}
    for key, definition in title_definitions().items():
        if data['actor_titles'][key]['definition'] != definition:
            raise ValueError('称号21个原字段与角色展示表不符: ' + key)
        if definition['nExpireDateArray']:
            calendar = dict(nExpireDateArray=definition['nExpireDateArray'],
                            local_rule='beijing_monday_0000_next_week')
            if key in data['title_calendars'] and data['title_calendars'][key] != calendar:
                raise ValueError('原称号日历与已批准规则冲突: ' + key)
            calendars[key] = deepcopy(calendar)
        elif definition['nExpireTime']:
            duration = definition['nExpireTime'] * 3600
            if key in data['title_lifetimes'] and data['title_lifetimes'][key] != duration:
                raise ValueError('原称号小时期限冲突: ' + key)
            durations[key] = duration
    data['title_calendars'].update(calendars)
    data['title_lifetimes'].update(durations)
    return data


def source_plan(row, policy):
    """编成完整原调用计划；该返回值不是可注册的礼包运行规则。"""
    entry = resources()['items'][str(row['id'])]
    if row != entry['item_projection'] or policy != entry['policy']:
        raise ValueError('称号原物品记录或用途条件变化: ' + str(row['id']))
    definition = entry['title']
    match = re.fullmatch(r'LuaActorGetTitle[(]([0-9]+)[)];?', row['other_effect'])
    if match is None or int(match[1]) != definition['nTitle_id']:
        raise ValueError('称号完整原脚本未恢复')
    predicates = []
    if row['condition']:
        match = re.fullmatch(r'if LuaCanActorGetTitle[(]([0-9]+),0[)] then return true else LuaSendNotice[(]"([^"]+)"[)] return false end', row['condition'])
        if match is None or int(match[1]) != definition['nTitle_id']:
            raise ValueError('称号完整原条件未恢复')
        predicates = [dict(name='LuaCanActorGetTitle', arguments=[int(match[1]), 0],
                           failure_notice=match[2])]
    skill_id = str(definition['nSpell_id'])
    skill = resources()['skills'][skill_id]['compact'] if skill_id != '0' else None
    blockers = []
    if skill is not None:
        blockers.append(SHIP_CONSUMER)
    if definition['strLoginImg']:
        blockers.append(LOGIN_CONSUMER)
    if predicates:
        blockers.append(TITLE_PREDICATE)
    return dict(source_id=row['id'], title_id=definition['nTitle_id'],
                original_row=deepcopy(row), source_policy=deepcopy(policy),
                original_shared_GCD=deepcopy(entry['original_shared_GCD']),
                definition=deepcopy(definition), predicates=predicates,
                ordered_calls=[dict(name='LuaActorGetTitle', arguments=[definition['nTitle_id']])],
                skill=deepcopy(skill), runtime_ready=False, blockers=blockers)


def compile_source(row, policy):
    plan = source_plan(row, policy)
    # 完整来源须保留船战/登录特效，不能退化成可消费的单称号奖励。
    raise ValueError('unrecovered_title_consumers:' + str(row['id']) + ':' + ','.join(plan['blockers']))


def attribute_plan(profile, skill_ids):
    """沿用既有本地五维算式，编出未应用的完整属性计划；船分数仍保留原单位。"""
    if profile.get('_growth_composed') is not True or '_title_primary' in profile:
        raise ValueError('称号属性须从未含称号加成的新鲜完整养成底档编译')
    names = ('LiDao', 'GenGu', 'YuanQi', 'ShenFa', 'DongCha', 'RenJin')
    wires = {'HitRate': 37, 'EvadeRate': 38, 'CritRate': 39, 'RisistCritRate': 40}
    flat = [Decimal(0)] * 6
    rates = [Decimal(0)] * 5
    fight = [Decimal(0)] * 169
    ship = []
    groups = set()
    for skill_id in skill_ids:
        skill = resources()['skills'][str(skill_id)]['compact']
        group = skill['identity']['m_nLevelGroup']
        if group in groups:
            raise ValueError('须先按持有称号机制确定同原技能组的有效技能，不能重复叠加')
        groups.add(group)
        frame, = skill['functions']['OnLearnFunc']
        if set(skill['functions']) != {'OnLearnFunc'} or frame['conditions']:
            raise ValueError('称号原回调或条件未完整恢复')
        for command, arguments in frame['operations']:
            name, operation, literal = arguments
            value = Decimal(literal)
            if command == 'ModifyPrimePropertyNotAffectZhanli' and name in names:
                index = names.index(name)
                if operation == 'Add':
                    flat[index] += value
                elif operation == 'Mul' and index < 5:
                    rates[index] += value
                else:
                    raise ValueError('原称号主属性操作未恢复')
            elif command == 'ModifyPropertyNotAffectZhanli' and operation == 'Add' and name in wires:
                fight[wires[name]] += value / Decimal('0.001')
            elif command == 'ModifyProperty' and operation == 'Add' and name in ('CannonDmgToShipAdd', 'ShipDmgDec'):
                ship.append(dict(skill_id=int(skill_id), command=command, arguments=list(arguments)))
            else:
                raise ValueError('原称号附加效果未恢复，不能仅应用五维')
    primary = [int(flat[i]) + int(Decimal(profile['primary'][i]) * rates[i]) for i in range(5)] + [int(flat[5])]
    return dict(primary_add=primary, fight_add=[str(value) for value in fight],
                ship_operations=ship, affects_rating=False, runtime_ready=False,
                arithmetic='reuse_local_owned_title_mixed_primary_v1', blockers=[SHIP_CONSUMER])


def snapshot(earned, selected, now):
    """从既有获得时间派生引用；不写存档、不刷新期限、不选择未知特效优先级。"""
    definitions = title_definitions()
    active = {}
    expired = {}
    spells = {}
    login = {}
    for key in sorted(earned.keys() & definitions.keys(), key=int):
        stamp = earned[key]
        cutoff = deadline(int(key), stamp)
        if cutoff is not None and now >= cutoff:
            expired[key] = dict(acquired=stamp, deadline=cutoff)
            continue
        definition = definitions[key]
        active[key] = dict(acquired=stamp, deadline=cutoff)
        skill_id = str(definition['nSpell_id'])
        if skill_id != '0':
            spells.setdefault(skill_id, []).append(int(key))
        if definition['strLoginImg']:
            login[key] = dict(asset=definition['strLoginImg'], behavior_id=definition['nBehaviorId'],
                              selected_slots=[i for i, tid in enumerate(selected) if tid == int(key)])
    skill_programs = {key: dict(title_ids=ids,
        original_skill=deepcopy(resources()['skills'][key]['compact'])) for key, ids in spells.items()}
    cutoffs = [value['deadline'] for value in active.values() if value['deadline'] is not None]
    return dict(active=active, expired=expired, owned_spell_references=skill_programs,
                login_candidates=login, next_deadline=min(cutoffs) if cutoffs else None)


def transition(before, after):
    """交付确切引用差分；父席可在真实消费者闭合后复用，不在此发布效果。"""
    previous = before['owned_spell_references']
    current = after['owned_spell_references']
    prior_login = before['login_candidates']
    next_login = after['login_candidates']
    return dict(
        removed_titles=sorted(map(int, before['active'].keys() - after['active'].keys())),
        added_titles=sorted(map(int, after['active'].keys() - before['active'].keys())),
        removed_spell_references={key: deepcopy(value) for key, value in previous.items()
                                  if current.get(key) != value},
        added_spell_references={key: deepcopy(value) for key, value in current.items()
                                if previous.get(key) != value},
        removed_login_candidates={key: deepcopy(value) for key, value in prior_login.items()
                                  if next_login.get(key) != value},
        added_login_candidates={key: deepcopy(value) for key, value in next_login.items()
                                if prior_login.get(key) != value})
