"""赏玩地面同骑，绑定双方连接、原骑乘实例和原准备流程。"""

from dataclasses import dataclass
from math import dist
import struct
from copy import deepcopy

from fashion_lotus_aircraft import GETOFF_REQUEST, board, getoff
from native_mount_status import FASHION_RIDE
from native_raid_team import INVITE_TTL, PeerLease
from skill_protocol import request_body, response
from skill_support import SKILL_RESTRICTED


INVITE, ASK, ANSWER = 0x6531, 0x6532, 0x6533
ERROR, PREPARE, CONFIRM, CANCEL = 0x6538, 0x6539, 0x653A, 0x653B
CANCEL_SYNC, APPROACH, APPROACH_SYNC, KICK = 0x653C, 0x653D, 0x653E, 0x653F
REQUESTS = frozenset((INVITE, ANSWER, CONFIRM, CANCEL, APPROACH, KICK, GETOFF_REQUEST))

# 原VehicleTable第5行，地面类型0、两个座位、挂件和装备字段均为0。
# 时装模型已经由原骑乘Buff装配。6536/6537只用此行选择地面绑定。
VEHICLE, SEAT, MAX_DISTANCE = 5, 1, 10000


def record_tongxin_ride(registry, owner, guest):
    from native_purchase_store import FamilySavePending, PurchaseError, commit_family_saves, purchase_save_guard

    driver = registry._peer(owner).social_store
    passenger = registry._peer(guest).social_store
    if driver is None or passenger is None:
        return
    with purchase_save_guard:
        left, right = driver.state.social['tongxin'], passenger.state.social['tongxin']
        if (left is None or right is None
                or (left['partner'], right['partner'], left['id'])
                != (passenger.actor, driver.actor, right['id'])):
            return
        root = driver.path.resolve().parent
        from role_appearance_store import store_path
        if any(store.path.resolve() != store_path(root, store.actor) for store in (driver, passenger)):
            raise PurchaseError('同心双方须使用同一组角色存档')
        driver_state, passenger_state = deepcopy(driver.state), deepcopy(passenger.state)
        from achievement_events import record
        record(driver_state, 412)
        record(passenger_state, 412)
        try:
            commit_family_saves(root, [(driver, driver_state), (passenger, passenger_state)])
        except FamilySavePending:
            # The journal is the durable commit point and both live stores are updated.
            return


@dataclass(frozen=True)
class View:
    scope: tuple
    mount: tuple | None
    available: bool
    position: tuple | None
    layer: int | None
    sampled_until: float


@dataclass
class Ride:
    driver: PeerLease
    guest: PeerLease
    driver_view: View
    guest_view: View
    expires: float
    phase: str = 'offered'
    approaching: bool = False


class GroundPassengers:
    def __init__(self, registry):
        self.registry = registry
        self.views = {}
        self.rides = {}
        self.notices = {}

    def _update(self, summons, lease, scope, *, sample=None):
        from fashion_shangwan import GROUND_RIDES, equipped, riding
        from fashion_lotus_aircraft import ROOT as LOTUS

        store = summons.c.active[2].store.state if scope is not None else None
        if store is None or store.powers[0][0] <= 0 or store.travel.get('pending') is not None:
            self.views.pop(lease.token, None)
            return
        entry = summons.c.active[0].entry_skills
        state = entry.state if entry.scope == scope and entry.state else {'status': {}, 'buffs': {}}
        own = state['buffs'].get(str(lease.actor), {})
        mount = state['status'].get(FASHION_RIDE)
        if mount is not None:
            variant = equipped(summons.c)
            pose, serial, mount_serial = mount
            pose_row = own.get(str(pose))
            ride_row = own.get('11017')
            if (variant not in GROUND_RIDES.values() or pose not in variant.riding_buffs
                    or pose_row is None or pose_row['serial'] != serial
                    or ride_row is None or ride_row['serial'] != mount_serial):
                mount = None
        available = ('11017' not in own and not riding(summons)
                     and not (LOTUS in summons.groups and summons.groups[LOTUS]['boarded'])
                     and not self.registry.lotus_guests.riding(lease, scope)
                     and not any({115, 127}.intersection(row['effective_categories']) for row in own.values()))
        if sample is None and summons.terrain is not None:
            sample = summons.terrain.player_sample(scope[2], scope[0], scope[1])
        self.views[lease.token] = View(scope, mount, available,
            tuple(sample['physical_position']) if sample is not None else None,
            sample['position'][3] if sample is not None else None, self.registry.clock() + 1)

    def _view(self, lease):
        peer = self.registry.peers.get(lease.token)
        view = self.views.get(lease.token)
        if (view is not None and peer is not None and peer.lease is lease and peer.ready
                and peer.connection.fileno() >= 0 and (peer.member['map_id'], peer.scene,
                peer.member.get('instance', 0)) == view.scope[1:]):
            return view
        return None

    def _near(self, driver, guest):
        now = self.registry.clock()
        return (driver.scope[1::2] == guest.scope[1::2] and driver.layer == guest.layer
                and driver.position is not None and guest.position is not None
                and now <= min(driver.sampled_until, guest.sampled_until)
                and dist(driver.position, guest.position) <= MAX_DISTANCE)

    def _current(self, ride):
        driver, guest = self._view(ride.driver), self._view(ride.guest)
        return (driver is not None and guest is not None
                and driver.scope == ride.driver_view.scope and guest.scope == ride.guest_view.scope
                and driver.mount == ride.driver_view.mount and guest.available
                and (ride.phase == 'boarded' or self.registry.clock() < ride.expires))

    def _send(self, ride, packet):
        for lease, view in ((ride.driver, ride.driver_view), (ride.guest, ride.guest_view)):
            self.notices.setdefault(lease.token, []).append((view.scope, packet))

    def _drop(self, ride):
        del self.rides[ride.driver.token], self.rides[ride.guest.token]
        if ride.phase == 'boarded':
            self._send(ride, getoff(ride.driver.actor, ride.guest.actor, vehicle=VEHICLE))
        elif ride.phase in ('prepared', 'confirmed'):
            self._send(ride, response(CANCEL_SYNC, struct.pack('>QQ', ride.guest.actor, ride.driver.actor)))

    def _drain(self, lease, scope):
        return [packet for bound, packet in self.notices.pop(lease.token, ()) if bound == scope]

    def depart(self, lease, scope):
        with self.registry.lock:
            self.views.pop(lease.token, None)
            ride = self.rides.get(lease.token)
            if ride is not None:
                self._drop(ride)
            return self._drain(lease, scope)

    def poll(self, summons, lease, scope, *, sample):
        with self.registry.lock:
            self.registry._peer(lease, owner=True)
            self._update(summons, lease, scope, sample=sample)
            ride = self.rides.get(lease.token)
            if ride is not None and not self._current(ride):
                self._drop(ride)
                ride = None
            if ride is not None and lease is ride.driver and ride.phase == 'confirmed':
                if self._near(self._view(ride.driver), self._view(ride.guest)):
                    from native_purchase_store import PurchaseError
                    try:
                        record_tongxin_ride(self.registry, ride.driver, ride.guest)
                    except (OSError, PurchaseError) as error:
                        self._drop(ride)
                        summons.emit('tongxin_ride_achievement_save_failed', actor=ride.driver.actor,
                                     partner=ride.guest.actor, reason=str(error))
                        return self._drain(lease, scope)
                    ride.phase = 'boarded'
                    self._send(ride, board(lease.actor, ride.guest.actor, vehicle=VEHICLE, seat=SEAT))
                else:
                    self._drop(ride)
            elif ride is not None and lease is ride.guest and ride.phase == 'offered':
                from native_raid_team_protocol import _name

                name = self.registry.peers[ride.driver.token].member['name']
                body = struct.pack('>Q', ride.driver.actor) + _name(name) + struct.pack('>iQ', SEAT, lease.actor)
                self.notices.setdefault(lease.token, []).append((scope, response(ASK, body)))
                ride.phase = 'invited'
            return self._drain(lease, scope)

    def handle(self, summons, lease, scope, mid, packet):
        with self.registry.lock:
            ride = self.rides.get(lease.token)
            if mid != INVITE and ride is None:
                return None
            if mid == GETOFF_REQUEST and (ride.phase != 'boarded' or lease is not ride.guest):
                return None
            self.registry._peer(lease, owner=True)
            self._update(summons, lease, scope)
            if mid == INVITE:
                driver = self._view(lease)
                if driver is None or driver.mount is None:
                    return None
            try:
                body = request_body(mid, packet)
                if scope is None or int.from_bytes(packet[16:24], 'big') != lease.actor:
                    raise ValueError('地面同骑角色与请求不符')
                out = self._request(lease, mid, body, ride)
            except (ValueError, struct.error):
                out = [response(ERROR, struct.pack('>I', SKILL_RESTRICTED))]
            return [*self._drain(lease, scope), *out]

    def _request(self, lease, mid, body, ride):
        if mid == INVITE:
            target, seat, vehicle = struct.unpack('>Qii', body)
            driver = self._view(lease)
            peer = self.registry.peers.get(self.registry.actors.get(target))
            guest = self._view(peer.lease) if peer is not None else None
            if (seat != SEAT or vehicle not in (0, VEHICLE) or ride is not None
                    or guest is None or not guest.available or peer.lease.token in self.rides
                    or not self._near(driver, guest)):
                raise ValueError('无法邀请目标同骑')
            ride = Ride(lease, peer.lease, driver, guest, self.registry.clock() + INVITE_TTL)
            self.rides[lease.token] = self.rides[peer.lease.token] = ride
            return []

        if not self._current(ride):
            self._drop(ride)
            raise ValueError('原骑乘已解除')
        identities = (ride.guest.actor, ride.driver.actor)
        if mid in (GETOFF_REQUEST, KICK):
            if (ride.phase != 'boarded' or mid == GETOFF_REQUEST and (lease is not ride.guest or body != b'\0')
                    or mid == KICK and (lease is not ride.driver or body != struct.pack('>i', SEAT))):
                raise ValueError('当前角色无法解除同骑')
            self._drop(ride)
            return []
        if lease is not ride.guest:
            raise ValueError('只有受邀乘客可以应答')
        if mid == ANSWER:
            guest, driver, agreed = struct.unpack('>QQB', body)
            if ride.phase != 'invited' or (guest, driver) != identities or agreed not in (0, 1):
                raise ValueError('同骑邀请应答不符')
            if not agreed:
                self._drop(ride)
                return []
            if not self._near(self._view(ride.driver), self._view(ride.guest)):
                self._drop(ride)
                raise ValueError('已超出同骑距离')
            ride.phase = 'prepared'
            ride.expires = self.registry.clock() + INVITE_TTL
            self._send(ride, response(PREPARE, struct.pack('>QiQ', guest, SEAT, driver)))
            return []
        if ride.phase != 'prepared':
            raise ValueError('当前没有等待上座的同骑')
        if mid == CONFIRM:
            guest, driver, seat = struct.unpack('>QQi', body)
            if (guest, driver) != identities or seat != SEAT:
                raise ValueError('同骑座位确认不符')
            if not self._near(self._view(ride.driver), self._view(ride.guest)):
                self._drop(ride)
                raise ValueError('已超出同骑距离')
            ride.phase = 'confirmed'
        elif mid == CANCEL:
            if struct.unpack('>QQ', body) != identities:
                raise ValueError('同骑角色不符')
            self._drop(ride)
        elif mid == APPROACH:
            guest, driver, _ = struct.unpack('>QQi', body)
            if (guest, driver) != identities:
                raise ValueError('同骑角色不符')
            if not ride.approaching:
                ride.approaching = True
                self._send(ride, response(APPROACH_SYNC, struct.pack('>QQi', *identities, SEAT)))
        return []
