"""原生任务协议；不接取任务、不结算奖励。证据见 static/calendar/protocol_quest_*。"""
from dataclasses import dataclass
import struct

from native_items import response
from skill_protocol import request_body

ACCEPT_REQ, ACCEPT_RSP = 0x1b64, 0x1b6d
COMMIT_REQ, COMMIT_RSP = 0x1b78, 0x1b81
CANCEL_REQ, CANCEL_RSP = 0x1b8c, 0x1b95
SNAPSHOT, EVENT_NOTIFY = 0x6c3, 0x1be5
REQUEST_IDS = (ACCEPT_REQ, COMMIT_REQ, CANCEL_REQ)
NPC_TALK_REQ = 0x1bef
ENTRY_FORMATS = {0: '', 1: 'Q', 2: 'Bi', 3: 'I', 4: '', 5: '', 6: '', 7: 'ii'}
GRT_FORMATS = {1: 'QII', 2: 'I', 3: 'II', 4: 'II', 5: 'I',
               6: 'iiiB', 7: 'I', 8: 'I', 9: 'Q'}
DECO_FORMATS = {0: 'i', 1: 'i', 2: 'i', 3: 'ii', 4: 'ii'}


def decode_request(inner, actor):
    if len(inner) < 28:
        raise ValueError('任务请求头不完整')
    mid = int.from_bytes(inner[4:8], 'big')
    if mid not in REQUEST_IDS or int.from_bytes(inner[16:24], 'big') != actor:
        raise ValueError('任务请求消息号或角色不符')
    body = request_body(mid, inner)
    if mid == CANCEL_REQ:
        if len(body) != 4:
            raise ValueError('任务取消请求长度不符')
        return mid, struct.unpack('>I', body)[0], None, None
    if len(body) < 5 or body[4] not in ENTRY_FORMATS:
        raise ValueError('任务入口类型或长度不符')
    kind = body[4]
    fmt = '>' + ENTRY_FORMATS[kind]
    end = 5 + struct.calcsize(fmt)
    if len(body) != end + (4 if mid == COMMIT_REQ else 0):
        raise ValueError('任务入口字段长度不符')
    quest = struct.unpack_from('>I', body)[0]
    entry = (kind, struct.unpack_from(fmt, body, 5))
    mask = struct.unpack_from('>I', body, end)[0] if mid == COMMIT_REQ else None
    return mid, quest, entry, mask


def decode_talk(inner, actor):
    if len(inner) != 44 or int.from_bytes(inner[16:24], 'big') != actor:
        raise ValueError('任务对话请求长度或角色不符')
    return struct.unpack('>IQi', request_body(NPC_TALK_REQ, inner))


def _array(rows, limit, count_fmt, encode):
    if len(rows) > limit:
        raise ValueError(f'任务数组超过原生上限{limit}')
    return struct.pack('>' + count_fmt, len(rows)) + b''.join(encode(row) for row in rows)


def _mask(ids, size):
    result = bytearray(size)
    for identity in ids:
        if type(identity) is not int or not 0 <= identity < size * 8:
            raise ValueError('任务完成掩码编号越界')
        result[identity // 8] |= 1 << (identity % 8)
    return bytes(result)


def _tagged(row, formats, reserved):
    kind, values = row
    if kind == reserved:
        if len(values) != 16:
            raise ValueError('任务保留union必须为16字节')
        payload = bytes(values)
    else:
        payload = struct.pack('>' + formats[kind], *values)
    return struct.pack('>B', kind) + payload


@dataclass(frozen=True)
class AcceptedQuest:
    quest_id: int
    group_id: int
    accept_time: int
    accept_stamp: int
    state: int
    active: int
    counters: tuple
    level: int
    reward_exp: int
    team_rid: int
    grt: tuple = ()
    deco: tuple = ()


def _accepted(row):
    if len(row.counters) != 8:
        raise ValueError('原生任务必须包含8个目标计数')
    return (struct.pack('>IIiIBB8i', row.quest_id, row.group_id, row.accept_time,
                        row.accept_stamp, row.state, row.active, *row.counters)
            + _array(row.grt, 8, 'b', lambda r: _tagged(r, GRT_FORMATS, 0))
            + struct.pack('>i', row.level)
            + _array(row.deco, 5, 'i', lambda r: _tagged(r, DECO_FORMATS, 5))
            + struct.pack('>QQ', row.reward_exp, row.team_rid))


def _random(data):
    wire = struct.pack('>IIiiiIiiB', data['last_peek'], data['period_end'],
                       data['uncommit_count'], data['inherit_count'], data['max_acceptable'],
                       data['last_replace'], data['replaced_count'], data['cur_committed'],
                       data['play_type'])
    if data['play_type'] == 6:
        round_data = data['round']
        wire += (struct.pack('>B', round_data['in_round'])
                 + _array(round_data['committed'], 16, 'i', lambda q: struct.pack('>I', q))
                 + _array(round_data['accepted'], 16, 'i', lambda q: struct.pack('>I', q))
                 + struct.pack('>i', round_data['accepted_level']))
    return wire + struct.pack('>i', data['total_committed'])


def _cycle(data):
    return struct.pack('>iIiIi', data['inherit_count'], data['start_time'],
                       data['commit_count'], data['second_start'], data['second_commit'])


def _group(row):
    # 快照group的1=random、2=cycle；结果journal的两值顺序相反。
    group_id, kind, peeked, committed, data = row
    wire = (struct.pack('>IB', group_id, kind)
            + _array(peeked, 16, 'i', lambda q: struct.pack('>I', q))
            + _array(committed, 16, 'i', lambda q: struct.pack('>I', q)))
    if kind == 1:
        wire += _random(data)
    elif kind == 2:
        wire += _cycle(data)
    elif data is not None:
        raise ValueError('该任务组类型没有原生union字段')
    return wire


def build_snapshot(actor, server_time, *, accepted=(), committed=(), groups=(),
                   committed_groups=(), group_expiry=(), quick_group_id=0,
                   quick_quests=(), quick_random_groups=(), expired_quests=(),
                   quick_complete=0, quick_complete_version=0, reborn_chapters=(), vote_result=0):
    """6C3完整快照。已提交任务只写掩码，不得再次放入accepted覆盖状态。"""
    if any(row.quest_id in committed for row in accepted):
        raise ValueError('已提交任务不能同时在接取列表中')
    wire = (struct.pack('>QI', actor, server_time)
            + _array(accepted, 100, 'i', _accepted) + _mask(committed, 8192)
            + _mask(committed_groups, 256) + _array(groups, 50, 'B', _group)
            + _array(group_expiry, 50, 'B', lambda r: struct.pack('>Ii', *r))
            + struct.pack('>i', quick_group_id)
            + _array(quick_quests, 4, 'B', lambda q: struct.pack('>I', q))
            + _array(quick_random_groups, 4, 'B', lambda r: struct.pack('>IB', *r))
            + _array(expired_quests, 60, 'B', lambda r: struct.pack('>Ii', *r))
            + struct.pack('>Bi', quick_complete, quick_complete_version)
            + _array(reborn_chapters, 32, 'B', lambda r: struct.pack('>Bi', *r))
            + struct.pack('>B', vote_result))
    return response(SNAPSHOT, wire)


def _journal(row):
    kind, values = row
    if kind in (1, 2):
        group_id, group_type, data = values
        wire = struct.pack('>IB', group_id, group_type)
        if group_type == 1:
            wire += _cycle(data)
        elif group_type == 2:
            wire += _random(data)
        elif data is not None:
            raise ValueError('该journal任务组类型没有原生union字段')
    elif kind in (3, 20, 28, 30):
        wire = struct.pack('>I', *values)
    elif kind == 29:
        wire = struct.pack('>Ii', *values)
    else:
        raise ValueError('尚未接入的任务journal类型')
    return struct.pack('>B', kind) + wire


def build_result(mid, quest_id, error, *, journal=(), cancel_reason=0):
    """响应真实业务结果；货币、阅历和背包仍由各自同步协议发送。"""
    if mid not in (ACCEPT_RSP, COMMIT_RSP, CANCEL_RSP):
        raise ValueError('任务结果消息号不符')
    if mid == CANCEL_RSP and error == 0 and (30, (quest_id,)) not in journal:
        raise ValueError('取消成功需要同任务的原生取消journal')
    wire = struct.pack('>Ii', quest_id, error)
    if mid == CANCEL_RSP:
        wire += struct.pack('>B', cancel_reason)
    return response(mid, wire + _array(journal, 20, 'i', _journal))


def build_events(rows):
    """1BE5绝对目标计数/状态。kind1=(quest,index,value,monster_rid或None)。"""
    def encode(row):
        kind, values = row
        if kind == 1:
            quest, index, value, monster = values
            if not 0 <= index < 8:
                raise ValueError('任务目标索引越界')
            wire = struct.pack('>BIBiB', kind, quest, index, value, int(monster is not None))
            return wire if monster is None else wire + struct.pack('>Q', monster)
        if kind == 2:
            return struct.pack('>BIB', kind, *values)
        if kind in (8, 9):
            return struct.pack('>BI', kind, *values)
        raise ValueError('尚未接入的任务事件类型')
    return response(EVENT_NOTIFY, _array(rows, 10, 'i', encode))
