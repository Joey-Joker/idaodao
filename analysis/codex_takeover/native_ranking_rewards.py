"""结算排行状态、38AD手动领奖与周概览。"""
from copy import deepcopy
from dataclasses import asdict, astuple, dataclass
from functools import cache
import json
from pathlib import Path
import struct

from skill_protocol import request_body, response

GET, QUERY, BATCH, ACHIEVEMENT, SUMMARY = 0x38AD, 0x38AF, 0x38B1, 0x38B3, 0x38B7
REQUESTS = frozenset((GET, QUERY, BATCH, ACHIEVEMENT, SUMMARY))
MAX_BATCH = 20
# 本地“结果不可用”，仅使用已证实的非零失败分支；不是恢复出的原服业务错误枚举。
UNAVAILABLE = -1


@dataclass(frozen=True)
class RewardStatus:
    rank_type: int
    rank_id: int
    last_rank_id: int
    has_get: int
    result: int


@dataclass(frozen=True)
class Summary:
    result: int
    last_build_time: int
    build_time: int
    gongli_rank_old: int
    gongli_rank_new: int
    gongli_old: int
    gongli_new: int
    zhanli_rank_old: int
    zhanli_rank_new: int
    zhanli_old: int
    zhanli_new: int
    charm_rank_old: int
    charm_rank_new: int
    charm_old: int
    charm_new: int
    tower_boss_level_old: int
    tower_boss_level_new: int
    tower_elite_level_old: int
    tower_elite_level_new: int
    family_damage_rank_old: int
    family_damage_rank_new: int
    family_damage_old: int
    family_damage_new: int


def decode_request(mid, inner):
    if mid not in REQUESTS:
        raise ValueError('unsupported ranking reward request')
    body = request_body(mid, inner)
    if mid == BATCH:
        if len(body) < 4:
            raise ValueError('short ranking reward batch')
        count, = struct.unpack_from('>i', body)
        if not 0 <= count <= MAX_BATCH or len(body) != 4 + 4 * count:
            raise ValueError('ranking reward batch count/length')
        return struct.unpack_from('>' + 'i' * count, body, 4)
    if len(body) != 4:
        raise ValueError('ranking reward request must contain one 32-bit field')
    return struct.unpack('>i' if mid in (GET, QUERY) else '>I', body)[0]


def build_reward_query(status):
    return response(QUERY + 1, struct.pack('>ihhBi', *astuple(status)))


def build_reward_batch(result, rows):
    rows = tuple(rows)
    if len(rows) > MAX_BATCH:
        raise ValueError('ranking reward batch exceeds native limit 20')
    body = struct.pack('>ii', result, len(rows))
    body += b''.join(struct.pack('>ihhBi', *astuple(row)) for row in rows)
    return response(BATCH + 1, body)


def build_reward_get(rank_type, result):
    return response(GET + 1, struct.pack('>ii', rank_type, result))


def build_achievement_query(result):
    return response(ACHIEVEMENT + 1, struct.pack('>i', result))


def build_summary(summary):
    return response(SUMMARY + 1, struct.pack('>23i', *astuple(summary)))


def _unsettled_status(rank_type):
    # row.result 非零让原生 B0/B2 回调同时清除“已领取”和“可领取”两个标志。
    return RewardStatus(rank_type, -1, -1, 0, UNAVAILABLE)


def _claim_token(board, build, actor):
    return f'ranking.{board}.{build["time"]}.{actor}'


def _eligibility(snapshots, board, actor, now):
    from native_gongli_ranking import FAMILY_BOARDS
    from native_purchase_store import RANKING_MONEY
    from native_ranking_reward_catalog import catalog, RewardItem, RewardMoney
    if board in FAMILY_BOARDS:
        return None
    build = snapshots.settled(board, now)
    if build is None:
        return None
    rank = snapshots.rank(board, actor, build)
    if not 1 <= rank <= 32767:
        return None
    result = catalog().resolve(board, rank, build['actors'][str(actor)]['level'])
    # 2FD4340 的 AD 发送与 AF 共用 2FD6910 榜型/门派门槛；
    # 不从静态 bBlockRewardSend 反推手动领取。特殊阻断榜仍待恢复。
    if (result.status != 'matched_claim_mode_unknown'
            or catalog().rank_configs[board].block_reward_send is True
            or any(not isinstance(item, RewardItem)
                   and not (isinstance(item, RewardMoney) and item.money_type in RANKING_MONEY)
                   for item in result.rule.rewards)):
        return None
    return build, rank, result.rule


def _settled_status(snapshots, board, actor, store, now):
    from native_ranking_snapshots import period
    eligible = _eligibility(snapshots, board, actor, now)
    if eligible is None:
        return _unsettled_status(board)
    build, rank, _rule = eligible
    previous_time = build['time'] - period(board, now)[1]
    previous_build = next((row for row in snapshots.history(board) if row['time'] == previous_time), None)
    previous = snapshots.rank(board, actor, previous_build) if previous_build is not None else -1
    claimed = int(_claim_token(board, build, actor) in store.state.receipts)
    return RewardStatus(board, rank, previous, claimed, 0)


def _summary(snapshots, actor, now):
    from native_gongli_ranking import TIANBOFU_CAREERS, TIANBOFU_ELITE
    from weekly_calendar_state import week_start
    newest = snapshots.settled(158, now)
    if newest is None or week_start(newest['time']) != newest['time']:
        return Summary(0, 0, 0, *([-1] * 20))
    older = next((build for build in snapshots.history(158)
                  if build['time'] == newest['time'] - 7 * 86400), None)

    def value(build, board):
        if build is None or str(board) not in build['boards']:
            return -1, -1
        rows = build['boards'][str(board)]
        return next(((rank, row[1]) for rank, row in enumerate(rows, 1)
                     if row[0] == actor), (-1, -1))

    values = []
    for board in (158, 159, 106):
        old_rank, old_score = value(older, board)
        new_rank, new_score = value(newest, board)
        values.extend((old_rank, new_rank, old_score, new_score))
    tower_levels = []
    # 沿用本地天波府模式：将领层 mode=1、精英层 mode=0；职业取各期冻结值。
    for elite in (False, True):
        for build in (older, newest):
            if build is None or str(actor) not in build['actors']:
                tower_levels.append(-1)
                continue
            career = build['actors'][str(actor)]['career']
            board = next(board for board, board_career in TIANBOFU_CAREERS.items()
                         if board_career == career and (board in TIANBOFU_ELITE) == elite)
            tower_levels.append(value(build, board)[1])
    return Summary(0, older['time'] if older else 0, newest['time'],
                   *values, *tower_levels, *([-1] * 4))


@cache
def _bound_silver_maximum():
    from gift_simple_rules import bound_silver_capacity
    limits = json.loads((Path(__file__).parent /
                         'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']
    return bound_silver_capacity(limits)['maximum']


def _handle_settled(mid, value, session, snapshots):
    from native_purchase_store import (MAX_MONEY, MAX_RECEIPTS, RANKING_MONEY, Offer, PurchaseError,
                                       purchase_save_guard, transaction_lock)
    from native_ranking_reward_catalog import RewardItem, RewardMoney
    mall = session.active[2]
    store = mall.store
    actor = session.role['actor_id']
    with session.social.lock, transaction_lock(store), purchase_save_guard:
        now = int(store.wall_clock())
        if mid == SUMMARY:
            return [build_summary(_summary(snapshots, actor, now))]
        if mid == QUERY:
            return [build_reward_query(_settled_status(snapshots, value, actor, store, now))]
        if mid == BATCH:
            return [build_reward_batch(0, (_settled_status(snapshots, board, actor, store, now)
                                          for board in value))]
        if mid == ACHIEVEMENT:
            return [build_achievement_query(UNAVAILABLE)]
        eligible = _eligibility(snapshots, value, actor, now)
        if eligible is None:
            return [build_reward_get(value, UNAVAILABLE)]
        build, _rank, rule = eligible
        token = _claim_token(value, build, actor)
        money_rewards = tuple(item for item in rule.rewards if isinstance(item, RewardMoney))
        try:
            store.assert_current_save()
            if token not in store.state.receipts:
                entries = [(Offer(f'{token}.{index}', item.template_id, item.quantity, 'points', 0,
                                  flags=int(item.bound)), 1)
                           for index, item in enumerate(rule.rewards) if isinstance(item, RewardItem)]
                if not money_rewards:
                    store.purchase_cart(entries, token)
                else:
                    if len(store.state.receipts) >= MAX_RECEIPTS:
                        raise PurchaseError('排行领奖流水已满')
                    proposed = deepcopy(store.state)
                    lines = []
                    for offer, quantity in entries:
                        store._offer(offer)
                        store._deliver(proposed, offer, quantity)
                        lines.append(dict(asdict(offer), quantity=quantity))
                    credits = {}
                    for item in money_rewards:
                        credits[item.money_type] = credits.get(item.money_type, 0) + item.quantity
                    ledger = []
                    for money_type, amount in credits.items():
                        currency = RANKING_MONEY[money_type]
                        maximum = _bound_silver_maximum() if currency == 'bound_silver' else MAX_MONEY
                        balance = proposed.wallets.get(currency, 0) + amount
                        if balance > maximum:
                            raise PurchaseError('排行奖励货币余额超过上限')
                        proposed.wallets[currency] = balance
                        if currency == 'bound_silver':
                            from weekly_calendar_events import record
                            record(proposed, 4294, amount, session.role['level'], now)
                        ledger.append(dict(money_type=money_type, currency=currency, amount=amount))
                    proposed.receipts[token] = dict(lines=lines, ranking_credits=ledger)
                    store._commit(proposed)
        except (PurchaseError, OSError):
            return [build_reward_get(value, UNAVAILABLE)]
        mall._restore()
        packets = [build_reward_get(value, 0), *mall.snapshot_packets()]
        if money_rewards:
            packets.append(mall.money())
        return packets


def handle_local(mid, inner, session, items_type, profile_for, *, snapshots=None):
    """只有对应当前周期的结算资格能领取；物品、货币与流水同次提交。"""
    if mid not in REQUESTS:
        return None
    if session.role is None or not session.active:
        return []
    try:
        value = decode_request(mid, inner)
    except ValueError:
        return []
    if int.from_bytes(inner[16:24], 'big') != session.role['actor_id']:
        return []
    if snapshots is not None:
        return _handle_settled(mid, value, session, snapshots)
    if mid == GET:
        return [build_reward_get(value, UNAVAILABLE)]
    if mid == QUERY:
        return [build_reward_query(_unsettled_status(value))]
    if mid == BATCH:
        return [build_reward_batch(0, (_unsettled_status(board) for board in value))]
    if mid == ACHIEVEMENT:
        return [build_achievement_query(UNAVAILABLE)]
    # 无构建记录：时间0；历史及新一期统计均未知。1901090 使用 -1 禁用周概览按钮。
    # *_new 同属构建快照，不填当前实时功力、魅力或塔层数。
    return [build_summary(Summary(0, 0, 0, *([-1] * 20)))]
