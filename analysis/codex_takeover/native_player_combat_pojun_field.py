"""大驱影阵·破军的已提交脉冲及其真实敌对受方。"""
from dataclasses import dataclass, replace
import copy
import math

from native_player_combat_control import (
    CONTROL_ATTRS, LAYERS, Lease, POLICY, SECONDS, _SEAL, _array_ward, _immune_lease,
    _knockup_buff, _lease_signature, superarmor,
)
from native_player_combat_relation import Rejected, battlefield_side_facts
from native_raid_actor_protocol import build_stop
from native_raid_team import TeamRejected
from native_zhenwu_fusion import FIELD, GATHER_RADIUS, MARK, NEAR, POJUN, POJUN_PULSE_RADIUS, SECOND, paid_field, pulse_contains, pulse_multiplier
from native_career_mechanic_state import profile_fingerprint


@dataclass(frozen=True)
class Pulse:
    duel: str | None
    battlefield: tuple | None
    source: object
    target: object
    source_key: tuple
    target_key: tuple
    center: tuple
    event: str
    flow: int
    control: str
    deadline: float
    field_key: str


def _within(position, center, radius):
    return position[3] == center[3] and math.dist(position[:3], center[:3]) <= radius


def tick_peers(owner, entry, state, facts):
    field = state['career_semantics']['0']['statuses'][FIELD]
    player = getattr(owner.c, 'player_combat', None)
    if (field['source'] != POJUN or player is None or player.host is not owner or player.entry is not entry
        or not field['next_tick'] <= facts['now'] < field['until']
        or not _within(facts['position'], field['position'], 10)):
        return ()
    relations = player.manager.relations
    with relations.registry.lock:
        targets = []
        for peer, duel, battlefield in relations.combat_opponents(player.lease):
            try:
                relations._pair(player.lease, peer, battlefield=battlefield is not None)
                snapshot = relations._snapshot(peer)
            except (Rejected, TeamRejected):
                continue
            position = snapshot.context['position']
            if snapshot.context['powers'][0][0] > 0 and pulse_contains(POJUN, field['position'], position):
                sides = tuple(battlefield_side_facts(side) for side in battlefield) if battlefield is not None else None
                targets.append((peer.actor, peer.token, snapshot.entry_id, duel, sides, tuple(position)))
        if targets:
            paid_field(entry, dict(source_root=POJUN, **{MARK: field['cast_key']}), facts)
        return tuple(targets)


def queue_damage(tick):
    from native_player_combat_zhenwu_area import FieldWave
    from native_zhenwu_fusion import pulse_damage_rows, pulse_visual

    service = tick.owner.c.player_combat
    targets = tick.context['daquying_peers']
    action, = (a for a in tick.batch.actions if a.get('feature') == 'daquying.pulse')
    entry = tick.controller
    field = entry.state['career_semantics']['0']['statuses'][FIELD]
    at = tick.context['now']
    _, generation, flow = map(int, field['cast_key'].split(':'))
    count = action['target_count']
    players = action['target_player_count']
    if (action[MARK] != field['cast_key'] or field['next_tick'] != at + 1
        or tick.action.token not in entry._career_action_installed
        or action['multiplier'] != pulse_multiplier(POJUN, players)
        or tuple(action['origin']) != tuple(field['position']) or count < players or players != len(targets)
        or service.zhenwu_area is not None):
        raise ValueError('破军真人阵伤须绑定本次已提交的原阵法脉冲')
    facts = dict(daquying_cast=field['cast_key'], pulse_at=at, target_count=count,
                 target_player_count=players, player_target_count=players,
                 position=tuple(action['origin']), scope=tick.context['scope'])
    phase = dict(root=POJUN, skill=POJUN, flow=flow, generation=generation, ordinal=0,
                 expires=at + 1)
    visual = pulse_visual(entry, field, tick.context)
    service.zhenwu_area = FieldWave(phase, visual, facts, targets, damage_rows=pulse_damage_rows(tick.action, POJUN))


def record(owner, entry, actions):
    if entry.profile['id'] != 0 or entry.profile.get('_fusion', {}).get('target') != POJUN:
        return
    player = getattr(owner.c, 'player_combat', None)
    if player is None or player.entry is not entry or player.host is not owner:
        return
    effects = [a for a in actions if a.get('source_root') == POJUN and
               (a['kind'], a.get('feature')) in (('control_area', 'daquying.control'),
               ('control_area', 'daquying.finish'), ('periodic_area_damage', 'daquying.pulse'))]
    if not effects:
        return
    statuses = entry.state['career_semantics']['0']['statuses']
    relations = player.manager.relations
    with relations.registry.lock:
        opponents = []
        for peer, duel, battlefield in relations.combat_opponents(player.lease):
            try:source, target = relations._pair(player.lease, peer, battlefield=battlefield is not None)
            except (Rejected, TeamRejected):continue
            opponents.append((peer, duel, battlefield, source, target))
        now = entry.clock()
        for action in effects:
            pulling = action['kind'] == 'periodic_area_damage'
            kind = 'pull' if pulling else action['control']
            field = statuses.get(SECOND if kind == 'knockup' else FIELD)
            if field is None:
                continue
            center = tuple(action['origin'])
            radius = GATHER_RADIUS if pulling else NEAR
            if (action['radius_cm'] != (POJUN_PULSE_RADIUS if pulling else NEAR)
                or kind not in ('suppression', 'knockup', 'pull')
                or pulling and action[MARK] != field['cast_key']):
                raise ValueError('大驱影阵破军范围原动作改变')
            key = field['cast_key']
            queue = relations.pojun_pulls if pulling else relations.pojun_controls
            seconds = 1. if pulling else action['seconds']
            for peer, duel, battlefield, source, target in opponents:
                if _within(target.physical, center, radius):
                    pulse = Pulse(duel, battlefield, player.lease, peer,
                        source.key(player.lease), target.key(peer), center,
                        f'daquying:{entry.actor}:{key}:{kind}:{now}', int(key.rsplit(':', 1)[1]), kind,
                        min(field['until'], now + seconds), key)
                    pending = queue.setdefault(peer.token, {})
                    if pulling:
                        for event, old in tuple(pending.items()):
                            if old.source == player.lease:
                                pending.pop(event)
                    pending[pulse.event] = pulse


def _consume(player,queue,key):
    relations = player.manager.relations
    pulse = queue.get(key)
    if pulse is None:
        return None
    entry = player.entry
    host = player.host
    now = entry.clock()
    if (now >= pulse.deadline or pulse.battlefield is None
        and relations.members.get(player.lease.token) != pulse.duel):
        queue.pop(key)
        return None
    if player.blocked or player.c.fashion_youyu.blocked:
        return None
    try:
        if pulse.battlefield is not None and relations._battlefield(pulse.source, pulse.target) != pulse.battlefield:
            queue.pop(key)
            return None
        source, target = relations._pair(pulse.source, pulse.target, battlefield=pulse.battlefield is not None)
    except (Rejected, TeamRejected):
        return None
    if (source.key(pulse.source), target.key(pulse.target)) != (pulse.source_key, pulse.target_key):
        queue.pop(key)
        return None
    from native_taibai_player_poxue_effects import published_control_suppressed
    if published_control_suppressed(relations,pulse.source.token,now):
        queue.pop(key)
        return None
    sample = host._sample()
    if sample is None:
        return None
    queue.pop(key)
    scope = (*target.scope[:3], 0)
    position = tuple(sample['physical_position']) + (sample['position'][3],)
    state = entry.fresh_state(scope)
    radius = GATHER_RADIUS if pulse.control == 'pull' else NEAR
    if (host.store.state.powers[0][0] <= 0 or not _within(position, pulse.center, radius) or _immune_lease(entry, state, scope, now)
        or superarmor(entry, state, scope, now) or _array_ward(host, entry, scope, position, now)):
        return None
    return pulse, scope, position, state, tuple(sample['position'])


def poll_pull(player):
    if player.zhenwu_gather is not None:
        return
    relations = player.manager.relations
    queue = relations.pojun_pulls.get(player.lease.token)
    if not queue:
        return
    from native_player_combat_zhenwu_area import Gather

    competing = tuple(queue)
    for event in reversed(competing):
        current = _consume(player, queue, event)
        if current is None:
            continue
        pulse, scope, position, _, _ = current
        player.zhenwu_gather = Gather(pulse.event, pulse.duel, scope, position, pulse.center,
            pulse.deadline, root=POJUN, radius=GATHER_RADIUS, field_key=pulse.field_key,
            field_source=pulse.source.token, competing_pulls=competing,
            battlefield=tuple(battlefield_side_facts(side) for side in pulse.battlefield)
            if pulse.battlefield is not None else None)
        break
    if not queue:
        relations.pojun_pulls.pop(player.lease.token)


def discard_competing_pulls(player, gather):
    """一个方向已交付后消费同批候选，后到的新脉冲继续独立等待。"""
    relations = player.manager.relations
    with relations.registry.lock:
        queue = relations.pojun_pulls.get(player.lease.token)
        if queue is None:
            return
        for event in gather.competing_pulls:
            queue.pop(event, None)
        if not queue:
            relations.pojun_pulls.pop(player.lease.token)


def poll(player):
    relations = player.manager.relations
    queue = relations.pojun_controls.get(player.lease.token)
    if not queue:
        return ()
    packets = []
    for event in tuple(queue):
        current = _consume(player, queue, event)
        if current is not None:
            packets.extend(_install(player, current))
    if not queue:
        relations.pojun_controls.pop(player.lease.token)
    return packets


def _install(player, current):
    pulse, scope, _, state, wire = current
    entry = player.entry
    host = player.host
    now = entry.clock()
    status = state.setdefault('status', {})
    controls = status.setdefault('career_controls', {})
    layers = status.setdefault(LAYERS, {})
    actor = str(entry.actor)
    prior = controls.get(actor)
    if prior is not None and prior.get('policy') == POLICY:
        layers.setdefault(prior['control'], prior)
    until = now + SECONDS if pulse.control == 'knockup' else pulse.deadline
    old = layers.get(pulse.control)
    if old is not None and old['until'] >= until:
        return ()
    packets = []
    clone = copy.copy(entry)
    floating = None
    if pulse.control == 'knockup':
        floating = _knockup_buff(clone, state, pulse.source.actor, now, packets)
        if floating is None:
            return ()
        floating.update(career_effect_source=POJUN, career_effect_scope=scope, player_control_cap=pulse.event)
    row = dict(control=pulse.control, until=until, source=POJUN, scope=scope, generation=id(entry),
        source_actor=pulse.source.actor, source_flow=pulse.flow, source_event=pulse.event,
        buff_serial=floating['serial'] if floating is not None else None,
        cap=pulse.event, native_animation_verified=False, policy=POLICY)
    layers[pulse.control] = row
    controls[actor] = copy.deepcopy(max(layers.values(), key=lambda value: value['until']))
    packets.append(build_stop(entry.actor, tuple(round(v) for v in wire[:3]) + (wire[3],), 0.))
    lease = Lease(_SEAL, host, entry, scope, profile_fingerprint(entry.profile), host.c.session_nonce,
                  copy.deepcopy(row), copy.deepcopy(floating), wire, '')
    entry.state = state
    entry.scope = scope
    entry.serial = clone.serial
    setattr(entry, CONTROL_ATTRS[pulse.control], replace(lease, signature=_lease_signature(lease)))
    entry.cancel('player_' + pulse.control)
    return packets
