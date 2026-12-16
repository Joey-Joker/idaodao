"""原7216权威格子通知：两组最多1000条的13/21字节记录。"""
import struct

from skill_protocol import response


SYNC = 0x7216
MAX_CUBES = MAX_BORDERS = 1000
I32 = struct.Struct('>i')
CUBE = struct.Struct('>Q5B')
BORDER = struct.Struct('>iQBQ')


def sync(cubes, borders=()):
    if len(cubes)>MAX_CUBES or len(borders)>MAX_BORDERS:
        raise ValueError('别业权威格子通知超过原协议容量')
    return response(SYNC,I32.pack(len(cubes))+b''.join(CUBE.pack(*row) for row in cubes)
                    +I32.pack(len(borders))+b''.join(BORDER.pack(*row) for row in borders))


def decode_sync(payload):
    position=0
    def take(record):
        nonlocal position
        if position+record.size>len(payload):
            raise ValueError('别业权威格子通知字段不完整')
        row=record.unpack_from(payload,position);position+=record.size
        return row
    def array(record,maximum):
        count,=take(I32)
        if not 0<=count<=maximum:
            raise ValueError('别业权威格子通知超过原协议容量')
        return tuple(take(record) for _ in range(count))
    cubes=array(CUBE,MAX_CUBES);borders=array(BORDER,MAX_BORDERS)
    if position!=len(payload):
        raise ValueError('别业权威格子通知含多余字段')
    return cubes,borders
