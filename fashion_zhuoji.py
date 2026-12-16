"""捉鸡落地后的原NPC动作、两种状态和附近可见性。"""
from dataclasses import dataclass
import math

from fashion_pendant_resources import ZHUOJI as ROOT
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import build_npc_leave
from skill_protocol import build_cast_visual_probe

BIRTH = 400658
SPENT = 400659
SCREAM = 20182821
RANGE = 100
HEIGHT = 200
DISAPPEAR_AT = 4.0441
SERIAL = {BIRTH: 1, SPENT: 2}


def distance(group, sample):
    chicken = group['chicken']
    if sample is None or sample['position'][3] != chicken['layer']:
        return math.inf, math.inf
    x, y, z = sample['physical_position']
    a, b, c = chicken['point']
    return math.hypot(x-a, y-b), abs(z-c)


def remove(actor, buff):
    return build_buff_remove(actor, buff, SERIAL[buff])


def add(actor, buff):
    return build_buff_add(actor, buff, actor, SERIAL[buff], 0, run_forever=True)


def visual(actor, group):
    return build_cast_visual_probe(SCREAM, actor, 0, routine=0x101,
                                   caster_direction=group['chicken']['direction'])


def trigger(group, sample, now):
    """离线按原选取范围检查当前玩家，消耗本次召唤的待触发状态。"""
    chicken = group['chicken']
    if chicken['scream_at'] is not None:
        return False
    horizontal, height = distance(group, sample)
    if horizontal > RANGE or height > HEIGHT:
        return False
    chicken['scream_at'] = now
    actor, = group['actors']
    group['birth_removals'] = (remove(actor, SPENT),)
    return True


@dataclass
class View:
    scope: tuple
    seen_at: float
    spawned: bool = False
    buff: int = 0
    played: bool = False


class ChickenPacket(bytes):
    def __new__(cls, packet, actor, view, kind):
        result = super().__new__(cls, packet)
        result.actor, result.view, result.kind = actor, view, kind
        return result


class Chickens:
    def __init__(self, registry):
        self.registry = registry
        self.groups = {}
        self.views = {}

    def _live(self, lease, scope):
        return lease.token in self.registry.peers and self.registry.interaction_invites.live_scope(scope)

    def register(self, lease, group):
        actor, = group['actors']
        self.groups[actor] = lease, group
        self.views.setdefault(lease.token, {})[actor] = View(group['scope'], self.registry.clock(), True, BIRTH)

    def retract(self, lease, group):
        actor, = group['actors']
        self.groups.pop(actor, None)
        views = self.views.get(lease.token, {})
        view = views.pop(actor, None)
        if view is not None:
            group['birth_removals'] = (remove(actor, view.buff),) if view.buff else ()
        if not views:
            self.views.pop(lease.token, None)

    @staticmethod
    def close(actor, view):
        removed = [ChickenPacket(remove(actor, view.buff), actor, view, 'clear')] if view.buff else []
        return [*removed, ChickenPacket(build_npc_leave(actor), actor, view, 'leave')]

    def poll(self, lease, scope, sample):
        from fashion_youyu_peers import VISIBLE_RADIUS

        now = self.registry.clock()
        before = self.views.get(lease.token, {})
        active = {}
        out = []
        if scope is not None and self._live(lease, scope):
            for actor, (owner, group) in self.groups.items():
                anchor = group['scope']
                if ((anchor[1], anchor[3]) != (scope[1], scope[3]) or not self._live(owner, anchor)
                        or now >= group['until']):
                    continue
                view = before.get(actor)
                horizontal, _ = distance(group, sample)
                nearby = (view is not None and view.scope == scope) if sample is None else horizontal <= VISIBLE_RADIUS
                if owner is not lease and not nearby:
                    continue
                chicken = group['chicken']
                reacted = chicken['scream_at']
                if ((view is None or view.scope != scope or not view.spawned)
                        and reacted is not None and now - reacted >= DISAPPEAR_AT):
                    continue
                if view is None or view.scope != scope:
                    view = View(scope, now)
                active[actor] = view
                trigger(group, sample, now)
                reacted = chicken['scream_at']
                current = BIRTH if reacted is None else SPENT
                if not view.spawned:
                    out.append(ChickenPacket(chicken['spawn'], actor, view, 'spawn'))
                if view.buff != current:
                    if view.buff:
                        out.append(ChickenPacket(remove(actor, view.buff), actor, view, 'remove'))
                    out.append(ChickenPacket(add(actor, current), actor, view, current))
                if reacted is not None and not view.played and view.seen_at <= reacted and now-reacted < DISAPPEAR_AT:
                    out.append(ChickenPacket(visual(actor, group), actor, view, 'visual'))
        for actor, view in before.items():
            if actor in active or view.scope != scope or not view.spawned:
                continue
            binding = self.groups.get(actor)
            if binding is None or binding[0] is not lease:
                out.extend(self.close(actor, view))
        if active:
            self.views[lease.token] = active
        else:
            self.views.pop(lease.token, None)
        return out

    def send(self, lease, connection, packet):
        from native_local_server import wire

        with self.registry.lock:
            peer = self.registry._peer(lease, owner=True)
            if connection is not peer.connection:
                raise ValueError('捉鸡同步必须使用角色当前连接')
            actor, view, kind = packet.actor, packet.view, packet.kind
            current = self.views.get(lease.token, {}).get(actor)
            if kind in ('clear', 'leave'):
                if (current is not None and current.spawned
                        or self.registry.interaction_invites._scope(peer) != view.scope
                        or not view.spawned):
                    return
                if kind == 'clear' and not view.buff or kind == 'leave' and view.buff:
                    return
                connection.sendall(wire(packet))
                if kind == 'clear':
                    view.buff = 0
                else:
                    view.spawned = False
                return
            registered = self.groups.get(actor)
            if current is not view or registered is None or not self._live(lease, view.scope):
                return
            owner, group = registered
            now = self.registry.clock()
            if not self._live(owner, group['scope']) or now >= group['until']:
                return
            reacted = group['chicken']['scream_at']
            if kind == 'spawn':
                if view.spawned or reacted is not None and now - reacted >= DISAPPEAR_AT:
                    return
            elif not view.spawned:
                return
            elif kind == 'remove':
                if view.buff != BIRTH or reacted is None:
                    return
            elif kind == 'visual':
                if view.played or view.buff != SPENT or now-reacted >= DISAPPEAR_AT:
                    return
            elif view.buff or kind != (BIRTH if reacted is None else SPENT):
                return
            connection.sendall(wire(packet))
            if kind == 'spawn':
                view.spawned = True
            elif kind == 'remove':
                view.buff = 0
            elif kind == 'visual':
                view.played = True
            else:
                view.buff = kind

    def depart(self, lease, scope):
        if scope is None:
            for owner, group in tuple(self.groups.values()):
                if owner is lease:
                    self.retract(lease, group)
        views = self.views.get(lease.token, {})
        out = []
        for actor, view in tuple(views.items()):
            if actor in self.groups and self.groups[actor][0] is lease:
                continue
            del views[actor]
            if view.scope == scope and view.spawned:
                out.extend(self.close(actor, view))
        if not views:
            self.views.pop(lease.token, None)
        return out
