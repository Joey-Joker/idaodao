"""原别业独立家具缩放请求与回执。"""
from dataclasses import dataclass
import struct

from housing_villa_protocol import body
from skill_protocol import response


SAVE_VERSION = 266
REQUEST, REPLY = 0x71B3, 0x71B4
ROW = struct.Struct('>iiQBB')


@dataclass(frozen=True)
class Scale:
    operation: int
    version: int
    entity: int
    value: int
    negative: int


def decode(actor, packet):
    payload = body(REQUEST, actor, packet)
    if len(payload) != ROW.size:
        raise ValueError('别业家具缩放请求长度无效')
    return Scale(*ROW.unpack(payload))


def reply(command, version, error=0):
    return response(REPLY, struct.pack('>iiiQ', command.operation, version, error, command.entity))
