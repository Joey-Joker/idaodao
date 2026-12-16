"""返场活动原生协议；字段与消息映射证据见 static/encore。"""
import struct
from native_items import response

INFO_REQ, INFO_RSP = 0x1159, 0x115a
EXPLORE_REQ, EXPLORE_RSP = 0x115b, 0x115c
WISH_REQ, WISH_RSP = 0x115d, 0x115e
LIST_REQ, LIST_RSP = 0x115f, 0x1160
SCORE_REQ, SCORE_RSP = 0x3f9, 0x3fa
CLAIM_REQ, CLAIM_RSP = 0x3fb, 0x3fc


def decode_request(inner, actor):
    if len(inner) < 28:
        raise ValueError('返场请求头不完整')
    size, mid = struct.unpack_from('>II', inner)
    if (size != len(inner) or mid not in (INFO_REQ, EXPLORE_REQ, WISH_REQ, LIST_REQ, SCORE_REQ, CLAIM_REQ)
            or int.from_bytes(inner[16:24], 'big') != actor
            or int.from_bytes(inner[24:28], 'big') != mid):
        raise ValueError('返场请求身份、消息号或长度不符')
    body = inner[28:]
    if mid in (INFO_REQ, LIST_REQ, SCORE_REQ):
        if len(body) != 1:
            raise ValueError('返场查询保留字段长度不符')
        return mid, (body[0],)
    if mid == CLAIM_REQ:
        if len(body) != 16:
            raise ValueError('返场次数奖励请求长度不符')
        return mid, struct.unpack('>iiq', body)
    if mid == EXPLORE_REQ:
        if len(body) != 12:
            raise ValueError('返场探索字段长度不符')
        return mid, struct.unpack('>iii', body)
    if len(body) < 4:
        raise ValueError('返场许愿数量缺失')
    count = struct.unpack_from('>i', body)[0]
    if not 0 <= count <= 3 or len(body) != 4 + count * 4:
        raise ValueError('返场许愿列表长度或数量不符')
    return mid, struct.unpack_from('>' + count * 'i', body, 4)


def build_info(session_id, total, garments, last_wishes, wishes, season_id, error=0):
    # garment: 配置ID、拼图位图(u32)、保底次数、拼图完成次数。
    if len(garments) > 2000 or len(last_wishes) > 3 or len(wishes) > 3:
        raise ValueError('返场基础信息超过原生数组上限')
    body = bytearray(struct.pack('>4i', error, session_id, total, len(garments)))
    for garment in garments:
        body.extend(struct.pack('>iIii', *garment))
    for pool in (last_wishes, wishes):
        body.extend(struct.pack('>i', len(pool)))
        for config_id in pool:
            body.extend(struct.pack('>i', config_id))
    body.extend(struct.pack('>i', season_id))
    return response(INFO_RSP, bytes(body))


def build_explore(config_id, custom, count, bitmap, items, guarantee, completed, error=0):
    if len(items) > 10:
        raise ValueError('返场探索奖励超过原生数组上限')
    body = bytearray(struct.pack('>4iIi', error, config_id, custom, count, bitmap, len(items)))
    for item_id, item_count in items:
        body.extend(struct.pack('>ii', item_id, item_count))
    body.extend(struct.pack('>ii', guarantee, completed))
    return response(EXPLORE_RSP, bytes(body))


def build_wish(error=0):
    return response(WISH_RSP, struct.pack('>i', error))


def build_list(garments, error=0):
    if len(garments) > 2000:
        raise ValueError('返场许愿信息超过原生数组上限')
    body = bytearray(struct.pack('>ii', error, len(garments)))
    for garment in garments:
        body.extend(struct.pack('>iIii', *garment))
    return response(LIST_RSP, bytes(body))


def build_scores(records):
    # 原协议以数组下标表示积分类型，条目为积分、已领阶段、刷新时间、周期奖励积分。
    if len(records) > 14 or any(len(row[1]) > 36 for row in records):
        raise ValueError('原生积分数组超过上限')
    body = bytearray(struct.pack('>i', len(records)))
    for score, stages, refreshed, cycle in records:
        body.extend(struct.pack('>qi', score, len(stages)))
        for stage in stages:
            body.extend(struct.pack('>i', stage))
        body.extend(struct.pack('>iq', refreshed, cycle))
    return response(SCORE_RSP, bytes(body))


def build_claim(stage, error=0, *, score_type=10):
    return response(CLAIM_RSP, struct.pack('>iii', error, score_type, stage))
