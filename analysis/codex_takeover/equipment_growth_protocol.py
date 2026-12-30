"""精工、琢磨原生协议；规则与事务由共享装备槽持有。

原 union3C1C280 对4330/4336使用同一3C13260，响应使用3926A50。
证据保存在 static/equipment_growth/growth_codecs_native.txt。
"""
import struct
from skill_protocol import request_body,response

REQUESTS=frozenset((0x4330,0x4336))

def decode_request(mid,raw,actor):
    if mid not in REQUESTS:return None
    if len(raw)<28 or int.from_bytes(raw[16:24],'big')!=actor:raise ValueError('Foreign equipment growth request')
    body=request_body(mid,raw)
    if len(body)!=7:raise ValueError('Equipment growth request must have seven bytes')
    slot,container,position,count=struct.unpack('>HBHH',body)
    if slot>=13 or count==0:raise ValueError('Invalid equipment growth slot or material count')
    return dict(action='jinggong'if mid==0x4330 else'zhuomo',slot=slot,
        material_container=container,material_position=position,count=count)

def upgrade_response(action,slot,ret=0):
    if action not in ('jinggong','zhuomo'):raise ValueError('Unknown equipment growth operation')
    if type(slot)is not int or not 0<=slot<13:raise ValueError('Invalid equipment growth slot')
    if type(ret)is not int or not -(2**31)<=ret<2**31:raise ValueError('Invalid equipment growth return code')
    return response(0x4331 if action=='jinggong'else 0x4337,struct.pack('>iH',ret,slot))
