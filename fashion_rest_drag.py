"""一念生财与醉卧春风按同心或金兰关系解除暂离并拖至施放者。"""

from dataclasses import dataclass
import copy
import math

from fashion_elegant_idle import LEAVE
from fashion_relation_targets import RADIUS, matches_recipient, select_jinlan, select_tongxin
from native_raid_team import MAX_OUTBOX
from native_skill_cooldowns import build_skill_cooldown
from skill_protocol import build_cast_visual_probe, decode_cast_request
from static.travel.position_correction import build_physical_correction


# SkillLogical_Fashion: 原入口、阻断状态、拖拽子技及落点效果。
ACTIONS = {
    20201688: (402075, 20201708, 402087, '一念生财'),
    20201689: (402075, 20201708, 402087, '一念生财'),
    20201973: (402534, 20201975, 402535, '醉卧春风'),
    20201974: (402534, 20201975, 402535, '醉卧春风'),
}
FALLBACKS = {20201688: 20201689, 20201973: 20201974}
COOLDOWN_MS = 4000
DRAG_DELAY = 2.0


@dataclass
class Drag:
    owner: object
    owner_scope: tuple
    owner_terrain: object
    target_scope: tuple
    relation: int | str
    effect: int
    skill: int
    expires: float
    due: float | None = None
    ticket: str | int | None = None
    point: dict | None = None


def cooldown(spell, remaining=COOLDOWN_MS):
    return build_skill_cooldown(dict(id=spell, cd_id=spell, native_cd_ms=COOLDOWN_MS),
                                remaining_ms=min(remaining, COOLDOWN_MS))


def find(manager, packet, scope, key):
    direction = decode_cast_request(packet)['caster_direction']
    return execute(manager, scope, key[1], key[2], direction)


def execute(manager, scope, spell, flow, direction):
    blocked, child, effect, name = ACTIONS[spell]
    team = manager._online_team()
    entry = manager.c.active[0].entry_skills
    store = manager.c.active[2].store
    now = manager.clock()
    state = entry.fresh_state(scope)
    actor = scope[0]
    if (team is None or manager.terrain is None or spell not in manager.c.profile['_literal_book_skills']
            or entry.members(state, actor, 'ID', blocked, now) or not store.state.powers[0][0]
            or store.state.travel['pending'] is not None):
        raise ValueError(f'当前无法使用{name}寻找同心或金兰')
    if now < manager.cooldowns.get((actor, spell), 0):
        raise ValueError('找同心尚在冷却')
    if not math.isfinite(direction):
        raise ValueError('找同心方向无效')
    team._publish()
    registry = team.registry
    with registry.lock:
        if spell in FALLBACKS:
            target = select_tongxin(team, scope, store)
            targets = (target,) if target is not None else ()
            if target is None:
                manager.jinlan_fallbacks[FALLBACKS[spell]] = (scope, now + 1, direction)
        else:
            targets = select_jinlan(team, scope, store)
        for guest, guest_scope, relation in targets:
            if guest.lease.token not in registry.rest_drags:
                registry.rest_drags[guest.lease.token] = Drag(
                    team.lease, scope, manager.terrain, guest_scope, relation, effect, child, now+10)
    manager.cooldowns[actor, spell] = now + COOLDOWN_MS / 1000
    manager.seen[scope, spell, flow] = True
    if len(manager.seen) > 256:
        manager.seen.pop(next(iter(manager.seen)))
    return [build_cast_visual_probe(spell, actor, flow, routine=1, caster_direction=direction), cooldown(spell)]


def _release(scope, entry, store, sample):
    from literal_skill_books import before_cast, material
    from native_fashion_summons import prepare_cast_state

    row = material()['rows'][LEAVE]
    before = entry.fresh_state(scope)
    context = dict(scope=scope, target=entry.actor, powers=store.state.powers)
    entry.check(row, before, context)
    before_cast(entry, row, before, context)
    state, serial, packets = prepare_cast_state(entry, row, scope, sample, store, logic=True)
    entry.cancel('other_accepted_cast')
    state['version'] += 1
    entry.state, entry.scope, entry.serial = state, scope, serial
    return [build_cast_visual_probe(LEAVE, entry.actor, 0, routine=1), *packets]


def clear(manager, team):
    job = team.registry.rest_drags.pop(team.lease.token, None)
    if job is not None and job.ticket is not None:
        manager.terrain.cancel_height(job.ticket)


def poll(manager, team, scope):
    registry = team.registry
    key = team.lease.token
    job = registry.rest_drags.get(key)
    if job is None:
        return []
    now = manager.clock()
    owner = registry.peers.get(job.owner.token)
    if (scope != job.target_scope or manager.terrain is None or now >= job.expires or owner is None
            or not registry.interaction_invites.live_scope(job.owner_scope)):
        clear(manager, team)
        return []
    entry = manager.c.active[0].entry_skills
    store = manager.c.active[2].store
    if (not matches_recipient(store, owner, job.relation)
            or not store.state.powers[0][0] or store.state.travel['pending'] is not None):
        clear(manager, team)
        return []
    if job.due is not None and now < job.due:
        return []
    caster, caster_map, caster_scene, _ = job.owner_scope
    source = job.owner_terrain.player_sample(caster_scene, caster, caster_map)
    if source is None:
        if job.ticket is not None:
            manager.terrain.cancel_height(job.ticket)
            job.ticket = None
            job.point = None
        return []
    sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
    if sample is None:
        return []
    x, y = map(round, source['physical_position'][:2])
    layer = source['position'][3]
    if sample['position'][3] != layer:
        clear(manager, team)
        return []
    if job.due is None:
        if math.hypot(x - sample['physical_position'][0], y - sample['physical_position'][1]) > RADIUS:
            del registry.rest_drags[key]
            return []
        try:
            result = _release(scope, entry, store, sample)
        except ValueError:
            del registry.rest_drags[key]
            return []
        job.due = now + DRAG_DELAY
        return result
    point = dict(key='rest-drag', x=x, y=y, layer=layer)
    if job.point != point:
        if job.ticket is not None:
            manager.terrain.cancel_height(job.ticket)
        job.point = None
        job.ticket = manager.terrain.request(scope[2], scope[0], scope[1], [point], sample['position'][2])
        if job.ticket is not None:
            job.point = point
        return []
    answer = manager.terrain.take(job.ticket)
    if answer is None:
        return []
    del registry.rest_drags[key]
    if answer.get('timeout'):
        return []
    result, = answer['points']
    if not result['ok'] or any(result[k] != point[k] for k in ('key', 'x', 'y')):
        return []
    try:
        correction = build_physical_correction(scope[0], x, y, math.trunc(result['physical_z']), layer)
    except ValueError:
        return []
    state = entry.fresh_state(scope)
    worker = copy.copy(entry)
    worker.state = state
    from native_basic_attacks import interrupt

    interrupt(state)
    effects = []
    worker.add_buff(state, scope[0], job.effect, 1000, effects, source=owner.lease.actor, literal_book=True)
    visual = build_cast_visual_probe(job.skill, owner.lease.actor, 0, routine=1, target=scope[0])
    if len(owner.outbox) + len(effects) + 1 <= MAX_OUTBOX:
        registry._deliver([(owner.lease, [visual, *effects])])
    entry.cancel('fashion_tongxin_drag')
    state['version'] += 1
    entry.state, entry.scope, entry.serial = state, scope, worker.serial
    return [visual, correction, *effects]
