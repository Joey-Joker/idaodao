"""61件馥郁装备实际佩戴时提供原逻辑、动作及Buff资源；不授予施放权限。"""
from copy import deepcopy
from functools import cache
from hashlib import sha256
from pathlib import Path
import json

PATH = Path(__file__).resolve().parent / 'static/gifts/fybattle_scope50_20261207/skill58_original_logical.json'
SHA256 = 'b81f8bc3b7654e87a8bcd5d2150bff914ae2ad74ad48f12d30353e2598e7c66d'
EFFECTS_PATH = PATH.with_name('skill58_original_effects.json')
EFFECTS_SHA256 = 'e5c8b2eaddcb9136d0ac3d5613fdc5441746546e3094e2ad3e5ea57bcfb87a89'


@cache
def resources():
    raw = PATH.read_bytes()
    if sha256(raw).hexdigest() != SHA256:
        raise ValueError('馥郁58条技能原逻辑资源改变')
    return json.loads(raw)


@cache
def effect_resources():
    raw = EFFECTS_PATH.read_bytes()
    if sha256(raw).hexdigest() != EFFECTS_SHA256:
        raise ValueError('馥郁58条技能原动作及Buff资源改变')
    source = json.loads(raw)
    if source['primary_logical_sha256'] != SHA256:
        raise ValueError('馥郁原动作及Buff与原逻辑版本不符')
    return source


def contains_skill(skill_id):
    # 当前固定哈希的原逻辑和临时技能表都在此区间。
    if not 320010216 <= skill_id <= 320012103:
        return False
    key = str(skill_id)
    return key in resources()['rows'] or key in effect_resources()['temporary_skill_rows']


def selected(skill_ids):
    """仅沿原SubSkills/CastSkill关系选择依赖，不按相邻ID扩展。"""
    source = resources()
    pending = list(skill_ids)
    selected_ids = set()
    children = {}
    for edge in source['edges']:
        children.setdefault(edge['parent'], []).append(edge['child'])
    while pending:
        sid = pending.pop()
        if sid in selected_ids:
            continue
        # 调用方只传当前有效装备的原Spell向量；未知ID须暴露内部契约错误。
        source['rows'][str(sid)]
        selected_ids.add(sid)
        pending.extend(children.get(sid, ()))
    rows = [deepcopy(source['rows'][str(sid)]) for sid in sorted(selected_ids)]
    for row in rows:
        # 本批156条原冷却都是整毫秒；原float仍保存在original_fields。
        if not float(row['cdLength']).is_integer():
            raise ValueError('馥郁原冷却不满足现有整数毫秒接口')
        row['cdLength'] = int(row['cdLength'])
    return rows


def project(profile, skill_ids):
    if not skill_ids:
        return profile
    rows = {row['id']: row for row in profile['resources']['rows']}
    owned = selected(skill_ids)
    for row in owned:
        rows[row['id']] = row
    source = effect_resources()
    logical = {str(row['id']): row for row in owned}
    buff_ids = set()
    temporary = {}
    pending = list(logical)
    while pending:
        sid = pending.pop()
        buff_ids.update(source['skill_buff_ids'][sid])
        for edge in source['buff_skill_edges']:
            key = str(edge['skill_id'])
            if edge['buff_id'] in buff_ids and key not in logical:
                row = source['temporary_skill_rows'][key]
                temporary[key] = logical[key] = row
                pending.append(key)
    behavior_ids = {str(row['behaviorID']) for row in logical.values() if row['behaviorID']}
    definitions = {str(bid): source['buff_definitions'][str(bid)] for bid in sorted(buff_ids)}
    buff_behavior_ids = {str(row['original_fields']['dwBehaviorID']) for row in definitions.values()
        if row['original_fields']['dwBehaviorID']}
    effects = deepcopy(dict(source_sha256=EFFECTS_SHA256,
        skill_behaviors={bid: source['skill_behaviors'][bid] for bid in sorted(behavior_ids)},
        buff_definitions=definitions,
        buff_behaviors={bid: source['buff_behaviors'][bid] for bid in sorted(buff_behavior_ids)},
        temporary_skill_rows=temporary,
        buff_skill_edges=[edge for edge in source['buff_skill_edges'] if edge['buff_id'] in buff_ids],
        replacements=[row for row in source['replacements'] if str(row['buff_behavior_id']) in buff_behavior_ids]))
    return dict(profile, resources=dict(profile['resources'], rows=list(rows.values()), fybattle_effects=effects))
