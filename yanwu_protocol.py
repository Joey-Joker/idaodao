"""衍武同步 0x78BD。只编码状态，不扣丹、不推进冷却、不发送消息。

请求和单独的结果包沿用 career_transfer_protocol。外层为玩家。NPC 对话
路径见 static/npc/talk_exit_native_evidence.txt 的 1D1BE22 和历史快照
246CCCA（对话对象 +8）、2DA1E89..2DA1E97（衍武对象 +20）。
请求体 Q 取后者，0x78C0 是通知。历史记录里
2DA1A66 传入 -1，2678505 分流，2678697 保存选择值，但回调至
28A310C 的绑定未核实。保留请求原字节，不在协议层认定清空值。
"""
import struct

from career_transfer_protocol import (
    DUAL_CAREER_REQUESTS, decode_dual_career_request, dual_career_result,
)
from jingmai_protocol import name_bytes
from knack_protocol import MAX_PAGES, _page
from skill_protocol import response


DUAL_CAREER_SYNC = 0x78BD


def _count(rows, limit, field):
    n = len(rows)
    if n > limit:
        raise ValueError(f'{field} 数量 {n} 超过 {limit}')
    return n


def _jingmai(tag, state):
    # 3AD5070 先写所有页名，再按相同页序写选石，节点在最后。
    pages, selections, nodes = state['pages'], state['selections'], state['nodes']
    if len(pages) != len(selections):
        raise ValueError('经脉页与选石页数量不一致')
    out = bytearray(struct.pack('>BBB', tag, state['page'], _count(pages, 10, '经脉页')))
    for name in pages:
        out += name_bytes(name)
    for selected in selections:
        out.append(_count(selected, 90, '经脉选石'))
        for row in selected:
            out += struct.pack('>BBH', row['channel'], row['position'], row['group'])
    out += struct.pack('>H', _count(nodes, 300, '经脉节点'))
    for row in nodes:
        out += struct.pack('>BBB', row['channel'], row['position'], row['level'])
    return out


def _knack(state):
    # 3AD55F0 和 3AD5C40 复用 3909530 的页结构，均无 0x1966 的装饰组尾段。
    pages = state['pages']
    header = struct.pack('>BB', state['active'], _count(pages, MAX_PAGES, '诀要页'))
    return header + b''.join(_page(page) for page in pages)


def build_dual_career_sync(data, *, field_04, rows_0c, pairs_6738, pairs_19fbc,
                           bytes_1a218, jingmai, knack, knack_records):
    """data 取已校验的 dual_career_state。其余输入必须是同次角色快照。

    后缀是原解码结构偏移。field_04 为 i32，rows_0c 每项为 (i32, i32序列)，
    两组 pairs 每项为 (i32, i32)，bytes_1a218 为原始字节串。
    jingmai 和 knack 均为 (u8, 进度字典)，knack_records 每项为
    (i32, 诀要进度字典)。不推定这些前导值、数组与当前门派的对应关系。
    """
    # 286A2E0 先放首门派，再独立投影解锁数和已选数组。当前激活门派
    # 由实体另外维护，不能用它替换首位，也不擅自填入 field_04。
    learned = data['learned']
    unlocked = 1 + len(data['unlocks'])
    if unlocked > 13 or len(learned) > unlocked:
        raise ValueError('辅修位超过界面容量或已选门派超过开通位数')
    body = bytearray(struct.pack('>iiii', data['main'], field_04, data['switch_at'],
                                 _count(rows_0c, 300, 'rows_0c')))
    for key, values in rows_0c:
        n = _count(values, 20, 'rows_0c 内层')
        body += struct.pack(f'>ii{n}i', key, n, *values)

    # 286A2E0 将 +8、+6730、+6734 分别送至切换倒计时、重选倒计时、费用索引
    # 对应的字段。后续各见 286AE32、286AFDA、286A029。
    body += struct.pack('>ii', data['selected_at'], data['switches'])
    for pairs, limit, name in ((pairs_6738, 10000, 'pairs_6738'), (pairs_19fbc, 75, 'pairs_19fbc')):
        body += struct.pack('>i', _count(pairs, limit, name))
        for first, second in pairs:
            body += struct.pack('>ii', first, second)
    body += struct.pack('>i', _count(bytes_1a218, 14, 'bytes_1a218'))
    body += bytes_1a218
    body += _jingmai(*jingmai)
    tag, pages = knack
    body.append(tag)
    body += _knack(pages)
    body += struct.pack(f'>ii{len(learned)}i', unlocked, len(learned), *learned)
    body += struct.pack('>i', _count(knack_records, 14, 'knack_records'))
    for key, pages in knack_records:
        body += struct.pack('>i', key)
        body += _knack(pages)
    return response(DUAL_CAREER_SYNC, body)
