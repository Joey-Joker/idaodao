"""原现金镖查询、参与选择与余额协议。"""
import struct
from skill_protocol import request_body,response

QUERY, SYNC, OPTION, OPTION_RESULT=0x8c0b,0x8c0c,0x8c0d,0x8c0e

def decode(mid,inner,actor):
    body=request_body(mid,inner)
    if int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('现金镖请求角色不符')
    if mid==QUERY:
        if body!=bytes(4):raise ValueError('现金镖查询应为原生零参数')
        return {}
    if mid!=OPTION or len(body)!=17:raise ValueError('现金镖参与选择长度不符')
    enabled,npc,path_id,dart_id=struct.unpack('>BQii',body)
    if enabled not in(0,1):raise ValueError('现金镖参与选项不符')
    return dict(enabled=enabled,npc=npc,path_id=path_id,dart_id=dart_id)

def balance(coupons):
    # 3A28910: iRet,llMoney,llRob_reward_count,llTotal_get_cash_dart_num,
    # llExpired_cash_coupon_num. 2814AC0 displays total-money-expired.
    if type(coupons)is not int or not 0<=coupons<2**63:raise ValueError('现金镖券余额不符')
    return response(SYNC,struct.pack('>iqqqq',0,0,0,coupons,0))

def option_result(actor,enabled,error=0):
    # 3A474C0 / 29F2EC0: iRet,bUse_cash_dart,ullActor_id.
    return response(OPTION_RESULT,struct.pack('>iBQ',error,enabled,actor))
