"""原生 D36/D3A 每日奖池绝对同步；两种消息均调用 3A8EAD0 解码。"""
import struct
from skill_protocol import response


def _body(values):
    if len(values) != 6 or any(type(v) is not int or not 0 <= v < 2**64 for v in values):
        raise ValueError('原生每日奖池必须包含六个无符号64位整数')
    return struct.pack('>6Q', *values)


def build_exp_pool_sync(values):
    return response(0xD36, _body(values))


def build_xiuwei_pool_sync(values):
    return response(0xD3A, _body(values))
