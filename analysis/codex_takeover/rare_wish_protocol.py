"""原35A6按count、card_id_arr、item_id_arr；35A7附原设置周时间。"""
import struct
from skill_protocol import request_body,response

SET = 0x35a6


def decode(inner,actor):
    body = request_body(SET,inner)
    if int.from_bytes(inner[16:24],'big') != actor:
        raise ValueError('奇珍心愿请求角色不匹配')
    if len(body)<4:
        raise ValueError('奇珍心愿数量缺失')
    count, = struct.unpack_from('>i',body)
    if not 0<=count<=5 or len(body) != 4+8*count:
        raise ValueError('奇珍心愿数量或长度错误')
    cards = struct.unpack_from(f'>{count}i',body,4)
    items = struct.unpack_from(f'>{count}i',body,4+4*count)
    return [list(row) for row in zip(cards,items,strict=True)]


def result(error,data):
    from rare_wish_state import week
    rows = data['rows'] if data else []
    body = struct.pack('>ii',error,len(rows))
    body += b''.join(struct.pack('>i',cid) for cid,tid in rows)
    body += b''.join(struct.pack('>i',tid) for cid,tid in rows)
    return response(SET+1,body+struct.pack('>i',week(data)))


def core(state,now):
    from rare_wish_state import slots,week
    from rare_exchange_state import view
    data = state.rare_wishes
    rows = data['rows'] if data else []
    exchange = view(state.rare_exchange,now)
    received = {tuple(row[1:]) for row in exchange['received']} if week(data)==exchange['week'] else set()
    body = struct.pack('>3iI2ihi',week(data),exchange['week'],len(exchange['sent']),exchange['total'],
                       0,0,slots(state.rare_collection),len(rows))
    body += b''.join(struct.pack('>iiB',cid,tid,int((cid,tid) in received)) for cid,tid in rows)
    for key in ('sent','received'):
        body += struct.pack('>i',len(exchange[key]))
        body += b''.join(struct.pack('>Qii',*row) for row in exchange[key])
    return body
