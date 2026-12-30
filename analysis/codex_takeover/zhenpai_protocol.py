"""原始镇派 45E7–45F1 协议；布局证据见 static/zhenpai。"""
import struct
from skill_protocol import request_body,response

REQUESTS=frozenset((0x45e7,0x45e9,0x45eb,0x45ed,0x45f0))


def decode_request(raw,actor):
    mid=int.from_bytes(raw[4:8],'big');body=request_body(mid,raw)
    if mid not in REQUESTS or int.from_bytes(raw[16:24],'big')!=actor:raise ValueError('镇派请求角色或消息号不匹配')
    if mid==0x45e9:
        if body!=b'\0':raise ValueError('镇派查询格式错误')
        return dict(action='query')
    if mid==0x45e7:
        if len(body)<4:raise ValueError('镇派分离请求过短')
        count=struct.unpack_from('>i',body)[0]
        if not 1<=count<=5 or len(body)!=4+count*8:raise ValueError('镇派分离数量错误')
        positions=[dict(container=c,position=p)for c,p in struct.iter_unpack('>ii',body[4:])]
        if len({(r['container'],r['position'])for r in positions})!=count:raise ValueError('镇派分离位置重复')
        return dict(action='separate',positions=positions)
    if len(body)!=4:raise ValueError('镇派部位请求格式错误')
    position=struct.unpack('>i',body)[0]
    if not 0<=position<=12:raise ValueError('镇派部位无效')
    return dict(action={0x45eb:'upgrade',0x45ed:'awaken',0x45f0:'clear'}[mid],position=position)


def data(rows):
    if len(rows)>51:raise ValueError('镇派部位数超过原始协议限制')
    return struct.pack('>i',len(rows))+b''.join(struct.pack('>iiii',r['position'],r['group'],r['level'],int(r['cuixing']))for r in rows)+struct.pack('>iQi',0,0,0)


def query(rows,error=0):return response(0x45ea,struct.pack('>i',error)+data(rows))
def sync(rows):return response(0x45ef,data(rows))
def operation(action,position,error=0):
    body=struct.pack('>ii',error,position)
    if action=='clear':body+=struct.pack('>iq',0,0)
    return response({'upgrade':0x45ec,'awaken':0x45ee,'clear':0x45f1}[action],body)


def separate(results):
    body=struct.pack('>i',len(results))
    for result in results:
        items=result['items']
        body+=struct.pack('>ii',result['error'],len(items))
        body+=b''.join(struct.pack('>ii',r['template_id'],r['count'])for r in items)
        body+=struct.pack('>q',0)
    return response(0x45e8,body)
