"""原674E/6750会员身份倍率请求，674F通知及6751成员选择同步。"""
import struct
from skill_protocol import request_body,response

ASK_REQ,ASK_NOTIFY=0x674e,0x674f
SELECT_REQ,SELECT_SYNC=0x6750,0x6751
REQUESTS=(ASK_REQ,SELECT_REQ)

def decode(mid,inner,actor):
    body=request_body(mid,inner)
    if int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('会员倍率请求角色不符')
    if mid==ASK_REQ:
        if len(body)<47:raise ValueError('会员倍率询问字段不足')
        module,multiple=struct.unpack_from('>iB',body);count=body[45]
        if count>5 or len(body)!=47+8*count:raise ValueError('会员倍率询问成员数量不符')
        members=list(struct.unpack_from('>'+'Q'*count,body,46))if count else[]
        value=dict(module=module,multiple=multiple,members=members,use_extra=body[-1])
    elif mid==SELECT_REQ:
        if len(body)!=18:raise ValueError('会员倍率选择字段长度不符')
        module,multiple,selected,team,extra=struct.unpack('>iBiQB',body)
        if selected not in(0,1):raise ValueError('会员倍率选择状态不符')
        value=dict(module=module,multiple=multiple,selected=selected,team=team,use_extra=extra)
    else:raise ValueError('未知会员倍率请求')
    if not 0<=value['module']<5 or value['use_extra']not in(0,1):raise ValueError('会员倍率玩法或道具选项不符')
    return value

def notify(module,team,members,leader,multiple,use_extra):
    if len(members)>5:raise ValueError('会员倍率通知成员超出原协议上限')
    body=struct.pack('>iQB',module,team,len(members))
    body+=b''.join(struct.pack('>Q',actor)for actor in members)
    body+=struct.pack('>QBB',leader,multiple,use_extra)+bytes(40)
    return response(ASK_NOTIFY,body)

def sync(module,actor,multiple,selected,use_extra):
    return response(SELECT_SYNC,struct.pack('>iQBiB',module,actor,multiple,selected,use_extra))
