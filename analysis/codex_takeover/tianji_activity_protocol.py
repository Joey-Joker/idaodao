"""Native status and seek replies after the original 天机寻宝 season ends."""

import struct

from mall_sale_time import sale_reason
from native_system_chat import build_system_chat
from skill_protocol import request_body, response


STATUS_REQUEST, STATUS_REPLY = 0x15E3, 0x15E4
SEEK_REQUEST, SEEK_REPLY = 0x15E5, 0x15E6
REQUESTS = frozenset((STATUS_REQUEST, SEEK_REQUEST))


def handle_ended(mid, inner, role, mall):
    try:
        body = request_body(mid, inner)
    except ValueError:
        return []
    if int.from_bytes(inner[16:24], 'big') != role['actor_id']:
        return []
    now = int(mall.store.wall_clock())
    window = next(iter(mall.catalog.tianji_windows.values()))
    if sale_reason(window, now) != 'sale_ended':
        return []
    if mid == STATUS_REQUEST:
        if body != bytes(4):
            return []
        # 3B87BC0 decodes the empty 44-byte state. Zero entries clear reward prompts.
        return [response(STATUS_REPLY, bytes(44))]
    if len(body) != 8:
        return []
    # 1FEFC8E takes the error branch before it reads either reward array.
    return [response(SEEK_REPLY, struct.pack('>5i', -120008, 0, 0, 0, 0)),
            build_system_chat('本期天机寻宝已结束，寻宝道具已保留。', server_time=now)]
