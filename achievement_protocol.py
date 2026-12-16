"""Original achievement and role charm packets."""

import struct

from skill_protocol import request_body, response

COMPLETE_REQ = 0x1D6D
BATCH_COMPLETE_REQ = 0x1D77
MAX_BATCH = 20
MAX_REFRESH = 200
MAX_COMPLETIONS = 7000


def decode_completion(mid, inner, actor):
    body = request_body(mid, inner)
    if int.from_bytes(inner[16:24], 'big') != actor:
        raise ValueError('Achievement request actor mismatch')
    if mid == COMPLETE_REQ:
        if len(body) != 4:
            raise ValueError('Achievement request length')
        return struct.unpack('>I', body)
    if len(body) < 4:
        raise ValueError('Achievement batch count missing')
    count, = struct.unpack_from('>i', body)
    if not 0 <= count <= MAX_BATCH or len(body) != 4 + 4 * count:
        raise ValueError('Achievement batch length')
    return struct.unpack_from(f'>{count}I', body, 4)


def _levels(levels):
    if len(levels) > 8:
        raise ValueError('Achievement level count exceeds original limit')
    return struct.pack('>i', len(levels)) + b''.join(struct.pack('>iii', *row) for row in levels)


def build_initial(completed, *, levels=(), total_points=0, total_score=0, requirements=()):
    if len(completed) > MAX_COMPLETIONS:
        raise ValueError('Achievement completion count exceeds original limit')
    if len(requirements) > 5700:
        raise ValueError('Achievement requirement count exceeds original limit')
    body = struct.pack('>III', total_points, total_score, len(completed))
    body += b''.join(struct.pack('>II', aid, stamp) for aid, stamp in sorted(completed.items()))
    return response(0x1D6B, body + _levels(levels) + struct.pack('>I', len(requirements))
                    + b''.join(_requirement(rid, value) for rid, value in requirements))


def build_achievement_complete(achievement_id, completed_at, *, total_points, total_score, error=0, levels=()):
    values = (achievement_id, completed_at, total_points, total_score)
    if achievement_id == 0 or any(type(value) is not int or not 0 <= value < 2**32 for value in values):
        raise ValueError('Achievement completion field bounds')
    body = struct.pack('>IiIII', achievement_id, error, completed_at, total_points, total_score)
    return response(0x1D6E, body + _levels(levels))


def build_batch_complete(rows, *, levels=(), total_points=0, total_score=0):
    if len(rows) > MAX_BATCH:
        raise ValueError('Achievement batch exceeds original limit')
    body = struct.pack('>i', len(rows)) + b''.join(struct.pack('>IiI', *row) for row in rows)
    return response(0x1D78, body + struct.pack('>II', total_points, total_score) + _levels(levels))


def _requirement(requirement_id, value):
    if type(requirement_id) is not int or not 0 < requirement_id < 2**32 or type(value) is not int or not 0 <= value < 2**64:
        raise ValueError('Achievement requirement field bounds')
    return struct.pack('>Ii', requirement_id, int(value > 0xffffffff)) + struct.pack('>Q' if value > 0xffffffff else '>I', value)


def build_requirement_value(requirement_id, value):
    return response(0x1D6C, _requirement(requirement_id, value))


def build_level_reward(error, levels):
    return response(0x1D76, struct.pack('>i', error) + _levels(levels))


def build_compare(actor, completed, total_points, *, error=0):
    latest = sorted(completed.items(), key=lambda row: (row[1], row[0]), reverse=True)[:5]
    return response(0x1D70, struct.pack('>QiIII', actor, error, total_points, len(completed), len(latest))
                    + b''.join(struct.pack('>II', aid, stamp) for aid, stamp in latest))


def build_worldwide(records):
    if len(records) > 85:
        raise ValueError('天下第一成就记录数量超过原协议上限')
    mask = [0, 0]
    body = bytearray(struct.pack('>I', len(records)))
    for worldwide_id, stamp, actor, name in records:
        if not 1 <= worldwide_id <= 85:
            raise ValueError('天下第一成就编号错误')
        encoded = name.encode('utf8') + b'\0'
        if not 1 < len(encoded) <= 32:
            raise ValueError('天下第一成就角色名长度错误')
        mask[worldwide_id // 64] |= 1 << (worldwide_id % 64)
        body.extend(struct.pack('>IIQI', worldwide_id, stamp, actor, 1))
        body.extend(struct.pack('>QI', actor, len(encoded)) + encoded + struct.pack('>Q', actor))
    return response(0x1D73, struct.pack('>QQ', *mask) + body)


def build_requirement_refresh(requirements):
    if not 0 < len(requirements) <= MAX_REFRESH:
        raise ValueError('Achievement refresh count bound')
    return response(0x1D79, struct.pack(f'>i{len(requirements)}I', len(requirements), *requirements))


def build_charm_sync(increment, total):
    return response(0x11F6, struct.pack('>QQ', increment, total))
