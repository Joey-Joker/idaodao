"""呼唤师妹的发送与跟随状态，只确认当前连接实际送出的实体。"""
from dataclasses import replace
import math

from npc_protocol import build_npc_leave, build_npc_position_sync
from native_purchase_store import PurchaseError, transaction_lock


class Packet(bytes):
    def __new__(cls, raw, delivery, kind, companion):
        packet = super().__new__(cls, raw)
        packet.delivery, packet.kind, packet.companion = delivery, kind, companion
        return packet


class Delivery:
    def __init__(self, manager):
        self.m = manager
        self.binding = None
        self.failed_connection = None
        self.target = self.sent = self.registered = None
        self.pending = []
        self.next_follow = 0

    def reset(self):
        self.binding = None
        self.target = self.sent = self.registered = self.m.child_companion = None
        self.pending.clear()
        self.next_follow = 0

    def bind(self):
        c = self.m.c
        scope = self.m._scope()
        binding = None
        if scope is not None and c.connection is not None and c.connection is not self.failed_connection:
            binding = c.connection, c.active[2].store, c.session_nonce, scope
        if binding != self.binding:
            self.reset()
            self.binding = binding

    def set_target(self, companion, spawn=None, *, refresh=False):
        from fashion_child_companion import respawn
        if companion is None and self.target is None and not refresh:
            return list(self.pending)
        self.target = companion
        self.m.child_companion = None
        self.pending.clear()
        if self.sent is not None:
            self.pending.append(Packet(build_npc_leave(self.sent.actor), self, 'leave', self.sent))
        if self.registered is not None and (companion is None or companion.actor != self.registered.actor):
            self.pending.append(Packet(respawn(0), self, 'unlink', self.registered))
        if companion is not None:
            self.pending.extend((Packet(spawn, self, 'spawn', companion),
                                 Packet(respawn(companion.actor), self, 'link', companion)))
        return list(self.pending)

    def poll(self):
        from fashion_child_companion import SPELL, FORBIDDEN_MAPS, _practice, _appearance, build_spawn
        from child_lessons import attending
        self.bind()
        if self.binding is None:
            return []
        companion = self.target
        if companion is None:
            return list(self.pending)
        c = self.m.c
        store = self.binding[1]
        try:
            store.assert_current_save()
        except (PurchaseError, OSError):
            return self.set_target(None)
        child = _practice(store)
        if (child is None or child['rid'] != companion.pupil or store.state.powers[0][0] <= 0
                or store.state.travel.get('pending') is not None or companion.scope[1] in FORBIDDEN_MAPS
                or SPELL not in c.profile.get('_literal_book_skills', ())
                or attending(child, int(store.wall_clock()))):
            return self.set_target(None)
        appearance = _appearance(child)
        if appearance != companion.appearance:
            npc = replace(companion.npc, name=child['name'])
            replacement = replace(companion, npc=npc, appearance=appearance)
            spawn = build_spawn(npc, child, companion.scope[0], c.profile['id'], c.profile['_role_gender'], c.role['name'])
            return self.set_target(replacement, spawn)
        if self.pending and self.pending[0].kind == 'spawn':
            scope = companion.scope
            sample = self.m.terrain.player_sample(scope[2], scope[0], scope[1]) if self.m.terrain else None
            if sample is None:
                return list(self.pending)
            position = tuple(sample['position'])
            npc = replace(companion.npc, x=round(position[0]), y=round(position[1]),
                          z=round(position[2]), layer=position[3])
            if npc != companion.npc:
                replacement = replace(companion, npc=npc)
                spawn = build_spawn(npc, child, scope[0], c.profile['id'], c.profile['_role_gender'], c.role['name'])
                return self.set_target(replacement, spawn)
        if self.pending and self.pending[0].kind == 'move':
            scope = companion.scope
            sample = self.m.terrain.player_sample(scope[2], scope[0], scope[1]) if self.m.terrain else None
            if sample is None:
                return list(self.pending)
            position = tuple(sample['position'])
            sent_npc = self.sent.npc
            if (position[3] == sent_npc.layer
                    and math.dist(position[:3], (sent_npc.x, sent_npc.y, sent_npc.z)) <= 300):
                self.pending.pop(0)
            else:
                raw = build_npc_position_sync(companion.actor, *position)
                if self.pending[0] != raw:
                    moved = replace(companion, npc=replace(sent_npc, x=round(position[0]), y=round(position[1]),
                                                           z=round(position[2]), layer=position[3]))
                    self.pending[0] = Packet(raw, self, 'move', moved)
        if self.pending or self.m.clock() < self.next_follow:
            return list(self.pending)
        scope = companion.scope
        sample = self.m.terrain.player_sample(scope[2], scope[0], scope[1]) if self.m.terrain else None
        if sample is None:
            return []
        self.next_follow = self.m.clock() + 0.5
        position = tuple(sample['position'])
        npc = companion.npc
        if position[3] != npc.layer or math.dist(position[:3], (npc.x, npc.y, npc.z)) > 300:
            moved = replace(companion, npc=replace(npc, x=round(position[0]), y=round(position[1]),
                                                  z=round(position[2]), layer=position[3]))
            raw = build_npc_position_sync(companion.actor, *position)
            self.pending.append(Packet(raw, self, 'move', moved))
        return list(self.pending)

    def send(self, connection, packet):
        if type(packet) is not Packet:
            return False
        self.poll()
        if (packet.delivery is not self or self.binding is None or connection is not self.binding[0]
                or not self.pending or self.pending[0] is not packet):
            return True
        if packet.kind in ('spawn', 'link', 'move'):
            scope = packet.companion.scope
            sample = self.m.terrain.player_sample(scope[2], scope[0], scope[1]) if self.m.terrain else None
            if sample is None:
                return True
        from native_local_server import wire
        binding = self.binding
        try:
            connection.sendall(wire(packet))
        except OSError:
            with transaction_lock(binding[1]):
                self.bind()
                if self.binding == binding:
                    self.failed_connection = connection
                    self.reset()
            raise
        with transaction_lock(binding[1]):
            self.bind()
            if self.binding != binding:
                return True
            current = bool(self.pending and self.pending[0] is packet)
            if current:
                self.pending.pop(0)
            if packet.kind == 'leave':
                self.sent = None
            elif packet.kind == 'unlink':
                self.registered = None
            elif packet.kind == 'spawn':
                self.sent = packet.companion
            elif packet.kind == 'link':
                self.registered = packet.companion
                if current:
                    self.m.child_companion = packet.companion
                self.next_follow = self.m.clock() + 0.5
            elif packet.kind == 'move':
                self.sent = packet.companion
                if current:
                    self.target = self.registered = self.m.child_companion = packet.companion
                self.next_follow = self.m.clock() + 0.5
            if packet.kind in ('spawn', 'link', 'move'):
                if self.target is None:
                    self.set_target(None, refresh=True)
                elif not current and packet.kind in ('spawn', 'link'):
                    spawn = next(queued for queued in self.pending
                                 if queued.kind == 'spawn' and queued.companion is self.target)
                    self.set_target(self.target, spawn)
                else:
                    self.poll()
        return True
