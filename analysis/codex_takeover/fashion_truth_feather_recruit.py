"""真理之羽的找同心入口及收件人自己的许可与入座。"""

from dataclasses import dataclass
import math

from fashion_relation_targets import RADIUS, matches_recipient, nearby, select_jinlan, select_tongxin
import fashion_truth_feather as feather
import fashion_truth_feather_guest as visitor
from native_buff_protocol import build_buff_remove
from native_skill_cooldowns import build_skill_cooldown
from skill_protocol import build_cast_visual_probe, decode_cast_request


FIND_TONGXIN = 20201486
FIND_JINLAN = 20201487
ACTIONS = (FIND_TONGXIN, FIND_JINLAN)
COOLDOWN_MS = 4000
JOIN_DELAY = 1.0


@dataclass
class Recruitment:
    owner: object
    owner_scope: tuple
    guest_scope: tuple
    group: dict
    relation_id: int | str
    permit_serial: int | None = None
    due: float = 0
    joining: bool = False


def find(manager, packet, scope, key):
    direction = decode_cast_request(packet)['caster_direction']
    return execute(manager, scope, key[1], key[2], direction)


def cooldown(spell, remaining=COOLDOWN_MS):
    return build_skill_cooldown(dict(id=spell, cd_id=spell, native_cd_ms=COOLDOWN_MS),
                                remaining_ms=min(remaining, COOLDOWN_MS))


def execute(manager, scope, spell, flow, direction):
    team = manager._online_team()
    group = manager.groups.get(feather.ROOT)
    actor = scope[0]
    if (team is None or group is None or group['scope'] != scope or group.get('room_closed')
            or group['room'].slot_of(actor) != 1 or group['room'].occupants()[2]
            or feather.ROOT not in manager.c.profile['_literal_book_skills']
            or feather.visible_pose(group) is None or manager.clock() >= group['until']):
        raise ValueError('须在自己的真理之羽主位上寻找同心或金兰')
    if manager.clock() < manager.cooldowns.get((actor, spell), 0):
        raise ValueError('找人技能尚在冷却')
    if not math.isfinite(direction):
        raise ValueError('找同心方向无效')
    store = manager.c.active[2].store
    if not store.state.powers[0][0] or store.state.travel['pending'] is not None:
        raise ValueError('当前角色无法寻找同心')

    team._publish()
    registry = team.registry
    invites = registry.interaction_invites
    with registry.lock:
        if spell == FIND_TONGXIN:
            target = select_tongxin(team, scope, store)
            targets = (target,) if target is not None else ()
            if target is None:
                manager.jinlan_fallbacks[FIND_JINLAN] = (scope, manager.clock() + 1, direction)
        else:
            targets = select_jinlan(team, scope, store)
        for guest, guest_scope, relation in targets:
            if guest.lease.token not in invites.feather_recruits:
                invites.feather_recruits[guest.lease.token] = Recruitment(team.lease, scope, guest_scope, group, relation)
    manager.cooldowns[actor, spell] = manager.clock() + COOLDOWN_MS / 1000
    manager.seen[scope, spell, flow] = True
    if len(manager.seen) > 256:
        manager.seen.pop(next(iter(manager.seen)))
    return [build_cast_visual_probe(spell, actor, flow, routine=1, caster_direction=direction), cooldown(spell)]


def poll(manager, team, scope):
    registry = team.registry
    invites = registry.interaction_invites
    key = team.lease.token
    recruit = invites.feather_recruits.get(key)
    if recruit is None:
        return []
    group = recruit.group
    room = group['room']
    if (manager.feather_guest is not None and manager.feather_guest.view.group is group
            and manager.feather_guest.permit_serial == recruit.permit_serial):
        del invites.feather_recruits[key]
        return []
    if scope != recruit.guest_scope or manager.terrain is None:
        del invites.feather_recruits[key]
        return []
    owner = registry.peers.get(recruit.owner.token)
    view = invites.inbox.get(key, {}).get(room.host)
    entry = manager.c.active[0].entry_skills
    store = manager.c.active[2].store
    if (owner is None or view is None or view.group is not group or view.owner is not recruit.owner
            or view.owner_scope != recruit.owner_scope or not invites.current(team.lease, scope, view)
            or not matches_recipient(store, owner, recruit.relation_id)
            or store.state.powers[0][0] <= 0 or store.state.travel['pending'] is not None or room.occupants()[2]):
        return _clear(manager, invites, key, recruit, entry)
    if recruit.joining:
        if manager.pending is not None and manager.pending.get('recruitment') is recruit:
            return []
        return _clear(manager, invites, key, recruit, entry)

    now = manager.clock()
    if recruit.permit_serial is None:
        guest = registry._peer(team.lease, owner=True)
        sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
        before = entry.fresh_state(scope)
        if (sample is None or sample['position'][3] != group['stage']['layer'] or not nearby(owner, guest)
                or math.hypot(owner.member['x']-sample['physical_position'][0], owner.member['y']-sample['physical_position'][1]) > RADIUS
                or not entry.members(before, scope[0], 'Category', 120, now)
                or entry.members(before, scope[0], 'Category', 58, now)
                or entry.members(before, scope[0], 'ID', 401768, now)
                or entry.members(before, scope[0], 'ID', visitor.PERMIT, now)):
            del invites.feather_recruits[key]
            return []
        packets = []
        entry.add_buff(before, scope[0], visitor.PERMIT, 0, packets, lifetime='cosmetic-scene', source=recruit.owner.actor)
        permit = before['buffs'].get(str(scope[0]), {}).get(str(visitor.PERMIT))
        if permit is None:
            del invites.feather_recruits[key]
            return []
        recruit.permit_serial = permit['serial']
        recruit.due = now + JOIN_DELAY
        before['version'] += 1
        entry.state, entry.scope = before, scope
        return packets
    if now < recruit.due:
        return []
    try:
        visitor.queue_join(manager, team, scope, (scope, visitor.JOIN, 0), room.host, 0., recruitment=recruit)
    except ValueError:
        return _clear(manager, invites, key, recruit, entry)
    recruit.joining = True
    return []


def clear(manager, team):
    invites = team.registry.interaction_invites
    key = team.lease.token
    recruit = invites.feather_recruits.get(key)
    if recruit is None:
        return []
    return _clear(manager, invites, key, recruit, manager.c.active[0].entry_skills)


def _clear(manager, invites, key, recruit, entry):
    del invites.feather_recruits[key]
    if manager.pending is not None and manager.pending.get('recruitment') is recruit:
        manager.terrain.cancel_height(manager.pending['ticket'])
        manager.pending = None
    if recruit.permit_serial is not None and entry.scope == recruit.guest_scope and entry.state is not None:
        own = entry.state['buffs'].get(str(entry.actor), {})
        permit = own.get(str(visitor.PERMIT))
        if permit is not None and permit['serial'] == recruit.permit_serial:
            del own[str(visitor.PERMIT)]
            entry.state['version'] += 1
            return [build_buff_remove(entry.actor, visitor.PERMIT, recruit.permit_serial)]
    return []
