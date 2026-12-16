"""君须怜我：原来袭受方 Store 成功后，周围敌对真人各自接收击飞。"""
from dataclasses import dataclass
import copy
import math

from native_tianxiang_mechanics import PASSIVE, POLICY_VALUES
from native_player_combat_relation import Rejected
from native_raid_team import TeamRejected

SECONDS = POLICY_VALUES['control_seconds']
RADIUS = POLICY_VALUES['area_radius_cm']
POLICY = 'LOCAL 君须怜我：已提交阈值来袭触发周围500cm敌对真人击飞2秒；原1004状态，垂直动画未复原'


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


def _action(actions):
    return next((a for a in actions if a['kind'] == 'control_area' and a.get('source_root') == PASSIVE), None)


def split_actions(calc, actions, facts):
    action = _action(actions)
    if action is None:
        return actions
    statuses = calc._base_state.get('career_semantics', {}).get('7', {}).get('statuses', {})
    hp, maximum = facts['powers'][0]
    if (calc.entry.profile['id'] != 7 or PASSIVE not in calc.entry.profile['skills']
        or calc.player_source is None or not facts['hit'] or facts['incoming_damage'] <= 0
        or 5 * (hp - facts['incoming_damage']) >= maximum
        or any(key in statuses and facts['now'] < statuses[key]['until']
               for key in ('passive_lock', 'passive_immunity'))
        or action.get('trigger_root') != 0 or action['control'] != 'launch'
        or action['seconds'] != SECONDS or action['radius_cm'] != RADIUS
        or action.get('require_trusted_registry') is not True
        or action.get('native_animation_verified') is not False):
        raise ValueError('君须怜我真人范围控制需要当前完整来袭及准确被动动作')
    return [a for a in actions if a is not action]


def _within(position, center):
    return position[3] == center[3] and math.dist(position[:3], center[:3]) <= RADIUS


def installed(owner, entry, relation, transition, *, committed_store):
    action = _action(transition.batch.actions)
    if action is None:
        return
    from native_career_incoming import Transition, _SEAL, _fingerprint
    from native_taibai_player_poxue_effects import suppresses_control_output

    receipt = entry._career_incoming_receipts[transition.receipt]
    if (type(transition) is not Transition or transition.seal is not _SEAL
        or transition.payload_sha256 != _fingerprint(transition)
        or transition.controller.owner is not owner or transition.controller.entry is not entry
        or transition.controller.player_source.relation is not relation
        or relation.target.actor != entry.actor or transition.event_id != relation.request_token
        or owner.store.state is not committed_store or not receipt['installed']
        or receipt['token'] is not transition.token
        or transition.effects.token not in entry._career_action_installed
        or receipt.get('tianxiang_threshold_installed')):
        raise ValueError('君须怜我范围控制必须在原受方唯一 Store 与职业效果安装后发布')
    receipt['tianxiang_threshold_installed'] = True
    player = owner.c.player_combat
    center = tuple(transition.controller.context['position'])
    now = entry.clock()
    if suppresses_control_output(entry.state, entry.actor, transition.scope, now):
        return
    relations = player.manager.relations
    event = 'tianxiang-threshold:' + transition.event_id
    for peer, duel, battlefield in relations.combat_opponents(player.lease):
        try:
            source, target = relations._pair(player.lease, peer, battlefield=battlefield is not None)
        except (Rejected, TeamRejected):
            continue
        if _within(target.physical, center):
            queue = player.manager.tianxiang_thresholds.setdefault(peer.token, {})
            queue.setdefault(event, Pulse(duel, battlefield, player.lease, peer,
                source.key(player.lease), target.key(peer), center, event, relation.flow, now + SECONDS))


def poll(player):
    from native_player_combat_control import (LAYERS, POLICY as CONTROL_POLICY, _array_ward,
        _immune_lease, _install_layers, _knockup_buff, superarmor)
    from native_raid_actor_protocol import build_stop

    queue = player.manager.tianxiang_thresholds.get(player.lease.token)
    if not queue or player.blocked or player.c.fashion_youyu.blocked:
        return ()
    entry, host = player.entry, player.host
    relations = player.manager.relations
    now = entry.clock()
    packets = []
    for event, pulse in tuple(queue.items()):
        if (now >= pulse.deadline or pulse.duel is not None
            and relations.members.get(player.lease.token) != pulse.duel):
            queue.pop(event)
            continue
        try:
            if pulse.battlefield is not None and relations._battlefield(pulse.source, pulse.target) != pulse.battlefield:
                queue.pop(event)
                continue
            source, target = relations._pair(pulse.source, pulse.target, battlefield=pulse.battlefield is not None)
        except (Rejected, TeamRejected):
            queue.pop(event)
            continue
        if (source.key(pulse.source), target.key(pulse.target)) != (pulse.source_key, pulse.target_key):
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
        floating = _knockup_buff(clone, state, pulse.source.actor, now, packets, duration=round(SECONDS * 1000))
        if floating is None:
            continue
        floating.update(career_effect_source=PASSIVE, career_effect_scope=scope, player_control_cap=event)
        status = state.setdefault('status', {})
        layers = status.setdefault(LAYERS, {})
        controls = status.setdefault('career_controls', {})
        prior = controls.get(str(entry.actor))
        if prior is not None and prior.get('policy') == CONTROL_POLICY:
            layers.setdefault(prior.get('slot', prior['control']), copy.deepcopy(prior))
        row = dict(control='knockup', until=now + SECONDS, source=PASSIVE, scope=scope,
            generation=id(entry), source_actor=pulse.source.actor, source_flow=pulse.flow,
            source_event=event, buff_serial=floating['serial'], cap=event,
            native_animation_verified=False, policy=CONTROL_POLICY, offline_rule=POLICY)
        layers['knockup'] = row
        controls[str(entry.actor)] = copy.deepcopy(row)
        wire = tuple(sample['position'])
        entry.scope = scope
        _install_layers(entry, host, scope, base, state, clone.serial, ('knockup',), now, wire)
        entry.cancel('player_tianxiang_threshold_knockup')
        packets.append(build_stop(entry.actor, tuple(round(v) for v in wire[:3]) + (wire[3],), 0.))
    if not queue:
        player.manager.tianxiang_thresholds.pop(player.lease.token, None)
    if packets:
        player.c.fashion_youyu.publish_current()
    return packets


def close(player):
    for token, queue in tuple(player.manager.tianxiang_thresholds.items()):
        for event, pulse in tuple(queue.items()):
            if player.lease in (pulse.source, pulse.target):
                queue.pop(event)
        if not queue:
            player.manager.tianxiang_thresholds.pop(token)
