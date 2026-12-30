"""活动日历原生消息；静态字段证据见 static/calendar/protocol_*。"""
import struct
from native_items import response

INFO_REQ, INFO_RSP = 0x6b09, 0x6b0a
SET_TIME_REQ, SET_TIME_RSP, TIME_NTF = 0x6b0b, 0x6b0c, 0x6b0d
QUERY_TIME_REQ, QUERY_TIME_RSP = 0x6b0e, 0x6b0f
SET_SETTINGS_REQ, SET_SETTINGS_RSP = 0x6b10, 0x6b11
GET_SETTINGS_REQ, GET_SETTINGS_RSP = 0x6b12, 0x6b13
REQUEST_IDS = (INFO_REQ, SET_TIME_REQ, QUERY_TIME_REQ, SET_SETTINGS_REQ, GET_SETTINGS_REQ)
WEEKLY_COMPLETE_REQ, WEEKLY_COMPLETE_RSP = 0x2012, 0x2013
WEEKLY_REWARD_REQ, WEEKLY_REWARD_RSP = 0x2014, 0x2015
WEEKLY_REQ, WEEKLY_RSP = 0x2018, 0x2019
CHALLENGE_SYNC = 0x2009


def decode_request(inner, actor):
    if len(inner) < 28:
        raise ValueError('活动日历请求头不完整')
    size, mid = struct.unpack_from('>II', inner)
    if (size != len(inner) or mid not in REQUEST_IDS
            or int.from_bytes(inner[16:24], 'big') != actor
            or int.from_bytes(inner[24:28], 'big') != mid):
        raise ValueError('活动日历请求身份、消息号或长度不符')
    body = inner[28:]
    if mid in (INFO_REQ, QUERY_TIME_REQ, GET_SETTINGS_REQ):
        if len(body) != 1:
            raise ValueError('活动日历查询保留字段长度不符')
        return mid, (body[0],)
    if mid == SET_TIME_REQ:
        if len(body) != 11:
            raise ValueError('活动提醒时间字段长度不符')
        return mid, struct.unpack('>iiBBB', body)
    if len(body) < 4:
        raise ValueError('活动提醒设置数量缺失')
    count = struct.unpack_from('>i', body)[0]
    if not 0 <= count <= 128 or len(body) != 4 + count * 20:
        raise ValueError('活动提醒设置数量或长度不符')
    return mid, tuple(struct.unpack_from('>5i', body, 4 + i * 20) for i in range(count))


def build_info(rows):
    # 每条为(type,used,total,remain,start六字节,end六字节,extra)。
    # type3的extra是商城货架号，type4的extra是任务组号；其他类型无extra字段。
    if len(rows) > 64:
        raise ValueError('活动日历条目超过原生上限')
    body = bytearray(struct.pack('>i', len(rows)))
    for activity_type, used, total, remain, start, end, extra in rows:
        body.extend(struct.pack('>4i12B', activity_type, used, total, remain, *start, *end))
        if activity_type in (3, 4):
            body.extend(struct.pack('>i', extra))
    return response(INFO_RSP, bytes(body))


def build_set_time(error=0):
    return response(SET_TIME_RSP, struct.pack('>i', error))


def build_time_notice(activity_type, weekday, hour, minute):
    return response(TIME_NTF, struct.pack('>iBBB', activity_type, weekday, hour, minute))


def build_times(rows):
    if len(rows) > 64:
        raise ValueError('活动提醒时间超过原生上限')
    return response(QUERY_TIME_RSP, struct.pack('>i', len(rows)) + b''.join(struct.pack('>iiBBB', *row) for row in rows))


def build_settings(rows, *, setting=False, error=0):
    if len(rows) > 128:
        raise ValueError('活动提醒设置超过原生上限')
    body = struct.pack('>i', len(rows)) + b''.join(struct.pack('>5i', *row) for row in rows)
    if setting:
        body = struct.pack('>i', error) + body
    return response(SET_SETTINGS_RSP if setting else GET_SETTINGS_RSP, body)


def build_weekly(statuses, levels, *, level_min, level_max, through_time,
                 active_limit, updated, experience, last_experience,
                 request_time, quests=(), alliance_claimed=0):
    if len(statuses) > 500 or len(levels) > 200 or len(quests) > 8:
        raise ValueError('每周目标数据超过原生数组上限')
    body = bytearray()
    for rows in (statuses, levels):
        body.extend(struct.pack('>i', len(rows)))
        for row in rows:
            body.extend(struct.pack('>iB', *row))
    body.extend(struct.pack('>8i', level_min, level_max, through_time, active_limit,
                            updated, experience, last_experience, request_time))
    body.extend(struct.pack('>i', len(quests)))
    for row in quests:
        body.extend(struct.pack('>ii', *row))
    body.extend(struct.pack('>B', alliance_claimed))
    return response(WEEKLY_RSP, bytes(body))


def build_challenge_states(challenges, groups):
    # 原字段为(challenge_id,cur_state)及(group_id,picked_reward)，不是统计累计值。
    if len(challenges) > 1800 or len(groups) > 400:
        raise ValueError('挑战状态超过原生数组上限')
    body = bytearray()
    for rows in (challenges, groups):
        body.extend(struct.pack('>i', len(rows)))
        for row in rows:
            body.extend(struct.pack('>ii', *row))
    return response(CHALLENGE_SYNC, bytes(body))


def decode_weekly_request(inner, actor):
    from skill_protocol import request_body
    if len(inner) < 28:
        raise ValueError('每周目标请求头不完整')
    mid = int.from_bytes(inner[4:8], 'big')
    if mid not in (WEEKLY_REQ, WEEKLY_COMPLETE_REQ, WEEKLY_REWARD_REQ):
        raise ValueError('每周目标请求类型不符')
    body = request_body(mid, inner)
    if int.from_bytes(inner[16:24], 'big') != actor or len(body) != 4:
        raise ValueError('每周目标请求身份或字段长度不符')
    return mid, struct.unpack('>i', body)[0]


def build_weekly_result(mid, identity, error=0):
    if mid not in (WEEKLY_COMPLETE_RSP, WEEKLY_REWARD_RSP):
        raise ValueError('每周目标结果类型不符')
    return response(mid, struct.pack('>ii', identity, error))
