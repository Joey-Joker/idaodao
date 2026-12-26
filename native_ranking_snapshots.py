"""角色与帮派排行的共享原子快照，角色奖励去重由 PurchaseStore 保管。

本地日/周周期沿用既有北京时间日历：daily 零点、weekly weekday=1
的周一零点。尚未确认的 weekday=0/7 不参与自动结算；不补造未观察周期。
"""
from copy import deepcopy
from functools import cache
import hashlib
import json
import os
from pathlib import Path
import tempfile

from actor_activity_state import day_start
from native_inventory_store import atomic_replace, no_duplicate_keys
from native_purchase_store import purchase_save_guard
from native_ranking_catalog import catalog
from native_ranking_protocol import encode_entry
from weekly_calendar_state import week_start

SCHEMA = 'tianya-offline-ranking'
VERSION = 2
OPTIONAL_EFFIGY_VERSION = 3  # 仅首次需要保存无雕像的成绩时升级，旧版仍要求完整实例。
MAX_BYTES = 16 * 1024 * 1024
MAX_VERSIONS = 12


_PERIOD_CACHE = {}


def period(board, now):
    now_i = int(now)
    # Daily/weekly boundaries are Beijing midnight; cache per board+hour.
    bucket = now_i // 3600
    ckey = (board, bucket)
    cached = _PERIOD_CACHE.get(ckey)
    if cached is not None or ckey in _PERIOD_CACHE:
        return cached
    config = catalog()[board]
    if (config.get('bNeedSnapshot') != 'TRUE'
            or config['iRefreshHour'] != '0' or config['iRefreshMin'] != '0'
            or config['enRefreshType_1'] != 'REFRESH_PERIOD_NONE'):
        res = None
    elif config['enRefreshType'] == 'REFRESH_PERIOD_DAILY':
        res = (day_start(now_i), 86400)
    elif (config['enRefreshType'] == 'REFRESH_PERIOD_WEEKLY'
            and config['iRefreshWeekDay'] == '1'):
        res = (week_start(now_i), 7 * 86400)
    else:
        res = None
    if len(_PERIOD_CACHE) > 2048:
        _PERIOD_CACHE.clear()
    _PERIOD_CACHE[ckey] = res
    return res


def _integer(value, lo, hi):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError('排行快照数值越界')


def _validate(doc):
    from native_gongli_ranking import FAMILY_BOARDS
    if (type(doc) is not dict or set(doc) != {'schema', 'version', 'tracking', 'builds'}
            or doc['schema'] != SCHEMA or type(doc['version']) is not int
            or doc['version'] not in (1, VERSION, OPTIONAL_EFFIGY_VERSION)
            or type(doc['tracking']) is not dict or type(doc['builds']) is not list
            or len(doc['tracking']) > len(catalog())
            or len(doc['builds']) > len(catalog()) * MAX_VERSIONS):
        raise ValueError('排行快照格式错误')
    for board, stamp in doc['tracking'].items():
        if board != str(int(board)) or int(board) not in catalog():
            raise ValueError('排行快照榜号错误')
        _integer(stamp, 0, 2**31 - 1)
        cycle = period(int(board), stamp)
        if cycle is None or cycle[0] != stamp:
            raise ValueError('排行快照周期错误')
    previous = 2**31
    versions = {}
    for build in doc['builds']:
        if (type(build) is not dict or set(build) != {'time', 'boards', 'actors'}
                or type(build['boards']) is not dict or not build['boards']
                or type(build['actors']) is not dict):
            raise ValueError('排行结算记录格式错误')
        _integer(build['time'], 1, previous - 1)
        previous = build['time']
        for actor, data in build['actors'].items():
            if actor != str(int(actor)):
                raise ValueError('排行角色编号格式错误')
            _integer(int(actor), 1, 2**64 - 1)
            if type(data) is not dict or set(data) != {'level', 'career', 'instance'}:
                raise ValueError('排行角色快照格式错误')
            _integer(data['level'], 1, 200)
            _integer(data['career'], 0, 13)
            if doc['version'] >= OPTIONAL_EFFIGY_VERSION and data['instance'] is None:
                continue
            if type(data['instance']) is not str or not 2 <= len(data['instance']) <= 65536:
                raise ValueError('排行雕像快照长度错误')
            bytes.fromhex(data['instance'])
        for board, rows in build['boards'].items():
            if board not in doc['tracking'] or type(rows) is not list:
                raise ValueError('排行结算榜号错误')
            if build['time'] > doc['tracking'][board]:
                raise ValueError('排行结算时间晚于已保存排行周期')
            config = catalog()[int(board)]
            if len(rows) > min(65535, int(config['iMaxCount'])):
                raise ValueError('排行结算条数越界')
            if period(int(board), build['time'])[0] != build['time']:
                raise ValueError('排行结算时间不是周期边界')
            versions[board] = versions.get(board, 0) + 1
            if versions[board] > MAX_VERSIONS:
                raise ValueError('排行历史版本超过12个')
            seen = set()
            for row in rows:
                if type(row) is not list or len(row) != 3:
                    raise ValueError('排行成绩格式错误')
                actor, score, metadata = row
                _integer(actor, 1, 2**64 - 1)
                family_board = int(board) in FAMILY_BOARDS
                if ((not family_board and str(actor) not in build['actors'])
                        or actor in seen or type(metadata) is not dict):
                    raise ValueError('排行成绩角色重复或缺失')
                seen.add(actor)
                _integer(score, 0, 2**63 - 1)
                if family_board:
                    family = metadata.get('family')
                    if (doc['version'] < 2 or set(metadata) - {'family', 'last_rank'}
                            or type(family) is not dict
                            or set(family) != {'id', 'name', 'level', 'leader', 'alliance'}
                            or family['id'] != actor or type(family['id']) is not int
                            or type(family['alliance']) is not int
                            or family['alliance'] != FAMILY_BOARDS[int(board)]):
                        raise ValueError('排行帮派主体格式错误')
                    _integer(family['level'], 1, 32767)
                    _integer(family['leader'], 1, 2**64 - 1)
                    if (type(family['name']) is not str or not family['name']
                            or '\0' in family['name'] or len(family['name'].encode('utf-8')) > 31):
                        raise ValueError('排行帮派名称错误')
                    _integer(metadata.get('last_rank', 0), 0, 32767)
                    encode_entry(int(board), actor, score, metadata)
                    continue
                if any(key not in ('career', 'duration', 'finish_time') for key in metadata):
                    raise ValueError('排行成绩附加字段错误')
                for value in metadata.values():
                    _integer(value, 0, 2**31 - 1)
                encode_entry(int(board), actor, score, metadata)


class RankingSnapshots:
    def __init__(self, path):
        self.path = Path(path)
        raw = self.path.read_bytes() if self.path.exists() else None
        if raw is not None and len(raw) > MAX_BYTES:
            raise ValueError('排行快照文件过大')
        self.doc = (json.loads(raw, object_pairs_hook=no_duplicate_keys) if raw is not None else
                    dict(schema=SCHEMA, version=VERSION, tracking={}, builds=[]))
        _validate(self.doc)
        self.digest = hashlib.sha256(raw).digest() if raw is not None else None

    def _commit(self, doc):
        _validate(doc)
        raw = (json.dumps(doc, ensure_ascii=False, allow_nan=False, separators=(',', ':')) + '\n').encode()
        if len(raw) > MAX_BYTES:
            raise ValueError('排行快照文件超过容量')
        current = self.path.read_bytes() if self.path.exists() else None
        digest = hashlib.sha256(current).digest() if current is not None else None
        if digest != self.digest:
            raise ValueError('排行快照已由其他服务修改')
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.path.parent, prefix=self.path.name + '.',
                                             suffix='.tmp', delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            atomic_replace(temporary, self.path)
            temporary = None
        finally:
            if temporary is not None:
                temporary.unlink()
        self.doc = doc
        self.digest = hashlib.sha256(raw).digest()

    def advance(self, boards, now, capture):
        """在玩法修改前调用。capture(边界, 榜号) 返回 rows_by_board, actors。"""
        from native_gongli_ranking import FAMILY_BOARDS
        with purchase_save_guard:
            cycles = {board: cycle for board in boards
                      if (cycle := period(board, now)) is not None}
            if all(self.doc['tracking'].get(str(board)) == cycle[0]
                   for board, cycle in cycles.items()):
                return
            proposed = deepcopy(self.doc)
            proposed['version'] = max(VERSION, proposed['version'])
            due = {}
            for board, cycle in cycles.items():
                start, length = cycle
                key = str(board)
                previous = proposed['tracking'].get(key)
                if previous is not None and start < previous:
                    raise ValueError('当前时间早于已保存排行周期')
                if previous is not None and start == previous + length and start == now:
                    due.setdefault(previous + length, []).append(board)
                proposed['tracking'][key] = start
            for stamp, group in sorted(due.items()):
                rows, actors = capture(stamp, tuple(sorted(group)))
                build = next((row for row in proposed['builds'] if row['time'] == stamp), None)
                if build is None:
                    build = dict(time=stamp, boards={}, actors={})
                    proposed['builds'].append(build)
                for board in group:
                    key = str(board)
                    if key in build['boards']:
                        raise ValueError('同一周期排行榜已结算')
                    build['boards'][key] = deepcopy(rows[board])
                for actor, data in actors.items():
                    frozen = build['actors'].setdefault(actor, deepcopy(data))
                    if frozen['instance'] is None:
                        proposed['version'] = OPTIONAL_EFFIGY_VERSION
            proposed['builds'].sort(key=lambda row: row['time'], reverse=True)
            counts = {}
            for build in proposed['builds']:
                for key in list(build['boards']):
                    counts[key] = counts.get(key, 0) + 1
                    if counts[key] > MAX_VERSIONS:
                        del build['boards'][key]
                actors = {str(row[0]) for board, rows in build['boards'].items()
                          if int(board) not in FAMILY_BOARDS for row in rows}
                build['actors'] = {key: value for key, value in build['actors'].items() if key in actors}
            proposed['builds'] = [row for row in proposed['builds'] if row['boards']]
            if proposed != self.doc:
                self._commit(proposed)

    def history(self, board):
        key = str(board)
        return tuple(build for build in self.doc['builds'] if key in build['boards'])

    def latest(self, board):
        return next(iter(self.history(board)), None)

    def settled(self, board, now):
        """当前周期的上期结算；历史版本不能替代漏采的本次结算。"""
        build = self.latest(board)
        if build is None:
            return None
        cycle = period(board, now)
        return build if cycle is not None and build['time'] == cycle[0] else None

    def rank(self, board, actor, build=None):
        build = self.latest(board) if build is None else build
        if build is None:
            return 0
        return next((rank for rank, row in enumerate(build['boards'][str(board)], 1)
                     if row[0] == actor), 0)


@cache
def _snapshots_for(root):
    return RankingSnapshots(Path(root) / 'offline_ranking_snapshots.json')


def snapshots_for(root):
    with purchase_save_guard:
        return _snapshots_for(root)


def effigy_instance(session, role, main, snapshots):
    """辅门派只沿用该角色同一主门派的旧雕像，未留存时只保留成绩。"""
    if role['career'] == main:
        from native_ranking_appearance import encode_role
        return encode_role(session, role)
    if snapshots is not None:
        key = str(role['actor_id'])
        for build in snapshots.doc['builds']:
            actor = build['actors'].get(key)
            if actor and actor['career'] == main and actor['instance'] is not None:
                return bytes.fromhex(actor['instance'])
    return None


def advance_session(session, items_type, profile_for, *, now=None):
    """调用方持有 social.lock，所有角色保存值在统一保存锁内读取。"""
    import native_gongli_ranking as ranking
    from native_role_store import load_roles

    def capture(stamp, boards):
        roles = {role['actor_id']: role for role in load_roles(session.roles.store) or ()}
        roles[session.role['actor_id']] = session.role
        saved = ({actor: ranking._role_data(session, role, items_type, profile_for)
                  for actor, role in roles.items()}
                 if any(board not in ranking.FAMILY_BOARDS for board in boards) else {})
        rows = {}
        ratings_cache = {}
        families = ranking._family_world(session) if any(board in ranking.FAMILY_BOARDS for board in boards) else None
        for board in boards:
            metadata = {}
            standings = ranking._standings(session, roles.values(), board, stamp - 1,
                                          items_type, profile_for, metadata=metadata,
                                          saved_data=saved, ratings_cache=ratings_cache,
                                          family_data=families)
            rows[board] = [[actor, score, metadata.get(actor, {})] for actor, score in
                           standings[:int(catalog()[board]['iMaxCount'])]]
        included = {row[0] for board, entries in rows.items()
                    if board not in ranking.FAMILY_BOARDS for row in entries}
        actors = {}
        for actor in included:
            role = roles[actor]
            main = ranking.ranking_career(session, role, saved)
            instance = effigy_instance(session, role, main, session.ranking)
            actors[str(actor)] = dict(level=role['level'], career=main,
                                      instance=instance.hex() if instance is not None else None)
        return rows, actors

    stamp = int(session.active[2].store.wall_clock()) if now is None else now
    session.ranking.advance(ranking.SUPPORTED_BOARDS - ranking.LOCAL_EMPTY_BOARDS, stamp, capture)
