"""冲盈和光破军：首个真实命中提交后，逐个敌对受方安装范围击飞。"""
from dataclasses import dataclass
import copy
import math

from native_player_combat_control import (
    LAYERS, POLICY, _array_ward, _immune_lease, _install_layers,
    _knockup_buff, superarmor,
)
from native_player_combat_relation import Rejected
from native_raid_actor_protocol import build_stop
from native_raid_team import TeamRejected
from native_zhenwu_mechanics import (
    CONTROL, HEGUANG_POJUN_FIRST_RADIUS_CM, HEGUANG_POJUN_FIRST_POLICY,
)

ROOT = 18108001
FEATURE = 'heguang.pojun_first_area'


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
    deadline: float


def _within(position, center):
    return (position[3] == center[3]
            and math.dist(position[:3], center[:3]) <= HEGUANG_POJUN_FIRST_RADIUS_CM)


def area_action(actions):
    return next((a for a in actions if a.get('feature') == FEATURE and a['kind'] == 'control_area'), None)


def _record(player, action, flow, generation):
    if action is None:
        return
    entry = player.entry
    if (action['source_root'] != ROOT or action['control'] != 'knockup'
        or action['seconds'] != CONTROL or action['radius_cm'] != HEGUANG_POJUN_FIRST_RADIUS_CM
        or action['policy'] != HEGUANG_POJUN_FIRST_POLICY
        or f'once:heguang_pojun_first_area:{ROOT}:{generation}:{flow}'
           not in entry.state['career_semantics']['0']['once']):
        raise ValueError('和光破军范围击飞须绑定首个已提交命中动作')
    relations = player.manager.relations
    with relations.registry.lock:
        if not player.c.fashion_youyu.publish_current():
            return
        center = tuple(action['origin'])
        event = f'heguang-pojun-first:{entry.actor}:{generation}:{flow}'
        for peer, duel, battlefield in relations.combat_opponents(player.lease):
            try:
                source, target = relations._pair(player.lease, peer, battlefield=battlefield is not None)
            except (Rejected, TeamRejected):
                continue
            if _within(target.physical, center):
                queue = relations.heguang_pojun_controls.setdefault(peer.token, {})
                queue.setdefault(event, Pulse(duel, battlefield, player.lease, peer,
                    source.key(player.lease), target.key(peer), center, event, flow, entry.clock() + CONTROL))


def record_phase(prepared):
    from native_career_phase_bridge import Commit, _SEAL

    phase = prepared.phase
    if phase.issued['root'] != ROOT:
        return
    action = area_action(phase.builder.actions)
    if action is None:
        return
    entry, owner = phase.controller, phase.owner
    player = getattr(owner.c, 'player_combat', None)
    if player is None or player.entry is not entry or player.host is not owner:
        return
    if (type(prepared) is not Commit or prepared.seal is not _SEAL
        or prepared.action.token not in entry._career_action_installed
        or phase.generation != entry.generation):
        raise ValueError('和光破军范围击飞需要已安装的原NPC阶段')
    _record(player, action, phase.issued['flow'], phase.generation)


def record_player(player, result, request):
    from native_player_combat_phase import SourceResult, _SEAL, _result_signature

    action = area_action(result.batch.actions)
    if action is None:
        return
    job = player.manager.transfers.jobs[request.token]
    player.manager.transfers._check(job)
    if (type(result) is not SourceResult or result.seal is not _SEAL
        or result.signature != _result_signature(result) or result.source.entry is not player.entry
        or job.request != request or job.status != 'acknowledged'
        or not job.target_committed or not job.ack.accepted or not job.ack.value['hit']):
        raise ValueError('和光破军范围击飞需要原真人命中已提交回执')
    _record(player, action, result.facts['flow'], result.facts['generation'])


def record_player_area(player, effect, facts, request, ack):
    """范围结算器在安装已提交命中效果后调用。"""
    action = area_action(effect.actions)
    if action is None or not ack.accepted or not ack.value['hit']:
        return
    job = player.manager.transfers.jobs[request.token]
    player.manager.transfers._check(job)
    if (job.request != request or job.status != 'acknowledged' or not job.target_committed
        or job.ack != ack or facts['root'] != ROOT or facts['target'] != request.target.actor):
        raise ValueError('和光破军范围击飞需要原真人命中已提交回执')
    _record(player, action, facts['flow'], facts['generation'])


def poll(player):
    relations = player.manager.relations
    queue = relations.heguang_pojun_controls.get(player.lease.token)
    if not queue or player.blocked or player.c.fashion_youyu.blocked:
        return ()
    entry, host = player.entry, player.host
    now = entry.clock()
    packets = []
    for event, pulse in tuple(queue.items()):
        if (now >= pulse.deadline or pulse.duel is not None
            and relations.members.get(player.lease.token) != pulse.duel):
            queue.pop(event)
            continue
        try:
            if (pulse.battlefield is not None
                and relations._battlefield(pulse.source, pulse.target) != pulse.battlefield):
                queue.pop(event)
                continue
            source, target = relations._pair(pulse.source, pulse.target, battlefield=pulse.battlefield is not None)
        except (Rejected, TeamRejected):
            continue
        if (source.key(pulse.source), target.key(pulse.target)) != (pulse.source_key, pulse.target_key):
            queue.pop(event)
            continue
        from native_taibai_player_poxue_effects import published_control_suppressed
        if published_control_suppressed(relations,pulse.source.token,now):
            queue.pop(event)
            continue
        sample = host._sample()
        if sample is None:
            continue
        queue.pop(event)
        scope = (*target.scope[:3], 0)
        position = (*sample['physical_position'], sample['position'][3])
        base = entry.fresh_state(scope)
        if (host.store.state.powers[0][0] <= 0 or not _within(position, pulse.center)
            or _immune_lease(entry, base, scope, now) or superarmor(entry, base, scope, now)
            or _array_ward(host, entry, scope, position, now)):
            continue
        state = copy.deepcopy(base)
        clone = copy.copy(entry)
        floating = _knockup_buff(clone, state, pulse.source.actor, now, packets,
                                 duration=round(CONTROL * 1000))
        if floating is None:
            continue
        floating.update(career_effect_source=ROOT, career_effect_scope=scope, player_control_cap=event)
        status = state.setdefault('status', {})
        layers = status.setdefault(LAYERS, {})
        controls = status.setdefault('career_controls', {})
        row = dict(control='knockup', until=now + CONTROL, source=ROOT, scope=scope,
            generation=id(entry), source_actor=pulse.source.actor, source_flow=pulse.flow,
            source_event=event, buff_serial=floating['serial'], cap=event,
            native_animation_verified=False, policy=POLICY)
        prior = controls.get(str(entry.actor))
        if prior is not None and prior.get('policy') == POLICY:
            layers.setdefault(prior.get('slot', prior['control']), copy.deepcopy(prior))
        layers['knockup'] = row
        controls[str(entry.actor)] = copy.deepcopy(row)
        wire = tuple(sample['position'])
        entry.scope = scope
        _install_layers(entry, host, scope, base, state, clone.serial, ('knockup',), now, wire)
        entry.cancel('player_heguang_pojun_first_knockup')
        packets.append(build_stop(entry.actor, tuple(round(v) for v in wire[:3]) + (wire[3],), 0.))
    if not queue:
        relations.heguang_pojun_controls.pop(player.lease.token, None)
    if packets:
        player.c.fashion_youyu.publish_current()
    return packets
