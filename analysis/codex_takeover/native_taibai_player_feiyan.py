"""飞燕逐月复用原范围阶段和跨玩家事务。"""
import math

from native_taibai_mechanics import FEIYAN

RADIUS_CM = 800
HEIGHT_CM = 300


def phase_context(owner, cast):
    from native_entry_world import snapshot
    context = snapshot(owner, dict(observe_only=True))
    return dict(context, locked_selected_target=cast['entry_scope']['boss'])


def player_candidates(owner, phase, center, *, empowered, jiuxiao, direction):
    service = getattr(owner.c, 'player_combat', None)
    if service is None:
        return ()
    from native_player_combat_relation import Rejected
    from native_raid_team import TeamRejected
    relations = service.manager.relations
    candidates = {}
    with service.manager.registry.lock:
        if not service.c.fashion_youyu.publish_current():
            return ()
        opponents = relations.combat_opponents(service.lease)
        duel = next((peer for peer, token, _ in opponents if token is not None), None)
        peers = (duel,) if duel is not None else tuple(peer for peer, _, _ in opponents)
        for peer in peers:
            try:
                grant = relations.authorize(service.lease, peer.actor, root=FEIYAN, flow=phase['flow'],
                                            requires_selection=not empowered)
            except (Rejected, TeamRejected):
                continue
            relations.grants.pop(grant.token)
            position = grant.target_snapshot.context['position']
            if grant.target_snapshot.context['powers'][0][0] <= 0 or not contains(center, position, jiuxiao, direction):
                continue
            candidates[peer.actor] = (peer.actor, peer.token, grant.target_snapshot.entry_id)
    return tuple(candidates[actor] for actor in sorted(candidates))


def check_anchor(context):
    if not contains(context['position'], context['target_position'], False, 0.):
        raise ValueError('飞燕逐月需要同层800cm内且高差不超过300cm的目标')


def contains(center, position, jiuxiao, direction):
    if (center[3] != position[3] or abs(center[2] - position[2]) > HEIGHT_CM
            or math.dist(center[:3], position[:3]) > RADIUS_CM):
        return False
    return (not jiuxiao or (position[0] - center[0]) * math.cos(direction)
            + (position[1] - center[1]) * math.sin(direction) >= -1e-9)


def validate_facts(relation, facts):
    from native_career_description_selection import POLICY
    from native_career_sequence_hits import NS
    profile = relation.source_snapshot.profile
    state = relation.source_snapshot.state
    key = f'cast:{FEIYAN}:{facts["flow"]}:{facts["generation"]}'
    paid = state['career_semantics']['1']['statuses'].get(key)
    geometry = facts['area_geometry']
    if (profile['id'] != 1 or FEIYAN not in profile['skills']
            or profile.get('_description_semantics_enabled') is not True
            or paid is None or not facts['now'] < paid['until']
            or facts['phase'] != FEIYAN or facts['ordinal'] != facts['physical_ordinal']
            or not 1 <= facts['ordinal'] <= paid['hit_limit']
            or facts['last_phase'] != (facts['ordinal'] == paid['hit_limit'])
            or facts['position'] != facts['area_origin'] or geometry['center'] != facts['position']
            or geometry['radius'] != RADIUS_CM or geometry['height'] != HEIGHT_CM or geometry['policy'] != POLICY
            or relation.requires_selection != (not geometry['empowered'])
            or geometry['empowered'] != bool(paid.get('empowered'))
            or geometry['jiuxiao'] != bool(paid.get('jiuxiao'))
            or relation.target.actor not in geometry['target_actors']
            or (relation.target.actor, relation.target.token, relation.target_snapshot.entry_id)
               not in geometry['player_candidates']):
        raise ValueError('飞燕玩家命中须绑定已付款剑意段数及同段混合范围')
    ledger = next((node for node in state['status'][NS].values()
                   if node['root'] == FEIYAN and node['flow'] == facts['flow']
                   and node['generation'] == facts['generation']), None)
    complete = (facts['last_phase'] and ledger is not None
                and all(str(i) in ledger['stages'] for i in range(1, paid['hit_limit'] + 1)))
    if facts['sequence_complete'] != complete:
        raise ValueError('飞燕末段完成须具有全部已结算原段次')


def settled_attempt(entry, state, facts, plan):
    from native_career_mechanic_dispatch import Builder
    builder = Builder(entry.profile, state, facts)
    builder.add('before_damage')
    builder.add('hit', hit=any(hit['hit'] for hit in plan['hits']), damage=plan['damage'],
                defer_feiyan_immunity=True,
                event_id=facts['event_id'] + ':hit')
    return builder.finish()


def completion_dingli(relation, facts, current):
    from native_taibai_mechanics import evaluate
    if not facts['last_phase'] or not facts['sequence_complete']:
        return current
    snapshot = relation.source_snapshot
    result = evaluate('hit', snapshot.profile, snapshot.state,
                      dict(facts, hit=False, damage=0, event_id=facts['event_id'] + ':hit'))
    amount = sum(action['amount'] for action in result.actions
                 if action['kind'] == 'dingli_damage_request' and action['target'] == relation.target.actor)
    return (max(0, current[0] - amount), current[1])
