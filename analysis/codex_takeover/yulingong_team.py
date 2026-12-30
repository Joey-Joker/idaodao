"""本地羽林宫20秒队伍确认；只管理进程内队列，不准入、不扣费、不提交。

queue = Confirmations(registry)，由宿主持有；不向共享 Registry 塞属性。
start(leader_lease, request_id, raw, difficulties, *, nonce) -> 独立状态字典。
answer(lease, token, accepted, *, nonce) / status(lease, token, *, nonce) -> 状态。
ready(leader_lease, token, *, nonce) -> ReadyTicket；expire() -> 新取消的状态元组。

实际成员来自 Registry 的 room.members，沿用其 PeerLease 对象身份、nonce、
revision、owner线程及ready/connection状态；不创建或修改队伍/玩家/出站包。
仅队长可发起，1..5名真实成员，全员含队长都须明确回答。difficulties 由宿主
从各成员当前真实羽林宫资格生成，键为实际 lease.token，值为难度ordinal1..11；
不是客户端传入的资格或角色等级。最大值减最小值不得超过2。
raw 是宿主已解析准入请求的原始bytes，本模块不猜测任何原生opcode或字节布局。

同会话同request_id重试不延长deadline；更换raw或难度表复用编号拒绝。
同回答无副作用；同意可在截止前改为拒绝以撤回，拒绝不能改回同意。
revision/成员lease/nonce/连接/ready变化、任何拒绝或now>=deadline均取消。
等待及ready都受原20秒截止约束；结果至deadline+60秒保留，之后编号不再防重。
总记录数默认最多128，满时拒绝新请求，不驱逐正在确认的队伍。每个接口都会清理，
宿主空闲poll可额外调用expire；没有后台线程或永久回执承诺。

与PartyVisits一样只用registry.lock串行化队伍快照和队列，不在锁内做业务回调、
文件I/O或申请Store锁。ReadyTicket是当前一致性快照，不是入场/资源提交回执；
主线程仍须沿既有owner/锁顺序，在多Store原子准入时复核lease/nonce/revision、
20秒截止和各人的真实资格，并负责通知、持久幂等、失败恢复及共享战斗。
"""
from dataclasses import dataclass, field
import re
import uuid

from native_raid_team import TeamRejected


CONFIRM_SECONDS = 20
RESULT_SECONDS = 60
MAX_CONFIRMATIONS = 128
MAX_REQUEST_BYTES = 4096


@dataclass(frozen=True)
class ReadyTicket:
    token: str
    request_id: str
    team_id: int
    revision: int
    leader: int
    leases: tuple
    nonces: tuple
    difficulties: tuple
    raw: bytes
    deadline: float


@dataclass
class _Confirmation:
    token: str
    request_key: tuple
    raw: bytes
    team_id: int
    revision: int
    leader: int
    leases: tuple
    nonces: tuple
    difficulties: tuple
    deadline: float
    answers: dict = field(default_factory=dict)
    phase: str = 'waiting'
    reason: str = ''


class Confirmations:
    def __init__(self, registry, *, capacity=MAX_CONFIRMATIONS):
        if type(capacity) is not int or capacity < 1:
            raise ValueError('羽林宫确认队列容量必须为正整数')
        self.registry = registry
        self.capacity = capacity
        self._records = {}
        self._requests = {}

    def _caller(self, lease, nonce):
        peer = self.registry._peer(lease, owner=True)
        if type(nonce) is not str or not nonce or peer.nonce != nonce:
            raise TeamRejected('羽林宫确认的实际角色会话已改变')
        return peer

    def _view(self, record):
        return dict(token=record.token, request_id=record.request_key[2],
            team_id=record.team_id, revision=record.revision, leader=record.leader,
            members=tuple(lease.actor for lease in record.leases),
            difficulties={lease.actor: level for lease, level in zip(record.leases, record.difficulties)},
            answers=dict(record.answers), deadline=record.deadline,
            phase=record.phase, reason=record.reason,
            local_rules=True, policy='local-yulingong-team-v1')

    def _roster_issue(self, record):
        room = self.registry.rooms.get(record.team_id)
        if (room is None or room.revision != record.revision or room.leader != record.leader
                or len(room.members) != len(record.leases)
                or any(current is not captured for current, captured in zip(room.members, record.leases))):
            return 'roster_changed'
        for lease, nonce in zip(record.leases, record.nonces):
            peer = self.registry.peers.get(lease.token)
            if (peer is None or peer.lease is not lease or peer.nonce != nonce
                    or peer.team_id != record.team_id or peer.departing
                    or peer.connection.fileno() < 0):
                return 'session_changed'
            if not peer.ready:
                return 'not_ready'
        return ''

    def _expire(self, now):
        cancelled = []
        for token, record in tuple(self._records.items()):
            if record.phase in ('waiting', 'ready'):
                reason = 'timeout' if now >= record.deadline else self._roster_issue(record)
                if reason:
                    record.phase, record.reason = 'cancelled', reason
                    cancelled.append(self._view(record))
            if now >= record.deadline + RESULT_SECONDS:
                del self._records[token]
                del self._requests[record.request_key]
        return tuple(cancelled)

    def _record(self, lease, token):
        if type(token) is not str:
            raise TeamRejected('羽林宫确认编号错误')
        record = self._records.get(token)
        if record is None or not any(member is lease for member in record.leases):
            raise TeamRejected('羽林宫确认已失效或不属于当前连接')
        return record

    def start(self, leader_lease, request_id, raw, difficulties, *, nonce):
        if type(request_id) is not str or re.fullmatch('[0-9a-f]{32}', request_id) is None:
            raise ValueError('羽林宫确认request_id须为32位小写十六进制字符串')
        if type(raw) is not bytes or not 1 <= len(raw) <= MAX_REQUEST_BYTES:
            raise ValueError('羽林宫确认必须携带有界的实际原始请求')
        with self.registry.lock:
            now = self.registry.clock()
            self._expire(now)
            self._caller(leader_lease, nonce)
            room = self.registry._room(leader_lease, leader=True)
            if not 1 <= len(room.members) <= 5:
                raise TeamRejected('本地羽林宫队伍最多5名真实成员')
            leases = room.members
            if type(difficulties) is not dict or difficulties.keys() != {lease.token for lease in leases}:
                raise ValueError('羽林宫难度表必须对应全部当前真实成员lease')
            levels = tuple(difficulties[lease.token] for lease in leases)
            if any(type(level) is not int or not 1 <= level <= 11 for level in levels):
                raise ValueError('羽林宫成员难度必须为1..11整数，不是角色等级')
            if max(levels) - min(levels) > 2:
                raise TeamRejected('羽林宫各成员难度差不能超过2')
            key = leader_lease.token, nonce, request_id
            if key in self._requests:
                record = self._records[self._requests[key]]
                if record.raw != raw or record.difficulties != levels:
                    raise TeamRejected('羽林宫同确认请求编号不能更换内容或成员难度')
                return self._view(record)
            record = _Confirmation(uuid.uuid4().hex, key, raw, room.team_id, room.revision,
                room.leader, leases, tuple(self.registry._peer(lease).nonce for lease in leases),
                levels, now + CONFIRM_SECONDS)
            issue = self._roster_issue(record)
            if issue:
                raise TeamRejected('羽林宫实际队伍尚不可确认: ' + issue)
            member_tokens = {lease.token for lease in leases}
            if any(existing.phase in ('waiting', 'ready')
                   and any(lease.token in member_tokens for lease in existing.leases)
                   for existing in self._records.values()):
                raise TeamRejected('羽林宫成员已有正在等待的确认')
            if len(self._records) >= self.capacity:
                raise TeamRejected('羽林宫确认队列已满')
            self._records[record.token] = record
            self._requests[key] = record.token
            return self._view(record)

    def answer(self, lease, token, accepted, *, nonce):
        if type(accepted) is not bool:
            raise ValueError('羽林宫确认必须明确同意或拒绝')
        with self.registry.lock:
            self._expire(self.registry.clock())
            self._caller(lease, nonce)
            record = self._record(lease, token)
            previous = record.answers.get(lease.actor)
            if previous is accepted:
                return self._view(record)
            if record.phase not in ('waiting', 'ready'):
                raise TeamRejected('羽林宫确认已取消，不能改变回答')
            if previous is False:
                raise TeamRejected('羽林宫拒绝后不能改为同意')
            record.answers[lease.actor] = accepted
            if not accepted:
                record.phase, record.reason = 'cancelled', 'rejected'
            elif len(record.answers) == len(record.leases):
                record.phase = 'ready'
            return self._view(record)

    def status(self, lease, token, *, nonce):
        with self.registry.lock:
            self._expire(self.registry.clock())
            self._caller(lease, nonce)
            return self._view(self._record(lease, token))

    def ready(self, leader_lease, token, *, nonce):
        with self.registry.lock:
            self._expire(self.registry.clock())
            self._caller(leader_lease, nonce)
            record = self._record(leader_lease, token)
            if record.leader != leader_lease.actor or record.phase != 'ready':
                raise TeamRejected('羽林宫仅原队长可取得全员同意的当前快照')
            return ReadyTicket(record.token, record.request_key[2], record.team_id, record.revision,
                record.leader, record.leases, record.nonces, record.difficulties, record.raw, record.deadline)

    def expire(self):
        with self.registry.lock:
            return self._expire(self.registry.clock())
