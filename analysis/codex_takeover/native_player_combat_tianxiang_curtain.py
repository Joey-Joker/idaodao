"""Paid Tianxiang Curtain and its effects on the original duel opponent."""
import math

from native_raid_team import TeamRejected
from native_player_combat_transfer import TransferRejected
from native_tianxiang_mechanics import CURTAIN

STATUS = 'player_tianxiang_curtain'
LEASE = 'tianxiang.curtain.defense'
RESOURCE_LABEL_BY_CAREER = {2: '霸气', 7: '香意', 6: '禅意', 10: '龙芒'}


def publish_change(owner, entry, before):
    previous = (before or {}).get('status', {}).get(STATUS)
    current = entry.state['status'].get(STATUS)
    if previous != current and owner.c.player_combat is not None:
        owner.c.fashion_youyu.publish_current()


def preflight(relation):
    from native_dungeon_damage import node_from_profile
    from native_player_combat_phase import _selection_bounds
    source, target = relation.source_snapshot, relation.target_snapshot
    if (source.profile['id'] != 7 or source.profile.get('_description_semantics_enabled') is not True
            or CURTAIN not in source.effective):
        raise TransferRejected('玉帘拂衣需要天香已学武功')
    row = node_from_profile(source.profile,CURTAIN)
    low, high = _selection_bounds(row['selection'])
    start, end = source.context['position'], target.context['position']
    if start[3] != end[3] or not low <= math.dist(start[:3], end[:3]) <= high:
        raise TransferRejected('玉帘拂衣目标超出原技能施放范围或物理层')


def effect(entry, action, state, context):
    from native_tianxiang_current_source import own

    kind = action['kind']
    status = state['status']
    if (kind == 'debuff' and action.get('tag') == 'curtain_defense'
            and context['root'] == CURTAIN and context.get('target_is_player') is True):
        player = entry._career_cast_owner.c.player_combat
        relation = player.relation_for(action['target'])
        if relation is None or relation.root != CURTAIN or relation.flow != context['flow']:
            raise ValueError('玉帘拂衣减防缺少原切磋施放凭据')
        relation.service.validate(relation, player.lease)
        channel = own(state)['statuses']['channel']
        status[STATUS] = dict(receipt=channel['receipt'], target=relation.target.actor,
            generation=relation.target_snapshot.entry_id, duel=relation.duel, flow=relation.flow,
            # Entry installation cancels the previous sequence once after payment.
            until=channel['end_at'], cancellation=entry.cancellation_serial + 1,
            modifiers={key:action[key] for key in ('external_defense_multiplier','internal_defense_multiplier')})
        return dict(kind=kind, source_root=CURTAIN, target=action['target'])
    source = status.get(STATUS)
    if source is None or action.get('source_root') != CURTAIN:
        return None
    if (kind == 'control' and action.get('control') == 'bind' and action.get('trigger_root') == 0
            and context.get('target_is_player') is True and action['target'] == source['target']):
        channel = own(entry.state)['statuses']['channel']
        if channel['receipt'] != source['receipt'] or context['now'] < source['until']:
            raise ValueError('玉帘拂衣禁锢需要实际完成的原引导')
        source.update(bind_until=context['now'] + action['seconds'],
                      resource_drain=dict(percent=action['on_control_success_resource_drain_percent'],
                                          labels=tuple(action['allowed_resource_labels']),
                                          basis=action['local_percent_basis']))
        return dict(kind=kind, source_root=CURTAIN, target=action['target'])
    if (kind == 'revoke_effect_lease' and action.get('tag') == 'curtain_defense'
            and action['target'] == source['target'] and 'bind_until' not in source):
        status.pop(STATUS)
    return None


def tick_context(owner, entry):
    from native_tianxiang_current_source import own

    state = entry.state or {}
    source = state.get('status', {}).get(STATUS)
    channel = own(state).get('statuses', {}).get('channel')
    if source is None or channel is None or channel['receipt'] != source['receipt']:
        return None
    player = owner.c.player_combat
    if player is None or entry.cancellation_serial != source['cancellation']:
        return None
    relations = player.manager.relations
    with player.manager.registry.lock:
        player.c.fashion_youyu.publish_current()
        try:
            relation = relations.authorize(player.lease, source['target'], root=CURTAIN, flow=source['flow'])
        except (ValueError, TeamRejected):
            return None
        if (relation.duel != source['duel'] or relation.target_snapshot.entry_id != source['generation']):
            relations.grants.pop(relation.token)
            return None
        previous = player.relation_for(source['target'])
        if previous is not None:
            relations.grants.pop(previous.token, None)
        player.relations[source['target']] = relation
        return player.context(CURTAIN, source['flow'], source['target'])


def poll(player):
    from native_player_combat_control import _array_ward, _immune_lease, install_movement_lock, movement_lock, superarmor
    from native_raid_actor_protocol import build_stop

    if player.blocked or player.c.fashion_youyu.blocked:
        return []
    entry = player.entry
    relations = player.manager.relations
    current = (entry.state or {}).get('status', {}).get('career_effect_leases', {}).get(LEASE)
    duel = relations.duels.get(relations.members.get(player.lease.token))
    if duel is None and current is None:
        return []
    now = entry.clock()
    source = snapshot = None
    if duel is not None and duel.accepted:
        other = duel.invitee if player.lease is duel.inviter else duel.inviter
        candidate = relations.casts.snapshots.get(other.token)
        if (duel.started == {player.lease.token, other.token} and relations.members.get(other.token) == duel.token
                and candidate is not None and STATUS in candidate.state.get('status', {})):
            try:
                relations._pair(player.lease, other)
                snapshot = relations._snapshot(other)
            except (ValueError, TeamRejected):
                pass
            if snapshot is not None:
                row = snapshot.state['status'][STATUS]
                if (row['target'] == entry.actor and row['generation'] == id(entry) and row['duel'] == duel.token
                        and ('bind_until' in row or row['cancellation'] == snapshot.cancellation)
                        and snapshot.context['powers'][0][0] > 0):
                    source = row
    if source is None and current is None:
        return []
    scope = (entry.actor, player.host.map_id, player.host.scene, 0)
    live = player.host.store.state.powers[0][0] > 0
    defense = None
    if live and source is not None and 'bind_until' not in source and now < source['until']:
        defense = dict(target=entry.actor, until=source['until'], source=CURTAIN, scope=scope, generation=None,
                       modifiers=source['modifiers'], kind='stats', policy='LOCAL paid duel Curtain')
    completion = (snapshot.lease.token, source['receipt']) if live and source is not None and now < source.get('bind_until', 0) else None
    if defense == current and (completion is None or completion == player.curtain_completed):
        return []
    state = entry.fresh_state(scope)
    leases = state.setdefault('status', {}).setdefault('career_effect_leases', {})
    if defense is None:
        leases.pop(LEASE, None)
    else:
        leases[LEASE] = defense
    entry.scope = scope
    entry.state = state
    if completion is None or completion == player.curtain_completed:
        return []
    sample = player.host._sample()
    if sample is None or sample['position'][3] != snapshot.context['position'][3]:
        return []
    position = tuple(sample['physical_position']) + (sample['position'][3],)
    from native_taibai_player_poxue_effects import suppresses_control_output
    from native_taibai_mechanics import blocks_incoming_bind
    if (suppresses_control_output(snapshot.state,snapshot.lease.actor,snapshot.context['scope'],now)
            or blocks_incoming_bind(entry.profile,state,scope,now,buff_id=121051)
            or _immune_lease(entry, state, scope, now) or superarmor(entry, state, scope, now)
            or _array_ward(player.host, entry, scope, position, now)):
        player.curtain_completed = completion
        return []
    wire = tuple(sample['position'])
    lock = movement_lock(player, state, scope, wire, control='bind', source=snapshot.lease.actor,
                         root=CURTAIN, flow=source['flow'], event='curtain:' + source['receipt'],
                         until=source['bind_until'])
    if lock is None:
        player.curtain_completed = completion
        return []
    from native_dungeon_packets import build_unit_powers
    career = entry.profile['id']
    label = RESOURCE_LABEL_BY_CAREER.get(career)
    changes = {}
    resource_packet = None
    if label in source['resource_drain']['labels']:
        drain = source['resource_drain']
        if drain['basis'] != 'maximum':
            raise ValueError('玉帘拂衣离线资源扣除规则必须按资源上限计算')
        effect = player.host.c.active[1].bag.effect_handler
        current, maximum = effect.powers[9]
        amount = math.ceil(maximum * drain['percent'] / 100)
        changes[9] = (max(0, current - amount), maximum)
        resource_packet = build_unit_powers(entry.actor, powers=changes)
    stop_packet = build_stop(entry.actor, tuple(round(v) for v in wire[:3]) + (wire[3],), 0.)
    from native_taibai_current_source import combo_interrupt_for_bind
    interrupt = combo_interrupt_for_bind(entry, state, scope, now)
    install_movement_lock(entry, state, lock)
    if interrupt:
        entry.cancel(interrupt)
    if changes:
        effect.powers.update(changes)
    player.curtain_completed = completion
    packets = [stop_packet]
    if resource_packet is not None:
        packets.append(resource_packet)
    return packets
