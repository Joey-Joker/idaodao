"""两名在线队员在各自的角色会话进入同一个同心刻字位面。"""

from dataclasses import dataclass, field, replace
from math import hypot
from uuid import uuid4

from native_purchase_store import FamilySavePending, PurchaseError, PurchaseStore, commit_family_saves, purchase_save_guard, transaction_lock
from native_raid_team import PeerLease, TeamRejected, _Room
from native_tongxin_prepare import MIN_LEVEL
import native_tongxin_protocol as wire
from native_travel_catalog import tables, transfer_location
from role_appearance_store import store_path
from skill_protocol import request_body


PLANE = 340004
TRANSFER = 1073
CARVE_NPC = 10190003
CARVE_MENU = 1019000300
GUIDE_MAP = 10198
GUIDE_NPC = 10190001
GUIDE_OPEN = 1019000100
GUIDE_UNAVAILABLE = 1019000102
GUIDE_HELP = 1019000104
LOAD_SECONDS = 60
CARVE_SECONDS = 300
CONFIRM_DELAY = 3.0


@dataclass
class Ceremony:
    room: _Room
    opener: PeerLease
    origins: dict[PeerLease, tuple[int, int, str]]
    key: bytes
    instance: int
    created: int
    started: float
    preparing: set[PeerLease] = field(default_factory=set)
    packets: dict[PeerLease, list[bytes]] = field(default_factory=dict)
    delivered: set[PeerLease] = field(default_factory=set)
    failed: bool = False
    stores: dict[PeerLease, PurchaseStore] = field(default_factory=dict)
    inscriptions: dict[int, tuple[str, int]] = field(default_factory=dict)
    confirm_at: float | None = None
    confirmed: set[PeerLease] = field(default_factory=set)
    complete: bool = False
    completion_delivered: set[PeerLease] = field(default_factory=set)


class TongxinCeremonies:
    def __init__(self, registry):
        self.registry = registry
        self.sessions = {}

    @staticmethod
    def _position(peer):
        return peer.member['map_id'], peer.member.get('instance', 0), peer.scene

    def _entry_origins(self, team, room):
        if room.team_type != 1 or len(room.members) != 2 or team.c.active[2].store.state.social['tongxin'] is not None:
            return {}
        peers = [self.registry._peer(member) for member in room.members]
        if (peers[0].member['map_id'] != peers[1].member['map_id']
                or not all(peer.ready and peer.member['level'] >= MIN_LEVEL and peer.member['hp'] > 0
                           and not peer.member.get('instance', 0) and peer.lease not in self.sessions for peer in peers)):
            return {}
        return {peer.lease: self._position(peer) for peer in peers}

    def can_enter(self, team):
        with self.registry.lock:
            try:
                return bool(self._entry_origins(team, self.registry._room(team.lease)))
            except TeamRejected:
                return False

    def open(self, team, inner):
        try:
            body = request_body(wire.ENTER_CEREMONY, inner)
        except ValueError:
            return []
        if int.from_bytes(inner[16:24], 'big') != team.actor:
            return []
        rejected = [wire.ceremony_enter_result(accepted=False)]
        if body != b'\0':
            return rejected
        registry, lease = self.registry, team.lease
        with registry.lock:
            try:
                room = registry._room(lease)
                current = self.sessions.get(lease)
                if current is not None and current.room is room and not current.failed:
                    return []
                origins = self._entry_origins(team, room)
            except TeamRejected:
                return rejected
            if not origins:
                return rejected
            key = uuid4().bytes
            run = Ceremony(room, lease, origins, key,
                           int.from_bytes(key[:8], 'big'), int(registry.wall_clock()), registry.clock())
            self.sessions.update((member, run) for member in room.members)
        return []

    def depart(self, lease):
        self.sessions.pop(lease, None)

    def handle(self, team, mid, inner):
        try:
            body = request_body(mid, inner)
        except ValueError:
            return [] if mid == wire.CARVE else None
        if mid == wire.CONFIRM and body != wire.CONFIRM_BODY:
            return None
        if int.from_bytes(inner[16:24], 'big') != team.actor:
            return []
        if mid == wire.CARVE:
            try:
                inscription = wire.decode_carve(body)
            except ValueError:
                return [wire.carve_result()]
            from native_world_npcs import npc_actor_id

            npcs = team.c.npcs
            if npcs.map_id != PLANE:
                return [wire.carve_result()]
            point = npcs.interaction_point(npc_actor_id(PLANE, 4))
            if point is None or point['template_id'] != CARVE_NPC:
                return [wire.carve_result()]
            team._publish()
            return self._carve(team.lease, inscription)
        team._publish()
        return self._confirm(team)

    def _active(self, lease):
        registry = self.registry
        registry._peer(lease, owner=True)
        run = self.sessions.get(lease)
        if run is None or run.failed or run.complete or not self._valid(run) or len(run.delivered) != 2:
            return None
        if any(not registry.peers[member.token].ready or store.state.travel['pending'] is not None
               or (context := store.state.travel['instance']) is None
               or (context['plane_id'], context['id'], context['phase']) != (PLANE, run.instance, 'active')
               for member, store in run.stores.items()):
            return None
        return run

    def _carve(self, lease, inscription):
        with self.registry.lock:
            run = self._active(lease)
            if run is None:
                return [wire.carve_result()]
            previous = run.inscriptions.get(lease.actor)
            if previous is not None:
                return [wire.carve_result(previous if previous == inscription else None)]
            inscriptions = {**run.inscriptions, lease.actor: inscription}
            notice = wire.carve_notice(tuple(member.actor for member in run.room.members), inscriptions)
            try:
                self.registry._deliver([(member, [notice]) for member in run.room.members if member is not lease])
            except TeamRejected:
                return [wire.carve_result()]
            run.inscriptions = inscriptions
            if len(inscriptions) == 2:
                run.confirm_at = self.registry.clock() + CONFIRM_DELAY
            return [wire.carve_result(inscription), notice]

    def _confirm(self, team):
        lease = team.lease
        with self.registry.lock:
            run = self._active(lease)
            if (run is None or run.confirm_at is None or self.registry.clock() < run.confirm_at
                    or team.c.instances.designer_logic != wire.EVENT):
                return []
            run.confirmed.add(lease)
            if len(run.confirmed) != 2:
                return []
            try:
                with purchase_save_guard:
                    if self._active(lease) is not run:
                        return []
                    self._persist(run)
            except (OSError, PurchaseError) as error:
                team.emit('tongxin_ceremony_registration_failed', actor=lease.actor, reason=str(error))
                return [wire.create_result(accepted=False)]
            run.complete = True
            run.completion_delivered.add(lease)
            return [wire.create_result(accepted=True)]

    def _persist(self, run):
        left, right = (run.stores[lease] for lease in run.room.members)
        left_member, right_member = (self.registry._peer(lease).member for lease in run.room.members)
        distance = hypot(left_member['x'] - right_member['x'], left_member['y'] - right_member['y'])
        root = left.path.resolve().parent
        changes = []
        created_at = int(self.registry.wall_clock())
        for store, partner in ((left, right), (right, left)):
            if store.path.resolve() != store_path(root, store.actor):
                raise PurchaseError('同心双方须使用同一组角色存档')
            if store.state.social['tongxin'] is not None:
                raise PurchaseError('同心双方须尚未建立其他同心关系')
            name, color = run.inscriptions[store.actor]
            relation = dict(partner=partner.actor, id=run.instance, created_at=created_at,
                            inscription=dict(name=name, color=color))
            proposed = replace(store.state, social=dict(store.state.social, tongxin=relation))
            from achievement_events import record_tongxin_event
            record_tongxin_event(proposed, 9, (wire.EVENT,), distance)
            changes.append((store, proposed))
        try:
            commit_family_saves(root, changes)
        except FamilySavePending:
            # The journal is durable before commit_family_saves updates both live stores.
            if any(store.state.social['tongxin'] != draft.social['tongxin'] for store, draft in changes):
                raise

    def _valid(self, run):
        registry, room = self.registry, run.room
        actual = registry.rooms.get(room.team_id)
        if (actual is None or actual.revision != room.revision or actual.members != room.members
                or actual.team_type != room.team_type):
            return False
        elapsed = registry.clock() - run.started
        if elapsed >= CARVE_SECONDS:
            return False
        loaded = 0
        for lease, origin in run.origins.items():
            peer = registry.peers.get(lease.token)
            if peer is None or peer.lease is not lease or peer.connection.fileno() < 0 or peer.member['hp'] <= 0:
                return False
            position = self._position(peer)
            if lease in run.preparing and position[:2] == (PLANE, run.instance):
                loaded += peer.ready and lease in run.delivered
            elif position != origin or lease in run.packets or lease in run.delivered or (
                    lease not in run.preparing and not peer.ready):
                return False
        return loaded == len(room.members) or elapsed < LOAD_SECONDS

    def poll(self, team):
        registry, lease = self.registry, team.lease
        with registry.lock:
            run = self.sessions.get(lease)
            if run is None:
                return []
            registry._peer(lease, owner=True)
            if run.complete and lease not in run.completion_delivered:
                run.completion_delivered.add(lease)
                return [wire.create_result(accepted=True)]
            run.failed = run.failed or not self._valid(run)
            if not run.failed:
                if lease in run.preparing:
                    if lease in run.packets and len(run.packets) + len(run.delivered) == len(run.origins):
                        return self._deliver(run, lease)
                    return []
                run.preparing.add(lease)
        if run.failed:
            return self._abort(team, run)

        c = team.c
        store = c.active[2].store
        try:
            with transaction_lock(store):
                store.assert_current_save()
                if (store.state.social['tongxin'] is not None or store.state.travel['pending'] is not None
                        or c.instances.context is not None or not c.scene_ready):
                    raise TeamRejected('当前角色状态无法进入同心位面')
                target = transfer_location(tables()[1][TRANSFER])
                token, context = c.instances._reservation(PLANE, target, run.key)
                context.update(id=run.instance, created=run.created)
                packets = c.travel.change_instance(target, context, token)
        except (OSError, ValueError) as error:
            team.emit('tongxin_ceremony_entry_failed', actor=lease.actor, reason=str(error))
            with registry.lock:
                run.failed = True
            return self._abort(team, run)

        with registry.lock:
            run.packets[lease] = packets
            run.stores[lease] = store
            run.failed = run.failed or not self._valid(run)
            if not run.failed:
                if len(run.packets) + len(run.delivered) == len(run.origins):
                    return self._deliver(run, lease)
                return []
        return self._abort(team, run)

    @staticmethod
    def _deliver(run, lease):
        run.delivered.add(lease)
        packets = run.packets.pop(lease)
        if lease is run.opener:
            packets.insert(0, wire.ceremony_enter_result(accepted=True))
        return packets

    def _abort(self, team, run):
        c, lease = team.c, team.lease
        packets = []
        context = c.instances.context
        if context is not None and context['id'] == run.instance:
            store = c.active[2].store
            try:
                with transaction_lock(store):
                    if store.state.travel['pending'] is not None:
                        packets.extend(c.travel.cancel_pending())
                    else:
                        packets.extend(c.instances._leave(run.key))
            except (OSError, PurchaseError) as error:
                team.emit('tongxin_ceremony_return_failed', actor=lease.actor, reason=str(error))
                return []
        if lease is run.opener and lease not in run.delivered:
            packets.append(wire.ceremony_enter_result(accepted=False))
        with self.registry.lock:
            self.depart(lease)
        return packets
