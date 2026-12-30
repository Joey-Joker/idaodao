"""红豆相思大树和聚五灵法阵的旁观进出场。"""
from dataclasses import dataclass
from math import dist

from fashion_xiangsi_trees import Packet
from npc_protocol import build_npc_leave


@dataclass
class View:
    scope: tuple
    enter: tuple
    leave: tuple
    visible: bool = True
    sent: int = 0


class RestSummonViews:
    def __init__(self, registry):
        self.registry = registry
        self.groups = {}
        self.views = {}

    def register(self, owner, group, clock):
        actor, = group['actors']
        self.groups[actor] = (owner, group, clock)

    def retract(self, owner, group):
        actor, = group['actors']
        binding = self.groups.get(actor)
        if binding is not None and binding[0] is owner and binding[1] is group:
            del self.groups[actor]

    def _live(self, actor):
        binding = self.groups.get(actor)
        if binding is not None:
            owner, group, clock = binding
            if (owner.token in self.registry.peers and clock() < group['until']
                    and self.registry.interaction_invites.live_scope(group['scope'])):
                return owner, group
        return None

    def poll(self, lease, scope, sample):
        from fashion_youyu_peers import VISIBLE_RADIUS

        views = self.views.get(lease.token, {})
        wanted = set()
        if scope is not None and self.registry.interaction_invites.live_scope(scope):
            for actor in self.groups:
                live = self._live(actor)
                if live is None:
                    continue
                owner, group = live
                owner_scope = group['scope']
                if owner is lease or (owner_scope[1], owner_scope[3]) != (scope[1], scope[3]):
                    continue
                position, enter, removals = group['scene_prop']
                view = views.get(actor)
                if sample is None:
                    nearby = view is not None and view.scope == scope and view.visible and view.sent > 0
                else:
                    nearby = (sample['position'][3] == position[3]
                              and dist(sample['physical_position'], position[:3]) <= VISIBLE_RADIUS)
                if nearby:
                    wanted.add(actor)
                    if view is None or view.scope != scope:
                        leave = (build_npc_leave(actor), *removals)
                        views[actor] = View(scope, enter, leave)

        out = []
        for actor, view in tuple(views.items()):
            view.visible = actor in wanted
            if view.scope != scope or (not view.visible and view.sent == 0):
                del views[actor]
                continue
            if view.visible:
                indices = range(view.sent, len(view.enter))
                packets, action = view.enter, 'enter'
            else:
                indices = range(view.sent - 1, -1, -1)
                packets, action = view.leave, 'leave'
            out.extend(Packet(packets[i], lease, actor, view, action, delivery=self, mark=i) for i in indices)
        if views:
            self.views[lease.token] = views
        else:
            self.views.pop(lease.token, None)
        return out

    def send(self, lease, connection, packet):
        from native_local_server import wire

        with self.registry.lock:
            if connection is not self.registry._peer(lease, owner=True).connection:
                raise ValueError('暂离召唤物同步必须使用角色当前连接')
            views = self.views.get(lease.token, {})
            view = views.get(packet.actor)
            if view is not packet.view or packet.lease is not lease:
                return
            visible = (view.visible and self._live(packet.actor) is not None
                       and self.registry.interaction_invites.live_scope(view.scope))
            if packet.action == 'enter':
                if not visible or packet.mark != view.sent:
                    return
                connection.sendall(wire(view.enter[view.sent]))
                view.sent += 1
            elif not visible and packet.mark == view.sent - 1:
                connection.sendall(wire(view.leave[packet.mark]))
                view.sent -= 1
                if view.sent == 0:
                    del views[packet.actor]

    def depart(self, lease, scope):
        for actor, (owner, _, _) in tuple(self.groups.items()):
            if owner is lease:
                del self.groups[actor]
        return [packet for view in self.views.pop(lease.token, {}).values()
                if view.scope == scope for packet in reversed(view.leave[:view.sent])]
