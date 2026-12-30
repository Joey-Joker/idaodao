"""排行榜历史版本、雕像和批量名次查询；字段证据见 static/ranking_queries_evidence_20261125.txt。"""
import struct

from skill_protocol import request_body, response

SUMMARY, PERIOD, BATCH = 0x38B9, 0x38BD, 0x38BF
REQUESTS = frozenset((SUMMARY, PERIOD, BATCH))
MAX_BOARDS, MAX_VERSIONS, MAX_BATCH, MAX_ACTORS = 35, 12, 253, 20
VERSION_RUNTIME, VERSION_SNAPSHOT = 1, 2


def decode_request(mid, inner, actor_id):
    """返回汇总榜号元组、周期 (榜号, 类型)，或批量查询元组；保留顺序和重复项。"""
    if mid not in REQUESTS:
        raise ValueError('非排行榜补充查询')
    body = request_body(mid, inner)
    if int.from_bytes(inner[16:24], 'big') != actor_id:
        raise ValueError('排行榜补充查询角色不符')
    if mid == PERIOD:
        if len(body) != 8:
            raise ValueError('排行榜雕像查询必须为 8 字节')
        return struct.unpack('>Ii', body)
    if len(body) < 4:
        raise ValueError('排行榜补充查询缺少数量')
    count = struct.unpack_from('>i', body)[0]
    maximum, width = (MAX_BOARDS, 4) if mid == SUMMARY else (MAX_BATCH, 8)
    if not 0 <= count <= maximum or len(body) != 4 + count * width:
        raise ValueError('排行榜补充查询数量或长度错误')
    if mid == SUMMARY:
        return struct.unpack(f'>{count}i', body[4:])
    return tuple(struct.iter_unpack('>Ii', body[4:]))


def build_summary(items, *, result=0):
    """38BA: iRet, dwSize, (dwType, dwSize, (iVersion, iCreate_time, iRank_id)[])[]。"""
    items = tuple(items)
    if len(items) > MAX_BOARDS:
        raise ValueError('排行榜汇总最多 35 个榜')
    body = bytearray(struct.pack('>iI', result, len(items)))
    for board, versions in items:
        versions = tuple(versions)
        if len(versions) > MAX_VERSIONS:
            raise ValueError('单榜最多 12 个版本')
        body.extend(struct.pack('>II', board, len(versions)))
        for version in versions:
            body.extend(struct.pack('>iii', *version))
    return response(SUMMARY + 1, body)


def _cstring(value):
    raw = value.encode('utf-8') if isinstance(value, str) else value
    if len(raw) > 31 or b'\0' in raw:
        raise ValueError('排行榜角色或帮派名必须为至多 31 字节且不含 NUL')
    return struct.pack('>I', len(raw) + 1) + raw + b'\0'


def encode_actor(actor_id, name, server_id, appearance, alliance_id,
                 puppet_gender_changed, clan_name, sister_appearance):
    """3A18840 实例；外观参数是现有 3931DB0 / 3960A40 子协议的完整编码。"""
    return (struct.pack('>Q', actor_id) + _cstring(name)
            + struct.pack('>i', server_id) + appearance
            + struct.pack('>BB', alliance_id, puppet_gender_changed)
            + _cstring(clan_name) + sister_appearance)


def build_period(board, ver_type, instances, refresh_time):
    """38BE: dwType, iVer_type, iInst_cnt, 实例[], iRefresh_time；无 iRet。"""
    instances = tuple(instances)
    if len(instances) > MAX_ACTORS:
        raise ValueError('排行榜雕像最多 20 个实例')
    body = (struct.pack('>Iii', board, ver_type, len(instances))
            + b''.join(instances) + struct.pack('>i', refresh_time))
    return response(PERIOD + 1, body)


def build_batch(items):
    """38C0: iRank_cnt, (dwType:u32, iVer_type:i32, nRank_id:u16)[]；无 iRet。"""
    items = tuple(items)
    if len(items) > MAX_BATCH:
        raise ValueError('排行榜批量名次最多 253 项')
    body = struct.pack('>i', len(items))
    body += b''.join(struct.pack('>IiH', *item) for item in items)
    return response(BATCH + 1, body)


def handle(mid, inner, actor_id, source):
    """主线在统一读取快照/锁内传入 source：

    versions(board) -> (version, create_time, rank_id) 序列；
    period_actors(board, ver_type) -> (encode_actor 实例序列, refresh_time)；
    self_rank(board, ver_type) -> 本人名次 u16（未上榜为 0）。
    周期、历史版本和空榜策略由共享数据源决定，协议层不生成替代值。
    """
    if mid not in REQUESTS:
        return None
    try:
        query = decode_request(mid, inner, actor_id)
    except ValueError:
        return []
    if mid == SUMMARY:
        return [build_summary((board & 0xFFFFFFFF, source.versions(board)) for board in query)]
    if mid == PERIOD:
        board, ver_type = query
        instances, refresh_time = source.period_actors(board, ver_type)
        return [build_period(board, ver_type, instances, refresh_time)]
    return [build_batch((board, ver_type, source.self_rank(board, ver_type))
                        for board, ver_type in query)]
