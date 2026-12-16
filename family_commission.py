"""帮派建筑与制造材料委任的原配置和帮内进度。"""
import json
from functools import cache
from pathlib import Path

from actor_activity_state import day_start

WEEKLY_STATS = (4148, 4172, 7599)


@cache
def rules():
    return json.loads((Path(__file__).parent / 'static/social/family_commission_rules.json').read_bytes())


def initial():
    return dict(projects={}, work={}, jade={}, day=0, count=0, order=None, session='', receipts={}, field=None)


@cache
def field_resources():
    return json.loads((Path(__file__).parent / 'static/social/family_field_quests.json').read_bytes())


def active_field(social, now):
    field = social['commission']['field']
    if field is not None and field['family'] == social['family_id'] and day_start(field['at']) == day_start(now):
        return field
    return None


@cache
def field_options(level, building_level):
    return tuple(row for row in rules()['quests'] if row['iBuildLevel'] == building_level and row['bNoBuildDemand']
                 and row['iActorLevelBegin'] <= level <= row['iActorLevelEnd'])


def field_snapshot(social, level, now):
    from quest_protocol import AcceptedQuest

    field = active_field(social, now)
    if field is None:
        return ()
    group = field_resources()['quests'][str(field['quest'])]['group']
    return (AcceptedQuest(field['quest'], group, field['at'], int(field['token'][:8], 16), 0, 1,
                          (int(bool(field['point'])), 0, 0, 0, 0, 0, 0, 0), level, 0, 0),)


def profile(kind, level):
    return rules()['buildings'][str(kind)][str(level)]


@cache
def quests(level, building_level):
    return tuple(row for row in rules()['quests'] if row['iBuildLevel'] == building_level and row['iRecycleID']
                 and row['iActorLevelBegin'] <= level <= row['iActorLevelEnd'])


def bonus(level):
    return next((row for row in rules()['bonuses'] if row['iActorLevelBegin'] <= level <= row['iActorLevelEnd']), None)


@cache
def quests_by_id():
    return {row['iQuestID']: row for row in rules()['quests']}


def status(actors, family, day):
    guild = f"{family['id']:016x}"
    projects = actors[family['leader']]['commission']['projects']
    work = [progress['commission']['work'].get(guild, {}) for progress in actors.values()]
    result = {}
    for kind in rules()['building_types']:
        level, running, exp = projects.get(kind, [0, 0, 0])
        key = f'{kind}:{level}'
        jobs = [ledger[key] for ledger in work if key in ledger]
        exp += sum(job[0] for job in jobs)
        completed = sum(job[2] for job in jobs if job[1] == day)
        if running and exp >= profile(kind, level)['iNeedExp']:
            level, running, exp, completed = level + 1, 0, 0, 0
        result[kind] = (level, running, exp, completed)
    return result


def progress(projects, snapshot, allowance):
    active = [kind for kind, (_, running, _, _) in snapshot.items() if running == 1]
    for kind, (level, running, exp, _) in snapshot.items():
        old = projects.get(kind)
        if old is not None and old[0] != level:
            projects[kind] = [level, 0, 0]
        elif running == 1 and allowance:
            if exp + allowance // len(active) >= profile(kind, level)['iNeedExp']:
                projects[kind] = [level + 1, 0, 0]
            else:
                old[2] += allowance // len(active)
