"""金兰谱创建邀请、三方确认及同一份关系写盘。"""

from dataclasses import dataclass, field, replace
from itertools import combinations
import struct
from uuid import uuid4

import native_jinlan_protocol as wire
from native_purchase_store import FamilySavePending, PurchaseError, commit_family_saves, purchase_save_guard
from native_raid_team import INVITE_TTL, MAX_OUTBOX, PeerLease, TeamRejected
from role_appearance_store import store_path
from skill_protocol import request_body


MIN_LEVEL = 20
MIN_FRIENDLINESS = 1000
TARGET_NOT_FOUND = -167005
EXPIRED = -167009
INVITER_OFFLINE = -167010
NOT_MUTUAL_FRIENDS = -167022
INVALID_FRIENDS = -167024
LOW_FRIENDLINESS = -167025
CREATING = -167026
GROUPS_FULL = -167029
NOT_INVITED = -167031
ALREADY_ACCEPTED = -167032
LEVEL_TOO_LOW = -167038
RETRY = -120008
REQUESTS = (wire.QUERY_FRIENDS, wire.CREATE, wire.ANSWER)


@dataclass
class Creation:
    members: tuple[PeerLease, PeerLease, PeerLease]
    raw: bytes
    icon: int
    name: str
    expires: float
    accepted: set[PeerLease] = field(default_factory=set)

    def result(self, *, error=0):
        return wire.create_result(*(lease.actor for lease in self.members), self.icon, self.name, error=error)


class JinlanCreations:
    def __init__(self, registry):
        self.registry = registry
        self.pending = {}
        self.completed = {}

    def _online(self, actor):
        return self.registry.social_peer(actor)

    def _eligibility(self, peers):
        if any(peer is None for peer in peers):
            return TARGET_NOT_FOUND
        if any(peer.member['level'] < MIN_LEVEL for peer in peers):
            return LEVEL_TOO_LOW
        stores = [peer.social_store for peer in peers]
        if any(len(store.state.social['jinlan']) >= wire.MAX_GROUPS for store in stores):
            return GROUPS_FULL
        for left, right in combinations(stores, 2):
            score_a = left.state.social['personal_friends'].get(f'{right.actor:016x}')
            score_b = right.state.social['personal_friends'].get(f'{left.actor:016x}')
            if score_a is None or score_b is None:
                return NOT_MUTUAL_FRIENDS
            if min(score_a, score_b) < MIN_FRIENDLINESS:
                return LOW_FRIENDLINESS
        return 0

    def _notify_end(self, run, error):
        leader = self._online(run.members[0].actor)
        if leader is not None and leader.lease is run.members[0] and len(leader.outbox) < MAX_OUTBOX:
            self.registry._deliver([(leader.lease, [run.result(error=error)])])

    def expire(self):
        now = self.registry.clock()
        for actor, run in tuple(self.pending.items()):
            if now >= run.expires:
                del self.pending[actor]
                self._notify_end(run, EXPIRED)

    def depart(self, lease):
        self.completed.pop(lease, None)
        for actor, run in tuple(self.pending.items()):
            if lease in run.members:
                del self.pending[actor]
                if run.members[0] is not lease:
                    self._notify_end(run, TARGET_NOT_FOUND)

    def handle(self, team, mid, inner):
        try:
            body = request_body(mid, inner)
            if mid == wire.QUERY_FRIENDS:
                args = wire.decode_query(body)
            elif mid == wire.CREATE:
                args = wire.decode_create(body)
            else:
                args = struct.unpack('>QB', body)
                if args[1] > 1:
                    return []
        except (ValueError, struct.error):
            return []
        if int.from_bytes(inner[16:24], 'big') != team.actor:
            return []
        team._publish()
        with self.registry.lock:
            self.expire()
            if mid == wire.QUERY_FRIENDS:
                return self._query(team.lease, *args)
            if mid == wire.CREATE:
                return self._open(team.lease, inner, *args)
            return self._answer(team, *args)

    def _query(self, lease, target, candidates):
        peers = [self._online(lease.actor)]
        if target:
            if target == lease.actor:
                return [wire.query_result(target, (), error=INVALID_FRIENDS)]
            peers.append(self._online(target))
        error = self._eligibility(peers)
        if error:
            return [wire.query_result(target, (), error=error)]
        matched = tuple(actor for actor in dict.fromkeys(candidates)
                        if actor not in (lease.actor, target) and not self._eligibility([*peers, self._online(actor)]))
        return [wire.query_result(target, matched)]

    def _open(self, lease, inner, first, second, icon, name):
        actor = lease.actor
        previous = self.completed.get(lease)
        if previous is not None and previous.raw == inner:
            return [previous.result()]
        run = self.pending.get(actor)
        if run is not None and run.raw == inner:
            return []
        if len({actor, first, second}) != 3:
            return [wire.create_result(actor, first, second, icon, name, error=INVALID_FRIENDS)]
        peers = tuple(self._online(member) for member in (actor, first, second))
        error = CREATING if run is not None else self._eligibility(peers)
        if error:
            return [wire.create_result(actor, first, second, icon, name, error=error)]
        packet = wire.invited(actor, first, second, icon, name)
        members = tuple(peer.lease for peer in peers)
        try:
            self.registry._deliver([(member, [packet]) for member in members[1:]])
        except TeamRejected:
            return [wire.create_result(actor, first, second, icon, name, error=RETRY)]
        self.pending[actor] = Creation(members, inner, icon, name, self.registry.clock() + INVITE_TTL, {lease})
        return []

    def _answer(self, team, inviter, accepted):
        lease = team.lease
        run = self.pending.get(inviter)
        if run is None or lease not in run.members[1:]:
            return [wire.answer_result(inviter, accepted, error=NOT_INVITED)]
        peers = tuple(self._online(member.actor) for member in run.members)
        if peers[0] is None or peers[0].lease is not run.members[0]:
            del self.pending[inviter]
            return [wire.answer_result(inviter, accepted, error=INVITER_OFFLINE)]
        if any(peer is None or peer.lease is not member for peer,member in zip(peers, run.members, strict=True)):
            del self.pending[inviter]
            self._notify_end(run, TARGET_NOT_FOUND)
            return [wire.answer_result(inviter, accepted, error=TARGET_NOT_FOUND)]
        if lease in run.accepted:
            return [wire.answer_result(inviter, accepted, error=0 if accepted else ALREADY_ACCEPTED)]
        notice = wire.answered(inviter, run.name, lease.actor, accepted)
        completes = bool(accepted) and len(run.accepted) == len(run.members) - 1
        if any(len(peer.outbox) > MAX_OUTBOX - (3 if completes else 1) for peer in peers if peer.lease is not lease):
            return [wire.answer_result(inviter, accepted, error=RETRY)]
        result = wire.answer_result(inviter, accepted)
        if not completes:
            self.registry._deliver([(peer.lease, [notice]) for peer in peers if peer.lease is not lease])
            if accepted:
                run.accepted.add(lease)
            else:
                del self.pending[inviter]
            return [result]

        with purchase_save_guard:
            error = self._eligibility(peers)
            if error:
                del self.pending[inviter]
                self._notify_end(run, error)
                return [wire.answer_result(inviter, accepted, error=error)]
            gid = uuid4().hex[:16]
            group = dict(name=run.name, icon=run.icon, level=1, members=[member.actor for member in run.members])
            created = wire.created(gid, group)
            try:
                self._commit(peers, gid, group)
            except (OSError, PurchaseError) as error:
                team.emit('jinlan_creation_save_failed', actor=lease.actor, reason=str(error))
                return [wire.answer_result(inviter, accepted, error=RETRY)]

        del self.pending[inviter]
        self.completed[run.members[0]] = run
        self.registry._deliver([(peer.lease, [notice, run.result(), created] if index == 0 else [notice, created])
                                for index, peer in enumerate(peers) if peer.lease is not lease and peer.connection.fileno() >= 0])
        return [result, created]

    def _commit(self, peers, gid, group):
        stores = [peer.social_store for peer in peers]
        root = stores[0].path.resolve().parent
        changes = []
        for store in stores:
            if store.path.resolve() != store_path(root, store.actor):
                raise PurchaseError('金兰成员须使用同一组角色存档')
            groups = dict(store.state.social['jinlan'])
            groups[gid] = group
            changes.append((store, replace(store.state, social=dict(store.state.social, jinlan=groups))))
        try:
            commit_family_saves(root, changes)
        except FamilySavePending:
            if any(store.state.social['jinlan'].get(gid) != group for store in stores):
                raise
