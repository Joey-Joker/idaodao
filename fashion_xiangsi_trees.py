"""可交互时装召唤物的在线可见性、出生与状态同步。"""
from dataclasses import dataclass, field
import math

from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import build_npc_leave


@dataclass
class View:
    scope: tuple
    visible: bool = True
    spawned: bool = False
    birth: bool = False
    marks: dict = field(default_factory=dict)
    cues: set = field(default_factory=set)


class Packet(bytes):
    def __new__(cls, raw, lease, actor, view, action, *, delivery, mark=None):
        packet = super().__new__(cls, raw)
        packet.lease, packet.actor, packet.view = lease, actor, view
        packet.action, packet.mark, packet.delivery = action, mark, delivery
        return packet


class SummonViews:
    def __init__(self, registry, *, key, birth, mark_statuses, birth_serial=1, include_owner=True):
        self.registry = registry
        self.key, self.birth, self.mark_statuses = key, birth, mark_statuses
        self.birth_serial, self.include_owner = birth_serial, include_owner
        self.groups = {}
        self.views = {}

    def live(self, actor):
        binding = self.groups.get(actor)
        if binding is not None:
            owner, group, clock = binding
            if (owner.token in self.registry.peers and clock() < group['until']
                    and self.registry.interaction_invites.live_scope(group['scope'])):
                return owner, group
        return None

    def register(self, owner, group, clock):
        actor, = group['actors']
        self.groups[actor] = owner, group, clock
        if self.include_owner:
            self.views.setdefault(owner.token, {})[actor] = View(group['scope'], spawned=True, birth=True)

    def retract(self, owner, group):
        actor, = group['actors']
        if actor not in self.groups:
            return None
        del self.groups[actor]
        view = self.views.get(owner.token, {}).pop(actor, None)
        return [] if view is None else [build_buff_remove(actor, bid, serial) for bid, serial in view.marks.items()]

    def select(self, lease, scope, actor):
        view = self.views.get(lease.token, {}).get(actor)
        binding = self.live(actor)
        if (binding is not None and view is not None and view.scope == scope and view.visible and view.birth
                and self.registry.interaction_invites.live_scope(scope)):
            return binding[1]
        return None

    def visible_group(self, lease, viewer, actor):
        from fashion_youyu_peers import VISIBLE_RADIUS

        group = self.select(lease, viewer.scope, actor)
        if group is not None:
            own = group[self.key]
            if (viewer.physical[3] == own['layer']
                    and math.dist(viewer.physical[:3], own['position']) <= VISIBLE_RADIUS):
                return group
        return None

    def current_birth(self, own, now):
        return own['birth_packet']

    def marks(self, own):
        return own['marks'].values()

    def birth_releasable(self, lease, actor):
        return True

    def _changes(self, lease, actor, view):
        if not view.visible:
            out = [Packet(build_buff_remove(actor, bid, serial), lease, actor, view, 'remove',
                          delivery=self, mark=(bid, serial))
                   for bid, serial in view.marks.items()]
            if view.birth:
                out.append(Packet(build_buff_remove(actor, self.birth, self.birth_serial), lease, actor, view,
                                  'clear_birth', delivery=self))
            if view.spawned:
                out.append(Packet(build_npc_leave(actor), lease, actor, view, 'leave', delivery=self))
            return out
        binding = self.live(actor)
        if binding is None:
            return []
        _, group = binding
        clock = self.groups[actor][2]
        now = clock()
        own = group[self.key]
        out = []
        birth = self.current_birth(own, now)
        if not view.spawned:
            out.append(Packet(own['spawn'], lease, actor, view, 'spawn', delivery=self))
        if birth is not None and not view.birth:
            out.append(Packet(birth, lease, actor, view, 'birth', delivery=self))
        marks = {row['id']: row for row in self.marks(own) if now < row['until']} if birth is not None else {}
        for bid, serial in view.marks.items():
            if bid not in marks or marks[bid]['serial'] != serial:
                out.append(Packet(build_buff_remove(actor, bid, serial), lease, actor, view, 'remove',
                                  delivery=self, mark=(bid, serial)))
        for bid, row in marks.items():
            if view.marks.get(bid) == row['serial']:
                continue
            forever = math.isinf(row['until'])
            remaining = 0 if forever else math.ceil((row['until'] - now) * 1000)
            packet = build_buff_add(actor, bid, row['source'], row['serial'], remaining,
                                    statuses=self.mark_statuses(bid), layers=row.get('layers', 1), run_forever=forever)
            out.append(Packet(packet, lease, actor, view, 'add', delivery=self, mark=(bid, row['serial'])))
        if birth is None and view.birth:
            out.append(Packet(build_buff_remove(actor, self.birth, self.birth_serial), lease, actor, view,
                              'clear_birth', delivery=self))
        return out

    def poll(self, lease, scope, sample):
        from fashion_youyu_peers import VISIBLE_RADIUS

        views = self.views.get(lease.token, {})
        wanted = set()
        if scope is not None and self.registry.interaction_invites.live_scope(scope):
            for actor in self.groups:
                binding = self.live(actor)
                if binding is None:
                    continue
                owner, group = binding
                if owner is lease and not self.include_owner:
                    continue
                if (group['scope'][1], group['scope'][3]) != (scope[1], scope[3]):
                    continue
                old = views.get(actor)
                own = group[self.key]
                nearby = (old is not None and old.scope == scope and old.visible if sample is None
                          else sample['position'][3] == own['layer']
                          and math.dist(sample['physical_position'], own['position']) <= VISIBLE_RADIUS)
                if owner is lease or nearby:
                    wanted.add(actor)
                    if old is None or old.scope != scope:
                        views[actor] = View(scope, spawned=owner is lease, birth=owner is lease)
        out = []
        for actor, view in tuple(views.items()):
            view.visible = actor in wanted
            if view.scope != scope or not (view.visible or view.spawned):
                del views[actor]
            else:
                out.extend(self._changes(lease, actor, view))
        if views:
            self.views[lease.token] = views
        else:
            self.views.pop(lease.token, None)
        return out

    def send(self, lease, connection, packet):
        from native_local_server import wire

        with self.registry.lock:
            if connection is not self.registry._peer(lease, owner=True).connection:
                raise ValueError('召唤物同步必须使用角色当前连接')
            view = self.views.get(lease.token, {}).get(packet.actor)
            if view is not packet.view or packet.lease is not lease:
                return
            if view.visible and not self.registry.interaction_invites.live_scope(view.scope):
                return
            for current in self._changes(lease, packet.actor, view):
                if (current.action, current.mark) == (packet.action, packet.mark):
                    break
            else:
                return
            action = current.action
            if (action != 'spawn' and not view.spawned
                    or action == 'cue' and not view.birth
                    or action == 'add' and (not view.birth or current.mark[0] in view.marks)
                    or action == 'clear_birth' and not self.birth_releasable(lease, packet.actor)
                    or action == 'leave' and (view.birth or view.marks)):
                return
            connection.sendall(wire(current))
            if action == 'spawn':
                view.spawned = True
            elif action == 'birth':
                view.birth = True
            elif action == 'cue':
                view.cues.add(current.mark)
            elif action == 'clear_birth':
                view.birth = False
            elif action == 'add':
                bid, serial = current.mark
                view.marks[bid] = serial
            elif action == 'remove':
                del view.marks[current.mark[0]]
            elif action == 'leave':
                del self.views[lease.token][packet.actor]

    def depart(self, lease, scope):
        for actor, (owner, group, _) in tuple(self.groups.items()):
            if owner is lease:
                self.retract(lease, group)
        out = []
        for actor, view in self.views.pop(lease.token, {}).items():
            if view.scope == scope and view.spawned:
                out.extend(build_buff_remove(actor, bid, serial) for bid, serial in view.marks.items())
                if view.birth:
                    out.append(build_buff_remove(actor, self.birth, self.birth_serial))
                out.append(build_npc_leave(actor))
        return out
