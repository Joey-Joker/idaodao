"""原7E5F至7E65魅力领奖、置顶和分类同步。"""
import struct

from skill_protocol import request_body, response

PROGRESS = 0x7E5F
LEVEL = 0x7E61
PIN = 0x7E63
INFO = 0x7E65
REQUESTS = {PROGRESS, LEVEL, PIN}


def decode(mid, inner, actor):
    body = request_body(mid, inner)
    if int.from_bytes(inner[16:24], 'big') != actor:
        raise ValueError('魅力请求角色不匹配')
    if mid == PROGRESS:
        if len(body) < 4:
            raise ValueError('魅力领奖数量缺失')
        count, = struct.unpack_from('>i', body)
        if not 0 <= count <= 50 or len(body) != 4 + 4 * count:
            raise ValueError('魅力领奖数量或长度错误')
        return struct.unpack_from(f'>{count}i', body, 4)
    if len(body) != (8 if mid == PIN else 4):
        raise ValueError('魅力请求长度错误')
    result = struct.unpack('>ii' if mid == PIN else '>i', body)
    if mid == PIN and result[1] not in (0, 1):
        raise ValueError('魅力置顶标记错误')
    return result


def progress_result(error, ids):
    return response(PROGRESS + 1, struct.pack(f'>ii{len(ids)}i', error, len(ids), *ids))


def level_result(error, kind, claimed):
    return response(LEVEL + 1, struct.pack('>iii', error, kind, claimed))


def pin_result(error, aid, flag):
    return response(PIN + 1, struct.pack('>iii', error, aid, flag))


def info(state):
    from charm_catalog import level, values
    main, series = values(state)
    data = state.charm
    progress = data.get('progress', ())
    body = struct.pack(f'>i{len(progress)}ii', len(progress), *progress, 5)
    for kind, amount in enumerate(main):
        pins = data.get('pins', {}).get(str(kind), ())
        body += struct.pack(f'>iQiii{len(pins)}i', kind, amount, level(kind, main, series)['nLevel'],
                            data.get('levels', {}).get(str(kind), 0), len(pins), *pins)
    body += struct.pack('>i', len(series))
    body += b''.join(struct.pack('>iQ', kind, amount) for kind, amount in sorted(series.items()))
    return response(INFO, body)
