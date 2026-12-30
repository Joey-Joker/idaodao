"""原预共建的邀请、确认、退出及状态包。"""
import struct

from skill_protocol import response

CREATE, CREATED, INVITED, CONFIRM, QUIT, QUITTED, LEFT, CONFIRMED = range(0x72AD, 0x72B5)
QUERY, STATUS, STATUS_NOTICE, CHANGE_EVENT = range(0x72B8, 0x72BC)
REQUESTS = frozenset((CREATE, CONFIRM, QUIT, QUERY))
LAND = struct.Struct('>QQ6i')


def roster(members, accepted):
    return b''.join(struct.pack('>Q', actor) for actor in members) + bytes(actor in accepted for actor in members)


def created(kind, members=(), accepted=(), *, end=0, error=0, land_records=()):
    if land_records and len(land_records) != len(members):
        raise ValueError('共建土地记录数量与成员数不一致')
    lands = b''.join(LAND.pack(*record) for record in land_records) if land_records else bytes(LAND.size * len(members))
    return response(CREATED, struct.pack('>BiiH', kind, error, end, len(members))
                    + roster(members, accepted) + lands)


def invited(kind, inviter, members, accepted, end):
    return response(INVITED, struct.pack('>BiiQH', kind, 0, end, inviter, len(members)) + roster(members, accepted))


def status(kind, members=(), accepted=(), *, phase=0, end=0, error=0, notice=False, land_records=()):
    if land_records and len(land_records) != len(members):
        raise ValueError('共建土地记录数量与成员数不一致')
    lands = b''.join(LAND.pack(*record) for record in land_records) if land_records else bytes(LAND.size * len(members))
    return response(STATUS_NOTICE if notice else STATUS,
                    struct.pack('>BiBiH', kind, error, phase, end, len(members)) + roster(members, accepted)
                    + (b'' if notice else lands))


def confirmed(kind, actor, result, members=(), accepted=(), *, error=0):
    # 原消费者0刷新，1显示指定成员拒签，2显示三分钟确认超时。
    return response(CONFIRMED, struct.pack('>BiBQH', kind, error, result, actor, len(members)) + roster(members, accepted))


def quitted(kind, error=0):
    return response(QUITTED, struct.pack('>Bi', kind, error))


def change_event(kind, event):
    return response(CHANGE_EVENT, struct.pack('>BB', kind, event))


def left(kind, departed, remaining):
    return response(LEFT, struct.pack('>Bi', kind, len(departed))
                    + b''.join(struct.pack('>Q', actor) for actor in departed)
                    + struct.pack('>H', len(remaining))
                    + b''.join(struct.pack('>Q', actor) for actor in remaining))
