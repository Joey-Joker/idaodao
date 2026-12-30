"""原帮派醉侠伤害榜、跨帮列表、积分和召唤协议。"""
import struct

from build_create_role_probe import cs
from skill_protocol import request_body, response

DAMAGE_REQ, DAMAGE_SYNC = 0x2600, 0x2601
CHALLENGE_REQ, CHALLENGE_RSP = 0x2604, 0x2605
CHALLENGE_LIST_REQ, CHALLENGE_LIST_RSP = 0x2606, 0x2607
CHALLENGE_QUIT_REQ, CHALLENGE_QUIT_RSP = 0x2608, 0x2609
SCORE_REQ, SCORE_RSP = 0x2696, 0x2697
SUMMON_REQ, SUMMON_RSP = 0x26d0, 0x26d1


def check_request(mid, inner, actor):
    body = request_body(mid, inner)
    if int.from_bytes(inner[16:24], 'big') != actor:
        raise ValueError('无效醉侠请求')
    if mid in (DAMAGE_REQ, CHALLENGE_REQ):
        if len(body) != 8:
            raise ValueError('无效醉侠请求')
        return int.from_bytes(body, 'big')
    if mid == CHALLENGE_LIST_REQ and len(body) == 1:
        return
    if body != b'\0':
        raise ValueError('无效醉侠请求')


def _damage_row(actor, name, family, family_name, current, period, refreshed, started):
    return (struct.pack('>Q', actor) + cs(name.encode('utf-8')) + struct.pack('>Q', family)
            + cs(family_name.encode('utf-8')) + struct.pack('>iqqii', 0, current, period, refreshed, started))


def damage_packet(family=0, family_name='', rows=(), *, outside=(), visitor=None, error=0):
    count = len(rows) + len(outside)
    if count > 185 or error and (count or visitor):
        raise ValueError('无效醉侠伤害榜')
    body = bytearray(struct.pack('>iiQ', error, count, family))
    ranked = [(actor, name, family, family_name, *score) for actor, name, *score in rows]
    ranked.extend(outside)
    for row in sorted(ranked, key=lambda row: (-row[5], row[0])):
        body += _damage_row(*row)
    # 原解码器在跨帮标记为 0 时仍读取一条完整的跨帮伤害记录。
    if visitor is None:
        body += bytes(1 + 8) + cs(b'') + bytes(8) + cs(b'') + bytes(28)
    else:
        body += b'\1' + _damage_row(*visitor)
    return response(DAMAGE_SYNC, bytes(body))


def challenge_list_packet(cost=0, rows=(), *, selected=0, name='', error=0):
    if len(rows) > 200 or error and rows:
        raise ValueError('无效醉侠跨帮挑战列表')
    body = bytearray(struct.pack('>iiQ', error, cost, selected) + cs(name.encode('utf-8'))
                     + struct.pack('>ii', 0, len(rows)))
    for target, level, target_name in rows:
        body += struct.pack('>Qi', target, level) + cs(target_name.encode('utf-8'))
    return response(CHALLENGE_LIST_RSP, bytes(body))


def challenge_result(family=0, *, error=0):
    return response(CHALLENGE_RSP, struct.pack('>iQ', error, family))


def challenge_quit_result(error=0):
    return response(CHALLENGE_QUIT_RSP, struct.pack('>i', error))


def score_packet(scores, *, error=0):
    rows = sorted(scores.items(), key=lambda row: (-row[1], row[0]))
    if len(rows) > 180 or error and rows:
        raise ValueError('无效醉侠积分榜')
    body = struct.pack('>iii', error, sum(scores.values()), len(rows))
    for actor, score in rows:
        body += struct.pack('>Qii', actor, score, 0)
    return response(SCORE_RSP, body)


def summon_packet(error=0):
    return response(SUMMON_RSP, struct.pack('>i', error))
