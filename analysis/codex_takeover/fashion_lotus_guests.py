"""唤莲同乘邀请、在线连接租约和远端莲座清理。"""

from dataclasses import dataclass, field
from copy import copy
import math

import fashion_lotus_aircraft as lotus
from native_raid_team import INVITE_TTL, MAX_OUTBOX, PeerLease
from skill_support import SKILL_RESTRICTED


@dataclass
class Duet:
    inviter: PeerLease
    fields: tuple
    expires: float
    delivered: bool = False


@dataclass
class Invitation:
    owner: PeerLease
    guest: PeerLease
    group: dict
    guest_scope: tuple
    expires: float
    delivered: bool = False
    owner_saw_guest: bool = False
    closed: bool = False
    guest_seat: tuple | None = None
    duet: Duet | None = None
    performing: bool = False
    application: bool = False
    approved: bool = False
    leave_at: float | None = None
    board_slot: int = -1
    carousel_guest_buff: tuple | None = None


@dataclass
class AircraftView:
    scope: tuple
    owner: PeerLease
    vehicle: int
    boarded: bool = False
    seat: tuple | None = None
    pilot: PeerLease | None = None
    motion: bytes | None = None
    fuel_exhausted: bool = False
    blasting: bool = False
    passengers: dict = field(default_factory=dict)
    carousel_started: float | None = None
    carousel_seats: dict = field(default_factory=dict)


def _board(group, actor, *, slot=None):
    vehicle = group.get('vehicle', lotus.VEHICLE_TYPE_ID)
    glider = group.get('glider')
    if slot is None:
        slot = -1 if glider is None else glider.owner_seat
        if group.get('cockpit_slot') is not None and group['seat'] is None:
            slot = -1
    return lotus.board(group['aircraft'], actor, vehicle=vehicle, seat=slot)


def _getoff(group, actor):
    return lotus.getoff(group['aircraft'], actor, vehicle=group.get('vehicle', lotus.VEHICLE_TYPE_ID))


def _guest_capacity(group):
    glider = group.get('glider')
    return 1 if glider is None else glider.guest_capacity if glider.guest_seat is not None else 0


class LotusGuests:
    def __init__(self, registry):
        self.registry = registry
        self.offers = {}
        self.riders = {}
        self.notices = {}
        self.aircraft = {}
        self.views = {}

    @staticmethod
    def _scope(peer):
        return peer.lease.actor, peer.member['map_id'], peer.scene, peer.member.get('instance', 0)

    def _current(self, lease, scope):
        peer = self.registry.peers.get(lease.token)
        return (peer is not None and peer.lease is lease and peer.connection.fileno() >= 0
                and peer.ready and peer.member['hp'] > 0 and self._scope(peer) == scope)

    def _valid(self, invite):
        group = invite.group
        return (not invite.closed and group['boarded'] and self._current(invite.owner, group['scope'])
                and self._current(invite.guest, invite.guest_scope))

    def publish(self, owner, group):
        with self.registry.lock:
            self.aircraft[group['aircraft']] = owner, group

    def notify_riders(self, owner, group, packet, *, exclude=None):
        with self.registry.lock:
            for ride in self.riders.values():
                if ride.owner is owner and ride.guest is not exclude and ride.group is group and self._valid(ride):
                    self._queue(ride, ride.guest, packet)

    def retract(self, group):
        with self.registry.lock:
            self.aircraft.pop(group['aircraft'], None)

    def prune_cockpit(self, group):
        from fashion_shangwan import leave_cockpit

        pilot = group['guest_pilot']
        if pilot is not None:
            ride = self.riders.get(pilot.token)
            if (ride is None or ride.guest is not pilot or ride.group is not group or not self._valid(ride)
                    or ride.leave_at is not None and self.registry.clock() >= ride.leave_at):
                leave_cockpit(group, self.registry.clock())

    def cockpit_request(self, lease, scope, mid, packet, *, ready):
        from fashion_shangwan import DRIVE_REQUEST, GUEST_COCKPITS, cockpit_control, drive, expire_fuel

        with self.registry.lock:
            ride = self._ride(lease, scope, None)
            if ride is None or ride.group.get('cockpit_slot') is None:
                return None
            group = ride.group
            now = self.registry.clock()
            expire_fuel(group, now)
            self.prune_cockpit(group)
            current = self.aircraft.get(group['aircraft'])
            valid = (ready and group['glider'].config in GUEST_COCKPITS and group['leave_at'] is None
                     and ride.leave_at is None and current is not None and current[0] is ride.owner
                     and current[1] is group)
            if mid != DRIVE_REQUEST:
                return cockpit_control(group, mid, packet, valid=valid, now=now, guest=lease)
            if not valid or group['guest_pilot'] is not lease:
                return []
            try:
                return [drive(group, packet)]
            except ValueError:
                return []

    @staticmethod
    def _sync_cockpit(view, lease, group):
        pilot = (group['guest_pilot'] or view.owner) if group['boarded'] and group['seat'] is not None else None
        if pilot is view.pilot:
            return []
        packets = []
        if view.pilot is not None and view.pilot is not lease:
            packets.append(lotus.ship_seat_notify(group['aircraft'], view.pilot.actor, None))
        if pilot is not None and pilot is not lease:
            packets.append(lotus.ship_seat_notify(group['aircraft'], pilot.actor, group['seat']))
        view.pilot = pilot
        return packets

    @staticmethod
    def _sync_motion(view, lease, group, *, new):
        latest = group.get('motion', group.get('parked_motion'))
        pilot = group.get('motion_guest') or view.owner
        changed = latest is not None and latest != view.motion and pilot is not lease
        view.motion = latest
        if new and 'motion' not in group:
            return []  # A freshly spawned view already has the parked coordinates.
        return [latest] if changed else []

    def _cockpit_updates(self, view, lease, group, *, new):
        motion = self._sync_motion(view, lease, group, new=new)
        controls = self._sync_cockpit(view, lease, group)
        return [*motion, *controls] if 'parked_motion' in group else [*controls, *motion]

    def _show_aircraft(self, lease, scope, owner, group):
        from fashion_shangwan import aircraft_enter, aircraft_fuel, expire_fuel

        aircraft = group['aircraft']
        views = self.views.setdefault(lease.token, {})
        view = views.get(aircraft)
        new = view is None or view.scope != scope
        cockpit = group.get('cockpit_slot') is not None
        now = self.registry.clock()
        if group.get('fuel_deadline') is not None:
            expire_fuel(group, now)
        if cockpit:
            self.prune_cockpit(group)
        if owner is lease:
            if new:
                view = views[aircraft] = AircraftView(scope, owner, group['vehicle'])
            return self._cockpit_updates(view, lease, group, new=False)
        packets = []
        if new:
            view = views[aircraft] = AircraftView(scope, owner, group.get('vehicle', lotus.VEHICLE_TYPE_ID))
            enter = (aircraft_enter(group, aircraft_fuel(group, now))
                     if group.get('fuel_deadline') is not None else group['enter'])
            packets.append(enter)
        passengers = {ride.guest: ride.board_slot for ride in self.riders.values()
                      if ride.group is group and ride.guest is not lease and self._valid(ride)}
        departed = [_getoff(group, rider.actor) for rider in view.passengers if rider not in passengers]
        if not cockpit:
            packets.extend(departed)
        if view.boarded != group['boarded']:
            packets.append(_board(group, owner.actor) if group['boarded'] else _getoff(group, owner.actor))
            view.boarded = group['boarded']
            view.seat = None
            if cockpit:
                view.pilot = (owner if view.boarded and group['glider'].auto_board
                              and group['seat'] is not None else None)
        if not cockpit and view.boarded and view.seat != group['seat']:
            ride = self.riders.get(lease.token)
            if ride is None or ride.group is not group:
                packets.append(lotus.seat_sync(aircraft, owner.actor, view.seat, group['seat']))
            view.seat = group['seat']
        packets.extend(_board(group, rider.actor, slot=slot) for rider, slot in passengers.items()
                       if rider not in view.passengers)
        if cockpit:
            packets.extend(self._cockpit_updates(view, lease, group, new=new))
            packets.extend(departed)
        else:
            packets.extend(self._sync_motion(view, lease, group, new=new))
        if 'fuel_notice' in group and not view.fuel_exhausted:
            if not new:
                packets.append(group['fuel_notice'])
            view.fuel_exhausted = True
        view.passengers = passengers
        blasting='blast_serial' in group
        if blasting!=view.blasting:
            packets.append(lotus.blast_sync(aircraft,blasting))
            view.blasting=blasting
        if 'carousel_seats' in group:
            from fashion_shangwan import carousel_seat_deltas, carousel_sync

            started = group['carousel_started']
            if started != view.carousel_started and view.carousel_started is not None:
                packets.append(carousel_sync(group, started=None, now=self.registry.clock()))
            visible = {owner.actor, *(rider.actor for rider in passengers)}
            previous = {actor: seat for actor, seat in view.carousel_seats.items() if actor in visible}
            seated = {actor: seat for actor, seat in group['carousel_seats'].items() if actor in visible}
            packets.extend(carousel_seat_deltas(group, previous, seated))
            view.carousel_seats = seated
            if started != view.carousel_started and started is not None:
                packets.append(carousel_sync(group, started=started, now=self.registry.clock()))
            view.carousel_started = started
        return packets

    def _sync_aircraft_views(self, lease, scope):
        from fashion_shangwan import GUEST_COCKPITS
        from fashion_youyu_peers import VISIBLE_RADIUS

        packets = []
        owned = []
        wanted = {}
        if scope is not None and self._current(lease, scope):
            viewer = self.registry.peers[lease.token].member
            ride = self.riders.get(lease.token)
            for aircraft, (owner, group) in self.aircraft.items():
                _, map_id, _, instance = group['scope']
                if (map_id, instance) != (scope[1], scope[3]) or not self._current(owner, group['scope']):
                    continue
                if owner is lease:
                    if group.get('cockpit_slot') is not None and group['glider'].config in GUEST_COCKPITS:
                        wanted[aircraft] = owner, group
                    continue
                x, y, _, _ = group['position']
                if (ride is not None and ride.group is group
                        or math.hypot(viewer['x']-x, viewer['y']-y) <= VISIBLE_RADIUS):
                    wanted[aircraft] = owner, group
        views = self.views.get(lease.token, {})
        for aircraft, view in tuple(views.items()):
            if aircraft in wanted and view.scope == scope:
                continue
            del views[aircraft]
            if view.scope == scope and view.owner is not lease:
                packets.extend(self._close_view(aircraft, view))
        for owner, group in wanted.values():
            target = owned if owner is lease else packets
            target.extend(self._show_aircraft(lease, scope, owner, group))
        if not self.views.get(lease.token):
            self.views.pop(lease.token, None)
        return packets, owned

    @staticmethod
    def _close_view(aircraft, view):
        packets = [lotus.getoff(aircraft, rider.actor, vehicle=view.vehicle) for rider in view.passengers]
        if view.boarded:
            packets.append(lotus.getoff(aircraft, view.owner.actor, vehicle=view.vehicle))
        return [*packets, lotus.leave(aircraft)]

    def _free_guest_place(self, guest, group):
        return (guest.token not in self.riders
                and sum(ride.group is group for ride in self.riders.values()) < _guest_capacity(group))

    def _revoke_offer(self, key, invite):
        del self.offers[key]
        if invite.application and self._current(invite.guest, invite.guest_scope):
            self._queue(invite, invite.guest, lotus.getin_result(invite.group['aircraft'], SKILL_RESTRICTED))

    def _board_guest(self, invite, entry):
        group, guest = invite.group, invite.guest
        status = []
        aircraft = group['aircraft']
        guest_views = self.views.get(guest.token)
        had_guest_views = guest_views is not None
        previous_view = None if guest_views is None else guest_views.get(aircraft)
        view_snapshot = None
        if previous_view is not None:
            view_snapshot = copy(previous_view)
            view_snapshot.passengers = dict(previous_view.passengers)
            view_snapshot.carousel_seats = dict(previous_view.carousel_seats)
        carousel_snapshot = None
        if 'carousel_seats' in group:
            from fashion_shangwan import add_carousel_guest

            carousel_snapshot = (entry.scope, entry.state, entry.serial)
            try:
                status = add_carousel_guest(entry, invite.guest_scope, invite.owner.actor)
            except ValueError:
                return None
            if status is None:
                return None
            invite.carousel_guest_buff = (entry, entry.serial)
        packets = self._show_aircraft(guest, invite.guest_scope, invite.owner, group)
        glider = group.get('glider')
        previous_board_slot = invite.board_slot
        if glider is not None and (glider.guest_capacity == 1 or not invite.application and all(
                ride.group is not group or ride.board_slot != glider.guest_seat for ride in self.riders.values())):
            invite.board_slot = glider.guest_seat
        from fashion_ground_passenger import record_tongxin_ride
        from native_purchase_store import PurchaseError

        try:
            record_tongxin_ride(self.registry, invite.owner, guest)
        except (OSError, PurchaseError):
            invite.board_slot = previous_board_slot
            if carousel_snapshot is not None:
                entry.scope, entry.state, entry.serial = carousel_snapshot
                invite.carousel_guest_buff = None
            current_guest_views = self.views.get(guest.token)
            if view_snapshot is None:
                if current_guest_views is not None:
                    current_guest_views.pop(aircraft, None)
                    if not current_guest_views and not had_guest_views:
                        self.views.pop(guest.token, None)
            else:
                current_guest_views[aircraft] = view_snapshot
            return None
        self.riders[guest.token] = invite
        return [*packets, *status]

    def _ride(self, lease, scope, group):
        if group is not None and group['boarded']:
            return next((ride for ride in self.riders.values() if ride.owner is lease
                         and ride.group is group and group['scope'] == scope and self._valid(ride)), None)
        ride = self.riders.get(lease.token)
        return ride if ride is not None and ride.guest is lease and ride.guest_scope == scope and self._valid(ride) else None

    def _queue(self, ride, recipient, packet):
        scope = ride.group['scope'] if recipient is ride.owner else ride.guest_scope
        self.notices.setdefault(recipient.token, []).append((ride.group, scope, packet))

    def _peer_action(self, lease):
        # Registry gender follows the original model prefix: male=0, female=1, girl=2.
        return {0: 1, 1: 2, 2: 2}.get(self.registry.peers[lease.token].member['gender'])

    @staticmethod
    def _other(ride, lease):
        return ride.guest if lease is ride.owner else ride.owner

    @staticmethod
    def _seat(ride, lease):
        return ride.group['seat'] if lease is ride.owner else ride.guest_seat

    def _set_seat(self, ride, lease, selection):
        previous = self._seat(ride, lease)
        if previous == selection:
            return None
        if lease is ride.owner:
            ride.group['seat'] = selection
        else:
            ride.guest_seat = selection
        return lotus.seat_sync(ride.group['aircraft'], lease.actor, previous, selection)

    def select_carousel(self, lease, scope, group, seat, action, *, ready):
        from fashion_shangwan import carousel_seat, carousel_seat_deltas, is_carousel

        with self.registry.lock:
            ride = self._ride(lease, scope, None) if group is None else None
            if ride is not None:
                group = ride.group
            if not is_carousel(group):
                return None
            actor = lease.actor
            seats = group['carousel_seats']
            previous = {actor: seats[actor]} if actor in seats else {}
            if ride is not None and ride.owner_saw_guest:
                ready = ready and len(self.notices.get(ride.owner.token, ())) + 2 <= MAX_OUTBOX
            result = carousel_seat(group, actor, seat, action, now=self.registry.clock(), ready=ready)
            if ride is not None and ride.owner_saw_guest:
                current = {actor: seats[actor]} if actor in seats else {}
                for packet in carousel_seat_deltas(group, previous, current):
                    self._queue(ride, ride.owner, packet)
            return result

    def select(self, lease, scope, group, seat, action):
        with self.registry.lock:
            ride = self._ride(lease, scope, group)
            if ride is None:
                return None
            if 'glider' in ride.group:
                return [lotus.seat_result(ride.group['aircraft'], seat, action, SKILL_RESTRICTED)]
            previous = self._seat(ride, lease)
            selection = (seat, action)
            peer = self._other(ride, lease)
            peer_seat = self._seat(ride, peer)
            aircraft = ride.group['aircraft']
            if seat == lotus.RELEASE_SEAT and action == 1 and previous is not None:
                selection = None
            elif not (selection == lotus.NPC_SEAT_ACTION or seat in lotus.SOLO_SEATS and action in lotus.SOLO_ACTIONS
                      or seat == lotus.DUET_SEAT and action == self._peer_action(lease)):
                return [lotus.seat_result(aircraft, seat, action, SKILL_RESTRICTED)]
            if (selection is not None and peer_seat is not None and peer_seat[0] == seat
                    and (seat != lotus.DUET_SEAT or peer_seat == selection)):
                return [lotus.seat_result(aircraft, seat, action, SKILL_RESTRICTED)]
            if len(self.notices.get(peer.token, ())) + 3 >= MAX_OUTBOX:
                return [lotus.seat_result(aircraft, seat, action, SKILL_RESTRICTED)]
            packets = [lotus.seat_result(aircraft, seat, action, 0)]
            if previous != selection:
                if ride.performing:
                    ride.performing = False
                    released = self._set_seat(ride, peer, None)
                    packets.append(released)
                    self._queue(ride, peer, released)
                if ride.duet is not None and (ride.duet.inviter is lease or seat != lotus.DUET_SEAT):
                    ride.duet = None
                delta = self._set_seat(ride, lease, selection)
                if lease is ride.owner or ride.owner_saw_guest:
                    self._queue(ride, peer, delta)
                if selection == lotus.NPC_SEAT_ACTION:
                    notify = lotus.npc_seat_action(aircraft, lease.actor)
                    packets.append(notify)
                    if lease is ride.owner or ride.owner_saw_guest:
                        self._queue(ride, peer, notify)
            return packets

    def action(self, lease, scope, group, fields):
        from fashion_shangwan import CRANE_CONFIG, crane_feedback, crane_ready

        with self.registry.lock:
            ride = self._ride(lease, scope, group)
            result = lotus.action_result(fields, SKILL_RESTRICTED)
            if ride is None or not ride.owner_saw_guest:
                return [result]
            glider = ride.group.get('glider')
            if glider is not None:
                now = self.registry.clock()
                if (lease is not ride.guest or glider.config != CRANE_CONFIG
                        or ride.leave_at is not None or not crane_ready(ride.group, fields, now)):
                    return [result]
                result, notice = crane_feedback(ride.group, lease.actor, fields, now)
                self._queue(ride, ride.owner, notice)
                self.notify_riders(ride.owner, ride.group, notice, exclude=lease)
                return [result, notice]
            action, mode, position, seat, target, target_seat, target_action = fields
            peer = self._other(ride, lease)
            failed_seating = mode == 4 and position == 0 and seat == action
            if (target != peer.actor or target_seat != lotus.DUET_SEAT
                    or not (seat == lotus.DUET_SEAT or failed_seating)
                    or action != self._peer_action(lease) or target_action != self._peer_action(peer)
                    or action == target_action):
                return [result]
            for recipient in (lease, peer):
                if len(self.notices.get(recipient.token, ())) + 3 >= MAX_OUTBOX:
                    return [result]
            now = self.registry.clock()
            if ride.duet is not None and now >= ride.duet.expires:
                ride.duet = None
            duet = ride.duet
            valid_answer = (duet is not None and duet.inviter is peer and duet.delivered
                            and (duet.fields[0], duet.fields[6]) == (target_action, action))
            if mode == 1 and position == action:
                if ride.performing:
                    return [result]
                if duet is not None:
                    return [lotus.action_result(fields, 0)] if duet.inviter is lease and duet.fields == fields else [result]
                ride.duet = Duet(lease, fields, now + INVITE_TTL)
            elif mode == 2:
                replying = position == 0 and valid_answer and self._seat(ride, lease) == (seat, action)
                both_ready = position == action and duet is None
                if not (replying or both_ready) or self._seat(ride, peer) != (seat, target_action):
                    return [result]
                ride.duet = None
                ride.performing = True
            elif valid_answer and (mode == 3 and position == seat or failed_seating):
                ride.duet = None
                # 1DD45B4 writes the action into iSlot on a failed 77F4, while the
                # receiving 1DC6D21 resolves iSlot as the actual station seat.
                notice = (action, mode, position, lotus.DUET_SEAT, target, target_seat, target_action)
                self._queue(ride, peer, lotus.action_notify(ride.group['aircraft'], lease.actor, notice))
                return [lotus.action_result(fields, 0)]
            else:
                return [result]
            delta = self._set_seat(ride, lease, (seat, action))
            packets = [delta] if delta is not None else []
            if delta is not None:
                self._queue(ride, peer, delta)
            packets.append(lotus.action_result(fields, 0))
            if mode == 2:
                notify = lotus.action_notify(ride.group['aircraft'], lease.actor, fields)
                packets.append(notify)
                self._queue(ride, peer, notify)
            return packets

    def invite(self, owner, group, actor):
        with self.registry.lock:
            remote = self.registry.peers.get(self.registry.actors.get(actor))
            if remote is None or remote.lease is owner or not self._free_guest_place(remote.lease, group):
                return False
            scope = self._scope(remote)
            x, y, _, _ = group['position']
            _, map_id, _, instance = group['scope']
            if ((scope[1], scope[3]) != (map_id, instance)
                    or math.hypot(remote.member['x']-x, remote.member['y']-y) > group.get('half_width', lotus.HALF_WIDTH)):
                return False
            now = self.registry.clock()
            key = (remote.lease.token, owner.actor)
            old = self.offers.get(key)
            if old is not None and old.group is group and now < old.expires and self._valid(old):
                return not old.application
            if len(self.offers) >= MAX_OUTBOX and old is None:
                return False
            invite = Invitation(owner, remote.lease, group, scope, now + INVITE_TTL)
            if not self._valid(invite):
                return False
            self.offers[key] = invite
            return True

    def answer(self, guest, scope, owner, agreed, sample, *, entry):
        with self.registry.lock:
            key = (guest.token, owner)
            invite = self.offers.get(key)
            if (invite is None or invite.application or not invite.delivered or invite.guest_scope != scope
                    or self.registry.clock() >= invite.expires or not self._valid(invite)):
                return []
            notices = self.notices.setdefault(invite.owner.token, [])
            if len(notices) >= MAX_OUTBOX:
                return []
            group = invite.group
            accepted = (agreed and sample is not None and lotus.near(group, sample)
                        and self._free_guest_place(guest, group))
            packets = self._board_guest(invite, entry) if accepted else None
            result = 0 if packets is not None or not agreed else SKILL_RESTRICTED
            del self.offers[key]
            self._queue(invite, invite.owner, lotus.invite_answer_result(guest.actor, agreed, result))
            if packets is None:
                return []
            return [*packets, _board(group, guest.actor, slot=invite.board_slot)]

    def apply(self, guest, scope, aircraft, sample):
        with self.registry.lock:
            entry = self.aircraft.get(aircraft)
            failed = [lotus.getin_result(aircraft, SKILL_RESTRICTED)]
            if entry is None or sample is None:
                return failed
            owner, group = entry
            if (owner is guest or (scope[1], scope[3]) != (group['scope'][1], group['scope'][3])
                    or not lotus.near(group, sample)):
                return failed
            now = self.registry.clock()
            key = guest.token, owner.actor
            invite = Invitation(owner, guest, group, scope, now + INVITE_TTL, application=True)
            if not self._valid(invite) or not self._free_guest_place(guest, group):
                return failed
            previous = self.offers.get(key)
            if previous is not None and previous.expires > now and self._valid(previous):
                return [] if previous.application and previous.group is group else failed
            if len(self.offers) >= MAX_OUTBOX and previous is None:
                return failed
            self.offers[key] = invite
            return []

    def approve(self, owner, group, applicant, agreed):
        with self.registry.lock:
            key = self.registry.actors.get(applicant), owner.actor
            invite = self.offers.get(key)
            if (invite is None or invite.owner is not owner or invite.group is not group
                    or not invite.application or not invite.delivered or invite.approved
                    or self.registry.clock() >= invite.expires or not self._valid(invite)):
                return []
            if agreed:
                invite.approved = True
            else:
                del self.offers[key]
                self._queue(invite, invite.guest, lotus.getin_answer_result(owner.actor, 0, 0))
            return []

    def _end_visit(self, invite, scope):
        if invite.group.get('guest_pilot') is invite.guest:
            from fashion_shangwan import leave_cockpit

            leave_cockpit(invite.group, self.registry.clock())
        status = []
        if 'carousel_seats' in invite.group:
            invite.group['carousel_seats'].pop(invite.guest.actor, None)
            if invite.carousel_guest_buff is not None:
                from fashion_shangwan import remove_carousel_guest

                entry, serial = invite.carousel_guest_buff
                status = remove_carousel_guest(entry, invite.guest_scope, serial)
        self._drop_action_notices(invite)
        if invite.owner_saw_guest and invite.owner.token in self.registry.peers:
            if invite.performing and not invite.closed:
                self._queue(invite, invite.owner, self._set_seat(invite, invite.owner, None))
            self._queue(invite, invite.owner, _getoff(invite.group, invite.guest.actor))
        if scope != invite.guest_scope:
            return []
        return [_getoff(invite.group, invite.guest.actor), *status]

    def leave(self, guest, scope):
        with self.registry.lock:
            invite = self.riders.get(guest.token)
            if invite is None:
                return None
            if invite.group['boarded'] and invite.group.get('carousel_started') is not None:
                return []
            del self.riders[guest.token]
            return self._end_visit(invite, scope)

    def riding(self, lease, scope):
        with self.registry.lock:
            invite = self.riders.get(lease.token)
            return invite is not None and invite.guest_scope == scope

    def glider_leave(self, lease, scope, spell):
        from fashion_shangwan import VEHICLE_OFF

        with self.registry.lock:
            ride = self._ride(lease, scope, None)
            if ride is None or 'glider' not in ride.group:
                return None
            glider = ride.group['glider']
            if spell not in (*glider.leave_skills, VEHICLE_OFF):
                return None
            if spell == VEHICLE_OFF:
                return self.leave(lease, scope)
            if ride.leave_at is None:
                ride.leave_at = self.registry.clock() + glider.leave_delay
            return []

    def _drop_action_notices(self, ride):
        if 'carousel_seats' in ride.group:
            return
        from fashion_shangwan import CRANE_CONFIG

        glider = ride.group.get('glider')
        if glider is not None and glider.config == CRANE_CONFIG:
            recipients = (ride.owner, ride.guest, *(r.guest for r in self.riders.values()
                                                   if r.group is ride.group and r is not ride))
            for lease in recipients:
                remaining = [item for item in self.notices.pop(lease.token, ())
                             if item[0] is not ride.group
                             or int.from_bytes(item[2][4:8], 'big') != lotus.SLOT_ACTION_NOTIFY
                             or (lease is not ride.guest and int.from_bytes(item[2][20:28], 'big') != ride.guest.actor)]
                if remaining:
                    self.notices[lease.token] = remaining
            return
        for lease in (ride.owner, ride.guest):
            remaining = [item for item in self.notices.pop(lease.token, ()) if item[0] is not ride.group
                         or int.from_bytes(item[2][4:8], 'big') not in (lotus.SYNC_SEAT, lotus.SLOT_ACTION_NOTIFY)]
            if remaining:
                self.notices[lease.token] = remaining

    def close(self, owner, group):
        with self.registry.lock:
            group['boarded'] = False
            if group.get('guest_pilot') is not None:
                from fashion_shangwan import leave_cockpit

                leave_cockpit(group, self.registry.clock())
            for key, invite in tuple(self.offers.items()):
                if invite.group is group:
                    self._revoke_offer(key, invite)
            queued = self.notices.pop(owner.token, ())
            remaining = [item for item in queued if item[0] is not group]
            if remaining:
                self.notices[owner.token] = remaining
            packets = [packet for other, _, packet in queued if other is group
                       and int.from_bytes(packet[4:8], 'big') == lotus.SYNC_GETOFF]
            for invite in self.riders.values():
                if invite.group is group:
                    self._drop_action_notices(invite)
                    invite.closed = True
                    if invite.owner_saw_guest:
                        invite.owner_saw_guest = False
                        packets.append(_getoff(group, invite.guest.actor))
            return packets

    def poll(self, lease, scope, sample, *, entry):
        with self.registry.lock:
            out = []
            now = self.registry.clock()
            ride = self.riders.get(lease.token)
            if ride is not None and (scope != ride.guest_scope or not self._valid(ride)
                                     or ride.leave_at is not None and now >= ride.leave_at):
                del self.riders[lease.token]
                out.extend(self._end_visit(ride, scope))
            views, owned = self._sync_aircraft_views(lease, scope)
            out.extend(views)
            for key, invite in tuple(self.offers.items()):
                if now >= invite.expires or not self._valid(invite):
                    self._revoke_offer(key, invite)
                elif invite.application and invite.approved and invite.guest is lease and scope == invite.guest_scope:
                    del self.offers[key]
                    accepted = (sample is not None and lotus.near(invite.group, sample)
                                and self._free_guest_place(invite.guest, invite.group))
                    packets = self._board_guest(invite, entry) if accepted else None
                    if packets is not None:
                        out.extend(packets)
                        out.append(lotus.getin_answer_result(invite.owner.actor, 1, 0))
                    out.append(lotus.getin_result(invite.group['aircraft'], 0 if packets is not None else SKILL_RESTRICTED))
                elif not invite.delivered and (invite.application and invite.owner is lease and invite.group['scope'] == scope
                        or not invite.application and invite.guest is lease and invite.guest_scope == scope):
                    out.append(lotus.getin_ask(invite.guest.actor) if invite.application else lotus.invite_ask(invite.owner.actor))
                    invite.delivered = True
            for invite in self.riders.values():
                if invite.owner is lease and invite.owner_saw_guest and not self._valid(invite):
                    self._drop_action_notices(invite)
            out.extend(packet for _, expected, packet in self.notices.pop(lease.token, ()) if expected == scope)
            for invite in self.riders.values():
                if (invite.owner is lease and invite.group['scope'] == scope
                        and not invite.owner_saw_guest and self._valid(invite)):
                    out.append(_board(invite.group, invite.guest.actor, slot=invite.board_slot))
                    if invite.guest_seat is not None:
                        out.append(lotus.seat_sync(invite.group['aircraft'], invite.guest.actor, None, invite.guest_seat))
                    if 'carousel_seats' in invite.group and invite.guest.actor in invite.group['carousel_seats']:
                        out.append(lotus.seat_sync(invite.group['aircraft'], invite.guest.actor, None,
                                                   invite.group['carousel_seats'][invite.guest.actor],
                                                   vehicle=invite.group['vehicle']))
                    invite.owner_saw_guest = True
                duet = invite.duet
                if duet is not None:
                    if duet.expires <= now:
                        invite.duet = None
                    elif (not duet.delivered and self._other(invite, duet.inviter) is lease and self._valid(invite)
                          and scope == (invite.group['scope'] if lease is invite.owner else invite.guest_scope)):
                        out.append(lotus.action_notify(invite.group['aircraft'], duet.inviter.actor, duet.fields))
                        duet.delivered = True
            # The passenger must be visible before an owner receives a cockpit attachment.
            return [*out, *owned]

    def depart(self, lease, scope):
        with self.registry.lock:
            packets = [packet for _, expected, packet in self.notices.pop(lease.token, ())
                       if expected == scope and int.from_bytes(packet[4:8], 'big') == lotus.SYNC_GETOFF]
            for key, invite in tuple(self.offers.items()):
                if invite.guest is lease:
                    del self.offers[key]
                elif invite.owner is lease:
                    self._revoke_offer(key, invite)
            invite = self.riders.pop(lease.token, None)
            if invite is not None:
                packets.extend(self._end_visit(invite, scope))
            for aircraft, view in self.views.pop(lease.token, {}).items():
                if view.scope == scope and view.owner is not lease:
                    packets.extend(self._close_view(aircraft, view))
            for aircraft, (owner, _) in tuple(self.aircraft.items()):
                if owner is lease:
                    del self.aircraft[aircraft]
            return packets
