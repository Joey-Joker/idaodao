"""真实队伍的预共建邀请；全员确认后原子保存关系。"""
from copy import deepcopy
from dataclasses import dataclass, field
import struct

import housing_villa_auction as auction
import housing_villa_union_protocol as wire
import housing_villa_union_state as unions
from housing_villa_protocol import body
from native_purchase_store import PurchaseError, purchase_save_guard, transaction_lock
from native_raid_team import MAX_OUTBOX, RaidTeam, TeamRejected

REQUESTS = wire.REQUESTS
NOT_IN_TEAM, TOO_FEW, ABSENT = -7812553, -7812554, -7812601
NOT_LEADER, NOT_MEMBER = -7812587, -7812556
HAVE_LAND, NO_CHANGE, FORBIDDEN = -7812633, -7812605, -7812636
CONFIRM_SECONDS = 180  # VillaCommTable及原超时文案“3分钟”。


@dataclass
class Pending:
    members: tuple
    team_id: int
    previous: tuple
    end: int
    expires: float
    kind: int = 0
    previous_district: tuple | None = None
    previous_begin: int | None = None
    district: tuple | None = None
    begin: int | None = None
    accepted: set = field(default_factory=set)

    @property
    def actors(self):
        return tuple(member.actor for member in self.members)


class VillaUnions:
    def __init__(self, registry):
        self.registry = registry
        self.pending = {}

    def _run(self, actor):
        return next((run for run in self.pending.values() if actor in run.actors), None)

    def _batches(self, source, actors, packets):
        batches = []
        for actor in actors:
            if actor == source:
                continue
            peer = self.registry.social_peer(actor)
            if peer is None:
                continue
            if len(peer.outbox) + len(packets) > MAX_OUTBOX:
                raise TeamRejected('预共建通知队列已满')
            batches.append((peer, packets))
        return batches

    @staticmethod
    def _deliver(batches):
        for peer, packets in batches:
            peer.outbox.extend(packets)

    def _cancel(self, run, *, timeout=False):
        packet = (wire.confirmed(run.kind, 0, 2, run.actors, run.accepted) if timeout
                  else wire.status(run.kind, notice=True))
        # 超时和断线不会改变已建立的关系，取消通知的增量至多一包。
        for lease in run.members:
            peer = self.registry.peers.get(lease.token)
            if peer is not None and peer.lease is lease:
                peer.outbox.append(packet)
        del self.pending[run.actors[0]]

    def expire(self):
        for run in tuple(self.pending.values()):
            room = self.registry.rooms.get(run.team_id)
            if (self.registry.clock() >= run.expires or room is None
                    or set(room.members) != set(run.members)
                    or room.leader != run.actors[0]):
                self._cancel(run, timeout=self.registry.clock() >= run.expires)

    def depart(self, lease):
        run = self._run(lease.actor)
        if run is not None and lease in run.members:
            self._cancel(run)

    def team_changed(self, team_id):
        for run in tuple(self.pending.values()):
            room = self.registry.rooms.get(team_id)
            if run.team_id == team_id and (room is None or set(room.members) != set(run.members)
                                           or room.leader != run.actors[0]):
                self._cancel(run)

    def _eligible(self, state, actors):
        if any(entry[4] and entry[0] in actors for entry in state['lots'].values()):
            return HAVE_LAND
        bids = [int(key) for key, entry in state['lots'].items() if entry[0] in actors]
        return unions.bid_error(state, actors, bids[0]) if bids else 0

    def handle(self, team, store, mid, kind, agree):
        team._publish()
        with self.registry.lock, transaction_lock(store), purchase_save_guard:
            self.expire()
            try:
                state = auction.world_state(store, open_today=True)
                run = self._run(team.actor)
                if run is not None and run.kind:
                    lands = [unions.owned_land(state, actor) for actor in run.actors]
                    if (None in lands or {unions.district(land) for land in lands} != {run.district}
                            or not unions.connected(lands)):
                        self._cancel(run)
                if mid == wire.CREATE:
                    return self._open(team, store, state, kind)
                if mid == wire.CONFIRM:
                    return self._confirm(team, store, state, kind, agree)
                if mid == wire.QUIT:
                    return self._quit(team, store, state, kind)
                return self._query(state, team.actor, kind)
            except (OSError, PurchaseError, TeamRejected) as error:
                team.emit('villa_union_rejected', actor=team.actor, mid=mid, reason=str(error))
                return failure(mid, kind, team.actor, agree, auction.SAVE_FAILED)

    def _query(self, state, actor, kind):
        run = self._run(actor)
        if run is not None:
            if run.kind == kind:
                records = self._land_records(state, run.actors) if kind else ()
                return [wire.status(kind, run.actors, run.accepted, phase=1, end=run.end, land_records=records)]
        group = unions.membership(state, actor, formal=bool(kind))
        if group is None:
            return [wire.status(kind)]
        records = self._land_records(state, group['members']) if kind else ()
        return [wire.status(kind, group['members'], group['members'], phase=2, land_records=records)]

    @staticmethod
    def _land_records(state, members):
        records = []
        for actor in members:
            rid = unions.owned_land(state, actor)
            if rid is None:
                raise PurchaseError(f'正式共建成员{actor}缺少土地')
            grand, sub, tid = auction.catalog.local_lands()[rid]
            land = auction.catalog.lands()[tid]
            records.append((rid, actor, grand, sub, 0, int(land['iDistrictID']),
                            int(land['szLandName']), tid))
        return tuple(records)

    def _open(self, team, store, state, kind):
        peer = self.registry._peer(team.lease, owner=True)
        room = self.registry.rooms.get(peer.team_id)
        if room is None:
            return failure(wire.CREATE, kind, team.actor, 0, NOT_IN_TEAM)
        if room.leader != team.actor:
            return failure(wire.CREATE, kind, team.actor, 0, NOT_LEADER)
        if len(room.members) < 2:
            return failure(wire.CREATE, kind, team.actor, 0, TOO_FEW)
        if len(room.members) > 5:
            return failure(wire.CREATE, kind, team.actor, 0, unions.DISTRICT_FULL)
        members = (team.lease, *(member for member in room.members if member is not team.lease))
        actors = tuple(member.actor for member in members)
        if any((online := self.registry.social_peer(member.actor)) is None
                or online.lease is not member or online.social_store.path.parent != store.path.parent for member in members):
            return failure(wire.CREATE, kind, team.actor, 0, ABSENT)
        run = self._run(team.actor)
        if run is not None:
            if run.kind != kind:
                return failure(wire.CREATE, kind, team.actor, 0, FORBIDDEN)
            return [wire.created(run.kind, run.actors, run.accepted, end=run.end,
                                 land_records=self._land_records(state, run.actors) if run.kind else ())]
        if any(self._run(actor) is not None for actor in actors):
            return failure(wire.CREATE, kind, team.actor, 0, FORBIDDEN)
        group = unions.membership(state, team.actor, formal=bool(kind))
        if any(unions.membership(state, actor, formal=not bool(kind)) is not None for actor in actors):
            return failure(wire.CREATE, kind, team.actor, 0, unions.DIFFERENT_UNION)
        previous = tuple(group['members']) if group else ()
        if set(previous) - set(actors):
            return failure(wire.CREATE, kind, team.actor, 0, ABSENT)
        if any((other := unions.membership(state, actor, formal=bool(kind))) is not None and other is not group for actor in actors):
            return failure(wire.CREATE, kind, team.actor, 0, unions.DIFFERENT_UNION)
        if set(previous) == set(actors):
            return failure(wire.CREATE, kind, team.actor, 0, NO_CHANGE)
        previous_district = tuple(group['district']) if group and group.get('district') is not None else None
        previous_begin = group.get('begin') if group else None
        district = None
        begin = None
        if kind == 0:
            error = self._eligible(state, actors)
            if error:
                return failure(wire.CREATE, kind, team.actor, 0, error)
            bids = [(int(key), entry) for key, entry in state['lots'].items() if entry[0] in actors]
            if bids and previous_district is None:
                if len({entry[2] for _, entry in bids}) != 1:
                    return failure(wire.CREATE, kind, team.actor, 0, FORBIDDEN)
                district = unions.district(bids[0][0])
                begin = min(entry[2] for _, entry in bids)
        else:
            owned = [unions.owned_land(state, actor) for actor in actors]
            if None in owned:
                return failure(wire.CREATE, kind, team.actor, 0, auction.NO_LAND)
            districts = {unions.district(land) for land in owned}
            if len(districts) != 1:
                return failure(wire.CREATE, kind, team.actor, 0, unions.DIFFERENT_DISTRICT)
            if not unions.connected(owned):
                return failure(wire.CREATE, kind, team.actor, 0, FORBIDDEN)
            district, = districts
        end = int(store.wall_clock()) + CONFIRM_SECONDS
        run = Pending(members, room.team_id, previous, end, self.registry.clock() + CONFIRM_SECONDS,
                      kind=kind, previous_district=previous_district, previous_begin=previous_begin,
                      district=district, begin=begin)
        packets = [wire.invited(kind, team.actor, actors, (), end)]
        batches = self._batches(team.actor, actors, packets)
        self.pending[team.actor] = run
        self._deliver(batches)
        return [wire.created(kind, actors, end=end, land_records=self._land_records(state, actors) if kind else ())]

    def _confirm(self, team, store, state, kind, agree):
        run = self._run(team.actor)
        if run is None and agree:
            group = unions.membership(state, team.actor, formal=bool(kind))
            if group is not None:
                return [wire.confirmed(kind, team.actor, 0, group['members'], group['members'])]
        if run is None or run.kind != kind or team.lease not in run.members:
            return failure(wire.CONFIRM, kind, team.actor, agree, NOT_MEMBER)
        if any((peer := self.registry.social_peer(member.actor)) is None
                or peer.lease is not member or peer.social_store.path.parent != store.path.parent for member in run.members):
            return failure(wire.CONFIRM, kind, team.actor, agree, ABSENT)
        accepted = run.accepted | {team.actor} if agree else run.accepted
        notice = wire.confirmed(kind, team.actor, 0 if agree else 1, run.actors, accepted)
        packets = [notice]
        completes = bool(agree) and len(accepted) == len(run.members)
        if completes:
            current = unions.membership(state, run.actors[0], formal=bool(kind))
            if (tuple(current['members']) if current else ()) != run.previous:
                return failure(wire.CONFIRM, kind, team.actor, agree, FORBIDDEN)
            if any((group := unions.membership(state, actor, formal=bool(kind))) is not None and group is not current
                   or unions.membership(state, actor, formal=not bool(kind)) is not None for actor in run.actors):
                return failure(wire.CONFIRM, kind, team.actor, agree, unions.DIFFERENT_UNION)
            if run.kind == 0:
                error = self._eligible(state, run.actors)
                if error:
                    return failure(wire.CONFIRM, kind, team.actor, agree, error)
                if run.previous_district is None and run.district is None:
                    bids = [(int(key), entry) for key, entry in state['lots'].items() if entry[0] in run.actors]
                    if bids:
                        if len({entry[2] for _, entry in bids}) != 1:
                            return failure(wire.CONFIRM, kind, team.actor, agree, FORBIDDEN)
                        run.district = unions.district(bids[0][0])
                        run.begin = min(entry[2] for _, entry in bids)
            else:
                lands = [unions.owned_land(state, actor) for actor in run.actors]
                if None in lands or {unions.district(land) for land in lands} != {run.district} or not unions.connected(lands):
                    return failure(wire.CONFIRM, 1, team.actor, agree, FORBIDDEN)
            packets.append(wire.change_event(run.kind, 0))
        elif not agree:
            current = unions.membership(state, run.actors[0], formal=bool(kind))
            members = current['members'] if current else ()
            packets.append(wire.status(kind, members, members, phase=2 if members else 0, notice=True))
        batches = self._batches(team.actor, run.actors, packets)
        if completes:
            proposed = deepcopy(state)
            rows = proposed['formal_unions' if kind else 'pre_unions']
            if run.previous:
                rows.remove(current)
            group_row = dict(members=list(run.actors), created=int(store.wall_clock()))
            if run.kind:
                rows.append(group_row)
            else:
                district = run.district if run.district is not None else run.previous_district
                if district is not None:
                    group_row['district'] = list(district)
                    begin = run.begin if run.begin is not None else run.previous_begin
                    if begin is not None:
                        group_row['begin'] = begin
                rows.append(group_row)
            from native_purchase_store import _replace_purchase_bytes
            _replace_purchase_bytes(store.path.parent / auction.WORLD_FILE, auction.encode_world(proposed))
        if completes or not agree:
            del self.pending[run.actors[0]]
        else:
            run.accepted = accepted
        self._deliver(batches)
        return packets

    def _quit(self, team, store, state, kind):
        group = unions.membership(state, team.actor, formal=bool(kind))
        if group is None:
            return [wire.quitted(kind, NOT_MEMBER)]
        run = self._run(team.actor)
        proposed = deepcopy(state)
        remaining = unions.detach(proposed, team.actor, formal=bool(kind))
        packets = [wire.left(kind, (team.actor,), remaining),
                   wire.status(kind, remaining, remaining, phase=2 if remaining else 0, notice=True)]
        batches = self._batches(team.actor, group['members'], packets)
        from housing_villa_union_mail import stage
        stage(proposed, group['members'], team.actor, team.c.team_member()['name'],
              int(store.wall_clock()), dissolved=not remaining, kind=kind)
        from native_purchase_store import _replace_purchase_bytes
        _replace_purchase_bytes(store.path.parent / auction.WORLD_FILE, auction.encode_world(proposed))
        if run is not None:
            self._cancel(run)
        self._deliver(batches)
        return [wire.quitted(kind), *packets]


def failure(mid, kind, actor, agree, error):
    if mid == wire.CREATE:
        return [wire.created(kind, error=error)]
    if mid == wire.CONFIRM:
        return [wire.confirmed(kind, actor, 0 if agree else 1, error=error)]
    if mid == wire.QUIT:
        return [wire.quitted(kind, error)]
    return [wire.status(kind, error=error)]


def handle(housing, mid, packet):
    try:
        payload = body(mid, housing.store.actor, packet)
        if mid == wire.CONFIRM:
            agree, kind = struct.unpack('>BB', payload)
            if agree not in (0, 1):
                return []
        else:
            kind, = struct.unpack('>B', payload)
            agree = 0
        if kind not in (0, 1):
            return []
    except (ValueError, struct.error):
        return []
    team = housing.team_provider()
    if type(team) is RaidTeam:
        return team.registry.villa_unions.handle(team, housing.store, mid, kind, agree)
    if mid == wire.QUERY:
        state = auction.world_state(housing.store)
        group = unions.membership(state, housing.store.actor, formal=bool(kind))
        if group is None:
            return [wire.status(kind)]
        records = VillaUnions._land_records(state, group['members']) if kind else ()
        return [wire.status(kind, group['members'], group['members'], phase=2, land_records=records)]
    return failure(mid, kind, housing.store.actor, agree, NOT_IN_TEAM)
