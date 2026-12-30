"""原好友申请、答复和角色好友存档。"""

from dataclasses import dataclass, replace
import struct

from native_purchase_store import FamilySavePending, PurchaseError, commit_family_saves, purchase_save_guard
from native_raid_team import MAX_OUTBOX, PeerLease, TeamRejected
from role_appearance_store import store_path
from skill_protocol import request_body, response


INVITE = 0x11FB
INVITE_RESULT = 0x11F9
INVITED = 0x12A3
ANSWER = 0x1205
ANSWER_RESULT = 0x1203
LIST_UPDATE = 0x12EF
REQUESTS = (INVITE, ANSWER)
FRIEND_LIMIT = 400
INVITE_TTL = 120  # 2883BAF 读取的邀请提示有效期。
REJECTED = -120008


def _cstring(name):
    data = name.encode('utf-8') + b'\0'
    return struct.pack('>I', len(data)) + data


def invite_result(target, error=0):
    return response(INVITE_RESULT, struct.pack('>iiQ', error, 1, target))


def invited(actor, name):
    return response(INVITED, struct.pack('>Q', actor) + _cstring(name) + bytes(4))


def answer_result(inviter, error=0):
    return response(ANSWER_RESULT, struct.pack('>iiQ', error, 0, inviter))


def list_update(rows, *, changed=False):
    # 类型 2 的操作 0 在 2654D76 插入，操作 2 在 26547EB 更新好友度。
    body = bytearray(struct.pack('>4i', len(rows), 2 if changed else 0, 2, 0))
    for actor, name, score, online in rows:
        body += struct.pack('>Q', actor) + _cstring(name) + bytes(25)
        body += _cstring('') + struct.pack('>4i', 0, score, 0, 0) + _cstring('') + struct.pack('>ii', online, 0)
    return response(LIST_UPDATE, body)


@dataclass(frozen=True)
class Invitation:
    sender: PeerLease
    recipient: PeerLease
    expires: float


class PersonalFriends:
    def __init__(self, registry):
        self.registry = registry
        self.pending = {}
        self.published = {}

    def expire(self):
        now = self.registry.clock()
        for pair, invite in tuple(self.pending.items()):
            if now >= invite.expires:
                del self.pending[pair]

    def depart(self, lease):
        self.published.pop(lease, None)
        for pair, invite in tuple(self.pending.items()):
            if lease in (invite.sender, invite.recipient):
                del self.pending[pair]

    def sync(self, lease, roles, *, initial=False):
        with self.registry.lock:
            peer = self.registry._peer(lease, owner=True)
            scores = peer.social_store.state.social['personal_friends']
            old = self.published.setdefault(lease, {})
            if initial:
                old.clear()
            if not scores:
                return []
            added, changed = [], []
            for role in roles:
                actor = role['actor_id']
                key = f'{actor:016x}'
                if key not in scores:
                    continue
                status = scores[key], self.registry.social_peer(actor) is not None
                if old.get(key) != status:
                    rows = changed if key in old else added
                    rows.append((actor, role['name'], *status))
                    old[key] = status
            packets = [list_update(added)] if added else []
            if changed:
                packets.append(list_update(changed, changed=True))
            return packets

    def handle(self, team, mid, inner):
        try:
            value, actor = struct.unpack('>iQ', request_body(mid, inner))
        except (ValueError, struct.error):
            return []
        if int.from_bytes(inner[16:24], 'big') != team.actor:
            return []
        if (mid == INVITE and value != 1) or (mid == ANSWER and value not in (0, -1)):
            return []
        team._publish()
        with self.registry.lock:
            self.expire()
            owner = self.registry.social_peer(team.actor)
            other = self.registry.social_peer(actor)
            if owner is None or owner.lease is not team.lease:
                return []
            if mid == INVITE:
                return self._invite(owner, other, actor)
            return self._answer(team, owner, other, actor, value)

    def _invite(self, sender, recipient, target):
        if recipient is None or sender is recipient:
            return [invite_result(target, REJECTED)]
        pair = sender.lease, recipient.lease
        if pair in self.pending:
            return [invite_result(target)]
        if not self._available(sender, recipient):
            return [invite_result(target, REJECTED)]
        if sum(invite.recipient is recipient.lease for invite in self.pending.values()) >= FRIEND_LIMIT:
            return [invite_result(target, REJECTED)]
        try:
            notice = invited(sender.lease.actor, sender.member['name'])
            self.registry._deliver([(recipient.lease, [notice])])
        except TeamRejected:
            return [invite_result(target, REJECTED)]
        self.pending[pair] = Invitation(*pair, self.registry.clock() + INVITE_TTL)
        return [invite_result(target)]

    def _answer(self, team, recipient, sender, inviter, result):
        if sender is None:
            return [answer_result(inviter, REJECTED)] if result == 0 else []
        pair = sender.lease, recipient.lease
        if pair not in self.pending:
            return []
        if result == -1:
            del self.pending[pair]
            return []
        if len(sender.outbox) >= MAX_OUTBOX:
            return [answer_result(inviter, REJECTED)]
        with purchase_save_guard:
            if not self._available(sender, recipient):
                del self.pending[pair]
                return [answer_result(inviter, REJECTED)]
            try:
                scores = self._commit(sender.social_store, recipient.social_store)
            except (OSError, PurchaseError) as error:
                team.emit('personal_friend_save_failed', actor=team.actor, reason=str(error))
                return [answer_result(inviter, REJECTED)]
        del self.pending[pair]
        self.pending.pop((recipient.lease, sender.lease), None)
        if sender.connection.fileno() >= 0:
            update = list_update([(recipient.lease.actor, recipient.member['name'], scores[0], True)])
            self.registry._deliver([(sender.lease, [update])])
            self.published.setdefault(sender.lease, {})[f'{recipient.lease.actor:016x}'] = scores[0], True
        online = sender.connection.fileno() >= 0
        self.published.setdefault(recipient.lease, {})[f'{inviter:016x}'] = scores[1], online
        return [list_update([(inviter, sender.member['name'], scores[1], online)]), answer_result(inviter)]

    @staticmethod
    def _available(sender, recipient):
        first = sender.social_store.state.social['personal_friends']
        second = recipient.social_store.state.social['personal_friends']
        first_has = f'{recipient.lease.actor:016x}' in first
        second_has = f'{sender.lease.actor:016x}' in second
        return (not (first_has and second_has) and (first_has or len(first) < FRIEND_LIMIT)
                and (second_has or len(second) < FRIEND_LIMIT))

    @staticmethod
    def _commit(first, second):
        root = first.path.resolve().parent
        changes, scores = [], []
        for store, other in ((first, second), (second, first)):
            if store.path.resolve() != store_path(root, store.actor):
                raise PurchaseError('好友双方须使用同一组角色存档')
            friends = dict(store.state.social['personal_friends'])
            scores.append(friends.setdefault(f'{other.actor:016x}', 0))
            changes.append((store, replace(store.state, social=dict(store.state.social, personal_friends=friends))))
        try:
            commit_family_saves(root, changes)
        except FamilySavePending:
            if any(store.state.social['personal_friends'] != state.social['personal_friends']
                   for store, state in changes):
                raise
        return scores
