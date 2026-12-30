"""同心关系及刻字位面的原客户端消息。"""

import struct

from skill_protocol import request_body, response
from skill_support import SKILL_RESTRICTED


QUERY = 0x6465
SNAPSHOT = 0x6467
QUERY_RELATION = 1
ENTER_CEREMONY = 0x6492
ENTER_RESULT = 0x6493
CARVE = 0x6486
CARVE_RESULT = 0x6487
CARVE_NOTICE = 0x6488
CREATE_RESULT = 0x6469
EVENT = 13252
CONFIRM = 0x138E
CONFIRM_BODY = struct.pack('>5i2Q', 1, EVENT, 2, 0, 0, 0, 0)


def ceremony_enter_result(*, accepted):
    return response(ENTER_RESULT, struct.pack('>I', 0 if accepted else SKILL_RESTRICTED))


def decode_carve(body):
    if len(body) < 14:
        raise ValueError('同心刻字请求缺少昵称或颜色')
    size, = struct.unpack_from('>I', body)
    if not 2 <= size <= 32 or len(body) != 12 + size:
        raise ValueError('同心刻字昵称长度无效')
    name = body[4:4+size]
    if name[-1] or b'\0' in name[:-1]:
        raise ValueError('同心刻字昵称格式无效')
    return name[:-1].decode('utf-8'), struct.unpack_from('>Q', body, 4+size)[0]


def _inscription(name, color):
    raw = name.encode('utf-8') + b'\0'
    return struct.pack('>I', len(raw)) + raw + struct.pack('>Q', color)


def carve_result(inscription=None):
    result = 0 if inscription is not None else SKILL_RESTRICTED
    return response(CARVE_RESULT, struct.pack('>I', result) + _inscription(*(inscription or ('', 0))))


def carve_notice(actors, inscriptions):
    body = struct.pack('>ii', 0, len(actors))
    return response(CARVE_NOTICE, body + b''.join(
        struct.pack('>Q', actor) + _inscription(*inscriptions.get(actor, ('', 0))) for actor in actors))


def create_result(*, accepted):
    return response(CREATE_RESULT, struct.pack('>I', 0 if accepted else SKILL_RESTRICTED))


def relationship_snapshot(relation):
    # 0x3952BE0: iRet, stActor_data (134 bytes), stInfo_data.
    body = bytearray(179)
    if relation is not None:
        struct.pack_into('>QQI', body, 8, relation['partner'], relation['id'], relation['created_at'])
    # An empty stCover_pic is still encoded as a length and a terminal NUL.
    struct.pack_into('>I', body, 138, 1)
    return response(SNAPSHOT, body)


def handle_query(store, inner):
    try:
        action, reserved = struct.unpack('>Bi', request_body(QUERY, inner))
    except (ValueError, struct.error):
        return []
    if action != QUERY_RELATION or reserved != 0 or int.from_bytes(inner[16:24], 'big') != store.actor:
        return []
    return [relationship_snapshot(store.state.social['tongxin'])]
