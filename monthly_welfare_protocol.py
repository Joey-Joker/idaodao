"""原生手机福利状态和领取协议，离线规则不使用手机资料。"""
import json,struct
from native_items import response
STATUS_REQ,STATUS_RSP=0x1582,0x1583
CLAIM_REQ,CLAIM_RSP=0x1588,0x1589
REQUESTS=(STATUS_REQ,CLAIM_REQ)
FIRST_POINTS,MONTHLY_POINTS=1000,300
TEXT=json.dumps(dict(bindUseSmsWithBtn='本地福利无需绑定手机号。首次礼1000绑定点券，每月礼300绑定点券。',unbind='离线福利免绑手机号，按角色保存。首次礼仅领一次，每月礼每个自然月一次。'),ensure_ascii=False,separators=(',',':'))
def decode(inner,actor):
    if len(inner)!=29:raise ValueError('每月福利请求长度不符')
    size,mid=struct.unpack_from('>II',inner)
    if size!=len(inner)or mid not in REQUESTS or int.from_bytes(inner[16:24],'big')!=actor or int.from_bytes(inner[24:28],'big')!=mid:raise ValueError('每月福利请求身份不符')
    if mid==CLAIM_REQ and inner[28]not in(0,1):raise ValueError('每月福利礼包编号不符')
    return mid,inner[28]
def string(value):
    raw=value.encode('utf8')+b'\0';return struct.pack('>I',len(raw))+raw
def status(first,monthly,now):
    # 手机字段仍遵守原生字符串契约；不存储或伪造号码。
    body=struct.pack('>iB',0,1)+string('')+struct.pack('>4i',now,first,now,monthly)+string(TEXT)
    return response(STATUS_RSP,body)
def claim(kind,error=0):return response(CLAIM_RSP,struct.pack('>iB',error,kind))
