"""青龙秘宝 0x811C 状态快照。只投影当前档期，不修改角色存档。"""
import struct

from native_qinglong_milestones import MAX_TIME, period_open, request_catalog
from qinglong_activity_protocol import STATUS_REPLY
from skill_protocol import response


def _pool(rows, won):
    # 0x3B30640 的槽位为奖励行号、命中、已兑换。False 仍是已命中。
    if len(rows) > 16:
        raise ValueError('青龙状态包单个奖池超过16行')
    return struct.pack('>i', len(rows)) + b''.join(
        struct.pack('>iBB', row, str(row) in won, won.get(str(row), False)) for row in rows)


def status_result(context, now):
    cfg = context['cfg']
    starts, ends = context['starts'], context['ends']
    open_cfg = cfg if period_open(context, now) else 0
    if context['period'] == f'offline_cfg{cfg}' and (starts, ends) == (1, MAX_TIME):
        ends = 0x7FFFFFFF
    elif ends > 0x7FFFFFFF:
        raise ValueError('青龙非本地档期截止时间超出有符号32位范围')

    page = context.get('pool', 1)
    if not 1 <= page <= 6:
        raise ValueError('青龙状态包最多容纳5个历史奖池')
    selected = context.get('selected', [])
    draws = context.get('draws', {})
    current = draws.get(str(page), {})
    # 0x2D49DAD 将 iCur_round 减一得到 SpinRound。负数显示起始面板。
    cur_round = len(current) + 1 if selected else 0
    # 0x2D4988D 按进度号匹配，达标未领也需要一条标记为 0 的记录。
    # 第七期用原进度号，旧期沿用本地 8121/8122 的来源号。
    rewards = [(key, 2 if row['source_id'] in context['claimed'] else 0)
               for key, row in request_catalog().items() if row['cfg'] == cfg]
    if len(rewards) > 12:
        raise ValueError('青龙状态包进度奖励超过12档')

    # 0x3B2FBF0 的 iTotal_draw_cnt 对应 BreakEvenCount。未核实的 iStatus、
    # iProgress_reward_max_score、iLast_progress_score 留零。大轮按本地池页投影。
    body = bytearray(struct.pack('>8i', 0, cfg, 0, context['progress'], 0, page - 1, cur_round, 4))
    for kind in range(1, 5):
        body.extend(struct.pack('>ii', kind, context['cards'][str(kind)]))
    # 0x2D49A82 对免费领取位取反。本地没有免费入口，抑制可领取提示。
    body.extend(struct.pack('>iiBi', 0, page, 1, len(rewards)))
    for key, flag in rewards:
        body.extend(struct.pack('>ii', key, flag))
    body.extend(struct.pack('>i', 0))  # 空祝福掩码数组

    body.extend(_pool(selected, current))
    body.extend(struct.pack('>ii', context.get('bonus_count', 0), page - 1))
    # 历史页按页码和原选择顺序排列，即使没有命中也要回传全部选项。
    for index in range(1, page):
        body.extend(_pool(context['past_selections'][index - 1], draws.get(str(index), {})))
    body.extend(struct.pack('>iii', open_cfg, starts, ends))
    return response(STATUS_REPLY, bytes(body))
