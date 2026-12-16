"""Online item-call invitations bound to real role connections and scenes."""

from dataclasses import dataclass, field
from uuid import uuid4

import native_rally_protocol as wire
from native_raid_team import MAX_OUTBOX, PeerLease

EXCEED_MAX = -153801
ACTOR_CALLING = -153802
NOT_SAME_FAMILY = -153804
NOT_SAME_ALLIANCE = -153803
NOT_EXIST = -153805
FINISHED = -153806
DEAD = -153807
IN_PLANE = -153808
NOT_SAME_INSTANCE = -153811


class RallyRejected(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


@dataclass
class _Call:
    issuer: PeerLease
    issuer_membership: tuple
    scene: str
    instance: int
    target: dict
    expires: float
    maximum: int
    invited: dict
    pending: dict = field(default_factory=dict)
    accepted: set = field(default_factory=set)


class RallyInvites:
    def __init__(self, registry):
        self.registry = registry
        self.calls = {}

    def _end(self, key, call):
        del self.calls[key]
        peer = self.registry.peers.get(call.issuer.token)
        if peer is not None and peer.connection.fileno() >= 0 and len(peer.outbox) < MAX_OUTBOX:
            peer.outbox.append(wire.invitation_count(*key, len(call.accepted), True))

    def expire(self):
        with self.registry.lock:
            now = self.registry.clock()
            for key, call in tuple(self.calls.items()):
                if now >= call.expires and not call.pending:
                    self._end(key, call)

    def departed(self, lease):
        with self.registry.lock:
            for key, call in tuple(self.calls.items()):
                if call.issuer is lease:
                    self._end(key, call)
                else:
                    call.pending.pop(lease, None)
            self.expire()

    def start(self, lease, call_type, group, members, destination, *,
              duration, maximum, subtype, subtype_data, reject_in_battle, commit):
        with self.registry.lock:
            self.expire()
            source = self.registry._peer(lease, owner=True)
            item = wire.ITEMS_BY_TYPE[call_type]
            key = call_type, group, item
            if not source.ready or source.member['map_id'] != destination['map_id']:
                raise RallyRejected(NOT_EXIST, '请等待当前地图加载完成。')
            if key in self.calls or any(call.issuer is lease for call in self.calls.values()):
                raise RallyRejected(ACTOR_CALLING, '你的帮派或联盟已有召集令生效。')
            packet = wire.invitation(call_type, group, item, lease.actor, source.member['name'],
                                     destination['map_id'], sub_type=subtype, sub_data=subtype_data,
                                     reject_reply_in_battle=reject_in_battle)
            recipients = [peer for peer in self.registry.peers.values()
                          if peer.lease is not lease and peer.lease.actor in members
                          and peer.member['instance'] in (0, source.member['instance'])
                          and peer.ready and peer.connection.fileno() >= 0]
            if not recipients or any(len(peer.outbox) >= MAX_OUTBOX for peer in recipients):
                raise RallyRejected(NOT_EXIST, '当前没有可接收召集的在线成员。')
            bindings = {peer.lease: members[peer.lease.actor] for peer in recipients}
            commit()
            call = _Call(lease, members[lease.actor], source.scene, source.member['instance'],
                         dict(destination), self.registry.clock() + duration, maximum, bindings)
            self.calls[key] = call
            for peer in recipients:
                peer.outbox.append(packet)

    def accept(self, lease, request, members, transfer):
        with self.registry.lock:
            peer = self.registry._peer(lease, owner=True)
            key = request['call_type'], request['group'], request['item']
            call = self.calls.get(key)
            if call is None or self.registry.clock() >= call.expires:
                self.expire()
                raise RallyRejected(FINISHED, '传送请求超时。')
            if (lease not in call.invited or members.get(lease.actor) != call.invited[lease]
                    or members.get(call.issuer.actor) != call.issuer_membership
                    or (request['caller'], request['map_id']) != (call.issuer.actor, call.target['map_id'])):
                code = NOT_SAME_FAMILY if request['call_type'] == wire.GUILD else NOT_SAME_ALLIANCE
                raise RallyRejected(code, '召集邀请与当前角色或成员关系不符。')
            result = wire.transport_result(0, *key)
            if lease.actor in call.accepted or lease in call.pending:
                return [result]
            if len(call.accepted) + len(call.pending) >= call.maximum:
                raise RallyRejected(EXCEED_MAX, '达到最大召集个数。')
            if not peer.ready:
                raise RallyRejected(ACTOR_CALLING, '请等待当前地图加载完成。')
            if peer.member['hp'] <= 0:
                raise RallyRejected(DEAD, '死亡状态不可传送。')
            source = self.registry.peers.get(call.issuer.token)
            if (source is None or source.connection.fileno() < 0 or not source.ready or source.member['hp'] <= 0
                    or (source.scene, source.member['instance'], source.member['map_id'])
                    != (call.scene, call.instance, call.target['map_id'])):
                raise RallyRejected(NOT_EXIST, '发起召集的角色已离开原场景。')
            token = uuid4().hex + uuid4().hex
            packets = transfer(dict(call.target), call.instance, token)
            if not packets:
                raise RallyRejected(NOT_SAME_INSTANCE, '无法进入召集目标场景。')
            call.pending[lease] = token
            return [result, *packets]

    def settle(self, lease, travel_history):
        with self.registry.lock:
            self.registry._peer(lease, owner=True)
            for key, call in self.calls.items():
                token = call.pending.get(lease)
                if token not in travel_history:
                    continue
                del call.pending[lease]
                if travel_history[token] == 'complete':
                    call.accepted.add(lease.actor)
                    source = self.registry.peers.get(call.issuer.token)
                    if (self.registry.clock() < call.expires and source is not None
                            and source.connection.fileno() >= 0 and len(source.outbox) < MAX_OUTBOX):
                        source.outbox.append(wire.invitation_count(*key, len(call.accepted), False))
                break
            self.expire()
