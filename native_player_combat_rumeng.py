"""Paid Yihua Rumeng control on the selected offline duel opponent."""
import copy
import math

from native_player_combat_skills import RUMENG
from native_player_combat_transfer import Prepared, TransferRejected

KEY_PREFIX = 'rumeng:'
BIND_PHASE = 20011101


def _check_range(relation):
    from native_dungeon_damage import node_from_profile
    from native_player_combat_phase import _selection_bounds

    source = relation.source_snapshot
    start = source.context['position']
    end = relation.target_snapshot.context['position']
    row = node_from_profile(source.profile,RUMENG)
    low, high = _selection_bounds(row['selection'])
    if start[3] != end[3] or not low <= math.dist(start[:3], end[:3]) <= high:
        raise TransferRejected('入梦引目标超出原技能施放范围或物理层')


def preflight(relation):
    from native_career_mechanic_state import selected_knack
    from native_yihua_mechanics import KNACK

    profile = relation.source_snapshot.profile
    if (profile['id'] != 9 or RUMENG not in profile['skills']
            or profile.get('_description_semantics_enabled') is not True):
        raise TransferRejected('入梦引需要原移花已学武功')
    if selected_knack(profile, KNACK[58303]):
        raise TransferRejected('入梦引·七杀需要实际头目目标')
    _check_range(relation)


def _facts(relation):
    from native_yihua_mechanics import rumeng_seconds

    source = relation.source_snapshot
    return dict(root=RUMENG, flow=relation.flow, generation=source.generation,
                scope=tuple(source.context['scope']), target=relation.target.actor,
                seconds=rumeng_seconds(source.profile))


def _key(facts):
    return f'{KEY_PREFIX}{facts["flow"]}:{facts["generation"]}'


def submit(player, packet, phase, cast, relation):
    facts = _facts(relation)
    key = _key(facts)
    if key in player.sources:
        return []
    payload = dict(relation=relation.token, source_snapshot=relation.source_snapshot.signature,
                   source=dict(facts=facts), key=key)
    player.sources[key] = (phase, cast)
    player.raw[key] = packet
    try:
        player.tx.submit(key, relation.target, payload, deadline=phase['expires'])
    except ValueError:
        player.sources.pop(key)
        player.raw.pop(key)
        raise
    return []


def validate_request(player, relation, request):
    facts = request.payload['source']['facts']
    if (relation.root != RUMENG or request.payload['source_snapshot'] != relation.source_snapshot.signature
            or facts != _facts(relation) or request.key != _key(facts)):
        raise TransferRejected('入梦引原施放凭据已改变')
    if player.lease is relation.source:
        entry = player.entry
        phase, cast = player.sources[request.key]
        if (entry.authorize(player.raw[request.key]) is not phase or phase.get('done')
                or phase['root'] != RUMENG or phase['kind'] != 'default'
                or phase['skill'] != BIND_PHASE or phase['ordinal'] != 1
                or phase['generation'] != facts['generation'] or phase['flow'] != facts['flow']
                or phase['expires'] != request.deadline
                or player.host.casts.get((RUMENG, facts['flow'])) is not cast or cast['charged'] is not True
                or cast['entry_scope']['boss'] != facts['target']):
            raise TransferRejected('入梦引需要原已付款的唯一施放阶段')


def prepare_target(player, relation, request):
    from native_player_combat_control import (
        _array_ward, _immune_lease, install_movement_lock, movement_lock, superarmor,
    )
    from native_raid_actor_protocol import build_stop

    _check_range(relation)
    facts = request.payload['source']['facts']
    entry = player.entry
    context = relation.target_snapshot.context
    scope = tuple(context['scope'])
    wire = tuple(context['wire_position'])
    position = tuple(context['position'])
    now = entry.clock()
    state = entry.fresh_state(scope)
    lease = None
    from native_taibai_player_poxue_effects import suppresses_control_output
    from native_taibai_mechanics import blocks_incoming_bind
    source=relation.source_snapshot
    if not (suppresses_control_output(source.state,source.lease.actor,source.context['scope'],now)
            or blocks_incoming_bind(entry.profile,state,scope,now,buff_group=20003015)
            or _immune_lease(entry, state, scope, now) or superarmor(entry, state, scope, now)
            or _array_ward(player.host, entry, scope, position, now)):
        lease = movement_lock(player, state, scope, wire, control='bind', source=relation.source.actor,
                              root=RUMENG, flow=relation.flow, event=request.token, until=now+facts['seconds'])
    from native_taibai_current_source import combo_interrupt_for_bind
    packets = () if lease is None else (build_stop(entry.actor, tuple(round(v) for v in wire[:3])+(wire[3],), 0.),)

    def validate():
        relation.service.validate(relation, player.lease)

    def install():
        install_movement_lock(entry, state, lease)
        if lease is not None and (interrupt := combo_interrupt_for_bind(entry, state, scope, entry.clock())):
            entry.cancel(interrupt)
        player.c.fashion_youyu.publish_current()

    return Prepared(copy.deepcopy(player.host.store.state), validate, install,
                    dict(request=request.token, applied=lease is not None), packets)


def settle(player, request, ack):
    from skill_support import build_cast_failure

    phase, cast = player.sources[request.key]
    packets = (player.raw[request.key],) if ack.accepted else (build_cast_failure(RUMENG, phase['flow']),)

    def validate():
        player.tx.validate_ack(request, ack)
        if ack.accepted and ack.value['request'] != request.token:
            raise ValueError('入梦引受方回执改变')

    def install():
        phase['done'] = True
        cast['hit'] = True
        player.sources.pop(request.key)
        player.raw.pop(request.key)
        player.manager.relations.grants.pop(request.payload['relation'], None)
        player.c.fashion_youyu.publish_current()

    return Prepared(None, validate, install, {}, packets, {})
