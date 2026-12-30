"""原生D35角色阅历绝对同步；字段由3A8E7D0解码器和3A8E8D0字段打印核对。"""
import struct
from skill_protocol import response

EXP_SYNC = 0xD35

def build_sync(level, current_exp, next_exp, extra_exp, extra_ratio):
    if type(level) is not int or not 1 <= level <= 200:
        raise ValueError('角色阅历等级超出已读取的原表范围')
    for value in (current_exp, next_exp, extra_exp):
        if type(value) is not int or not 0 <= value <= 2**64 - 1:
            raise ValueError('角色阅历必须是原协议64位无符号整数')
    if type(extra_ratio) is not int or not -2**31 <= extra_ratio < 2**31:
        raise ValueError('角色额外阅历比例超出原协议32位范围')
    return response(EXP_SYNC, struct.pack('>iQQQi', level, current_exp, next_exp, extra_exp, extra_ratio))
