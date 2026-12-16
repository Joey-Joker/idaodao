"""原任务技能奖励：按来源同事务保存，完整属性合成前投影已授予技能。"""
from dataclasses import asdict
from functools import lru_cache
import copy

FIELD = 'skill_grants'
SPECIAL = frozenset(((5421, 1102090), (9001, 900006)))


@lru_cache(maxsize=1)
def definitions():
    from native_offline_learning import catalog
    return catalog()


def reward_skills(qid, career, level):
    from story_opening import REWARDS
    from native_skill_entries import entry_from_resource
    data = definitions()
    result = []
    for good in REWARDS[qid]['goods']:
        if good['kind'] != 'skill' or good['career'] not in (None, career):
            continue
        sid = good['id']
        if (qid, sid) in SPECIAL:
            continue
        meta = data['rows'][sid]
        if meta['career_id'] not in (None, career):
            raise ValueError(f'剧情任务 {qid} 的技能 {sid} 与当前职业不符')
        minimum = meta['original_min_level']
        if minimum is not None and level < minimum:
            raise ValueError(f'剧情奖励技能 {sid} 尚未达到原等级要求')
        entry_from_resource(data['resources'][sid])
        result.append(sid)
    return sorted(set(result))


def grant(state, qid, career, level):
    skills = reward_skills(qid, career, level)
    if not skills:
        return False
    grants = state.story_opening.setdefault(FIELD, {})
    key = str(qid)
    value = dict(career=career, level=level, skills=skills)
    if key in grants:
        if grants[key]['career'] != career or grants[key]['skills'] != skills:
            raise ValueError('剧情技能奖励来源与已保存授予记录冲突')
        return False
    grants[key] = value
    return True


def validate(progress, committed):
    from story_opening import REWARDS
    grants = progress[FIELD]
    if type(grants) is not dict or not grants:
        raise ValueError('剧情技能授予记录必须是非空来源表')
    for key, value in grants.items():
        if (type(key) is not str or not key.isdecimal() or str(int(key)) != key
                or int(key) not in committed or int(key) not in REWARDS or type(value) is not dict
                or set(value) != {'career', 'level', 'skills'}
                or type(value['career']) is not int or not 0 <= value['career'] < 14
                or type(value['level']) is not int or not 1 <= value['level'] <= 200
                or type(value['skills']) is not list or not value['skills']
                or any(type(sid) is not int for sid in value['skills'])):
            raise ValueError('剧情技能授予缺少有效的原任务来源')
        if value['skills'] != reward_skills(int(key), value['career'], value['level']):
            raise ValueError('剧情技能授予与原任务奖励不符')


def project(profile, progress):
    from native_skill_entries import entry_from_resource
    grants = progress.get(FIELD, {})
    if not grants:
        return profile
    out = copy.deepcopy(profile)
    data = definitions()
    entries = {row['group_id']: row for row in out.get('skill_entries', ())}
    added = []
    for key, value in grants.items():
        if value['career'] != profile['id']:
            continue
        for sid in value['skills']:
            minimum = data['rows'][sid]['original_min_level']
            if minimum is not None and profile['level'] < minimum:
                continue
            entry = entry_from_resource(data['resources'][sid])
            previous = entries.get(entry.group_id)
            if previous is not None and previous['level'] >= entry.level:
                continue
            if previous is not None:
                out['skills'] = [old for old in out['skills'] if old != previous['skill_id']]
            entries[entry.group_id] = asdict(entry)
            if sid not in out['skills']:
                out['skills'].append(sid)
            added.append(sid)
    out['skill_entries'] = list(entries.values())
    present = {row['id'] for row in out['resources']['rows']}
    todo = list(added)
    seen = set()
    while todo:
        sid = todo.pop()
        if sid in seen:
            continue
        seen.add(sid)
        row = data['resources'][sid]
        if sid not in present:
            out['resources']['rows'].append(copy.deepcopy(row))
            present.add(sid)
        todo.extend(row.get('subSkills', {}).get('values', []))
    names = dict(out.get('skill_names', {}))
    for sid in added:
        name = data['rows'][sid]['name']
        if name:
            names[str(sid)] = name
    out['skill_names'] = names
    return out
