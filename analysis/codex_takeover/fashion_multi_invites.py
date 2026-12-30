"""邀约、公开互动场地和座位跟随在线角色凭据。"""
from dataclasses import dataclass, field
import math

import fashion_multi_interact as wire
import fashion_truth_feather as feather
import fashion_truth_feather_guest as feather_guest
import fashion_zengyou as zengyou
from native_buff_protocol import buff_add_with_remaining_lifetime, build_buff_add, build_buff_remove
from npc_protocol import build_npc_leave


@dataclass
class Invitation:
    owner: object
    owner_scope: tuple
    guest_scope: tuple
    group: dict
    slot: int
    join_spell: int
    delivered: bool = False
    consumed: bool = False
    visible_room: bytes | None = None
    joined: dict | None = None
    application: str | None = None
    inviter: int = 0
    waiting: tuple | None = None
    seat_removals: set[bytes] = field(default_factory=set)


class Invitations:
    def __init__(self, registry):
        self.registry = registry
        self.inbox = {}
        self.updates = {}
        self.rooms = {}
        self.feather_recruits = {}

    @staticmethod
    def _scope(peer):
        return peer.lease.actor, peer.member['map_id'], peer.scene, peer.member.get('instance', 0)

    def live_scope(self, scope):
        peer = self.registry.peers.get(self.registry.actors.get(scope[0]))
        return (peer is not None and peer.ready and peer.connection.fileno() >= 0 and peer.member['hp'] > 0
                and self._scope(peer) == scope)

    def _current(self, invite, guest):
        owner = self.registry.peers.get(invite.owner.token)
        return (owner is not None and owner.connection.fileno() >= 0 and owner.ready
                and self._scope(owner) == invite.owner_scope and owner.member['hp'] > 0
                and guest.ready and self._scope(guest) == invite.guest_scope and guest.member['hp'] > 0
                and not invite.group.get('room_closed')
                and self.registry.clock() < invite.group['until']
                and (invite.group['room'].kind != feather.ROOM_TYPE or feather.visible_pose(invite.group) is not None)
                and (invite.waiting is None or invite.consumed or self._inviter_waiting(invite))
                and (invite.slot != 0 or self._near(invite.group, guest)))

    def _inviter_waiting(self, invite):
        from fashion_multi_duet import waiting_seat

        root, binding = invite.waiting
        return (self.live_scope(binding[0]) and not invite.group['room'].occupants()[invite.slot]
                and waiting_seat(invite.group, invite.inviter, root) == binding)

    def _recipient_blocked(self, invite, entry, scope):
        if invite.waiting is None or invite.consumed or entry.scope != scope or entry.state is None:
            return False
        now = self.registry.clock()
        if entry.members(entry.state, entry.actor, 'Category', 103, now):
            return True
        return (invite.waiting[0] == zengyou.ROOT
                and any(entry.members(entry.state, entry.actor, kind, value, now)
                        for kind, value in (('Category', 58), ('ID', zengyou.LEAD), ('ID', zengyou.INVITE_BLOCK_MARKER))))

    @staticmethod
    def _near(group, guest):
        from fashion_youyu_peers import VISIBLE_RADIUS
        return math.dist(group['room_position'][:2], (guest.member['x'], guest.member['y'])) <= VISIBLE_RADIUS

    def register_room(self, owner, scope, group):
        with self.registry.lock:
            self.registry._peer(owner, owner=True)
            self.rooms[group['room'].host] = (owner, scope, group)

    def invite(self, lease, scope, group, invitee, slot, *, room_owner=None, radius=None, waiting=None):
        from native_raid_team import MAX_OUTBOX

        with self.registry.lock:
            sender = self.registry._peer(lease, owner=True)
            guest = self.registry.peers.get(self.registry.actors.get(invitee))
            room = group['room']
            skill, has_message = wire.slot_table().get((room.kind, slot), (0, False))
            seated_zengyou = waiting is not None and waiting[0] == zengyou.ROOT and skill == zengyou.JOIN
            if (guest is None or guest is sender or guest.connection.fileno() < 0
                    or room.kind not in {wire.source()[root]['room_type'] for root in wire.INVITABLE_ROOTS}
                    or not (has_message or seated_zengyou) or room.occupants()[slot]):
                return False
            guest_scope = self._scope(guest)
            if (scope[1], scope[3]) != (guest_scope[1], guest_scope[3]):
                return False
            if radius is not None and math.hypot(sender.member['x'] - guest.member['x'],
                                                 sender.member['y'] - guest.member['y']) > radius:
                return False
            owner, owner_scope = room_owner or (lease, scope)
            invite = Invitation(owner, owner_scope, guest_scope, group, slot, skill, inviter=lease.actor, waiting=waiting)
            if not self._current(invite, guest):
                return False
            pending = self.inbox.setdefault(guest.lease.token, {})
            previous = pending.get(room.host)
            if previous is not None:
                if self._current(previous, guest) and (not previous.consumed or previous.joined is not None):
                    return previous.slot == slot and not previous.consumed
                if previous.group is group and previous.guest_scope == guest_scope:
                    invite.visible_room = previous.visible_room
                    invite.seat_removals = previous.seat_removals
            elif len(pending) >= MAX_OUTBOX:
                return False
            pending[room.host] = invite
            return True

    def apply(self, lease, scope, host):
        from native_raid_team import MAX_OUTBOX

        with self.registry.lock:
            peer = self.registry._peer(lease, owner=True)
            invite = self.inbox.get(lease.token, {}).get(host)
            if (invite is None or invite.slot or invite.visible_room is None or invite.joined is not None
                    or invite.guest_scope != scope or not self._current(invite, peer)
                    or 'public_join' in invite.group
                    or invite.group['room'].kind == feather.ROOM_TYPE
                    or not wire.free_slots(invite.group['room'])):
                return False
            if invite.application == 'requested' or invite.application == 'approved' and not invite.consumed:
                return True
            updates = self.updates.setdefault(invite.owner.token, [])
            if len(updates) >= MAX_OUTBOX:
                return False
            invite.application = 'requested'
            invite.delivered = invite.consumed = False
            updates.append((invite.owner_scope, invite.group, (wire.apply_notify(host, lease.actor),), False, None))
            return True

    def authorize(self, lease, scope, group, applicant):
        with self.registry.lock:
            self.registry._peer(lease, owner=True)
            guest = self.registry.peers.get(self.registry.actors.get(applicant))
            if guest is None or guest.connection.fileno() < 0:
                return False
            room = group['room']
            invite = self.inbox.get(guest.lease.token, {}).get(room.host)
            if (invite is None or invite.owner is not lease or invite.owner_scope != scope
                    or invite.group is not group or invite.application != 'requested'
                    or not self._current(invite, guest) or not wire.free_slots(room)):
                return False
            invite.application = 'approved'
            return True

    def query(self, lease, scope, host):
        with self.registry.lock:
            guest = self.registry._peer(lease, owner=True)
            invite = self.inbox.get(lease.token, {}).get(host)
            if (invite is not None and invite.visible_room is not None and invite.guest_scope == scope
                    and self._current(invite, guest)):
                return [invite.group['room'].query_reply()]
            return []

    def find(self, lease, scope, host, spell, *, entry):
        guest = self.registry._peer(lease, owner=True)
        invite = self.inbox.get(lease.token, {}).get(host)
        if (invite is None or invite.guest_scope != scope or not self._current(invite, guest)
                or self._recipient_blocked(invite, entry, scope)):
            return None
        public_join = invite.group.get('public_join')
        if public_join is not None:
            slot_spells = (public_join['slot_spells'] if 'slot_spells' in public_join
                           else (public_join['slot_spell'],))
            if (invite.visible_room is not None and invite.joined is None and spell in slot_spells
                    and wire.free_slots(invite.group['room'], spell)):
                return invite
            return None
        if not invite.delivered or invite.consumed:
            return None
        if invite.slot:
            return invite if invite.join_spell == spell else None
        if invite.application == 'approved' and wire.free_slots(invite.group['room'], spell):
            return invite
        return None

    def current(self, lease, scope, invite):
        guest = self.registry._peer(lease, owner=True)
        return invite.guest_scope == scope and self._current(invite, guest)

    def publish(self, sender, group, packets, *, participant=None, room_changed=False, opening=None):
        public = tuple(packet for packet in packets if int.from_bytes(packet[4:8], 'big') in (0x15f, 0x161, 0x162))
        if participant is not None and (public or room_changed):
            self.updates.setdefault(participant.owner.token, []).append((participant.owner_scope, group, public, True, opening))
        if not public:
            return
        for token, inbox in self.inbox.items():
            invite = inbox.get(group['room'].host)
            if invite is not None and sender != token and invite.visible_room is not None:
                self.updates.setdefault(token, []).append((invite.guest_scope, group, public, False, opening))

    def _seat_buff_records(self, group, viewer, now):
        room = group['room']
        performers = []
        owner = group.get('performance')
        if room.owner_slot and room.master != viewer and owner is not None:
            performers.append((group['stage']['entry'], group['scope'], owner))
        for actor, _ in room.guests:
            if actor == viewer:
                continue
            other = self.inbox.get(self.registry.actors.get(actor), {}).get(room.host)
            if other is not None and other.group is group and other.joined is not None:
                performers.append((other.joined['entry'], other.guest_scope, other.joined))
        for entry, scope, performance in performers:
            if entry.scope != scope or entry.state is None or not self.live_scope(scope):
                continue
            own = entry.state['buffs'].get(str(entry.actor), {})
            for buff, serial in performance['owner_buffs']:
                row = own.get(str(buff))
                if (row is not None and row['serial'] == serial and now < row['until']
                        and row.get('literal_native_add')):
                    yield entry.actor, row

    def _retired_seat_removals(self, group, viewer, seen):
        if not seen:
            return []
        active = {build_buff_remove(actor, row['id'], row['serial'])
                  for actor, row in self._seat_buff_records(group, viewer, self.registry.clock())}
        retired = seen - active
        seen.difference_update(retired)
        return sorted(retired)

    def _scene_spawn(self, invite, viewer):
        group = invite.group
        room = group['room']
        host = room.host
        now = self.registry.clock()
        packets = [group['room_spawn']]
        for effect in group['stage']['birth_buffs'].values():
            expires = effect['until']
            if expires <= now:
                continue
            permanent = math.isinf(expires)
            packets.append(build_buff_add(host, effect['id'], effect['source'], effect['serial'],
                                          0 if permanent else math.ceil((expires - now) * 1000),
                                          run_forever=permanent))
        for effects in group.get('mahjong_effects', {}).values():
            packets.extend(packet for _, _, packet in effects)
        if room.kind == feather.ROOM_TYPE:
            pose = feather.visible_pose(group)
            if pose is not None:
                packets.append(pose)
            if (guest := group.get('feather_guest')) is not None:
                entry = guest.entry
                if entry.scope == guest.view.guest_scope and entry.state is not None:
                    row = entry.state['buffs'].get(str(entry.actor), {}).get(str(feather_guest.POSE))
                    if row is not None and row['serial'] == guest.pose_serial:
                        packets.append(bytes.fromhex(row['literal_native_add']))
        for spawn, births in group.get('room_props', ()):
            packets.append(spawn)
            for actor, buff, source, serial, lifetime_ms in births:
                remaining = math.ceil((group['created_at'] - now) * 1000 + lifetime_ms)
                if lifetime_ms == 0 or remaining > 0:
                    packets.append(build_buff_add(actor, buff, source, serial, max(0, remaining),
                                                  run_forever=lifetime_ms == 0))
        performers = [group.get('performance')]
        for actor, _ in room.guests:
            other = self.inbox.get(self.registry.actors.get(actor), {}).get(host)
            if other is not None:
                performers.append(other.joined)
        for performance in performers:
            if performance is not None:
                effects = [(host, effect) for effect in performance['host_effects'].values()]
                effects.extend(performance.get('prop_effects', ()))
                packets.extend(performance.get('ensemble_buffs', ()))
                for actor, effect in effects:
                    expires = effect['until']
                    if expires > now:
                        permanent = math.isinf(expires)
                        packets.append(build_buff_add(actor, effect['id'], effect['source'], effect['serial'],
                                                      0 if permanent else math.ceil((expires - now) * 1000),
                                                      run_forever=permanent))
        for actor, row in self._seat_buff_records(group, viewer, now):
            expires = min(row['until'], group['until'])
            if expires <= now:
                continue
            packet = bytes.fromhex(row['literal_native_add'])
            if not math.isinf(row['until']):
                remaining = max(1, round((expires - now) * 1000))
                packet = buff_add_with_remaining_lifetime(packet, remaining)
            packets.append(packet)
            invite.seat_removals.add(build_buff_remove(actor, row['id'], row['serial']))
        return packets

    def poll(self, lease, scope, *, entry):
        with self.registry.lock:
            guest = self.registry._peer(lease, owner=True)
            packets = []
            changed_rooms = {}
            inbox = self.inbox.setdefault(lease.token, {})
            for expected, group, batch, sync_room, opening in self.updates.pop(lease.token, ()):
                if scope != expected or group.get('room_closed'):
                    continue
                if group['scope'] == scope:
                    seen = group.setdefault('host_seat_removals', set()) if sync_room else None
                else:
                    invite = inbox.get(group['room'].host)
                    if (invite is None or invite.group is not group or not self._current(invite, guest)
                            or self._recipient_blocked(invite, entry, scope)):
                        continue
                    seen = invite.seat_removals
                if opening is not None and not any(
                        (actor, row['id'], row['serial']) == opening
                        for actor, row in self._seat_buff_records(group, None, self.registry.clock())):
                    batch = tuple(packet for packet in batch if int.from_bytes(packet[4:8], 'big') == 0x162)
                if seen is not None:
                    seen.difference_update(batch)
                    for actor, row in self._seat_buff_records(group, lease.actor, self.registry.clock()):
                        if bytes.fromhex(row['literal_native_add']) in batch:
                            seen.add(build_buff_remove(actor, row['id'], row['serial']))
                packets.extend(batch)
                if sync_room:
                    changed_rooms[group['room'].host] = group
            for group in changed_rooms.values():
                packets.extend(self._retired_seat_removals(group, lease.actor, group['host_seat_removals']))
                packets.append(group['room'].sync())
            for host, (owner, owner_scope, group) in tuple(self.rooms.items()):
                if owner.token not in self.registry.peers or group.get('room_closed') or self.registry.clock() >= group['until']:
                    del self.rooms[host]
                elif (scope is not None and owner is not lease and host not in inbox
                      and (scope[1], scope[3]) == (owner_scope[1], owner_scope[3])):
                    view = Invitation(owner, owner_scope, scope, group, 0, 0)
                    if self._current(view, guest):
                        inbox[host] = view
            for host, invite in tuple(inbox.items()):
                group = invite.group
                room = group['room']
                if (scope != invite.guest_scope or not self._current(invite, guest)
                        or self._recipient_blocked(invite, entry, scope)):
                    if invite.visible_room is not None and scope == invite.guest_scope:
                        packets.extend(self._scene_leave(invite, lease.actor))
                    del inbox[host]
                    continue
                state = room.body()
                if invite.visible_room is not None and invite.visible_room != state:
                    packets.extend(self._retired_seat_removals(group, lease.actor, invite.seat_removals))
                if invite.slot and not invite.delivered and not room.occupants()[invite.slot]:
                    owns_room = invite.owner is lease
                    if invite.visible_room is None and not owns_room:
                        packets.extend(self._scene_spawn(invite, lease.actor))
                    packets.append(wire.invite_notify(room, invite.slot, scope[1], group['room_position'],
                                                      inviter=invite.inviter))
                    if owns_room:
                        del inbox[host]
                        continue
                    invite.delivered = True
                    invite.visible_room = state
                elif not invite.slot and invite.visible_room is None:
                    packets.extend((*self._scene_spawn(invite, lease.actor), room.sync()))
                    invite.visible_room = state
                elif invite.application == 'approved' and not invite.delivered:
                    packets.append(wire.authorize_notify(room))
                    invite.delivered = True
                    invite.visible_room = state
                elif invite.visible_room is not None and invite.visible_room != state:
                    packets.append(room.sync())
                    invite.visible_room = state
            if not inbox:
                del self.inbox[lease.token]
            return packets

    @staticmethod
    def _scene_leave(invite, viewer):
        group = invite.group
        room = group['room']
        packets = [*sorted(invite.seat_removals), room.close()]
        if room.kind == feather.ROOM_TYPE:
            entry, buff, serial = group['owned_buffs'][0]
            packets.append(build_buff_remove(entry.actor, buff, serial))
            if (guest := group.get('feather_guest')) is not None and guest.entry.actor != viewer:
                packets.append(build_buff_remove(guest.entry.actor, feather_guest.POSE, guest.pose_serial))
            packets.extend(group['birth_removals'])
        if room.kind == 288:
            packets.extend(build_buff_remove(actor, bid, serial)
                           for actor, effects in group.get('mahjong_effects', {}).items() if actor != viewer
                           for bid, serial, _ in effects)
            packets.extend(group['birth_removals'])
        packets.extend(build_npc_leave(actor) for actor in reversed(group['actors']))
        return packets

    def depart(self, lease, scope):
        with self.registry.lock:
            self.feather_recruits.pop(lease.token, None)
            self.updates.pop(lease.token, None)
            return [packet for invite in self.inbox.pop(lease.token, {}).values()
                    if invite.guest_scope == scope and invite.visible_room is not None
                    for packet in self._scene_leave(invite, lease.actor)]
