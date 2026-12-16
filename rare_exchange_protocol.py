"""原35A8/35A9/35AA互赠与35AC/35AD累计赠送领奖。"""
import struct
from skill_protocol import request_body,response

SEND = 0x35a8
REWARD = 0x35ac
REQUESTS = {SEND,REWARD}


def decode(mid,inner,actor):
    body = request_body(mid,inner)
    if int.from_bytes(inner[16:24],'big') != actor:
        raise ValueError('奇珍互赠请求角色不匹配')
    if len(body) != (16 if mid==SEND else 4):
        raise ValueError('奇珍互赠请求长度错误')
    return struct.unpack('>Qii' if mid==SEND else '>i',body)


def sent(error,peer,card,item):
    return response(SEND+1,struct.pack('>iQii',error,peer,card,item))


def received(sender,card,item):
    return response(0x35aa,struct.pack('>Qii',sender,card,item))


def reward(error,condition):
    return response(REWARD+1,struct.pack('>ii',error,condition))
