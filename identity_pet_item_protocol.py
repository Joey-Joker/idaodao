"""原PET48DB tag10/11；3915840/38F6BB0请求，39A0950响应。"""
import struct
from skill_protocol import request_body,response

def decode_request(mid,inner,actor):
    if mid!=0x48db or int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('pet item request identity')
    body=request_body(mid,inner)
    if not body or body[0]not in(10,11):raise ValueError('pet item request tag')
    tag=body[0]
    if len(body)!=(17 if tag==10 else 13):raise ValueError('pet item request length')
    rid,tid=struct.unpack_from('>Qi',body,1)
    count=struct.unpack_from('>i',body,13)[0]if tag==10 else 1
    return dict(action='pet_vitality_item'if tag==10 else'pet_life_item',tag=tag,rid=rid,template_id=tid,count=count)

def reply(tag,rid,*,error=0):
    if tag not in(10,11):raise ValueError('pet item reply tag')
    return response(0x48dc,struct.pack('>iBQ',error,tag,rid))
