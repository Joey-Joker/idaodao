"""青龙秘宝活动请求、里程碑及未开放档期回包。"""

import struct

from native_system_chat import build_system_chat
from qinglong_pool_wire import SELECT_REQUEST, SPIN_REQUEST, SPIN_REPLY, RESET_REQUEST
from skill_protocol import request_body, response


STATUS_REQUEST, STATUS_REPLY = 0x811B, 0x811C
REQUESTS = frozenset((STATUS_REQUEST, SELECT_REQUEST, SPIN_REQUEST, RESET_REQUEST))
PROGRESS_REQUEST, PROGRESS_REPLY = 0x8121, 0x8122
EXCHANGE_REQUEST, EXCHANGE_REPLY = 0x8123, 0x8124
EXITEM_SYNC = 0x812B
FILL_REQUEST, FILL_REPLY = 0x8129, 0x812A


def decode_progress(inner, actor):
    body = request_body(PROGRESS_REQUEST, inner)
    if len(body) != 8 or int.from_bytes(inner[16:24], 'big') != actor:
        raise ValueError('青龙里程碑请求长度或角色错误')
    return struct.unpack('>ii', body)


def progress_result(error, received=()):
    if len(received) > 12:
        raise ValueError('青龙原生领取回执超过12档')
    return response(PROGRESS_REPLY, struct.pack('>ii', error, len(received))+
                    b''.join(struct.pack('>ii', *row) for row in received))


def exchange_count(kind, count):
    return response(EXITEM_SYNC, struct.pack('>ii', kind, count))


def decode_exchange(inner, actor):
    body = request_body(EXCHANGE_REQUEST, inner)
    if len(body) != 8 or int.from_bytes(inner[16:24], 'big') != actor:
        raise ValueError('青龙兑换请求长度或角色错误')
    # ExchangeSubmit 提交原奖励行号和从一开始的奖池页码。
    return struct.unpack('>ii', body)


def exchange_result(error):
    return response(EXCHANGE_REPLY, struct.pack('>i', error))


def decode_fill(inner, actor):
    body = request_body(FILL_REQUEST, inner)
    if len(body) != 4 or int.from_bytes(inner[16:24], 'big') != actor:
        raise ValueError('青龙补进度请求长度或角色错误')
    return struct.unpack('>i', body)[0]


def fill_result(error, total=0):
    return response(FILL_REPLY, struct.pack('>ii', error, total))


def handle_closed(mid, inner, role, *, now):
    try:
        body = request_body(mid, inner)
    except ValueError:
        return []
    if len(body) != 4:
        return []
    if mid == STATUS_REQUEST:
        # 3CC64E0 decodes 73 bytes with empty arrays. Config ID and both
        # timestamps stay zero so 2D4C280 cannot select an active config.
        return [response(STATUS_REPLY, bytes(73))]
    if role is None or int.from_bytes(inner[16:24], 'big') != role['actor_id']:
        return []
    # 2D4EBD0 takes the error branch and clears the spin animation.
    return [response(SPIN_REPLY, struct.pack('>iiii', -120008, 0, 0, 0)),
            build_system_chat('青龙秘宝当前未开放，天字令已保留。', server_time=now)]
