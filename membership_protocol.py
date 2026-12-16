"""原生天涯会员协议；布局见static/welfare/member_state_codec.txt。"""
import struct
from native_items import response
INFO_REQ,INFO_RSP=0x6748,0x6749
DAILY_REQ,DAILY_RSP=0x674a,0x674b
LEVEL_REQ,LEVEL_RSP=0x674c,0x674d
HISTORY_REQ,HISTORY_RSP=0x6752,0x6753
HIDE_REQ,HIDE_RSP=0x6754,0x6755
REQUESTS=(INFO_REQ,DAILY_REQ,LEVEL_REQ,HISTORY_REQ,HIDE_REQ)
def decode(inner,actor):
    if len(inner)<28:raise ValueError('会员请求头不完整')
    size,mid=struct.unpack_from('>II',inner)
    if size!=len(inner)or mid not in REQUESTS or int.from_bytes(inner[16:24],'big')!=actor or int.from_bytes(inner[24:28],'big')!=mid:raise ValueError('会员请求身份不符')
    widths={INFO_REQ:8,DAILY_REQ:8,LEVEL_REQ:4,HISTORY_REQ:8,HIDE_REQ:1}
    if len(inner)!=28+widths[mid]:raise ValueError('会员请求字段长度不符')
    value=int.from_bytes(inner[28:],'big')
    if mid in(INFO_REQ,DAILY_REQ,HISTORY_REQ)and value!=actor:raise ValueError('会员请求角色不符')
    return mid,value
def info(actor,experience,day_time,levels,hidden,multipliers=(1,1,1,1,1),*,grade):
    # 26D0AB0逐字节保留状态；AS SetRewardMC仅在状态1显示按钮，2显示已领取。
    states=bytes(2 if i in levels else 1 if i<grade else 0 for i in range(5))
    body=struct.pack('>QqiiiB',actor,experience,0,0,day_time,5)+states+bytes([5,*multipliers,int(hidden)])
    return response(INFO_RSP,body)
def daily(error=0):return response(DAILY_RSP,struct.pack('>i',error))
def level(index,error=0):return response(LEVEL_RSP,struct.pack('>ii',index,error))
def hide(hidden):return response(HIDE_RSP,bytes([int(hidden)]))
def history(records):
    rows=[]
    for record in reversed(records):
        amount=record['amount']
        while amount and len(rows)<500:
            part=min(amount,2**31-1);rows.append((record['time'],part,0));amount-=part
        if len(rows)==500:break
    return response(HISTORY_RSP,struct.pack('>i',len(rows))+b''.join(struct.pack('>iii',*r)for r in rows))
