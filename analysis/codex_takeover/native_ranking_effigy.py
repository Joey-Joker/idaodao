"""0x38B5/0x38B6 快照名次批量查询；真正的雕像消息是 0x38BD/0x38BE。"""
import struct

from skill_protocol import request_body, response

QUERY, INFO = 0x38B5, 0x38B6
REQUESTS = frozenset((QUERY,))
MAX_TYPES = 20


def decode_query(inner):
    body = request_body(QUERY, inner)
    if len(body) < 4:
        raise ValueError('effigy query count missing')
    count, = struct.unpack_from('>i', body)
    if not 0 <= count <= MAX_TYPES or len(body) != 4 + 4 * count:
        raise ValueError('effigy query count/length')
    return struct.unpack_from(f'>{count}i', body, 4)


def build_info_response(rank_info=(), *, result=0):
    """3a244e0：iRet:i32、iType_num:i32、(iType:i32, nRank_id:i16)。"""
    entries = tuple(rank_info)
    if len(entries) > MAX_TYPES:
        raise ValueError('effigy response exceeds 20 types')
    body = struct.pack('>ii', result, len(entries))
    body += b''.join(struct.pack('>ih', board, rank) for board, rank in entries)
    return response(INFO, body)


def handle(mid, inner, session, *, snapshot_ranks=None):
    """snapshot_ranks 是调用方提供的当前角色快照 {榜型: 名次}；缺快照返回空表。"""
    if mid not in REQUESTS:
        return None
    if session.role is None or not session.active:
        return []
    try:
        boards = decode_query(inner)
    except ValueError:
        return []
    actor = session.role['actor_id']
    if int.from_bytes(inner[16:24], 'big') != actor:
        return []

    # 调用方只提供当前周期对应的结算；不以实时名次或更早历史代替。
    entries = (() if snapshot_ranks is None else
               ((board, snapshot_ranks[board]) for board in boards if board in snapshot_ranks))
    return [build_info_response(entries)]
