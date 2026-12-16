"""本地排行榜通用协议。"""
import struct

from family_manor_imprints import active_selection
from native_growth_profile import compose_profile
from native_flower_gifts import RANK_STAT, rank_score as flower_rank_score
from native_purchase_store import (DUAL_CAREER_SAVE_VERSION, PurchaseStore, purchase_save_guard,
                                   read_purchase_save)
from native_role_store import load_roles
from native_ranking_catalog import catalog
from native_ranking_protocol import encode_entry
import native_ranking_extra_scores
from role_appearance_store import store_path
from skill_protocol import request_body, response

COUNT, DATA, SELF = 0x38A5, 0x38A7, 0x38A9
REQUESTS = frozenset((COUNT, DATA, SELF))
OVERALL = 158
COMBAT_POWER = 159
CHARM = 106
ACHIEVEMENT_BOARDS = frozenset((*range(80, 84), 88))
FAMILY_BOARDS = {112: 5, 113: 6}
CAREER_BOARDS = (176, 177, 178, 179, 180, 181, 182, 183, 184, 185, 186, 187, 203, 213)
CAREER_COMBAT_BOARDS = (*range(188, 200), 204, 214)
CAREER_RATING_BOARDS = {
    **{board: (career, 'gongli') for career, board in enumerate(CAREER_BOARDS)},
    **{board: (career, 'zhanli') for career, board in enumerate(CAREER_COMBAT_BOARDS)},
}
SCHOOL_BOARD = 53
RATING_BOARDS = {OVERALL: 'gongli', COMBAT_POWER: 'zhanli'}
FLOWER_BOARDS = frozenset(RANK_STAT)
# 原始 RankCfgTable 的 TOWER_*_ROUND_CAREER_n 按职业分榜。
TIANBOFU_CAREERS = {
    **{board: career for career, board in enumerate((*range(122, 134), 207, 216))},
    **{board: career for career, board in enumerate((*range(134, 146), 208, 217))},
}
TIANBOFU_BOARDS = frozenset(TIANBOFU_CAREERS)
TIANBOFU_ELITE = frozenset((*range(122, 134), 207, 216))
SHENSI_BOARD = 209
YULINGONG_BOARD = 151
ISLAND_INVESTMENT_BOARDS = {board: island for island, board in
                            enumerate(range(90, 105), start=1)}
RANK_SUMMARY_BOARDS = frozenset((
    63, 106, 153, 158, 159, 162, *range(176, 200),
    203, 204, 213, 214, 218,
))
# 已识别但无真实分数来源的榜单返回空结果；151 是完成用时榜，不能使用通关节点数。
LOCAL_EMPTY_BOARDS = frozenset((
    35, 39, 49, 50, 51, 52, 65, 108, 109, 110, 111, 116, 117, 146, 149,
    150, YULINGONG_BOARD, 153, 160, 162, 200, 201, 218, 236,
))
SUPPORTED_BOARDS = (frozenset((OVERALL, COMBAT_POWER, CHARM, SCHOOL_BOARD,
                               SHENSI_BOARD, YULINGONG_BOARD)) | FLOWER_BOARDS
                    | ACHIEVEMENT_BOARDS | frozenset(FAMILY_BOARDS)
                    | frozenset(CAREER_RATING_BOARDS) | TIANBOFU_BOARDS
                    | frozenset(ISLAND_INVESTMENT_BOARDS) | RANK_SUMMARY_BOARDS
                    | LOCAL_EMPTY_BOARDS)


def _role_data(session, role, items_type, profile_for):
    actor = role['actor_id']
    if actor == session.role['actor_id']:
        return session.profile, session.active[2].store.state
    base = profile_for(role)
    items = items_type(actor, None, profile=base)
    saved = PurchaseStore(items.save_path.with_suffix('.mall.json'), actor,
                          session.active[2].store.policies,
                          initial_equipped=items.equipment,
                          wall_clock=session.active[2].store.wall_clock,
                          mono_clock=session.active[2].store.mono_clock).state
    return base, saved


def ranking_career(session, role, saved_data=None):
    """仅用于归榜和展示。角色、装备与数值仍使用当前激活的门派。"""
    actor = role['actor_id']
    if actor == session.role['actor_id']:
        dual = getattr(session.active[2].store.state, 'dual_career', {})
    elif saved_data is not None and actor in saved_data:
        dual = getattr(saved_data[actor][1], 'dual_career', {})
    else:
        # 分榜计数和初筛不构造其他门派的装备、属性及完整商城对象。
        from dual_career_state import validate
        from native_social import _decode_document
        raw = read_purchase_save(store_path(session.roles.store.parent, actor))
        doc = _decode_document(raw, actor, allow_inventory_save=True)
        if doc is None or 'dual_career' not in doc:
            return role['career']
        if doc['version'] < DUAL_CAREER_SAVE_VERSION:
            raise ValueError('旧版角色存档不能包含衍武字段')
        dual = doc['dual_career']
        if dual != {}:
            validate(dual, doc.get('career_transfer', {}))
    return dual['main'] if dual else role['career']


def _eligible(session, roles, board, saved_data=None):
    if board == SCHOOL_BOARD:
        career = ranking_career(session, session.role)
    elif board in CAREER_RATING_BOARDS:
        career = CAREER_RATING_BOARDS[board][0]
    else:
        career = TIANBOFU_CAREERS.get(board)
    if career is None:
        return roles
    return [role for role in roles if ranking_career(session, role, saved_data) == career]


def _family_world(session):
    from native_social import _world
    return _world(session.social.root, current_role=session.role,
                  current_social=session.active[2].store.state.social)[1]


def subject_id(session, board):
    if board not in FAMILY_BOARDS:
        return session.role['actor_id']
    actor = session.role['actor_id']
    return next((family['id'] for family in _family_world(session).values()
                 if any(member['id'] == actor for member in family['members'])), 0)


def _standings(session, roles, board, now, items_type, profile_for, *, metadata=None,
               saved_data=None, ratings_cache=None, family_data=None):
    limit = int(catalog()[board]['iMaxCount'])
    if board in FAMILY_BOARDS:
        families = _family_world(session) if family_data is None else family_data
        rows = []
        for family in families.values():
            if family['alliance'] != FAMILY_BOARDS[board]:
                continue
            rows.append((family['id'], family['exp']))
            if metadata is not None:
                metadata[family['id']] = dict(family={key: family[key]
                    for key in ('id', 'name', 'level', 'leader', 'alliance')})
        return sorted(rows, key=lambda row: (-row[1], row[0]))[:limit]
    if saved_data is None:
        saved_data = {}
    career_rank = CAREER_RATING_BOARDS.get(board)
    rating = (career_rank[1] if career_rank is not None else
              'gongli' if board == SCHOOL_BOARD else RATING_BOARDS.get(board))
    rows = []
    tianbofu_times = {}
    for role in _eligible(session, roles, board, saved_data):
        actor = role['actor_id']
        if actor not in saved_data:
            saved_data[actor] = _role_data(session, role, items_type, profile_for)
        base, saved = saved_data[actor]
        if board in FLOWER_BOARDS:
            score = flower_rank_score(saved.social['flowers'], board, now)
            if score:
                rows.append((actor, score))
            continue
        if board in ACHIEVEMENT_BOARDS:
            score = native_ranking_extra_scores.score(board, role, saved, now)
            if score:
                rows.append((actor, score))
            continue
        if board in TIANBOFU_BOARDS:
            from tianbofu_state import progress
            mode = 0 if board in TIANBOFU_ELITE else 1
            challenge = progress(saved.travel)['modes'][mode]
            score = challenge['cleared']
            if score:
                rows.append((actor, score))
                # best_time 是跨层最快用时，仅 best_round 对应当前层时可作为该成绩用时。
                duration = challenge['best_time'] if challenge['best_round'] == score else None
                tianbofu_times[actor] = duration if duration is not None else float('inf')
                if metadata is not None:
                    metadata[actor] = {'career': TIANBOFU_CAREERS[board]}
                    if duration is not None:
                        metadata[actor]['duration'] = duration
            continue
        if board == SHENSI_BOARD:
            from shensi_state import initial
            score = saved.travel.get('shensi_progress', initial())['cleared']
            if score:
                rows.append((actor, score))
            continue
        if board in ISLAND_INVESTMENT_BOARDS:
            from native_sailing_investment import totals_by_island
            score = totals_by_island(saved.sailing_investment).get(
                ISLAND_INVESTMENT_BOARDS[board], 0)
            if score:
                rows.append((actor, score))
            continue
        if board == CHARM:
            from wardrobe_achievements import role_charm
            score = role_charm(saved)
        elif actor == session.role['actor_id'] and ratings_cache is None:
            score = session.profile['_ratings'][rating]
        else:
            if ratings_cache is not None and actor in ratings_cache:
                ratings = ratings_cache[actor]
            else:
                if actor == session.role['actor_id']:
                    base = session.base_profile
                ratings = compose_profile(base, saved, fashion_now=now,
                                          manor_imprints=active_selection(saved, now))['_ratings']
                if ratings_cache is not None:
                    ratings_cache[actor] = ratings
            score = ratings[rating]
        rows.append((actor, score))
    if board in TIANBOFU_BOARDS:
        return sorted(rows, key=lambda row: (-row[1], tianbofu_times[row[0]], row[0]))[:limit]
    return sorted(rows, key=lambda row: (-row[1], row[0]))[:limit]


def handle(mid, inner, session, items_type, profile_for, *, snapshots=None):
    if session.role is None or not session.active:
        return []
    try:
        body = request_body(mid, inner)
        if int.from_bytes(inner[16:24], 'big') != session.role['actor_id']:
            return []
        if mid == DATA:
            if len(body) != 24:
                return []
            board, period, start, size, client_data = struct.unpack('>IiIIQ', body)
        else:
            if len(body) != 8:
                return []
            board, period = struct.unpack('>Ii', body)
    except ValueError:
        return []

    if board not in SUPPORTED_BOARDS:
        return None
    if period not in (1, 2):
        return []
    if mid == DATA and (start < 1 or not 1 <= size <= 100):
        return []

    with session.social.lock, purchase_save_guard:
        now = int(session.active[2].store.wall_clock())
        metadata = {}
        saved_build = snapshots.settled(board, now) if period == 2 and snapshots is not None else None
        if period == 2:
            rows = ([] if saved_build is None else
                    [(row[0], row[1]) for row in saved_build['boards'][str(board)]])
            metadata = ({} if saved_build is None else
                        {row[0]: row[2] for row in saved_build['boards'][str(board)]})
            count = len(rows)
        elif board in LOCAL_EMPTY_BOARDS:
            count, rows = 0, []
        else:
            roles = {role['actor_id']: role for role in load_roles(session.roles.store) or ()}
            roles[session.role['actor_id']] = session.role
            if mid == COUNT and (board in RATING_BOARDS or board in CAREER_RATING_BOARDS
                                 or board in (SCHOOL_BOARD, CHARM)):
                eligible = _eligible(session, roles.values(), board)
                count = min(len(eligible), int(catalog()[board]['iMaxCount']))
            else:
                rows = _standings(session, roles.values(), board, now, items_type, profile_for,
                                  metadata=metadata)
                count = len(rows)

        if board in FAMILY_BOARDS and snapshots is not None:
            previous = snapshots.settled(board, now)
            if period == 2:
                from native_ranking_snapshots import period as snapshot_period
                previous_time = saved_build['time'] - snapshot_period(board, now)[1] if saved_build else 0
                previous = next((build for build in snapshots.history(board)
                                 if build['time'] == previous_time), None)
            metadata = {rid: dict(data, last_rank=snapshots.rank(board, rid, previous)
                                 if previous is not None else 0) for rid, data in metadata.items()}
        subject = subject_id(session, board) if mid == SELF else 0
        if mid == SELF and board in TIANBOFU_BOARDS and subject not in metadata:
            frozen = saved_build['actors'].get(str(subject)) if saved_build is not None else None
            metadata[subject] = {'career': frozen['career'] if frozen else ranking_career(session, session.role)}

    if mid == COUNT:
        return [response(COUNT + 1, struct.pack('>iIiI', 0, board, period, count))]
    if mid == DATA:
        page = rows[start - 1:start - 1 + size]
        header = struct.pack('>iIIiIII', 0, board, 0, period, len(rows), start, len(page))
        entries = b''.join(encode_entry(board, actor, score, metadata.get(actor, {}))
                           for actor, score in page)
        return [response(DATA + 1, header + entries + struct.pack('>iQ', now if period == 1 else 0, client_data))]

    rank, score = next(((index, value) for index, (rid, value) in enumerate(rows, 1) if rid == subject),
                       (0, 0))
    result = struct.pack('>IIiH', board, period, 0, rank)
    details = metadata.get(subject, {})
    result += encode_entry(board, subject, score, details)
    return [response(SELF + 1, result)]
