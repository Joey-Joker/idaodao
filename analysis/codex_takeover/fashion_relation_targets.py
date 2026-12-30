"""时装找人使用的在线、同场景及双向存档关系判定。"""

import math


RADIUS = 500


def nearby(owner, guest):
    a, b = owner.member, guest.member
    return (a.get('layer', 0) == b.get('layer', 0)
            and math.hypot(a['x'] - b['x'], a['y'] - b['y']) <= RADIUS)


def select_tongxin(team, scope, store):
    registry = team.registry
    owner = registry._peer(team.lease, owner=True)
    relation = store.state.social['tongxin']
    if relation is None:
        return None
    target = _candidate(registry, owner, scope, relation['partner'])
    if target is None:
        return None
    guest, guest_scope = target
    if guest.member.get('tongxin') != (scope[0], relation['id']):
        return None
    return guest, guest_scope, relation['id']


def _candidate(registry, owner, scope, actor):
    guest = registry.peers.get(registry.actors.get(actor))
    if guest is None or not guest.ready or guest.connection.fileno() < 0 or guest.member['hp'] <= 0:
        return None
    guest_scope = registry.interaction_invites._scope(guest)
    if (guest_scope[1], guest_scope[3]) != (scope[1], scope[3]) or not nearby(owner, guest):
        return None
    return guest, guest_scope


def select_jinlan(team, scope, store):
    registry = team.registry
    owner = registry._peer(team.lease, owner=True)
    selected = {}
    for gid, group in sorted(store.state.social['jinlan'].items()):
        roster = tuple(sorted(group['members']))
        for actor in roster:
            if actor == scope[0] or actor in selected:
                continue
            target = _candidate(registry, owner, scope, actor)
            if target is not None and (gid, roster) in target[0].member.get('jinlan', ()):
                selected[actor] = (*target, gid)
    return tuple(selected.values())


def matches_recipient(store, owner, relation):
    current = store.state.social
    if isinstance(relation, int):
        link = current['tongxin']
        return (link is not None and (link['partner'], link['id']) == (owner.lease.actor, relation)
                and owner.member.get('tongxin') == (store.actor, relation))
    group = current['jinlan'].get(relation)
    return (group is not None and owner.lease.actor in group['members']
            and (relation, tuple(sorted(group['members']))) in owner.member.get('jinlan', ()))
