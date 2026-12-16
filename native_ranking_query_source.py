"""补充查询的会话数据源；实时雕像与名次复用普通排行榜。

版本枚举 1=RUNTIME、2=SNAPSHOT 已由客户端注册指令确认。历史版本、
快照名次和快照雕像读取同一份持久化结算；没有快照时返回空结果。
"""
import struct

import native_gongli_ranking as ranking
import native_ranking_queries as queries
from native_purchase_store import purchase_save_guard
from native_ranking_snapshots import effigy_instance
from native_role_store import load_roles

REQUESTS = queries.REQUESTS


class RankingQuerySource:
    """由 handle 在 social.lock / purchase_save_guard 内使用。"""

    def __init__(self, session, items_type, profile_for, snapshots=None):
        self.session = session
        self.items_type = items_type
        self.profile_for = profile_for
        self.snapshots = snapshots
        self.now = int(session.active[2].store.wall_clock()) if snapshots is not None else None

    def versions(self, board):
        if self.snapshots is None:
            return ()
        subject = ranking.subject_id(self.session, board)
        return tuple((build['time'], build['time'], self.snapshots.rank(
            board, subject, build))
            for build in self.snapshots.history(board))

    def period_actors(self, board, ver_type):
        if board in ranking.FAMILY_BOARDS:
            return (), 0
        if ver_type == queries.VERSION_SNAPSHOT and self.snapshots is not None:
            build = self.snapshots.settled(board, self.now)
            if build is None:
                return (), 0
            rows = build['boards'][str(board)]
            instances = (build['actors'][str(row[0])]['instance'] for row in rows[:queries.MAX_ACTORS])
            return tuple(bytes.fromhex(value) for value in instances if value is not None), build['time']
        if (ver_type != queries.VERSION_RUNTIME or board not in ranking.SUPPORTED_BOARDS
                or board in ranking.LOCAL_EMPTY_BOARDS):
            return (), 0
        roles = {role['actor_id']: role for role in load_roles(self.session.roles.store) or ()}
        roles[self.session.role['actor_id']] = self.session.role
        now = int(self.session.active[2].store.wall_clock())
        saved = {}
        rows = ranking._standings(self.session, roles.values(), board, now,
                                  self.items_type, self.profile_for, saved_data=saved)
        actors = []
        for actor, _score in rows[:queries.MAX_ACTORS]:
            role = roles[actor]
            main = ranking.ranking_career(self.session, role, saved)
            instance = effigy_instance(self.session, role, main, self.snapshots)
            if instance is not None:
                actors.append(instance)
        # 当前记录按请求时刻读取；这不是历史结算构建时间。
        return tuple(actors), now

    def self_rank(self, board, ver_type):
        if ver_type == queries.VERSION_SNAPSHOT and self.snapshots is not None:
            build = self.snapshots.settled(board, self.now)
            return 0 if build is None else self.snapshots.rank(board, ranking.subject_id(self.session, board), build)
        if ver_type != queries.VERSION_RUNTIME or board not in ranking.SUPPORTED_BOARDS:
            return 0
        actor = self.session.role['actor_id']
        inner = struct.pack('>IIIIQIIi', 36, ranking.SELF, 0, 0, actor,
                            ranking.SELF, board, ver_type)
        packet, = ranking.handle(ranking.SELF, inner, self.session,
                                  self.items_type, self.profile_for)
        # AA: 12 字节 envelope + dwType/u32 + iPeriod/i32 + iRet/i32 + nRank/u16。
        # 后续榜型 union 长度各异；这里只读取共同前缀。
        return struct.unpack_from('>H', packet, 24)[0]


def handle(mid, inner, session, items_type, profile_for, *, snapshots=None):
    """主线 dispatch 入口：无关消息 None，坏请求/未激活 []，成功 [完整回包]。

    两把锁覆盖协议校验、数据源读取及响应构造；SELF 内部使用同一可重入锁。
    不创建结算版本、雕像、历史名次或存档。
    """
    if mid not in REQUESTS:
        return None
    if session.role is None or not session.active:
        return []
    with session.social.lock, purchase_save_guard:
        source = RankingQuerySource(session, items_type, profile_for, snapshots)
        return queries.handle(mid, inner, session.role['actor_id'], source)
