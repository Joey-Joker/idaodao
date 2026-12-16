"""生产Registry持有的羽林宫多人确认宿主。

各连接只在所属socket线程调用。成员和难度来自实际RaidTeam及存档资格；
ready返回可失效的AdmissionReview，TeamRuns会在共同提交前再次复核。
"""
from dataclasses import dataclass

from native_purchase_store import purchase_save_guard
from native_raid_team import RaidTeam, TeamRejected
from yulingong_catalog import master_node_ids, resources
from yulingong_state import progress
from yulingong_team import Confirmations, MAX_CONFIRMATIONS
import yulingong_protocol as wire


@dataclass(frozen=True)
class MemberVersion:
    lease: object
    nonce: str
    store: object
    persisted_sha256: str
    difficulty: int


@dataclass(frozen=True)
class AdmissionReview:
    ticket: object
    members: tuple


class TeamHost:
    def __init__(self, registry, *, capacity=MAX_CONFIRMATIONS):
        self.registry = registry
        self.confirmations = Confirmations(registry, capacity=capacity)

    def _caller(self, c):
        team = c.team
        if type(team) is not RaidTeam or team.registry is not self.registry or c.role is None:
            raise TeamRejected('羽林宫确认需要当前连接的真实队伍')
        team.own_membership()
        peer = self.registry._peer(team.lease, owner=True)
        if (peer.social_store is not c.active[2].store
                or peer.social_store.actor != team.actor):
            raise TeamRejected('羽林宫确认的实际角色Store绑定已改变')
        return team

    def _roster(self, c, *, leader=False):
        # 调用方持Registry锁；不在此锁内读取Store状态或申请Store锁。
        team = self._caller(c)
        room = self.registry._room(team.lease, leader=leader)
        if not 1 <= len(room.members) <= 5:
            raise TeamRejected('本地羽林宫队伍最多5名真实成员')
        peers = tuple(self.registry._peer(lease) for lease in room.members)
        if any(peer.social_store is None or peer.social_store.actor != peer.lease.actor
               for peer in peers):
            raise TeamRejected('羽林宫成员尚无实际角色Store绑定')
        return (room.team_id, room.revision, room.leader, room.members,
                tuple(peer.nonce for peer in peers), tuple(peer.social_store for peer in peers))

    @staticmethod
    def _versions(roster):
        maximum = max(resources()['route_levels'].values())
        with purchase_save_guard:
            versions = []
            for lease, nonce, store in zip(roster[3], roster[4], roster[5]):
                cleared = set(progress(store.state.travel)['cleared_nodes'])
                completed = max((level for level in range(1, maximum + 1)
                                 if cleared.intersection(master_node_ids(level))), default=0)
                versions.append(MemberVersion(lease, nonce, store, store.persisted_sha256,
                                              min(maximum, completed + 1)))
            return tuple(versions)

    def _same_roster(self, c, expected, *, leader=False):
        current = self._roster(c, leader=leader)
        if (current[:3] != expected[:3] or current[4] != expected[4]
                or any(a is not b for a, b in zip(current[3], expected[3]))
                or len(current[3]) != len(expected[3])
                or any(a is not b for a, b in zip(current[5], expected[5]))):
            raise TeamRejected('羽林宫确认复核期间成员或Store绑定已改变')

    def start(self, c, request_id, raw):
        with self.registry.lock:
            roster = self._roster(c, leader=True)
            team = c.team
        req = wire.decode(raw, wire.CHALLENGE, team.actor)
        if req['double_drop'] not in (0, 1) or req['training'] and req['double_drop']:
            raise ValueError('羽林宫确认的双倍或训练组合错误')
        # 只校验实际目录；节点解锁、体力、周期与场景由最终准入事务复核。
        if str(req['level']) not in resources()['route_levels']:
            raise ValueError('羽林宫确认的路线不存在')
        versions = self._versions(roster)
        with self.registry.lock:
            self._same_roster(c, roster, leader=True)
            if not c.scene_ready:
                raise TeamRejected('请等待队长地图加载完成')
            return self.confirmations.start(team.lease, request_id, raw,
                {item.lease.token: item.difficulty for item in versions}, nonce=c.session_nonce)

    def answer(self, c, token, accepted):
        with self.registry.lock:
            team = self._caller(c)
            if accepted is True and not c.scene_ready:
                raise TeamRejected('请等待本连接地图加载完成再同意')
            return self.confirmations.answer(team.lease, token, accepted, nonce=c.session_nonce)

    def status(self, c, token):
        with self.registry.lock:
            team = self._caller(c)
            return self.confirmations.status(team.lease, token, nonce=c.session_nonce)

    def poll(self, c):
        """各成员取得本连接的确认编号/状态；有界重读，不写Registry出站队列。"""
        with self.registry.lock:
            team = self._caller(c)
            self.confirmations.expire()
            tokens = tuple(record.token for record in self.confirmations._records.values()
                           if any(lease is team.lease for lease in record.leases))
            return tuple(self.confirmations.status(team.lease, token, nonce=c.session_nonce)
                         for token in tokens)

    def ready(self, c, token):
        with self.registry.lock:
            roster = self._roster(c, leader=True)
            ticket = self.confirmations.ready(c.team.lease, token, nonce=c.session_nonce)
        versions = self._versions(roster)
        if tuple(item.difficulty for item in versions) != ticket.difficulties:
            raise TeamRejected('羽林宫成员实际难度资格已改变，请重新确认')
        with self.registry.lock:
            self._same_roster(c, roster, leader=True)
            current = self.confirmations.ready(c.team.lease, token, nonce=c.session_nonce)
            if current != ticket:
                raise TeamRejected('羽林宫确认在复核期间已改变')
            if not c.scene_ready:
                raise TeamRejected('队长场景已不再就绪')
        return AdmissionReview(ticket, versions)

    def revalidate(self, c, review):
        if type(review) is not AdmissionReview:
            raise ValueError('羽林宫准入复核需要宿主AdmissionReview')
        current = self.ready(c, review.ticket.token)
        if (current != review
                or any(a is not b for a, b in zip(current.ticket.leases, review.ticket.leases))
                or any(a.store is not b.store for a, b in zip(current.members, review.members))):
            raise TeamRejected('羽林宫确认或成员存档版本已改变')
        return current

    def command(self, c, command):
        if type(command) is not dict:
            raise ValueError('羽林宫本地队伍命令必须为字典')
        operation = command.get('operation')
        if operation == 'start' and command.keys() == {'operation', 'request_id', 'raw'}:
            return self.start(c, command['request_id'], command['raw'])
        if operation == 'answer' and command.keys() == {'operation', 'token', 'accepted'}:
            return self.answer(c, command['token'], command['accepted'])
        if operation == 'status' and command.keys() == {'operation', 'token'}:
            return self.status(c, command['token'])
        if operation == 'poll' and command.keys() == {'operation'}:
            return self.poll(c)
        raise ValueError('未知或字段不符的羽林宫本地队伍命令')

    def expire(self):
        return self.confirmations.expire()
