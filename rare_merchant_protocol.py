"""原359E/359F商人数据、35A2/35A3赠礼与35AB好感通知。"""
import struct
from skill_protocol import request_body,response
from rare_merchant_rules import merchants,view

DATA = 0x359e
GIFT = 0x35a2
WILD = 0x35b0
REQUESTS = {DATA,GIFT,WILD}


def decode(mid,inner,actor):
    body = request_body(mid,inner)
    if int.from_bytes(inner[16:24],'big') != actor:
        raise ValueError('奇珍商人请求角色不匹配')
    if mid == DATA:
        if body != bytes(4):
            raise ValueError('奇珍商人查询长度错误')
        return ()
    if mid == WILD:
        if body != bytes(1):
            raise ValueError('奇珍商人定位查询长度或参数错误')
        return ()
    if len(body) != 8:
        raise ValueError('奇珍商人赠礼长度错误')
    npc,position = struct.unpack('>ii',body)
    if npc not in merchants() or not 0 <= position < 300:
        raise ValueError('奇珍商人或赠礼槽位错误')
    return npc,position


def info(state,now):
    from rare_wish_protocol import core
    body = core(state,now)+struct.pack('>i',len(merchants()))
    for npc in merchants():
        row = view(state.rare_merchants,npc,now)
        body += struct.pack('>ihBi',npc,row['favor'],row['gifts'],row['week'])
    return response(DATA+1,body+struct.pack('>ih',0,0))


def locations():
    from rare_merchant_rules import resources
    body = struct.pack('>ii',1,len(merchants()))
    for npc,route in zip(merchants(),resources()['local_placement_routes'],strict=True):
        body += struct.pack('>4i',npc,route,1,2**31-1)
    return response(WILD+1,body)


def result(error,npc,position):
    return response(GIFT+1,struct.pack('>iii',error,npc,position))


def favor(npc,value):
    return response(0x35ab,struct.pack('>ih',npc,value))
