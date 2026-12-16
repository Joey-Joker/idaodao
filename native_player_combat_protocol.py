"""原玩家 PK／切磋编码；关系授权和保护判定由会话所有者负责。

依据 static/skill_semantics/player_pk_source_audit_20261116.json。
"""
from dataclasses import dataclass
import struct

from native_items import response

PK_MODE_REQUEST = 0xC78
PK_MODE_RESULT = 0xC77
PK_UPDATE = 0xDA3
DUEL_ACTION = 0x4650
DUEL_RESULT = 0x4651
DUEL_EVENT = 0x4652
REQUESTS = frozenset((PK_MODE_REQUEST, DUEL_ACTION))
MAX_FOES = 80


def _integer(value, low, high, field):
    if type(value) is not int or not low <= value <= high:
        raise ValueError('原玩家对战字段范围：' + field)
    return value


def decode_request(mid, packet, actor):
    """接收完整 28 B 请求头，严格绑定当前连接角色。"""
    _integer(actor, 1, 2**64 - 1, 'actor')
    if mid not in REQUESTS:
        raise ValueError('未支持的原玩家对战请求')
    size = 4 if mid == PK_MODE_REQUEST else 9
    if type(packet) is not bytes or len(packet) != 28 + size:
        raise ValueError('原玩家对战请求长度')
    length, outer, zero, tick, rid, selector = struct.unpack_from('>IIIIQI', packet)
    if (length, outer, zero, rid, selector) != (len(packet), mid, 0, actor, mid):
        raise ValueError('原玩家对战请求头／角色不匹配')
    if mid == PK_MODE_REQUEST:
        # 原请求是有符号 i32；允许哪些模式由上层策略决定。
        return dict(mode=struct.unpack_from('>i', packet, 28)[0])
    action, peer = struct.unpack_from('>BQ', packet, 28)
    _integer(action, 0, 2, 'action')
    _integer(peer, 1, 2**64 - 1, 'peer')
    return dict(action=action, peer=peer)


def mode_result(result, mode):
    _integer(result, -2**31, 2**31 - 1, 'result')
    _integer(mode, -2**31, 2**31 - 1, 'mode')
    return response(PK_MODE_RESULT, struct.pack('>ii', result, mode))


@dataclass(frozen=True)
class PkInfo:
    mode: int
    pk_value: int
    temp_name: int
    temp_time: int
    rule_state: int
    alliance_flag: int
    identity: int
    peace: int
    maincity_protect: int
    monster_security_zone: int
    foes: tuple = ()


def pk_info(info):
    """原 stPk_info，可嵌入 579；保留所有字段和仇人顺序。"""
    for field in ('mode', 'temp_name', 'alliance_flag', 'identity', 'peace',
                  'maincity_protect', 'monster_security_zone'):
        _integer(getattr(info, field), 0, 255, field)
    _integer(info.pk_value, 0, 65535, 'pk_value')
    _integer(info.temp_time, 0, 65535, 'temp_time')
    _integer(info.rule_state, -128, 127, 'rule_state')
    _integer(len(info.foes), 0, MAX_FOES, 'foe_count')
    for foe in info.foes:
        _integer(foe, 1, 2**64 - 1, 'foe')
    return struct.pack('>BHBHbBBBBBB', info.mode, info.pk_value, info.temp_name,
                       info.temp_time, info.rule_state, info.alliance_flag,
                       info.identity, info.peace, info.maincity_protect,
                       info.monster_security_zone, len(info.foes)) + b''.join(
                           struct.pack('>Q', foe) for foe in info.foes)


def pk_update(actor, info):
    """DA3 单项 type 6；原消费者不安装 peace／monster_security_zone。"""
    _integer(actor, 1, 2**64 - 1, 'actor')
    return response(PK_UPDATE, struct.pack('>QBBB', actor, 1, 0, 6) + pk_info(info))


def duel_result(action, result, peer):
    _integer(action, 0, 2, 'action')
    _integer(result, -2**31, 2**31 - 1, 'result')
    _integer(peer, 1, 2**64 - 1, 'peer')
    return response(DUEL_RESULT, struct.pack('>BiQ', action, result, peer))


def duel_cancel(reason, inviter, invitee):
    """原 event 1：原因、发起者、被邀请者，双方顺序保持一致。"""
    _integer(reason, -2**31, 2**31 - 1, 'reason')
    _integer(inviter, 1, 2**64 - 1, 'inviter')
    _integer(invitee, 1, 2**64 - 1, 'invitee')
    return response(DUEL_EVENT, struct.pack('>BiQQ', 1, reason, inviter, invitee))


def duel_event(event, peer, *, reason=None):
    _integer(event, 0, 3, 'event')
    _integer(peer, 1, 2**64 - 1, 'peer')
    if event in (0, 2) and reason is None:
        body = struct.pack('>BQ', event, peer)
    elif event == 3:
        # 原结束通知必须包含原因和对手 RID，不能只发送前 5 B。
        _integer(reason, -2**31, 2**31 - 1, 'reason')
        body = struct.pack('>BiQ', event, reason, peer)
    else:
        raise ValueError('未支持的原切磋事件或字段组合')
    return response(DUEL_EVENT, body)
