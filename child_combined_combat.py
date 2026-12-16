"""Single-hit offline combat for the current practice child's equipped skill."""

from functools import cache
import json
import math

from child_lessons import attending
from child_skill_books import SOURCE, combined_book, combined_groups
from native_dungeon_damage import POLICY
from native_purchase_store import PurchaseError
from native_system_chat import build_system_chat
from native_skill_cooldowns import build_skill_cooldown
from npc_terrain import show_native_damage_if_missing
from skill_protocol import build_cast_visual_probe, decode_cast_request
from skill_support import build_cast_failure
from static.world_mobs.world_mob_packets import hit_feedback
from world_mob_combat import apply_quote


COOLDOWN_SECONDS = 120
CHILD_REACH = 600
COMBINED_ID_BLOCK = 1000
# The current original entrances and their declared stages use these ID blocks.
COMBINED_ID_BLOCKS = frozenset((11014, 11130, 11145, 11152, 11162, 12401, 13321,
                                14131, 15321, 16121, 17141, 18121, 19121, 20021))


@cache
def entrances():
    source = SOURCE.with_name('companion_combat_sources_20261123.json')
    ranks = json.loads(source.read_bytes())['child']['ranks']
    return {row['actor_skill']: (int(rank), row['group'], row['level']) for rank, row in ranks.items()}


@cache
def _combat_skill_fields():
    source = SOURCE.with_name('companion_skill_lookup_20261123.json')
    skills = json.loads(source.read_bytes())['skills']
    roots = entrances()
    combined = set(roots)
    for spell in roots:
        combined.update(skills[str(spell)]['fields']['m_kSubSkillsArray'])
    columns = ('m_nSkillID', 'm_kSubSkillsArray', 'm_nCastGroupID', 'm_nCastGroupSN',
               'm_fCDLength', 'm_nNeedsDistanceMax', 'm_nBehaviorID')
    result = {}
    for spell in combined:
        fields = skills[str(spell)]['fields']
        result[spell] = {column: fields[column] for column in columns}
    return result


@cache
def stage_bindings():
    skills = _combat_skill_fields()
    result = {}
    for spell in entrances():
        fields = skills[spell]
        stages = {}
        for subskill in fields['m_kSubSkillsArray']:
            if subskill // COMBINED_ID_BLOCK != spell // COMBINED_ID_BLOCK:
                raise ValueError('combined skill stage ID block differs from its entrance')
            subfields = skills[subskill]
            if int(subfields['m_nCastGroupID']) != spell:
                raise ValueError('combined skill stage group source mismatch')
            stage = int(subfields['m_nCastGroupSN'])
            stages.setdefault(stage, []).append(subskill)
        if stages and sorted(stages) != list(range(1, max(stages) + 1)):
            raise ValueError('combined skill stage sequence is not contiguous')
        last_stage = max(stages, default=0)
        for stage, skills_at_stage in stages.items():
            for subskill in skills_at_stage:
                if subskill in result:
                    raise ValueError('combined skill stage is shared by multiple entrances')
                result[subskill] = (spell, stage, last_stage)
    return result


@cache
def cooldown_bindings():
    skills = _combat_skill_fields()
    result = {}
    for spell in entrances():
        fields = skills[spell]
        if fields['m_nSkillID'] != spell:
            raise ValueError('combined skill cooldown source ID mismatch')
        cooldown_ms = int(fields['m_fCDLength'])
        if cooldown_ms != COOLDOWN_SECONDS * 1000:
            raise ValueError('combined skill cooldown differs from the shared offline rule')
        # Base definitions use their own ID as the type-1 cache key. The
        # captured combined-skill closure has no parent alias for these entries.
        result[spell] = dict(id=spell, cd_id=spell, native_cd_ms=cooldown_ms)
    return result


@cache
def reach_bindings():
    skills = _combat_skill_fields()
    result = {}
    for spell in entrances():
        fields = skills[spell]
        if fields['m_nSkillID'] != spell:
            raise ValueError('combined skill reach source ID mismatch')
        reach = int(fields['m_nNeedsDistanceMax'])
        if not 0 < reach <= 10000:
            raise ValueError('combined skill reach outside the recovered resource bounds')
        result[spell] = reach
    return result


def _combined_skill_equipped(service, children, child, rank, group):
    skills = children['skills']
    page = skills['pages'][skills['selected']]
    entry = next((row for row in page['children'] if row['index'] == child['index']), None)
    return (
        group == combined_book()['book']['career_skills'][str(service.role['career'])]
        and child['combine_slots'][0]
        and entry is not None
        and entry['combine'][0] == rank
        and any(known == rank for known, _, _ in skills['entries'])
        and all(value >= minimum for value, minimum in
                zip(child['prime'], combined_groups()[group]['required_primary']))
    )


@cache
def offline_schedules():
    """离线约定：原 SN 顺序、默认 Strike 时长；不是原阶段 producer。"""
    skills = _combat_skill_fields()
    source = SOURCE.with_name('child_combined_schedule_20261126.json')
    behaviors = json.loads(source.read_bytes())['behaviors']
    durations = {}
    for behavior, row in behaviors.items():
        duration = sum(next((strike['time']
                             for role in ('mAttackerInfos', 'mPuppetInfos', 'mDefenderInfos', 'mAffectedInfos')
                             for strike in element['roles'][role] if strike['strike_type'] == 0), 0)
                       for element in row['elements'])
        if not math.isfinite(duration) or duration < 0:
            raise ValueError('combined skill behavior duration is invalid')
        durations[int(behavior)] = duration
    result = {}
    bindings = stage_bindings()
    for root in entrances():
        stages = {}
        for spell in skills[root]['m_kSubSkillsArray']:
            behavior = skills[spell]['m_nBehaviorID']
            stages.setdefault(bindings[spell][1], []).append(
                (spell, durations[behavior] if behavior else 0))
        result[root] = tuple(tuple(stages[stage]) for stage in sorted(stages))
    return result


def _validated_stage(service, world, delivery):
    active = service.combined_combat_stage
    if active is None:
        raise PurchaseError('师妹合击阶段已结束。')
    store = service.mall.store
    try:
        store.assert_current_save()
        if (world is None or not world.active() or world.story_instance
                or store.state.travel['instance'] or store.state.travel['pending'] is not None
                or store.state.powers[0][0] <= 0):
            raise PurchaseError('当前状态无法继续师妹合击。')
        # 离线阶段最多存活至本入口冷却结束，不把旧轮续段留到下一轮。
        if world.clock() >= service.combined_combat_ready_at:
            raise PurchaseError('师妹合击阶段已过期。')
        if active['scene'] != world.scene or active['map_id'] != world.map_id:
            raise PurchaseError('师妹合击场景已变化。')

        delivery.bind()
        children = store.state.children
        child = next((row for row in children['children'] if row['index'] == children['practice']), None)
        companion = delivery.registered
        if (child is None or companion is None or delivery.target is not companion
                or child['rid'] != active['child_rid'] or companion.actor != active['companion_actor']
                or companion.pupil != active['child_rid'] or attending(child, int(store.wall_clock()))):
            raise PurchaseError('当前修习的师妹已变化。')

        rank, group, _ = entrances()[active['spell']]
        if not _combined_skill_equipped(service, children, child, rank, group):
            raise PurchaseError('当前师妹合击配置已变化。')

        mob = world.state['mobs'].get(active['target'])
        if mob is None or mob['generation'] != active['generation']:
            raise PurchaseError('师妹合击目标已变化。')
        sample = world._sample()
        layer = mob['wire_position'][3]
        if (sample is None or sample['position'][3] != layer
                or companion.npc.layer != layer):
            raise PurchaseError('师妹合击的同层位置已无法确认。')
    except PurchaseError:
        service.combined_combat_stage = None
        raise
    return active


def _accept_stage(service, spell, flow, direction, now):
    active = service.combined_combat_stage
    packet = build_cast_visual_probe(spell, service.actor, flow, routine=0x100,
                                     caster_direction=direction, target=active['target'])
    if active['stage'] == active['last_stage']:
        service.combined_combat_stage = None
    else:
        candidates = offline_schedules()[active['spell']][active['stage'] - 1]
        duration = next(duration for candidate, duration in candidates if candidate == spell)
        active.update(stage=active['stage'] + 1, next_at=now + duration, direction=direction)
    service.combined_combat_requests[active['spell'], active['flow']].add((spell, flow))
    return packet


def poll(service, world, delivery):
    """每次轮询最多发一续段；由会话轮询显式接入，不伪造客户端请求。"""
    with service.lock:
        if service.combined_combat_stage is None:
            return []
        try:
            active = _validated_stage(service, world, delivery)
        except PurchaseError:
            return []
        now = world.clock()
        if now < active['next_at']:
            return []
        candidates = offline_schedules()[active['spell']][active['stage'] - 1]
        # 同 SN 的零动作控制分支不与其动作分支重复派发。
        spell, _ = max(candidates, key=lambda row: row[1] > 0)
        return [_accept_stage(service, spell, active['flow'], active['direction'], now)]


def cast(service, world, delivery, inner):
    spell = int.from_bytes(inner[32:36], 'big')
    if spell // COMBINED_ID_BLOCK not in COMBINED_ID_BLOCKS:
        return None
    entrance = spell in entrances()
    stages = stage_bindings()
    if not entrance and spell not in stages:
        return None
    if int.from_bytes(inner[16:24], 'big') != service.actor:
        return []
    try:
        request = decode_cast_request(inner)
    except ValueError:
        return []
    flow = request['request_flow']
    if not entrance:
        parent, stage, last_stage = stages[spell]
        key = spell, flow
        with service.lock:
            completed = next(reversed(service.combined_combat_requests.values()), ())
            if key in completed:
                return []
            try:
                active = _validated_stage(service, world, delivery)
                if (active['spell'] != parent or active['stage'] != stage
                        or active['last_stage'] != last_stage or not math.isfinite(request['caster_direction'])):
                    raise PurchaseError('师妹合击阶段已结束。')
            except PurchaseError:
                return [build_cast_failure(spell, flow)]

            return [_accept_stage(service, spell, flow, request['caster_direction'], world.clock())]
    key = spell, flow
    store = service.mall.store
    with service.lock:
        if key in service.combined_combat_requests:
            return []
        try:
            store.assert_current_save()
            if world is None or not world.active() or store.state.travel['instance'] or world.story_instance:
                raise PurchaseError('师妹合击可在公开地图对野怪施放。')
            now = world.clock()
            if now < service.combined_combat_ready_at:
                raise PurchaseError('师妹合击尚在冷却。')
            if store.state.powers[0][0] <= 0 or store.state.travel['pending'] is not None:
                raise PurchaseError('当前状态无法施放师妹合击。')

            children = store.state.children
            child = next((row for row in children['children'] if row['index'] == children['practice']), None)
            delivery.bind()
            companion = delivery.registered
            if (child is None or companion is None or delivery.target is not companion
                    or companion.pupil != child['rid'] or attending(child, int(store.wall_clock()))):
                raise PurchaseError('请先呼唤当前修习的师妹。')

            rank, group, level = entrances()[spell]
            cooldown = cooldown_bindings()[spell]
            reach = reach_bindings()[spell]
            if not _combined_skill_equipped(service, children, child, rank, group):
                raise PurchaseError('请在当前配置页装配本门派已学会的师妹合击。')

            target = world._explicit_target(request)
            mob = world.state['mobs'].get(target)
            if (mob is None or not mob['alive'] or not mob['enemy'] or not mob['visible']
                    or mob['service'] or target in world.c.npcs.by_actor):
                raise PurchaseError('请选中同场存活的野怪。')
            point = world.points[mob['point_id']]
            if point.get('story_group') or point.get('story_credit'):
                raise PurchaseError('该剧情目标不能使用师妹合击。')
            sample = world._sample()
            npc = companion.npc
            wire = mob['wire_position']
            if (sample is None or not math.isfinite(request['caster_direction'])
                    or sample['position'][3] != wire[3] or npc.layer != wire[3]
                    or math.dist(sample['physical_position'], mob['physical_position'][:3]) > reach
                    or math.dist((npc.x, npc.y, npc.z), wire[:3]) > CHILD_REACH):
                raise PurchaseError('你或师妹离目标太远，无法施放合击。')
            current, maximum = mob['hp']
            damage = min(current - mob.get('hp_floor', 0), sum(child['prime'][:5]) // 5 + 2 * level)
            if damage <= 0:
                raise PurchaseError('当前目标无法受到师妹合击伤害。')
        except PurchaseError as error:
            return [build_cast_failure(*key), build_system_chat(str(error), server_time=int(store.wall_clock()))]

        hp = current - damage, maximum
        generation = mob['generation']
        killed = hp[0] == 0
        serial = world.serial + 1
        plan = dict(policy=POLICY, caster=service.actor, target=target, damage=damage, killed=killed,
                    expected_hp=mob['hp'], new_hp=hp, expected_dingli=mob['dingli'], new_dingli=mob['dingli'])
        quote = dict(context=dict(map_id=world.map_id, scene=world.scene, owner=service.actor),
                     receipt=f'{world.scene}:{service.actor}:{serial}:child', target=target,
                     template_id=mob['template_id'], generation=generation,
                     expected_position=tuple(mob['physical_position']), damage_plan=plan,
                     death_token=f'{world.scene}:{target}:{generation}' if killed else None)
        draft, _ = apply_quote(world.state, quote)
        ack = build_cast_visual_probe(spell, service.actor, flow, routine=0x100,
                                     caster_direction=request['caster_direction'], target=target)
        packets = hit_feedback(ack, target=target, damage=damage, hp=hp, caster=service.actor,
                               skill_id=spell, request_flow=flow,
                               timestamp=int(store.wall_clock()) if killed else None)
        try:
            world._capture_deaths(draft)
        except OSError as error:
            return [build_cast_failure(*key), build_system_chat(str(error), server_time=int(store.wall_clock()))]
        world.serial = serial
        packets.extend(world._install_hit(draft, [quote], key, dict(serial=serial), dict(skill_id=spell)))
        service.combined_combat_ready_at = now + cooldown['native_cd_ms'] / 1000
        packets.append(build_skill_cooldown(cooldown, total_ms=cooldown['native_cd_ms']))
        last_stage = max((binding[2] for binding in stages.values() if binding[0] == spell), default=0)
        service.combined_combat_stage = dict(
            spell=spell, stage=1, last_stage=last_stage, target=target,
            generation=generation, child_rid=child['rid'], companion_actor=companion.actor,
            scene=world.scene, map_id=world.map_id, flow=flow,
            direction=request['caster_direction'], next_at=now)
        # 只按成功入口保留512轮回执；续段重发仅在所属轮次内去重。
        service.combined_combat_requests[key] = set()
        if len(service.combined_combat_requests) > 512:
            del service.combined_combat_requests[next(iter(service.combined_combat_requests))]
        show_native_damage_if_missing(world.terrain, (service.actor, world.map_id, world.scene, 0), packets[0])
        world.emit('child_combined_hit', actor=companion.actor, owner=service.actor, skill=spell,
                   target=target, damage=damage, hp=hp, killed=killed, generation=generation)
        return packets
