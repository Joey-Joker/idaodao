"""原别业家具灯光与旋转状态协议；颜色以实体记录为唯一来源。"""
from dataclasses import dataclass
import struct

from housing_placement_protocol import ENTITY_STATUS, STATUS_ROW
from housing_villa_protocol import body
from skill_protocol import response


SAVE_VERSION = 267
REQUEST, REPLY = 0x71B7, 0x71B8
ROW = struct.Struct('>iiQQ4siB')


@dataclass(frozen=True)
class Status:
    operation: int
    version: int
    entity: int
    color: bytes
    speed: int
    direction: int


def decode(actor, packet):
    payload = body(REQUEST, actor, packet)
    if len(payload) != ROW.size:
        raise ValueError('别业家具状态请求长度无效')
    operation, version, entity, status_entity, color, speed, direction = ROW.unpack(payload)
    if entity != status_entity:
        raise ValueError('别业家具状态编号不一致')
    return Status(operation, version, entity, color, speed, direction)


def reply(command, version, error=0):
    return response(REPLY, struct.pack('>iiiQ', command.operation, version, error, command.entity))


def entries(layout, placed):
    return tuple((rid, placed[rid].color, speed, direction)
                 for rid, speed, direction in layout.get('statuses', ()))


def sync(rows):
    if len(rows) > 1000:
        raise ValueError('别业家具状态同步超过原协议容量')
    return response(ENTITY_STATUS, struct.pack('>i', len(rows))
                    + b''.join(STATUS_ROW.pack(*row) for row in rows))
