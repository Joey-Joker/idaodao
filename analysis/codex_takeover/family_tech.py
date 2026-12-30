"""经武宏文的帮派研究、进度与原协议。"""
from collections import Counter
from functools import cache
import json
from pathlib import Path
import struct

from build_create_role_probe import cs
from skill_protocol import response

INFO_REQ, INFO_RSP = 0x2581, 0x2582
START_REQ, START_RSP = 0x2583, 0x2584
STOP_REQ, STOP_RSP = 0x2589, 0x258a
AUTO_REQ, AUTO_RSP = 0x258b, 0x258c
ACTIONS = {START_REQ: 'tech_start', STOP_REQ: 'tech_stop', AUTO_REQ: 'tech_auto'}
SAVE_VERSION = 214
AUTO_SAVE_VERSION = 215
AUTH = 1 << 10
TREASURE_KIND = 2
RUNNING, PAUSED = 1, 2
COMMANDER_BRANCHES = ('39', '40', '41', '49')


@cache
def rules():
    return json.loads((Path(__file__).parent / 'static/social/family_tech_rules.json').read_bytes())


@cache
def tech_ids():
    return {row['id']: (branch, int(level)) for branch, rows in rules()['levels'].items()
            for level, row in rows.items()}


def economy_rate(family, effect):
    branch, rates = rules()['economy'][effect]
    level = family.get('tech', {}).get(branch, (0,))[0]
    return rates[level]


def scale_economy(family, effect, amount):
    return amount * (100 + economy_rate(family, effect)) // 100


def building_durability(family, kind):
    effect = rules()['building_durability']
    branch = effect['by_kind'].get(str(kind))
    if branch is None:
        return 0
    level = family.get('tech', {}).get(branch, (0,))[0]
    return effect['by_level'][level]


def active_command_battle(state, now):
    from family_manor_battle import CombatSide

    context = state.travel['instance']
    if (state.travel['pending'] is not None or context is None or context['phase'] != 'active'
            or 'manor_match' not in context):
        return None
    side = CombatSide.from_context(context)
    if (state.social['family_id'] == side.guild and side.open_at(now)
            and str(side.instance) in state.social['manor_combat']):
        return side
    return None


def commander_attributes(ranks):
    from additional_attributes import normalize_node_attributes

    hp, attack, defence, attributes = ranks
    stats = dict(m_nHpMax=150*hp, m_nWaigongAtkMin=6*attack, m_nWaigongAtkMax=6*attack,
                 m_nNeigongAtkMin=3*attack, m_nNeigongAtkMax=3*attack,
                 m_nWaigongDef=40*defence, m_nNeigongDef=40*defence,
                 m_nLidao=3*attributes, m_nGengu=3*attributes, m_nQijin=3*attributes,
                 m_nShenfa=3*attributes, m_nDongcha=3*attributes)
    return normalize_node_attributes(stats, source_key='manor_commander_tech')


def validate(state):
    levels = rules()['levels']
    if type(state) is not dict or not state.keys() <= levels.keys():
        raise ValueError('无效帮派科技研究账目。')
    for branch, row in state.items():
        if type(row) is not list or len(row) != 3 or any(type(value) is not int for value in row):
            raise ValueError('无效帮派科技研究进度。')
        level, status, exp = row
        if str(level) not in levels[branch] or status not in (0, RUNNING, PAUSED):
            raise ValueError('无效帮派科技研究等级。')
        if status:
            target = levels[branch].get(str(level+1))
            if target is None or not 0 <= exp < target['exp']:
                raise ValueError('无效帮派科技研究进度。')
        elif not level or exp:
            raise ValueError('无效帮派科技结算进度。')


def limits(total, estate, treasure):
    by_type = Counter({kind: 1+int(treasure) for kind in (1, 2, 3, 4)})
    total += int(treasure)
    if estate is not None:
        bonuses = rules()['bonuses']
        for row in estate['buildings'].values():
            building = bonuses.get(str(row['kind']))
            if building and row['level']:
                kind, per_type, extra = building[str(row['level'])]
                by_type[kind] += per_type
                total += extra
    return total, by_type


def requirement_error(state, target, family, construction):
    if family['level'] < target['guild']:
        return '帮派等级不足，无法研究该科技。'
    if target['building'] and construction[str(target['building'])][0] < target['building_level']:
        return '帮派天工馆等级不足，无法研究该科技。'
    if target['prereq']:
        previous, required = tech_ids()[target['prereq']]
        if state.get(previous, (0,))[0] < required:
            return '请先完成前置帮派科技。'
    if family['money'] < target['money']*5:
        return '帮派资金不足，无法研究该科技。'
    if family['jade'] < target['jade']:
        return '帮派玉石不足，无法研究该科技。'
    return None


def apply(state, mid, tech, flag, family, construction, total_limit, type_limits):
    config = rules()
    levels, subtypes = config['levels'], config['subtypes']
    branch, target_level = tech_ids()[tech]
    level, status, exp = state.get(branch, (0, 0, 0))
    if target_level != level+1:
        raise ValueError('请研究下一等级的帮派科技。')
    if mid == STOP_REQ and flag == 0:
        if status != RUNNING:
            raise ValueError('该项科技当前未在研究。')
        state[branch][1] = PAUSED
        return 0, 0
    if (mid == START_REQ and status) or (mid == STOP_REQ and status != PAUSED):
        raise ValueError('该项科技当前无法开始或恢复研究。')

    active = Counter(subtypes[key]['main'] for key, item in state.items() if item[1] == RUNNING)
    kind = subtypes[branch]['main']
    if sum(active.values()) >= total_limit or active[kind] >= type_limits[kind]:
        raise ValueError('帮派科技研究队列已满。')
    if mid == STOP_REQ:
        state[branch][1] = RUNNING
        return 0, 0
    target = levels[branch][str(target_level)]
    error = requirement_error(state, target, family, construction)
    if error is not None:
        raise ValueError(error)
    state[branch] = [level, RUNNING, exp]
    return target['money'], target['jade']


def fill_queue(state, family, construction, total_limit, type_limits):
    levels, subtypes = rules()['levels'], rules()['subtypes']
    active = Counter(subtypes[branch]['main'] for branch, row in state.items() if row[1] == RUNNING)
    remaining = total_limit - sum(active.values())
    available = dict(family)
    candidates = sorted((state.get(branch, (0,))[0], int(branch)) for branch in levels)
    for level, number in candidates:
        if remaining <= 0:
            break
        branch = str(number)
        kind = subtypes[branch]['main']
        target = levels[branch].get(str(level+1))
        if (target is None or state.get(branch, (0, 0))[1] or active[kind] >= type_limits[kind]
                or requirement_error(state, target, available, construction) is not None):
            continue
        state[branch] = [level, RUNNING, 0]
        available['money'] -= target['money']
        available['jade'] -= target['jade']
        active[kind] += 1
        remaining -= 1
    return family['money']-available['money'], family['jade']-available['jade']


def advance(state, allowance):
    levels = rules()['levels']
    active = sorted((branch for branch, row in state.items() if row[1] == RUNNING), key=int)
    if not active:
        return
    share, extra = divmod(allowance, len(active))
    for index, branch in enumerate(active):
        row = state[branch]
        row[2] += share+int(index < extra)
        if row[2] >= levels[branch][str(row[0]+1)]['exp']:
            row[:] = [row[0]+1, 0, 0]


def info(guild=0, family=None, error=0):
    levels = rules()['levels']
    state = {} if family is None else family.get('tech', {})
    completed = [levels[branch][str(row[0])]['id'] for branch, row in state.items() if row[0]]
    queue = [(levels[branch][str(row[0]+1)]['id'], row[2], int(row[1] == PAUSED))
             for branch, row in state.items() if row[1]]
    body = struct.pack('>iQi', error, guild, len(completed))
    body += b''.join(struct.pack('>i', tech) for tech in sorted(completed))
    body += struct.pack('>i', len(queue))
    body += b''.join(struct.pack('>iiB', *row) for row in sorted(queue))
    if family is None:
        body += struct.pack('>Bi', 1, 0) + cs(b'') + bytes(9) + cs(b'') + bytes(8)
    else:
        body += struct.pack('>Bi', int(not family.get('tech_auto', False)), sum(not row[2] for row in queue))
        body += cs(family['word'].encode())
        body += struct.pack('>iiB', family['level'], family['jade'], 0)
        body += cs(family['name'].encode()) + struct.pack('>Q', family['money'])
    return response(INFO_RSP, body)


def result(mid, tech=0, flag=0, error=0):
    if mid == START_REQ:
        return response(START_RSP, struct.pack('>iii', error, tech, 0))
    if mid == AUTO_REQ:
        return response(AUTO_RSP, struct.pack('>iB', error, flag))
    return response(STOP_RSP, struct.pack('>iiB', error, tech, flag))
