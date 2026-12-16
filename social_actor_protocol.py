"""帮派与献花界面的原生角色资料查询和缓存回复。"""
import struct

from skill_protocol import request_body, response

QUERY_REQ = 0x5368
QUERY_RSP = 0x5369
RANKING_SOURCES = frozenset((0x0D, 0x10))
QUERY_SOURCES = RANKING_SOURCES | {4, 0x47}


def decode_request(inner, actor):
    body = request_body(QUERY_REQ, inner)
    if int.from_bytes(inner[16:24], 'big') != actor:
        raise ValueError('角色资料请求的角色不符')
    if len(body) < 8:
        raise ValueError('角色资料请求过短')
    count = struct.unpack_from('>i', body)[0]
    if not 0 <= count <= 32:
        raise ValueError('角色资料查询人数超出范围')
    offset = 4 + count * 8
    if len(body) < offset + 4:
        raise ValueError('角色资料编号不完整')
    callback_size = struct.unpack_from('>i', body, offset)[0]
    if not 0 <= callback_size <= 32 or len(body) != offset + 4 + callback_size:
        raise ValueError('角色资料回调长度错误')
    callback = body[offset + 4:]
    # 空回调用于直接查看角色资料；带来源的回调按小端原样返回。
    if callback_size and (callback_size != 8 or
                          struct.unpack_from('<i', callback)[0] not in QUERY_SOURCES):
        raise ValueError('尚未支持该角色资料查询来源')
    actors = struct.unpack_from('>' + 'Q' * count, body, 4)
    return dict(actors=actors, callback=bytes(callback))


def _actor_record(role):
    # 3b115e0的原生空记录为297字节，6个CString按长度前缀变长。
    body = bytearray(297)
    for offset in (12, 60, 117, 122, 140, 145):
        struct.pack_into('>I', body, offset, 1)
        body[offset + 4] = 0
    gender = int.from_bytes(bytes.fromhex(role['model'])[:4], 'big')
    struct.pack_into('>IQ', body, 0, 0, role['actor_id'])
    struct.pack_into('>iiiiiii', body, 17, role['career'], 0, role['level'], gender,
                     role['map_id'], 0, 0)
    body[116] = role['alliance_id']
    struct.pack_into('>i', body, 127, role['family_logo'])
    struct.pack_into('>Q', body, 195, role['family_id'])
    name = role['name'].encode('utf-8')
    strings = ((12, name), (60, name), (117, role['family_name']),
               (122, role['family_word']), (140, b''), (145, b''))
    shift = 0
    for offset, value in strings:
        encoded = struct.pack('>I', len(value) + 1) + value + b'\0'
        current_offset = offset + shift
        body[current_offset:current_offset + 5] = encoded
        shift += len(encoded) - 5
    return bytes(body)


def build_result(roles, callback):
    body = struct.pack('>i', len(roles)) + b''.join(_actor_record(role) for role in roles)
    return response(QUERY_RSP, body + struct.pack('>i', len(callback)) + callback)
