"""原536C/536D通用角色查询的type2奇珍心愿。"""
import struct

from skill_protocol import request_body,response

QUERY = 0x536c


def decode(inner,actor):
    body = request_body(QUERY,inner)
    if int.from_bytes(inner[16:24],'big') != actor:
        raise ValueError('他人心愿查询角色不符')
    if len(body)<16:
        raise ValueError('他人心愿查询字段不完整')
    target,kind,size = struct.unpack_from('>Qii',body)
    if not 0<=size<=32 or len(body)!=16+size:
        raise ValueError('他人心愿查询回调长度错误')
    return target,kind,bytes(body[16:])


def result(target,callback,*,state=None,now=None,error=0):
    if error:
        body = struct.pack('>Qii',target,0,error)
    else:
        from rare_wish_state import slots,week
        from rare_exchange_state import view
        data = state.rare_wishes
        rows = data['rows'] if data else []
        exchange = view(state.rare_exchange,now)
        received = {tuple(row[1:]) for row in exchange['received']} if week(data)==exchange['week'] else set()
        body = struct.pack('>Qiihi',target,2,week(data),slots(state.rare_collection),len(rows))
        body += b''.join(struct.pack('>iiB',cid,tid,int((cid,tid) in received)) for cid,tid in rows)
    return response(QUERY+1,body+struct.pack('>i',len(callback))+callback)
